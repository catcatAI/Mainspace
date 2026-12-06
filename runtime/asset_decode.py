"""Bounded, injected image-decoder contract for the CPU presentation pipeline.

This module contains no codec, filesystem, network, display or device backend.
Production decoders are intentionally not supplied here; tests use fake decoders.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import hashlib
from typing import Protocol

from runtime.assets import (
    AssetBudgetExceeded,
    AssetError,
    AssetIntegrityError,
    AssetLicenseError,
    AssetLicensePolicy,
    AssetManifest,
    LoadedAsset,
)


RASTER_MEDIA_TYPES = frozenset({"image/png", "image/jpeg", "image/webp"})


class AssetDecodeError(AssetError):
    """The injected decoder failed or violated its output contract."""


class DecodedPixelFormat(str, Enum):
    RGBA8_UNPREMULTIPLIED = "rgba8_unpremultiplied"


@dataclass(frozen=True)
class DecodeLimits:
    max_encoded_bytes: int = 16 * 1024 * 1024
    max_width: int = 4096
    max_height: int = 4096
    max_pixels: int = 4 * 1024 * 1024
    max_decoded_bytes: int = 16 * 1024 * 1024
    max_frames: int = 1
    max_metadata_bytes: int = 64 * 1024

    def __post_init__(self) -> None:
        for name in (
            "max_encoded_bytes", "max_width", "max_height", "max_pixels",
            "max_decoded_bytes", "max_frames", "max_metadata_bytes",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise AssetError(f"{name} must be a positive integer")
        if self.max_decoded_bytes < 4:
            raise AssetError("max_decoded_bytes must allow at least one RGBA pixel")


@dataclass(frozen=True)
class DecodeRequest:
    manifest: AssetManifest
    encoded_payload: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.manifest, AssetManifest):
            raise AssetError("decode request requires AssetManifest")
        if not isinstance(self.encoded_payload, bytes):
            raise AssetError("encoded_payload must be immutable bytes")


@dataclass(frozen=True)
class DecodedImage:
    width: int
    height: int
    rgba8: bytes
    source_color_space: str = "srgb"
    pixel_format: DecodedPixelFormat = DecodedPixelFormat.RGBA8_UNPREMULTIPLIED
    frame_count: int = 1
    metadata: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        for name in ("width", "height", "frame_count"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise AssetDecodeError(f"decoded {name} must be a positive integer")
        if not isinstance(self.rgba8, bytes):
            raise AssetDecodeError("decoded RGBA payload must be immutable bytes")
        if len(self.rgba8) != self.width * self.height * 4:
            raise AssetDecodeError("decoded RGBA payload length does not match dimensions")
        if not isinstance(self.pixel_format, DecodedPixelFormat):
            raise AssetDecodeError("unsupported decoded pixel format")
        if (not isinstance(self.source_color_space, str)
                or not self.source_color_space.strip()
                or len(self.source_color_space) > 64):
            raise AssetDecodeError("source_color_space must be a non-empty identifier of at most 64 chars")
        metadata = tuple(self.metadata)
        if len(metadata) > 64 or any(
            not isinstance(pair, tuple) or len(pair) != 2
            or not all(isinstance(value, str) and value for value in pair)
            for pair in metadata
        ):
            raise AssetDecodeError("decoded metadata must contain at most 64 non-empty string pairs")
        if len({key for key, _ in metadata}) != len(metadata):
            raise AssetDecodeError("decoded metadata contains duplicate keys")
        object.__setattr__(self, "metadata", metadata)


class AssetDecoder(Protocol):
    """Injected pure decoder; must honor limits before allocating decoded output."""

    def decode(self, request: DecodeRequest, limits: DecodeLimits) -> DecodedImage:
        """Decode encoded bytes only; no I/O, networking or device access."""
        ...


class AssetDecodeService:
    """Validate raw asset provenance and decoder output before it can be cached."""

    def __init__(self, decoder: AssetDecoder, *, limits: DecodeLimits | None = None,
                 license_policy: AssetLicensePolicy | None = None,
                 supported_media_types: frozenset[str] = RASTER_MEDIA_TYPES) -> None:
        if not callable(getattr(decoder, "decode", None)):
            raise AssetError("decoder must provide decode(request, limits)")
        if not isinstance(supported_media_types, frozenset) or not supported_media_types:
            raise AssetError("supported_media_types must be a non-empty frozenset")
        if any(media not in RASTER_MEDIA_TYPES for media in supported_media_types):
            raise AssetError("only bounded raster media types may be enabled")
        if limits is not None and not isinstance(limits, DecodeLimits):
            raise AssetError("limits must be DecodeLimits")
        if license_policy is not None and not isinstance(license_policy, AssetLicensePolicy):
            raise AssetError("license_policy must be AssetLicensePolicy")
        self.decoder = decoder
        self.limits = limits or DecodeLimits()
        self.license_policy = license_policy or AssetLicensePolicy()
        self.supported_media_types = supported_media_types

    def validate_manifest(self, manifest: AssetManifest) -> None:
        """Cheap policy/identity preflight usable before asynchronous admission."""
        if not isinstance(manifest, AssetManifest):
            raise AssetError("manifest must be AssetManifest")
        if manifest.media_type not in self.supported_media_types:
            raise AssetDecodeError("unsupported or unsafe decoder media type")
        self.license_policy.check(manifest.license)
        if manifest.byte_length > self.limits.max_encoded_bytes:
            raise AssetBudgetExceeded("encoded asset exceeds decoder input budget")
        if manifest.width is not None:
            pixels = manifest.width * manifest.height
            if (manifest.width > self.limits.max_width
                    or manifest.height > self.limits.max_height
                    or pixels > self.limits.max_pixels
                    or pixels * 4 > self.limits.max_decoded_bytes):
                raise AssetBudgetExceeded("manifest dimensions exceed decoder output budget")

    def validate_decoded(self, manifest: AssetManifest,
                         decoded: DecodedImage) -> DecodedImage:
        """Validate a worker-produced image without invoking the synchronous decoder."""
        self.validate_manifest(manifest)
        if not isinstance(decoded, DecodedImage):
            raise AssetDecodeError("decoder must return DecodedImage")
        if decoded.width > self.limits.max_width or decoded.height > self.limits.max_height:
            raise AssetBudgetExceeded("decoded dimensions exceed budget")
        pixels = decoded.width * decoded.height
        if pixels > self.limits.max_pixels:
            raise AssetBudgetExceeded("decoded pixel count exceeds budget")
        decoded_bytes = pixels * 4
        if decoded_bytes > self.limits.max_decoded_bytes:
            raise AssetBudgetExceeded("decoded RGBA bytes exceed budget")
        if decoded.frame_count > self.limits.max_frames:
            raise AssetBudgetExceeded("decoded frame count exceeds budget")
        metadata_bytes = sum(
            len(key.encode("utf-8")) + len(value.encode("utf-8"))
            for key, value in decoded.metadata
        )
        if metadata_bytes > self.limits.max_metadata_bytes:
            raise AssetBudgetExceeded("decoded metadata exceeds budget")
        if manifest.width is not None and (decoded.width, decoded.height) != (
            manifest.width, manifest.height
        ):
            raise AssetIntegrityError("decoded dimensions do not match manifest claims")
        if (manifest.color_space is not None
                and decoded.source_color_space != manifest.color_space):
            raise AssetIntegrityError("decoded source color space does not match manifest claim")
        return decoded

    def decode(self, loaded: LoadedAsset) -> DecodedImage:
        if not isinstance(loaded, LoadedAsset):
            raise AssetError("loaded asset must be LoadedAsset")
        manifest = loaded.manifest
        payload = loaded.payload
        self.validate_manifest(manifest)
        if not isinstance(payload, bytes):
            raise AssetIntegrityError("loaded asset payload must be immutable bytes")
        if len(payload) != manifest.byte_length:
            raise AssetIntegrityError("encoded payload length does not match manifest")
        if hashlib.sha256(payload).hexdigest() != manifest.content_hash:
            raise AssetIntegrityError("encoded payload hash does not match manifest")
        request = DecodeRequest(manifest, payload)
        try:
            decoded = self.decoder.decode(request, self.limits)
        except AssetError:
            raise
        except Exception as exc:
            raise AssetDecodeError("injected asset decoder failed") from exc
        return self.validate_decoded(manifest, decoded)



__all__ = [
    "RASTER_MEDIA_TYPES", "AssetDecodeError", "DecodedPixelFormat",
    "DecodeLimits", "DecodeRequest", "DecodedImage", "AssetDecoder",
    "AssetDecodeService",
]
