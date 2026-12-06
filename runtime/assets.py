"""Bounded presentation asset manifests, license provenance and CAS loading.

The loader uses an injected blob-reader interface and never opens files or
connects to a storage/device backend itself.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import hashlib
import json
import re
from types import MappingProxyType
from typing import Mapping, Protocol

from runtime.graph import GraphNode, NodeKind
from runtime.presentation import AssetRef


ASSET_SCHEMA_VERSION = 1
MAX_MANIFEST_BYTES = 64 * 1024

_HASH = re.compile(r"^[0-9a-f]{64}$")
DEFAULT_MEDIA_TYPES = frozenset({
    "image/png", "image/jpeg", "image/webp", "image/svg+xml",
    "audio/wav", "audio/ogg", "audio/flac",
    "font/ttf", "font/otf", "font/woff2",
    "model/gltf+json", "model/gltf-binary",
})


class AssetError(ValueError):
    pass


class AssetNotFound(AssetError):
    pass


class AssetIntegrityError(AssetError):
    pass


class AssetLicenseError(AssetError):
    pass


class AssetBudgetExceeded(AssetError):
    pass


class AssetLoaderClosed(AssetError):
    pass


class LicenseStatus(str, Enum):
    DECLARED = "declared"
    REVIEW_REQUIRED = "review_required"
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass(frozen=True)
class LicenseProvenance:
    license_id: str
    license_name: str
    status: LicenseStatus
    creator: str = ""
    source_uri: str = ""
    attribution: str = ""
    attribution_required: bool = False
    review_record_id: str = ""

    def __post_init__(self) -> None:
        for name in ("license_id", "license_name"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise AssetError(f"{name} is required")
        if not isinstance(self.status, LicenseStatus):
            raise AssetError("status must be LicenseStatus")
        for name in ("creator", "source_uri", "attribution", "review_record_id"):
            if not isinstance(getattr(self, name), str):
                raise AssetError(f"{name} must be a string")
        if not isinstance(self.attribution_required, bool):
            raise AssetError("attribution_required must be bool")
        if self.attribution_required and not self.attribution.strip():
            raise AssetError("required attribution text is missing")
        if self.status is LicenseStatus.APPROVED:
            if not self.review_record_id.strip():
                raise AssetError("approved license provenance requires a review record")
            if not self.creator.strip() or not self.source_uri.strip():
                raise AssetError("approved license provenance requires creator and source")


@dataclass(frozen=True)
class AssetManifest:
    asset_id: str
    version: str
    content_hash: str
    media_type: str
    byte_length: int
    license: LicenseProvenance
    width: int | None = None
    height: int | None = None
    duration_ms: int | None = None
    color_space: str | None = None
    locale: str | None = None
    variant: str | None = None
    alt_text: str = ""
    metadata: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.asset_id, str) or not self.asset_id.strip():
            raise AssetError("asset_id is required")
        if not isinstance(self.version, str) or not self.version.strip():
            raise AssetError("version is required")
        if not isinstance(self.content_hash, str) or not _HASH.fullmatch(self.content_hash):
            raise AssetError("content_hash must be a lowercase SHA-256 digest")
        if (not isinstance(self.media_type, str)
                or not re.fullmatch(r"[a-z0-9][a-z0-9!#$&^_.+-]*/[a-z0-9][a-z0-9!#$&^_.+-]*", self.media_type)):
            raise AssetError("media_type must be a lowercase MIME type")
        if (isinstance(self.byte_length, bool) or not isinstance(self.byte_length, int)
                or self.byte_length < 0):
            raise AssetError("byte_length must be a non-negative integer")
        if not isinstance(self.license, LicenseProvenance):
            raise AssetError("license provenance is required")
        for name in ("width", "height", "duration_ms"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value <= 0
            ):
                raise AssetError(f"{name} must be a positive integer")
        if (self.width is None) != (self.height is None):
            raise AssetError("width and height must be provided together")
        if not isinstance(self.alt_text, str) or len(self.alt_text) > 4096:
            raise AssetError("alt_text must be a string of at most 4096 characters")
        for name in ("color_space", "locale", "variant"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise AssetError(f"{name} must be a non-empty string when provided")
        metadata = tuple(self.metadata)
        if any(
            not isinstance(pair, tuple) or len(pair) != 2
            or not all(isinstance(item, str) and item for item in pair)
            for pair in metadata
        ):
            raise AssetError("metadata must contain non-empty string pairs")
        if len(metadata) > 64 or len({key for key, _ in metadata}) != len(metadata):
            raise AssetError("metadata exceeds limit or contains duplicate keys")
        object.__setattr__(self, "metadata", metadata)

    def to_bytes(self) -> bytes:
        """Serialize a canonical, versioned manifest for storage as a CAS blob."""
        value = {
            "schema_version": ASSET_SCHEMA_VERSION,
            "asset_id": self.asset_id,
            "version": self.version,
            "content_hash": self.content_hash,
            "media_type": self.media_type,
            "byte_length": self.byte_length,
            "license": {
                "license_id": self.license.license_id,
                "license_name": self.license.license_name,
                "status": self.license.status.value,
                "creator": self.license.creator,
                "source_uri": self.license.source_uri,
                "attribution": self.license.attribution,
                "attribution_required": self.license.attribution_required,
                "review_record_id": self.license.review_record_id,
            },
            "width": self.width,
            "height": self.height,
            "duration_ms": self.duration_ms,
            "color_space": self.color_space,
            "locale": self.locale,
            "variant": self.variant,
            "alt_text": self.alt_text,
            "metadata": [list(pair) for pair in self.metadata],
        }
        payload = json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        if len(payload) > MAX_MANIFEST_BYTES:
            raise AssetError("serialized manifest exceeds size limit")
        return payload

    @classmethod
    def from_bytes(cls, payload: bytes) -> "AssetManifest":
        if not isinstance(payload, bytes) or len(payload) > MAX_MANIFEST_BYTES:
            raise AssetError("manifest payload must be bounded bytes")
        def unique_object(pairs):
            result = {}
            for key, item in pairs:
                if key in result:
                    raise AssetError("manifest contains duplicate JSON keys")
                result[key] = item
            return result

        try:
            value = json.loads(payload.decode("utf-8"), object_pairs_hook=unique_object)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AssetError("manifest is not valid UTF-8 JSON") from exc
        expected = {
            "schema_version", "asset_id", "version", "content_hash", "media_type",
            "byte_length", "license", "width", "height", "duration_ms",
            "color_space", "locale", "variant", "alt_text", "metadata",
        }
        if not isinstance(value, dict) or set(value) != expected:
            raise AssetError("manifest fields do not match schema")
        if (isinstance(value["schema_version"], bool)
                or not isinstance(value["schema_version"], int)
                or value["schema_version"] != ASSET_SCHEMA_VERSION):
            raise AssetError("unsupported asset manifest schema version")
        license_data = value["license"]
        license_fields = {
            "license_id", "license_name", "status", "creator", "source_uri",
            "attribution", "attribution_required", "review_record_id",
        }
        if not isinstance(license_data, dict) or set(license_data) != license_fields:
            raise AssetError("license provenance fields do not match schema")
        try:
            provenance = LicenseProvenance(
                license_data["license_id"], license_data["license_name"],
                LicenseStatus(license_data["status"]),
                creator=license_data["creator"],
                source_uri=license_data["source_uri"],
                attribution=license_data["attribution"],
                attribution_required=license_data["attribution_required"],
                review_record_id=license_data["review_record_id"],
            )
            metadata = tuple(tuple(pair) for pair in value["metadata"])
            return cls(
                value["asset_id"], value["version"], value["content_hash"],
                value["media_type"], value["byte_length"], provenance,
                width=value["width"], height=value["height"],
                duration_ms=value["duration_ms"], color_space=value["color_space"],
                locale=value["locale"], variant=value["variant"],
                alt_text=value["alt_text"], metadata=metadata,
            )
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, AssetError):
                raise
            raise AssetError("manifest values do not match schema") from exc

    def to_graph_node(self) -> GraphNode:
        """Create a descriptive graph node; this does not load or execute bytes."""
        details = {
            "media_type": self.media_type,
            "byte_length": self.byte_length,
            "license_id": self.license.license_id,
            "license_status": self.license.status.value,
            "manifest_json": self.to_bytes().decode("utf-8"),
        }
        if self.locale is not None:
            details["locale"] = self.locale
        if self.variant is not None:
            details["variant"] = self.variant
        return GraphNode.create(
            NodeKind.ART_ASSET, self.asset_id, self.version,
            content_hash=self.content_hash, trust="untrusted", metadata=details,
        )

    @classmethod
    def from_graph_node(cls, node: GraphNode) -> "AssetManifest":
        if not isinstance(node, GraphNode) or node.kind is not NodeKind.ART_ASSET:
            raise AssetError("graph node must be ART_ASSET")
        encoded = node.meta("manifest_json")
        if encoded is None:
            raise AssetError("ART_ASSET graph node has no manifest provenance")
        manifest = cls.from_bytes(encoded.encode("utf-8"))
        if (node.name != manifest.asset_id or node.version != manifest.version
                or node.content_hash != manifest.content_hash):
            raise AssetIntegrityError("graph node identity does not match asset manifest")
        return manifest


class BlobReader(Protocol):
    def get_blob_bounded(self, digest: str, max_bytes: int) -> bytes | None:
        """Return at most max_bytes; reject an oversized blob before full read."""
        ...


class AssetLicensePolicy:
    """Explicit license-status gate; it does not infer or provide legal advice."""

    def __init__(self, *, allowed_statuses: frozenset[LicenseStatus] = frozenset({
        LicenseStatus.APPROVED,
    }), denied_license_ids: frozenset[str] = frozenset()):
        if not isinstance(allowed_statuses, frozenset) or any(
            not isinstance(item, LicenseStatus) for item in allowed_statuses
        ):
            raise AssetError("allowed_statuses must be a frozenset of LicenseStatus")
        if not isinstance(denied_license_ids, frozenset) or any(
            not isinstance(item, str) or not item.strip()
            for item in denied_license_ids
        ):
            raise AssetError("denied_license_ids must be a frozenset of strings")
        self.allowed_statuses = allowed_statuses
        self.denied_license_ids = denied_license_ids

    def check(self, provenance: LicenseProvenance) -> None:
        if provenance.status is LicenseStatus.REJECTED:
            raise AssetLicenseError("asset license provenance is explicitly rejected")
        if provenance.license_id in self.denied_license_ids:
            raise AssetLicenseError("license ID is denied by policy")
        if provenance.status not in self.allowed_statuses:
            raise AssetLicenseError("license provenance is not approved by policy")


class AssetCatalog:
    """Immutable, version-exact asset manifest catalog."""

    def __init__(self, manifests: tuple[AssetManifest, ...], *, max_manifests: int = 4096):
        if isinstance(max_manifests, bool) or not isinstance(max_manifests, int) or max_manifests < 1:
            raise AssetError("max_manifests must be a positive integer")
        if not isinstance(manifests, tuple) or len(manifests) > max_manifests:
            raise AssetError("manifests must be a bounded tuple")
        entries: dict[tuple[str, str], AssetManifest] = {}
        for manifest in manifests:
            if not isinstance(manifest, AssetManifest):
                raise AssetError("catalog accepts AssetManifest values only")
            key = (manifest.asset_id, manifest.version)
            if key in entries:
                raise AssetError("duplicate asset identity/version")
            entries[key] = manifest
        self._entries: Mapping[tuple[str, str], AssetManifest] = MappingProxyType(entries)

    def resolve(self, asset_id: str, version: str) -> AssetManifest:
        try:
            return self._entries[(asset_id, version)]
        except KeyError as exc:
            raise AssetNotFound(f"asset manifest not found: {asset_id}@{version}") from exc

    def resolve_ref(self, asset_ref: AssetRef) -> AssetManifest:
        """Resolve an AssetRef to one exact manifest and verify all supplied claims."""
        if not isinstance(asset_ref, AssetRef):
            raise AssetError("asset_ref must be AssetRef")
        if asset_ref.version is not None:
            manifest = self.resolve(asset_ref.asset_id, asset_ref.version)
        else:
            identity_matches = tuple(
                item for (asset_id, _), item in self._entries.items()
                if asset_id == asset_ref.asset_id
            )
            if not identity_matches:
                raise AssetNotFound("AssetRef asset ID is not present in the catalog")
            matches = tuple(
                item for item in identity_matches
                if item.content_hash == asset_ref.content_hash
            )
            if not matches:
                raise AssetIntegrityError("AssetRef content hash does not match any catalog version")
            if len(matches) != 1:
                raise AssetIntegrityError("AssetRef version is ambiguous; include an explicit version")
            manifest = matches[0]

        if (manifest.asset_id != asset_ref.asset_id
                or manifest.content_hash != asset_ref.content_hash
                or manifest.media_type != asset_ref.media_type
                or manifest.byte_length != asset_ref.byte_length):
            raise AssetIntegrityError("AssetRef core metadata does not match resolved manifest")
        for name in ("width", "height", "duration_ms", "color_space"):
            claim = getattr(asset_ref, name)
            if claim is not None and claim != getattr(manifest, name):
                raise AssetIntegrityError(f"AssetRef {name} claim does not match manifest")
        if asset_ref.license_id is not None and asset_ref.license_id != manifest.license.license_id:
            raise AssetIntegrityError("AssetRef license ID does not match manifest")
        if asset_ref.alt_text and asset_ref.alt_text != manifest.alt_text:
            raise AssetIntegrityError("AssetRef alt_text does not match manifest")
        return manifest

    def __len__(self) -> int:
        return len(self._entries)


@dataclass(frozen=True)
class LoadedAsset:
    manifest: AssetManifest
    payload: bytes

    def to_ref(self) -> AssetRef:
        return AssetRef(
            self.manifest.asset_id, self.manifest.content_hash,
            self.manifest.media_type, self.manifest.byte_length,
            alt_text=self.manifest.alt_text, width=self.manifest.width,
            height=self.manifest.height, duration_ms=self.manifest.duration_ms,
            color_space=self.manifest.color_space,
            license_id=self.manifest.license.license_id,
            version=self.manifest.version,
        )


class MemoryBlobStore:
    """Pure in-memory blob reader for unit tests and software-only workflows."""

    def __init__(self, blobs: Mapping[str, bytes] | None = None):
        self._blobs: dict[str, bytes] = {}
        for digest, payload in (blobs or {}).items():
            if not isinstance(payload, bytes) or hashlib.sha256(payload).hexdigest() != digest:
                raise AssetIntegrityError("memory blob key does not match payload digest")
            self._blobs[digest] = payload

    def put(self, payload: bytes) -> str:
        if not isinstance(payload, bytes):
            raise AssetError("blob payload must be bytes")
        digest = hashlib.sha256(payload).hexdigest()
        self._blobs[digest] = payload
        return digest

    def get_blob_bounded(self, digest: str, max_bytes: int) -> bytes | None:
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 0:
            raise AssetError("max_bytes must be a non-negative integer")
        payload = self._blobs.get(digest)
        if payload is not None and len(payload) > max_bytes:
            raise AssetBudgetExceeded("blob exceeds bounded read limit")
        return payload


class AssetLoader:
    """Bounded lazy loader; content integrity and license policy checked before use."""

    def __init__(self, blob_reader: BlobReader, *,
                 license_policy: AssetLicensePolicy | None = None,
                 supported_media_types: frozenset[str] = DEFAULT_MEDIA_TYPES,
                 max_asset_bytes: int = 16 * 1024 * 1024,
                 max_total_bytes: int = 64 * 1024 * 1024,
                 max_loaded_assets: int = 256):
        if not callable(getattr(blob_reader, "get_blob_bounded", None)):
            raise AssetError("blob_reader must provide get_blob_bounded(digest, max_bytes)")
        if not isinstance(supported_media_types, frozenset) or not supported_media_types:
            raise AssetError("supported_media_types must be a non-empty frozenset")
        for name, value in (
            ("max_asset_bytes", max_asset_bytes),
            ("max_total_bytes", max_total_bytes),
            ("max_loaded_assets", max_loaded_assets),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise AssetError(f"{name} must be a positive integer")
        if max_asset_bytes > max_total_bytes:
            raise AssetError("max_asset_bytes cannot exceed max_total_bytes")
        if license_policy is not None and not isinstance(license_policy, AssetLicensePolicy):
            raise AssetError("license_policy must be AssetLicensePolicy")
        self.blob_reader = blob_reader
        self.license_policy = license_policy or AssetLicensePolicy()
        self.supported_media_types = supported_media_types
        self.max_asset_bytes = max_asset_bytes
        self.max_total_bytes = max_total_bytes
        self.max_loaded_assets = max_loaded_assets
        self._loaded: dict[tuple[str, str], LoadedAsset] = {}
        self._loaded_bytes = 0
        self._closed = False

    @property
    def loaded_bytes(self) -> int:
        return self._loaded_bytes

    @property
    def loaded_count(self) -> int:
        return len(self._loaded)

    def load(self, manifest: AssetManifest) -> LoadedAsset:
        if self._closed:
            raise AssetLoaderClosed("asset loader is closed")
        if not isinstance(manifest, AssetManifest):
            raise AssetError("manifest must be AssetManifest")
        key = (manifest.asset_id, manifest.version)
        cached = self._loaded.get(key)
        if cached is not None:
            if cached.manifest != manifest:
                raise AssetIntegrityError("asset identity/version was rebound to different metadata")
            return cached
        if manifest.media_type not in self.supported_media_types:
            raise AssetError("unsupported media type")
        self.license_policy.check(manifest.license)
        if manifest.byte_length > self.max_asset_bytes:
            raise AssetBudgetExceeded("asset exceeds per-asset byte budget")
        if len(self._loaded) >= self.max_loaded_assets:
            raise AssetBudgetExceeded("loaded asset count budget exceeded")
        if self._loaded_bytes + manifest.byte_length > self.max_total_bytes:
            raise AssetBudgetExceeded("total loaded asset byte budget exceeded")
        try:
            payload = self.blob_reader.get_blob_bounded(
                manifest.content_hash, min(self.max_asset_bytes, manifest.byte_length))
        except ValueError as exc:
            raise AssetBudgetExceeded("blob reader rejected bounded asset read") from exc
        if payload is None:
            raise AssetNotFound("asset blob is missing from CAS")
        if not isinstance(payload, bytes):
            raise AssetIntegrityError("blob reader returned a non-bytes payload")
        if len(payload) != manifest.byte_length:
            raise AssetIntegrityError("asset byte length does not match manifest")
        if hashlib.sha256(payload).hexdigest() != manifest.content_hash:
            raise AssetIntegrityError("asset SHA-256 does not match manifest")
        loaded = LoadedAsset(manifest, payload)
        self._loaded[key] = loaded
        self._loaded_bytes += len(payload)
        return loaded

    def release(self, asset_id: str, version: str) -> bool:
        loaded = self._loaded.pop((asset_id, version), None)
        if loaded is None:
            return False
        self._loaded_bytes -= len(loaded.payload)
        return True

    def close(self) -> None:
        if self._closed:
            return
        self._loaded.clear()
        self._loaded_bytes = 0
        self._closed = True


__all__ = [
    "ASSET_SCHEMA_VERSION", "MAX_MANIFEST_BYTES", "DEFAULT_MEDIA_TYPES",
    "AssetError", "AssetNotFound",
    "AssetIntegrityError", "AssetLicenseError", "AssetBudgetExceeded",
    "AssetLoaderClosed", "LicenseStatus", "LicenseProvenance",
    "AssetManifest", "BlobReader", "AssetLicensePolicy", "AssetCatalog",
    "LoadedAsset", "MemoryBlobStore", "AssetLoader",
]
