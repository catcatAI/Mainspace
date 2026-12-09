"""Native Resource Package for the default Demo UI (W4.19 dual-track).

A package is a directory containing ``manifest.json`` plus asset files,
addressed by a pinned ``PackageRef`` (package identity + design version +
manifest sha256 + entry id). The manifest declares entries (stable id,
revision, hash, size, media type, semantic tags, required/optional), typed
parameter definitions, named profiles with validated parameter snapshots,
dependency/conflict declarations, provenance and an explicit trust status.
The resolver validates all of it fail-closed, verifies every required
entry, lazily verifies an optional entry only when pinned, merges effective
profile parameters from declared defaults, and returns an immutable
snapshot. Any failure falls back to the Traditional Bootstrap UI in the
caller and never serves a half-verified mixture. Signed packages and
dependency resolution against other packages are future slices: this
resolver declares them unsupported rather than silently ignoring them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path


PACKAGE_SCHEMA = "mainspace.native-resource-package/1"
UI_CONTRACT_VERSIONS = ("1",)
DEFAULT_PACKAGE_ID = "org.mainspace.default-ui"
DEFAULT_PACKAGE_VERSION = "1.0.0"
DEFAULT_ENTRY_ID = "system-ui"
THEME_ENTRY_ID = "theme"
ICONS_ENTRY_ID = "icons"
POINTERS_ENTRY_ID = "pointers"
BUILDER_ID = "mainspace-ui-builder/1"
MAX_MANIFEST_BYTES = 64 * 1024
MAX_ASSET_BYTES = 4 * 1024 * 1024
MAX_ENTRIES = 64
MAX_PROFILES = 8

_MANIFEST_FIELDS = {
    "schema", "package_id", "package_version", "name", "purpose",
    "author", "license", "compatibility", "entries", "dependencies",
    "conflicts", "parameter_definitions", "profiles", "default_profile",
    "trust", "provenance",
}
_ENTRY_FIELDS = {
    "entry_id", "path", "media_type", "sha256", "size_bytes",
    "revision", "required", "tags",
}
_PROFILE_FIELDS = {"profile_id", "entry_id", "parameters"}
_PARAMETER_FIELDS = {"key", "type", "values", "default", "unit", "user_overridable", "fallback"}
_PACKAGE_ID_RE = re.compile(r"[a-z0-9][a-z0-9.-]*\Z")
_VERSION_RE = re.compile(r"\d+\.\d+\.\d+\Z")
_ENTRY_ID_RE = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
_PROFILE_ID_RE = re.compile(r"[a-z][a-z0-9-]{0,63}\Z")
_TAG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}\Z")
_PARAM_KEY_RE = re.compile(r"[a-z][a-z0-9_.]*\Z")
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")

# Semantic roles for the shipped palette, keyed by the exact hex used in the
# document CSS so the theme entry is a faithful token snapshot, never an
# invented palette. TOKEN_VARIABLES maps each role to its CSS custom property.
TOKEN_VARIABLES = {
    "color.background": "--ms-bg",
    "color.panel": "--ms-panel",
    "color.surface": "--ms-surface",
    "color.input": "--ms-input",
    "color.border": "--ms-border",
    "color.border-strong": "--ms-border-strong",
    "color.text": "--ms-text",
    "color.muted": "--ms-muted",
    "color.accent": "--ms-accent",
    "color.success": "--ms-success",
    "color.primary": "--ms-primary",
    "color.danger": "--ms-danger",
    "color.link": "--ms-link",
    "color.on-accent": "--ms-on-accent",
    "color.rail": "--ms-rail",
    "color.header": "--ms-header",
    "color.button": "--ms-button",
    "color.button-border": "--ms-button-border",
    "color.pill": "--ms-pill",
    "color.warning-bg": "--ms-warning-bg",
    "color.canvas-dot": "--ms-canvas-dot",
}
_PALETTE_ROLES = {variable_hex: role for role, variable_hex in [
    ("color.background", "#0b1220"),
    ("color.panel", "#111c2e"),
    ("color.surface", "#0d1828"),
    ("color.surface", "#0e1828"),
    ("color.input", "#07101d"),
    ("color.border", "#26364d"),
    ("color.border-strong", "#344963"),
    ("color.text", "#e5edf8"),
    ("color.muted", "#9aabc2"),
    ("color.accent", "#fbbf24"),
    ("color.success", "#14532d"),
    ("color.primary", "#1d4ed8"),
    ("color.danger", "#7f1d1d"),
    ("color.link", "#a5c8ff"),
    ("color.on-accent", "#111827"),
    ("color.rail", "#0a1220"),
    ("color.header", "#12203a"),
    ("color.button", "#1d3049"),
    ("color.button-border", "#3a506d"),
    ("color.pill", "#1c2b40"),
    ("color.warning-bg", "#78350f"),
    ("color.canvas-dot", "#1d2c44"),
]}
# The surface role is written from the settings-card hex; the capsule hex is
# an alias accepted during extraction and normalised to the same role.
_PALETTE_ROLES["#0e1828"] = "color.surface"

_LIGHT_TOKENS = {
    "color.background": "#f4f6fb",
    "color.panel": "#ffffff",
    "color.surface": "#eef1f7",
    "color.input": "#ffffff",
    "color.border": "#c3cedd",
    "color.border-strong": "#8fa3bd",
    "color.text": "#14202f",
    "color.muted": "#43536b",
    "color.accent": "#b45309",
    "color.success": "#166534",
    "color.primary": "#1d4ed8",
    "color.danger": "#b91c1c",
    "color.link": "#1d4ed8",
    "color.on-accent": "#ffffff",
    "color.rail": "#e6ebf2",
    "color.header": "#dbe4f0",
    "color.button": "#e2e8f0",
    "color.button-border": "#9fb0c3",
    "color.pill": "#e2e8f0",
    "color.warning-bg": "#fef3c7",
    "color.canvas-dot": "#b9c6da",
}
_HIGH_CONTRAST_TOKENS = {
    "color.background": "#000000",
    "color.panel": "#000000",
    "color.surface": "#111111",
    "color.input": "#000000",
    "color.border": "#ffffff",
    "color.border-strong": "#ffff00",
    "color.text": "#ffffff",
    "color.muted": "#d4d4d4",
    "color.accent": "#ffff00",
    "color.success": "#006400",
    "color.primary": "#0033cc",
    "color.danger": "#cc0000",
    "color.link": "#66ccff",
    "color.on-accent": "#000000",
    "color.rail": "#000000",
    "color.header": "#111111",
    "color.button": "#1a1a1a",
    "color.button-border": "#ffffff",
    "color.pill": "#222222",
    "color.warning-bg": "#7a5c00",
    "color.canvas-dot": "#666666",
}
_DENSITY_TOKENS = {
    "comfortable": {"font_size_px": 16, "panel_padding_px": 16, "control_padding": "8px 12px"},
    "compact": {"font_size_px": 14, "panel_padding_px": 10, "control_padding": "5px 8px"},
}
_POINTER_TOKENS = {
    "cursors": {
        "default": "default",
        "pointer": "pointer",
        "grab": "grab",
        "grabbing": "grabbing",
        "text": "text",
    }
}

PARAMETER_DEFINITIONS = [
    {
        "key": "theme", "type": "enum",
        "values": ["dark", "high-contrast", "light"],
        "default": "dark", "unit": "", "user_overridable": True, "fallback": "dark",
    },
    {
        "key": "density", "type": "enum",
        "values": ["comfortable", "compact"],
        "default": "comfortable", "unit": "", "user_overridable": True,
        "fallback": "comfortable",
    },
]
PROFILES = [
    {"profile_id": "default", "entry_id": DEFAULT_ENTRY_ID,
     "parameters": {"theme": "dark", "density": "comfortable"}},
    {"profile_id": "light", "entry_id": DEFAULT_ENTRY_ID,
     "parameters": {"theme": "light", "density": "comfortable"}},
    {"profile_id": "high-contrast", "entry_id": DEFAULT_ENTRY_ID,
     "parameters": {"theme": "high-contrast", "density": "comfortable"}},
    {"profile_id": "compact", "entry_id": DEFAULT_ENTRY_ID,
     "parameters": {"theme": "dark", "density": "compact"}},
]


class UiPackageError(RuntimeError):
    pass


class UiPackageNotFoundError(UiPackageError):
    pass


class UiPackageInvalidError(UiPackageError):
    pass


class UiPackageIncompatibleError(UiPackageError):
    pass


@dataclass(frozen=True, slots=True)
class PackageRef:
    package_id: str
    version: str
    manifest_sha256: str
    entry_id: str

    def __str__(self) -> str:
        return f"{self.package_id}@{self.version}#sha256:{self.manifest_sha256}:{self.entry_id}"

    @classmethod
    def parse(cls, text: str) -> "PackageRef":
        match = re.fullmatch(
            r"([a-z0-9][a-z0-9.-]*)@(\d+\.\d+\.\d+)#sha256:([0-9a-f]{64}):([a-z0-9][a-z0-9-]*)",
            text or "",
        )
        if not match:
            raise UiPackageInvalidError("package reference format is invalid")
        package_id, version, digest, entry_id = match.groups()
        return cls(package_id=package_id, version=version, manifest_sha256=digest, entry_id=entry_id)

    def to_dict(self) -> dict:
        return {
            "package_id": self.package_id,
            "version": self.version,
            "manifest_sha256": self.manifest_sha256,
            "entry_id": self.entry_id,
            "reference": str(self),
        }


@dataclass(frozen=True, slots=True)
class ResolvedUiPackage:
    ref: PackageRef
    manifest: dict
    asset_bytes: bytes
    media_type: str
    profile_id: str
    profile_parameters: dict


def _canonical_json(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise UiPackageInvalidError("duplicate manifest key")
        result[key] = value
    return result


def extract_theme_tokens(source_text: str) -> dict:
    """Derive the theme entry from the shipped document itself."""
    lowered = source_text.lower()
    tokens: dict[str, object] = {}
    for hex_value, role in sorted(_PALETTE_ROLES.items()):
        if hex_value in {"#0e1828", "#b91c1c"}:
            continue  # alias hexes folded into their canonical role variable
        if hex_value in lowered:
            tokens[role] = hex_value
    font = re.search(r"font-family:\s*([^;]+);", lowered)
    if font:
        tokens["typography.font_family"] = font.group(1).strip()
    if "color-scheme: dark" in lowered:
        tokens["color_scheme"] = "dark"
    panel_radius = re.search(r"\.panel\s*\{[^}]*border-radius:\s*(\d+)px", lowered)
    if panel_radius:
        tokens["shape.panel_radius_px"] = int(panel_radius.group(1))
    return {
        "color_scheme": tokens.pop("color_scheme", "dark"),
        "tokens": tokens,
        "profiles": {
            "light": dict(_LIGHT_TOKENS),
            "high-contrast": dict(_HIGH_CONTRAST_TOKENS),
        },
        "density": {name: dict(values) for name, values in _DENSITY_TOKENS.items()},
    }


def extract_icon_sprite(source_text: str) -> bytes:
    start = source_text.find('<svg id="ms-icon-sprite"')
    if start < 0:
        raise UiPackageInvalidError("UI source does not contain the icon sprite")
    end = source_text.find("</svg>", start)
    if end < 0:
        raise UiPackageInvalidError("UI icon sprite is malformed")
    return source_text[start:end + len("</svg>")].encode("utf-8")


def _entry_record(entry_id: str, rel_path: str, media_type: str, data: bytes,
                  required: bool, tags: list[str]) -> dict:
    return {
        "entry_id": entry_id,
        "path": rel_path,
        "media_type": media_type,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size_bytes": len(data),
        "revision": "1",
        "required": required,
        "tags": sorted(tags),
    }


def build_ui_package(
    source_html: Path | str,
    out_dir: Path | str,
    *,
    package_id: str = DEFAULT_PACKAGE_ID,
    version: str = DEFAULT_PACKAGE_VERSION,
    entry_id: str = DEFAULT_ENTRY_ID,
) -> PackageRef:
    """Build a deterministic multi-entry package from the shipped document."""
    if not _PACKAGE_ID_RE.fullmatch(package_id or ""):
        raise UiPackageInvalidError("package_id is invalid")
    if not _VERSION_RE.fullmatch(version or ""):
        raise UiPackageInvalidError("package version is invalid")
    if not _ENTRY_ID_RE.fullmatch(entry_id or ""):
        raise UiPackageInvalidError("entry_id is invalid")
    source = Path(source_html)
    try:
        asset = source.read_bytes()
    except OSError as exc:
        raise UiPackageNotFoundError("UI source asset is unavailable") from exc
    if not asset or len(asset) > MAX_ASSET_BYTES:
        raise UiPackageInvalidError("UI source asset size is outside supported bounds")
    try:
        source_text = asset.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise UiPackageInvalidError("UI source asset is not valid UTF-8") from exc
    theme_bytes = (
        json.dumps(extract_theme_tokens(source_text), ensure_ascii=False,
                   sort_keys=True, indent=2) + "\n"
    ).encode("utf-8")
    icons_bytes = extract_icon_sprite(source_text)
    pointers_bytes = (
        json.dumps(_POINTER_TOKENS, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    ).encode("utf-8")
    profiles = [
        {**profile, "entry_id": entry_id} for profile in PROFILES
    ]
    manifest = {
        "schema": PACKAGE_SCHEMA,
        "package_id": package_id,
        "package_version": version,
        "name": "Mainspace Default UI",
        "purpose": "Default browser UI for the local Mainspace Demo (spatial shell).",
        "author": "Mainspace Project",
        "license": "Apache-2.0",
        "compatibility": {"ui_contract_versions": list(UI_CONTRACT_VERSIONS)},
        "entries": [
            _entry_record(entry_id, "assets/index.html", "text/html", asset,
                          required=True, tags=["default-ui", "shell"]),
            _entry_record(THEME_ENTRY_ID, "assets/theme.json", "application/json",
                          theme_bytes, required=True, tags=["theme", "tokens"]),
            _entry_record(ICONS_ENTRY_ID, "assets/icons.svg", "image/svg+xml",
                          icons_bytes, required=True, tags=["icons", "shell"]),
            _entry_record(POINTERS_ENTRY_ID, "assets/pointers.json", "application/json",
                          pointers_bytes, required=True, tags=["pointer", "shell"]),
        ],
        "dependencies": {"required": {}, "optional": {}},
        "conflicts": [],
        "parameter_definitions": [dict(item) for item in PARAMETER_DEFINITIONS],
        "profiles": profiles,
        "default_profile": "default",
        "trust": {"status": "unsigned-development", "signature": None},
        "provenance": {"builder": BUILDER_ID, "source": "ui/index.html"},
    }
    manifest_bytes = _canonical_json(manifest)
    if len(manifest_bytes) > MAX_MANIFEST_BYTES:
        raise UiPackageInvalidError("package manifest exceeds size bound")
    out = Path(out_dir)
    assets_dir = out / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    (assets_dir / "index.html").write_bytes(asset)
    (assets_dir / "theme.json").write_bytes(theme_bytes)
    (assets_dir / "icons.svg").write_bytes(icons_bytes)
    (assets_dir / "pointers.json").write_bytes(pointers_bytes)
    (out / "manifest.json").write_bytes(manifest_bytes)
    return PackageRef(
        package_id=package_id,
        version=version,
        manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
        entry_id=entry_id,
    )


def _validate_dependency_map(value: object, label: str) -> None:
    if not isinstance(value, dict) or len(value) > 64:
        raise UiPackageInvalidError(f"package {label} dependencies are invalid")
    for key, constraint in value.items():
        if not isinstance(key, str) or not _PACKAGE_ID_RE.fullmatch(key):
            raise UiPackageInvalidError(f"package {label} dependency id is invalid")
        if not isinstance(constraint, str) or not constraint.strip() or len(constraint) > 128:
            raise UiPackageInvalidError(f"package {label} dependency constraint is invalid")


def _validate_parameter_definitions(value: object) -> dict[str, dict]:
    if not isinstance(value, list) or not value or len(value) > 16:
        raise UiPackageInvalidError("package parameter definitions are invalid")
    definitions: dict[str, dict] = {}
    for item in value:
        if not isinstance(item, dict) or set(item) != _PARAMETER_FIELDS:
            raise UiPackageInvalidError("package parameter definition schema mismatch")
        key = item["key"]
        if not isinstance(key, str) or not _PARAM_KEY_RE.fullmatch(key):
            raise UiPackageInvalidError("package parameter key is invalid")
        if key in definitions:
            raise UiPackageInvalidError("duplicate package parameter key")
        if item["type"] != "enum":
            raise UiPackageInvalidError("package parameter type is unsupported")
        values = item["values"]
        if (
            not isinstance(values, list) or not values or len(values) > 32
            or values != sorted(set(values))
            or any(not isinstance(v, str) or not re.fullmatch(r"[a-z][a-z0-9-]*", v) for v in values)
        ):
            raise UiPackageInvalidError("package parameter values are invalid")
        if item["default"] not in values or item["fallback"] not in values:
            raise UiPackageInvalidError("package parameter defaults are invalid")
        if not isinstance(item["unit"], str) or len(item["unit"]) > 32:
            raise UiPackageInvalidError("package parameter unit is invalid")
        if not isinstance(item["user_overridable"], bool):
            raise UiPackageInvalidError("package parameter overridability is invalid")
        definitions[key] = item
    return definitions


def _validate_manifest(manifest: object) -> dict:
    if not isinstance(manifest, dict) or set(manifest) != _MANIFEST_FIELDS:
        raise UiPackageInvalidError("package manifest schema mismatch")
    if manifest["schema"] != PACKAGE_SCHEMA:
        raise UiPackageInvalidError("package manifest schema is unsupported")
    if not isinstance(manifest["package_id"], str) or not _PACKAGE_ID_RE.fullmatch(manifest["package_id"]):
        raise UiPackageInvalidError("package identity is invalid")
    if not isinstance(manifest["package_version"], str) or not _VERSION_RE.fullmatch(manifest["package_version"]):
        raise UiPackageInvalidError("package version is invalid")
    for field in ("name", "purpose", "author", "license"):
        value = manifest[field]
        if not isinstance(value, str) or not value.strip() or len(value) > 512:
            raise UiPackageInvalidError("package manifest text field is invalid")
    compatibility = manifest["compatibility"]
    if not isinstance(compatibility, dict) or set(compatibility) != {"ui_contract_versions"}:
        raise UiPackageInvalidError("package compatibility declaration is invalid")
    versions = compatibility["ui_contract_versions"]
    if (
        not isinstance(versions, list) or not versions
        or any(not isinstance(v, str) for v in versions)
    ):
        raise UiPackageInvalidError("package compatibility declaration is invalid")
    dependencies = manifest["dependencies"]
    if not isinstance(dependencies, dict) or set(dependencies) != {"required", "optional"}:
        raise UiPackageInvalidError("package dependency declaration is invalid")
    _validate_dependency_map(dependencies["required"], "required")
    _validate_dependency_map(dependencies["optional"], "optional")
    conflicts = manifest["conflicts"]
    if not isinstance(conflicts, list) or len(conflicts) > 16 or any(
        not isinstance(c, str) or not _PACKAGE_ID_RE.fullmatch(c) for c in conflicts
    ):
        raise UiPackageInvalidError("package conflict declaration is invalid")
    trust = manifest["trust"]
    if not isinstance(trust, dict) or set(trust) != {"status", "signature"}:
        raise UiPackageInvalidError("package trust declaration is invalid")
    if trust["status"] not in {"unsigned-development", "unsigned-release"}:
        raise UiPackageInvalidError("package trust status is unsupported")
    if trust["signature"] is not None and (
        not isinstance(trust["signature"], str) or not _SHA256_RE.fullmatch(trust["signature"])
    ):
        raise UiPackageInvalidError("package signature declaration is invalid")
    provenance = manifest["provenance"]
    if not isinstance(provenance, dict) or set(provenance) != {"builder", "source"}:
        raise UiPackageInvalidError("package provenance is invalid")
    if not all(isinstance(provenance[k], str) and provenance[k] for k in provenance):
        raise UiPackageInvalidError("package provenance is invalid")
    definitions = _validate_parameter_definitions(manifest["parameter_definitions"])
    entries = manifest["entries"]
    if not isinstance(entries, list) or not entries or len(entries) > MAX_ENTRIES:
        raise UiPackageInvalidError("package entry index is invalid")
    seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != _ENTRY_FIELDS:
            raise UiPackageInvalidError("package entry schema mismatch")
        if not isinstance(entry["entry_id"], str) or not _ENTRY_ID_RE.fullmatch(entry["entry_id"]):
            raise UiPackageInvalidError("package entry id is invalid")
        if entry["entry_id"] in seen:
            raise UiPackageInvalidError("duplicate package entry id")
        seen.add(entry["entry_id"])
        path = entry["path"]
        if (
            not isinstance(path, str) or not path.startswith("assets/")
            or ".." in path.split("/") or path.startswith("/") or "\\" in path
        ):
            raise UiPackageInvalidError("package entry path is unsafe")
        if entry["media_type"] not in {"text/html", "application/json", "image/svg+xml"}:
            raise UiPackageInvalidError("package entry media type is unsupported")
        if not isinstance(entry["sha256"], str) or not _SHA256_RE.fullmatch(entry["sha256"]):
            raise UiPackageInvalidError("package entry hash is invalid")
        if (
            isinstance(entry["size_bytes"], bool) or not isinstance(entry["size_bytes"], int)
            or not 0 < entry["size_bytes"] <= MAX_ASSET_BYTES
        ):
            raise UiPackageInvalidError("package entry size is invalid")
        if not isinstance(entry["required"], bool):
            raise UiPackageInvalidError("package entry required flag is invalid")
        tags = entry["tags"]
        if (
            not isinstance(tags, list) or not tags or len(tags) > 8
            or tags != sorted(set(tags))
            or any(not isinstance(t, str) or not _TAG_RE.fullmatch(t) for t in tags)
        ):
            raise UiPackageInvalidError("package entry tags are invalid")
        if not isinstance(entry["revision"], str) or not entry["revision"]:
            raise UiPackageInvalidError("package entry revision is invalid")
    profiles = manifest["profiles"]
    if not isinstance(profiles, list) or not profiles or len(profiles) > MAX_PROFILES:
        raise UiPackageInvalidError("package profiles are invalid")
    profile_ids: set[str] = set()
    for profile in profiles:
        if not isinstance(profile, dict) or set(profile) != _PROFILE_FIELDS:
            raise UiPackageInvalidError("package profile schema mismatch")
        if not isinstance(profile["profile_id"], str) or not _PROFILE_ID_RE.fullmatch(profile["profile_id"]):
            raise UiPackageInvalidError("package profile id is invalid")
        if profile["profile_id"] in profile_ids:
            raise UiPackageInvalidError("duplicate package profile id")
        profile_ids.add(profile["profile_id"])
        if profile["entry_id"] not in seen:
            raise UiPackageInvalidError("package profile references an unknown entry")
        parameters = profile["parameters"]
        if not isinstance(parameters, dict) or len(parameters) > 16:
            raise UiPackageInvalidError("package profile parameters are invalid")
        for key, value in parameters.items():
            if key not in definitions:
                raise UiPackageInvalidError("package profile parameter is not declared")
            if value not in definitions[key]["values"]:
                raise UiPackageInvalidError("package profile parameter value is not declared")
    if manifest["default_profile"] not in profile_ids:
        raise UiPackageInvalidError("package default profile is not declared")
    return manifest


def _read_verified_entry(root: Path, entry: dict) -> bytes:
    asset_path = root / entry["path"]
    try:
        data = asset_path.read_bytes()
    except OSError as exc:
        raise UiPackageInvalidError("package asset is unavailable") from exc
    if len(data) != entry["size_bytes"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise UiPackageInvalidError("package asset integrity check failed")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise UiPackageInvalidError("package asset is not valid UTF-8") from exc
    return data


def resolve_ui_package(
    package_dir: Path | str,
    expected_ref: PackageRef | None = None,
    *,
    supported_versions: tuple[str, ...] = UI_CONTRACT_VERSIONS,
) -> ResolvedUiPackage:
    """Validate a package directory and load its pinned entry snapshot.

    Resolution is all-or-nothing: schema, compatibility, trust, dependency,
    conflict, profile and integrity failures raise `UiPackageError` and no
    partial candidate is returned. Every required entry is verified; an
    optional entry is verified only when it is the pinned selection.
    Effective profile parameters merge declared defaults with the default
    profile's snapshot.
    """
    root = Path(package_dir)
    manifest_path = root / "manifest.json"
    try:
        manifest_bytes = manifest_path.read_bytes()
    except OSError as exc:
        raise UiPackageNotFoundError("UI package manifest is unavailable") from exc
    if not manifest_bytes or len(manifest_bytes) > MAX_MANIFEST_BYTES:
        raise UiPackageInvalidError("package manifest size is outside supported bounds")
    try:
        manifest = json.loads(
            manifest_bytes.decode("utf-8"), object_pairs_hook=_unique_object
        )
    except UiPackageInvalidError:
        raise
    except Exception:
        raise UiPackageInvalidError("package manifest is unreadable") from None
    _validate_manifest(manifest)
    declared = set(manifest["compatibility"]["ui_contract_versions"])
    if not declared.intersection(supported_versions):
        raise UiPackageIncompatibleError("package UI contract version is incompatible")
    if manifest["dependencies"]["required"]:
        raise UiPackageInvalidError("required package dependencies cannot be resolved by this resolver")
    if manifest["conflicts"]:
        raise UiPackageInvalidError("package conflicts cannot be verified by this resolver")
    if manifest["trust"]["signature"] is not None:
        raise UiPackageInvalidError("signed packages are not supported by this resolver")
    profiles = {p["profile_id"]: p for p in manifest["profiles"]}
    default_profile = profiles[manifest["default_profile"]]
    definitions = {d["key"]: d for d in manifest["parameter_definitions"]}
    effective_parameters = {
        key: definition["default"] for key, definition in definitions.items()
    }
    effective_parameters.update(default_profile["parameters"])
    entry_id = expected_ref.entry_id if expected_ref else default_profile["entry_id"]
    entries = {e["entry_id"]: e for e in manifest["entries"]}
    entry = entries.get(entry_id)
    if entry is None:
        raise UiPackageInvalidError("package entry is not present")
    manifest_sha256 = hashlib.sha256(manifest_bytes).hexdigest()
    ref = PackageRef(
        package_id=manifest["package_id"],
        version=manifest["package_version"],
        manifest_sha256=manifest_sha256,
        entry_id=entry_id,
    )
    if expected_ref is not None and ref != expected_ref:
        raise UiPackageInvalidError("package does not match the pinned reference")
    asset_bytes = b""
    for candidate in manifest["entries"]:
        if candidate["entry_id"] != entry_id and not candidate["required"]:
            continue  # optional and not selected: lazy, not verified now
        data = _read_verified_entry(root, candidate)
        if candidate["entry_id"] == entry_id:
            asset_bytes = data
    return ResolvedUiPackage(
        ref=ref,
        manifest=manifest,
        asset_bytes=asset_bytes,
        media_type=entry["media_type"],
        profile_id=default_profile["profile_id"],
        profile_parameters=effective_parameters,
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="ui-resource-package")
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("--source", required=True)
    build.add_argument("--out", required=True)
    build.add_argument("--package-id", default=DEFAULT_PACKAGE_ID)
    build.add_argument("--version", default=DEFAULT_PACKAGE_VERSION)
    build.add_argument("--entry", default=DEFAULT_ENTRY_ID)
    verify = sub.add_parser("verify")
    verify.add_argument("--package-dir", required=True)
    verify.add_argument("--reference", default=None)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            ref = build_ui_package(
                args.source, args.out,
                package_id=args.package_id, version=args.version, entry_id=args.entry,
            )
        else:
            expected = PackageRef.parse(args.reference) if args.reference else None
            ref = resolve_ui_package(args.package_dir, expected).ref
    except UiPackageError as exc:
        print(f"ui-package {args.command} failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(ref.to_dict(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
