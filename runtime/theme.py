"""Bounded, pure-data Theme manifest validation and immutable resolution.

This module does not load files/assets, render UI, access devices or grant authority.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import re
from types import MappingProxyType
from typing import Mapping


THEME_SCHEMA_VERSION = 1
MAX_MANIFEST_BYTES = 256 * 1024
MAX_TOKENS = 4096
MAX_ASSET_REFS = 512
MAX_FALLBACK_HOPS = 8
MAX_ID_BYTES = 128
MAX_VERSION_BYTES = 64
_HASH = re.compile(r"^[0-9a-f]{64}$")
_TOKEN_ID = re.compile(r"^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*$")
_COLOR_SPACES = {"srgb", "linear-srgb", "display-p3", "linear-display-p3"}
_STYLES = {"normal", "italic", "oblique"}
_EASING = {"linear", "ease-in", "ease-out", "ease-in-out", "step"}
_STATE_IDS = {"focus", "selected", "pressed", "disabled", "loading", "warning", "error", "recovery", "os-owned-critical"}
_STATE_CUES = {"text-label", "icon", "outline", "underline", "shape", "pattern", "badge"}
_STATE_SEVERITY = {"none", "info", "warning", "error", "critical"}


class ThemeError(ValueError):
    pass


class ThemeBudgetExceeded(ThemeError):
    pass


def _bounded_text(value: object, field: str, maximum: int = MAX_ID_BYTES) -> str:
    if not isinstance(value, str) or not value:
        raise ThemeError(f"{field} must be a non-empty string within {maximum} UTF-8 bytes")
    try:
        encoded_length = len(value.encode("utf-8", errors="strict"))
    except UnicodeEncodeError as exc:
        raise ThemeError(f"{field} contains invalid Unicode scalar values") from exc
    if encoded_length > maximum:
        raise ThemeError(f"{field} must be a non-empty string within {maximum} UTF-8 bytes")
    return value


def _finite_number(value: object, field: str, minimum: float, maximum: float,
                   *, integer: bool = False) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ThemeError(f"{field} must be a finite number")
    if not math.isfinite(value) or value < minimum or value > maximum:
        raise ThemeError(f"{field} is outside its finite range")
    if integer and not isinstance(value, int):
        raise ThemeError(f"{field} must be an integer")
    return value


def _freeze(value):
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _thaw(value):
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ThemeError("manifest contains duplicate JSON object keys")
        result[key] = value
    return result


@dataclass(frozen=True)
class ThemeAssetRef:
    asset_id: str
    version: str
    content_hash: str

    def __post_init__(self):
        _bounded_text(self.asset_id, "asset_id")
        _bounded_text(self.version, "asset version", MAX_VERSION_BYTES)
        if not isinstance(self.content_hash, str) or not _HASH.fullmatch(self.content_hash):
            raise ThemeError("asset content_hash must be lowercase SHA-256")

    def to_dict(self) -> dict:
        return {"asset_id": self.asset_id, "version": self.version,
                "content_hash": self.content_hash}


@dataclass(frozen=True)
class TokenFallback:
    mode: str
    token_id: str | None = None

    def __post_init__(self):
        if not isinstance(self.mode, str) or self.mode not in {"required", "token", "omit"}:
            raise ThemeError("fallback mode is unsupported")
        if self.mode == "token":
            if not isinstance(self.token_id, str) or not _TOKEN_ID.fullmatch(self.token_id):
                raise ThemeError("token fallback requires a valid token_id")
        elif self.token_id is not None:
            raise ThemeError("only token fallback may name token_id")

    def to_dict(self) -> dict:
        result = {"mode": self.mode}
        if self.token_id is not None:
            result["token_id"] = self.token_id
        return result


@dataclass(frozen=True)
class ThemeToken:
    token_id: str
    token_type: str
    semantic_role: str
    value_version: int
    value: Mapping
    fallback: TokenFallback
    description_key: str | None = None

    def __post_init__(self):
        if not isinstance(self.token_id, str) or not _TOKEN_ID.fullmatch(self.token_id):
            raise ThemeError("token_id must be canonical lowercase dotted/dashed ASCII")
        _bounded_text(self.token_type, "token_type", 64)
        _bounded_text(self.semantic_role, "semantic_role", 128)
        _finite_number(self.value_version, "value_version", 1, 65535, integer=True)
        if not isinstance(self.value, Mapping):
            raise ThemeError("token value must be an object")
        if not isinstance(self.fallback, TokenFallback):
            raise ThemeError("token fallback must be TokenFallback")
        if self.description_key is not None:
            _bounded_text(self.description_key, "description_key", 256)
        object.__setattr__(self, "value", _freeze(dict(self.value)))

    def to_dict(self) -> dict:
        result = {
            "token_id": self.token_id, "token_type": self.token_type,
            "semantic_role": self.semantic_role, "value_version": self.value_version,
            "value": _thaw(self.value), "fallback": self.fallback.to_dict(),
        }
        if self.description_key is not None:
            result["description_key"] = self.description_key
        return result


@dataclass(frozen=True)
class ThemeManifest:
    theme_id: str
    theme_version: str
    display_name_key: str
    minimum_runtime_contract: str
    tokens: tuple[ThemeToken, ...]
    asset_refs: tuple[ThemeAssetRef, ...] = ()
    required_features: tuple[str, ...] = ()
    description_key: str | None = None
    provenance: Mapping = None
    schema_version: int = THEME_SCHEMA_VERSION

    def __post_init__(self):
        if not isinstance(self.theme_id, str) or not _TOKEN_ID.fullmatch(self.theme_id):
            raise ThemeError("theme_id must be a canonical lowercase namespaced identifier")
        _bounded_text(self.theme_version, "theme_version", MAX_VERSION_BYTES)
        _bounded_text(self.display_name_key, "display_name_key", 256)
        _bounded_text(self.minimum_runtime_contract, "minimum_runtime_contract", 64)
        if not self.minimum_runtime_contract.isdigit() or int(self.minimum_runtime_contract) < 1:
            raise ThemeError("minimum_runtime_contract must be a positive integer string")
        _finite_number(self.schema_version, "schema_version", 1, THEME_SCHEMA_VERSION, integer=True)
        if self.schema_version != THEME_SCHEMA_VERSION:
            raise ThemeError("unsupported Theme schema version")
        if self.description_key is not None:
            _bounded_text(self.description_key, "description_key", 256)
        tokens = tuple(self.tokens)
        assets = tuple(self.asset_refs)
        if isinstance(self.required_features, str):
            raise ThemeError("required_features must be a sequence of identifiers")
        features = tuple(self.required_features)
        if len(tokens) > MAX_TOKENS:
            raise ThemeBudgetExceeded("Theme token count exceeds limit")
        if len(assets) > MAX_ASSET_REFS:
            raise ThemeBudgetExceeded("Theme asset reference count exceeds limit")
        if any(not isinstance(item, ThemeToken) for item in tokens):
            raise ThemeError("tokens must contain ThemeToken values")
        if any(not isinstance(item, ThemeAssetRef) for item in assets):
            raise ThemeError("asset_refs must contain ThemeAssetRef values")
        if len({item.token_id for item in tokens}) != len(tokens):
            raise ThemeError("duplicate token IDs are not allowed")
        if len({(item.asset_id, item.version) for item in assets}) != len(assets):
            raise ThemeError("duplicate asset identity/version references are not allowed")
        if len(features) > 64 or len(set(features)) != len(features):
            raise ThemeBudgetExceeded("required_features exceeds limit or contains duplicates")
        for feature in features:
            _bounded_text(feature, "required feature", 128)
        if self.provenance is not None and not isinstance(self.provenance, Mapping):
            raise ThemeError("provenance must be an object")
        provenance = {} if self.provenance is None else dict(self.provenance)
        if not provenance or len(provenance) > 32:
            raise ThemeError("bounded provenance object is required")
        for key, value in provenance.items():
            _bounded_text(key, "provenance key", 64)
            _bounded_text(value, "provenance value", 512)
        object.__setattr__(self, "tokens", tokens)
        object.__setattr__(self, "asset_refs", assets)
        object.__setattr__(self, "required_features", features)
        object.__setattr__(self, "provenance", MappingProxyType(provenance))

    @property
    def token_map(self) -> Mapping[str, ThemeToken]:
        return MappingProxyType({item.token_id: item for item in self.tokens})

    @property
    def canonical_hash(self) -> str:
        return hashlib.sha256(self.to_bytes()).hexdigest()

    def to_dict(self) -> dict:
        result = {
            "schema_version": self.schema_version,
            "theme_id": self.theme_id,
            "theme_version": self.theme_version,
            "display_name_key": self.display_name_key,
            "minimum_runtime_contract": self.minimum_runtime_contract,
            "required_features": list(self.required_features),
            "tokens": [item.to_dict() for item in self.tokens],
            "asset_refs": [item.to_dict() for item in self.asset_refs],
            "provenance": dict(self.provenance),
        }
        if self.description_key is not None:
            result["description_key"] = self.description_key
        return result

    def to_bytes(self) -> bytes:
        payload = json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8")
        if len(payload) > MAX_MANIFEST_BYTES:
            raise ThemeBudgetExceeded("serialized Theme manifest exceeds byte limit")
        return payload

    @classmethod
    def from_bytes(cls, payload: bytes) -> "ThemeManifest":
        if not isinstance(payload, bytes) or len(payload) > MAX_MANIFEST_BYTES:
            raise ThemeBudgetExceeded("Theme payload must be bounded bytes")
        try:
            raw = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_object,
                             parse_constant=lambda value: (_ for _ in ()).throw(
                                 ThemeError("non-finite JSON numbers are forbidden")))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ThemeError("Theme manifest is not valid UTF-8 JSON") from exc
        if not isinstance(raw, dict):
            raise ThemeError("Theme manifest root must be an object")
        expected = {"schema_version", "theme_id", "theme_version", "display_name_key",
                    "minimum_runtime_contract", "required_features", "tokens",
                    "asset_refs", "provenance"}
        optional = {"description_key"}
        if not expected.issubset(raw) or set(raw) - expected - optional:
            raise ThemeError("Theme manifest fields do not match schema")
        if (not isinstance(raw["tokens"], list)
                or not isinstance(raw["asset_refs"], list)
                or not isinstance(raw["required_features"], list)
                or not isinstance(raw["provenance"], dict)):
            raise ThemeError("tokens, asset_refs, required_features and provenance must use array/object shapes")
        if len(raw["tokens"]) > MAX_TOKENS or len(raw["asset_refs"]) > MAX_ASSET_REFS:
            raise ThemeBudgetExceeded("Theme token or asset reference count exceeds limit")
        if len(raw["required_features"]) > 64:
            raise ThemeBudgetExceeded("Theme required feature count exceeds limit")
        try:
            tokens = []
            for item in raw["tokens"]:
                if not isinstance(item, dict) or set(item) - {
                    "token_id", "token_type", "semantic_role", "value_version",
                    "value", "fallback", "description_key"
                } or not {"token_id", "token_type", "semantic_role", "value_version",
                         "value", "fallback"}.issubset(item):
                    raise ThemeError("token fields do not match schema")
                fallback = item["fallback"]
                if not isinstance(fallback, dict) or set(fallback) - {"mode", "token_id"}:
                    raise ThemeError("fallback fields do not match schema")
                tokens.append(ThemeToken(
                    item["token_id"], item["token_type"], item["semantic_role"],
                    item["value_version"], item["value"],
                    TokenFallback(fallback["mode"], fallback.get("token_id")),
                    item.get("description_key"),
                ))
            assets = []
            for item in raw["asset_refs"]:
                if not isinstance(item, dict) or set(item) != {"asset_id", "version", "content_hash"}:
                    raise ThemeError("asset reference fields do not match schema")
                assets.append(ThemeAssetRef(**item))
            return cls(
                raw["theme_id"], raw["theme_version"], raw["display_name_key"],
                raw["minimum_runtime_contract"], tuple(tokens), tuple(assets),
                tuple(raw["required_features"]), raw.get("description_key"),
                raw["provenance"], raw["schema_version"],
            )
        except (KeyError, TypeError) as exc:
            raise ThemeError("Theme manifest values do not match schema") from exc


@dataclass(frozen=True)
class ResolvedThemeToken:
    token_id: str
    token_type: str
    semantic_role: str
    value: Mapping
    resolved_from: str
    fallback_token_id: str | None = None


@dataclass(frozen=True)
class ResolvedThemeSnapshot:
    theme_id: str
    theme_version: str
    manifest_hash: str
    contract_version: int
    tokens: Mapping[str, ResolvedThemeToken]

    def __post_init__(self):
        object.__setattr__(self, "tokens", MappingProxyType(dict(self.tokens)))


class ThemeResolver:
    """Validate and resolve a Theme into an immutable, bounded data snapshot."""

    def __init__(self, *, runtime_contract: int = 1,
                 supported_features: tuple[str, ...] = (
                     "semantic-color-v1", "typography-v1", "geometry-v1",
                     "opacity-v1", "depth-v1", "motion-v1", "asset-ref-v1", "state-v1"),
                 required_token_ids: tuple[str, ...] = ()):
        if isinstance(runtime_contract, bool) or not isinstance(runtime_contract, int) or runtime_contract < 1:
            raise ThemeError("runtime_contract must be a positive integer")
        if isinstance(supported_features, str):
            raise ThemeError("supported_features must be a sequence")
        supported_features = tuple(supported_features)
        for feature in supported_features:
            _bounded_text(feature, "supported feature", 128)
        if len(set(supported_features)) != len(supported_features):
            raise ThemeError("supported_features must be unique")
        if isinstance(required_token_ids, str):
            raise ThemeError("required_token_ids must be a sequence")
        required_token_ids = tuple(required_token_ids)
        for token_id in required_token_ids:
            if not isinstance(token_id, str) or not _TOKEN_ID.fullmatch(token_id):
                raise ThemeError("required_token_ids contains an invalid token ID")
        if len(set(required_token_ids)) != len(required_token_ids):
            raise ThemeError("required_token_ids must be unique")
        self.runtime_contract = runtime_contract
        self.supported_features = frozenset(supported_features)
        self.required_token_ids = required_token_ids

    @staticmethod
    def _validate_value(token: ThemeToken, asset_ids: set[tuple[str, str, str]]) -> None:
        value = token.value
        kind = token.token_type
        role = token.semantic_role
        if kind == "color":
            if not role.startswith("color.") or set(value) != {"color_space", "rgba", "alpha_mode"}:
                raise ThemeError("color token role/value fields are invalid")
            if (not isinstance(value["color_space"], str)
                    or value["color_space"] not in _COLOR_SPACES
                    or value["alpha_mode"] != "straight"):
                raise ThemeError("color token color-space/alpha mode is unsupported")
            rgba = value["rgba"]
            if not isinstance(rgba, tuple) or len(rgba) != 4:
                raise ThemeError("color rgba must contain four normalized channels")
            for channel in rgba:
                _finite_number(channel, "color channel", 0.0, 1.0)
        elif kind == "typography":
            if not role.startswith("typography."):
                raise ThemeError("typography token role is invalid")
            required = {"font_ref", "fallback_fonts", "font_size", "weight", "style"}
            if not required.issubset(value) or set(value) - required - {"line_height", "letter_spacing"}:
                raise ThemeError("typography token fields are invalid")
            refs = (value["font_ref"],) + tuple(value["fallback_fonts"])
            if len(refs) > 9:
                raise ThemeBudgetExceeded("typography fallback chain exceeds limit")
            for ref in refs:
                if not isinstance(ref, Mapping) or set(ref) != {"asset_id", "version", "content_hash"}:
                    raise ThemeError("font references must use exact asset identity")
                validated_ref = ThemeAssetRef(ref["asset_id"], ref["version"], ref["content_hash"])
                identity = (validated_ref.asset_id, validated_ref.version, validated_ref.content_hash)
                if identity not in asset_ids:
                    raise ThemeError("font reference is absent from Theme asset_refs")
            size = value["font_size"]
            if not isinstance(size, Mapping) or set(size) != {"value", "unit"} or size["unit"] != "logical_px":
                raise ThemeError("font_size must use logical_px")
            _finite_number(size["value"], "font_size", 0.01, 512)
            _finite_number(value["weight"], "font weight", 1, 1000, integer=True)
            if not isinstance(value["style"], str) or value["style"] not in _STYLES:
                raise ThemeError("font style is unsupported")
            for field in ("line_height", "letter_spacing"):
                if field in value:
                    item = value[field]
                    if not isinstance(item, Mapping) or set(item) != {"value", "unit"} or item["unit"] != "logical_px":
                        raise ThemeError(f"{field} must use logical_px")
                    _finite_number(item["value"], field, 0.01 if field == "line_height" else -256,
                                   1024 if field == "line_height" else 256)
        elif kind == "geometry":
            if not role.startswith("geometry.") or set(value) != {"value", "unit"} or value["unit"] != "logical_px":
                raise ThemeError("geometry token must use logical_px")
            _finite_number(value["value"], "geometry value", 0, 4096)
        elif kind == "opacity":
            if not role.startswith("opacity.") or set(value) != {"value"}:
                raise ThemeError("opacity token fields/role are invalid")
            _finite_number(value["value"], "opacity", 0, 1)
        elif kind == "depth":
            if not role.startswith("depth.") or set(value) != {"value"}:
                raise ThemeError("depth token fields/role are invalid")
            _finite_number(value["value"], "depth", 0, 256)
        elif kind == "motion":
            if not role.startswith("motion.") or set(value) != {"duration_ms", "easing", "reduced_motion"}:
                raise ThemeError("motion token fields/role are invalid")
            _finite_number(value["duration_ms"], "motion duration", 0, 10000, integer=True)
            if not isinstance(value["easing"], str) or value["easing"] not in _EASING:
                raise ThemeError("motion easing is unsupported")
            reduced = value["reduced_motion"]
            if not isinstance(reduced, Mapping) or set(reduced) - {"mode", "duration_ms"}:
                raise ThemeError("reduced motion alternative is invalid")
            if not isinstance(reduced.get("mode"), str) or reduced.get("mode") not in {"instant", "static", "fade"}:
                raise ThemeError("reduced motion mode is unsupported")
            if reduced["mode"] == "fade":
                if "duration_ms" not in reduced:
                    raise ThemeError("reduced fade requires duration_ms")
                _finite_number(reduced["duration_ms"], "reduced fade duration", 0, 1000, integer=True)
            elif "duration_ms" in reduced:
                raise ThemeError("instant/static reduced motion must not declare duration")
        elif kind == "state":
            required = {"state_id", "label_key", "visual_cues", "severity", "announce"}
            if not role.startswith("state.") or set(value) != required:
                raise ThemeError("state token fields/role are invalid")
            state_id = value["state_id"]
            if not isinstance(state_id, str) or state_id not in _STATE_IDS or role != f"state.{state_id}":
                raise ThemeError("state token identifier and semantic role must match a supported state")
            _bounded_text(value["label_key"], "state label_key", 256)
            cues = value["visual_cues"]
            if (not isinstance(cues, (list, tuple)) or not cues
                    or len(cues) > len(_STATE_CUES)
                    or any(not isinstance(cue, str) or cue not in _STATE_CUES for cue in cues)
                    or len(set(cues)) != len(cues)):
                raise ThemeError("state token requires unique supported non-color visual cues")
            if not isinstance(value["severity"], str) or value["severity"] not in _STATE_SEVERITY:
                raise ThemeError("state severity is unsupported")
            if not isinstance(value["announce"], bool):
                raise ThemeError("state announce must be boolean")
            critical = state_id in {"warning", "error", "recovery", "os-owned-critical"}
            expected_severity = {
                "warning": "warning", "error": "error", "recovery": "critical",
                "os-owned-critical": "critical",
            }.get(state_id, "none")
            if critical and value["severity"] != expected_severity:
                raise ThemeError("critical state severity does not match semantic state")
            if not critical and value["severity"] not in {"none", "info"}:
                raise ThemeError("non-critical state cannot claim warning/error/critical severity")
            if state_id in {"warning", "error", "recovery", "os-owned-critical"} and not value["announce"]:
                raise ThemeError("critical state must remain announceable")
        elif kind == "asset_reference":
            if not role.startswith("asset.") or set(value) != {"asset_id", "version", "content_hash"}:
                raise ThemeError("asset reference token fields/role are invalid")
            validated_ref = ThemeAssetRef(value["asset_id"], value["version"], value["content_hash"])
            identity = (validated_ref.asset_id, validated_ref.version, validated_ref.content_hash)
            if identity not in asset_ids:
                raise ThemeError("asset token reference is absent from Theme asset_refs")
        else:
            raise ThemeError(f"unknown token type: {kind}")

    def resolve(self, manifest: ThemeManifest) -> ResolvedThemeSnapshot:
        if not isinstance(manifest, ThemeManifest):
            raise ThemeError("resolve requires ThemeManifest")
        if int(manifest.minimum_runtime_contract) > self.runtime_contract:
            raise ThemeError("Theme requires a newer runtime contract")
        unsupported = set(manifest.required_features) - self.supported_features
        if unsupported:
            raise ThemeError("Theme requires unsupported features")
        token_map = manifest.token_map
        missing_required = set(self.required_token_ids) - set(token_map)
        if missing_required:
            raise ThemeError("Theme is missing required token IDs")
        asset_ids = {(item.asset_id, item.version, item.content_hash) for item in manifest.asset_refs}
        for token in manifest.tokens:
            self._validate_value(token, asset_ids)
            if token.fallback.mode == "omit" and token.semantic_role.startswith((
                "color.system.", "typography.system.", "state.",
            )):
                raise ThemeError("system-critical color/typography/state tokens cannot be omitted")
            if token.fallback.mode == "omit" and not token.semantic_role.startswith((
                "decoration.", "color.decoration.", "asset.decoration.",
                "geometry.decoration.", "state.decoration.",
            )):
                raise ThemeError("omit fallback is restricted to explicitly decorative roles")
            if token.fallback.mode == "token":
                target = token_map.get(token.fallback.token_id)
                if target is None:
                    raise ThemeError("fallback target token is missing")
                if target.token_type != token.token_type or target.semantic_role != token.semantic_role:
                    raise ThemeError("fallback target must have identical type and semantic role")

        resolved: dict[str, ResolvedThemeToken] = {}
        fallback_depths: dict[str, int] = {}
        visiting: set[str] = set()

        def visit(token_id: str, depth: int = 0) -> ResolvedThemeToken | None:
            if token_id in resolved:
                if depth + fallback_depths[token_id] > MAX_FALLBACK_HOPS:
                    raise ThemeBudgetExceeded("fallback chain exceeds hop limit")
                return resolved[token_id]
            if depth > MAX_FALLBACK_HOPS:
                raise ThemeBudgetExceeded("fallback chain exceeds hop limit")
            if token_id in visiting:
                raise ThemeError("fallback cycle detected")
            token = token_map.get(token_id)
            if token is None:
                return None
            visiting.add(token_id)
            fallback_id = token.fallback.token_id if token.fallback.mode == "token" else None
            if fallback_id is not None:
                fallback = visit(fallback_id, depth + 1)
                if fallback is None:
                    raise ThemeError("fallback chain did not resolve")
                fallback_depths[token_id] = 1 + fallback_depths[fallback_id]
            else:
                fallback_depths[token_id] = 0
            if depth + fallback_depths[token_id] > MAX_FALLBACK_HOPS:
                raise ThemeBudgetExceeded("fallback chain exceeds hop limit")
            result = ResolvedThemeToken(token.token_id, token.token_type,
                                        token.semantic_role, token.value,
                                        token.token_id, fallback_id)
            visiting.remove(token_id)
            resolved[token_id] = result
            return result

        for token in manifest.tokens:
            visit(token.token_id)
        return ResolvedThemeSnapshot(manifest.theme_id, manifest.theme_version,
                                     manifest.canonical_hash, self.runtime_contract,
                                     resolved)


__all__ = [
    "THEME_SCHEMA_VERSION", "MAX_MANIFEST_BYTES", "MAX_TOKENS", "MAX_ASSET_REFS",
    "MAX_FALLBACK_HOPS", "ThemeError", "ThemeBudgetExceeded", "ThemeAssetRef",
    "TokenFallback", "ThemeToken", "ThemeManifest", "ResolvedThemeToken",
    "ResolvedThemeSnapshot", "ThemeResolver",
]
