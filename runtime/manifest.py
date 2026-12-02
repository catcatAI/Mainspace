"""Phase 5 manifest schema（卷八 7.7）：完整 schema + 驗證（軟體層）。"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

REQUIRED_FIELDS = {"name", "version", "entry"}
OPTIONAL_FIELDS = {"digest", "trust_tier", "arch", "abi_major", "abi_minor",
                   "dependencies", "lifecycle", "metadata"}


@dataclass
class AppManifest:
    name: str
    version: str
    entry: str
    digest: str = ""
    trust_tier: str = "untrusted"
    arch: str = "x86_64"
    abi_major: int = 2
    abi_minor: int = 1
    dependencies: list[str] = field(default_factory=list)
    lifecycle: str = "owned"
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name, "version": self.version, "entry": self.entry,
            "digest": self.digest, "trust_tier": self.trust_tier, "arch": self.arch,
            "abi_major": self.abi_major, "abi_minor": self.abi_minor,
            "dependencies": list(self.dependencies), "lifecycle": self.lifecycle,
            "metadata": dict(self.metadata),
        }


class ManifestError(ValueError):
    pass


def validate_manifest(data: Any) -> AppManifest:
    if not isinstance(data, dict):
        raise ManifestError("manifest must be an object")
    missing = REQUIRED_FIELDS - set(data.keys())
    if missing:
        raise ManifestError(f"missing required fields: {sorted(missing)}")
    unknown = set(data.keys()) - REQUIRED_FIELDS - OPTIONAL_FIELDS
    if unknown:
        raise ManifestError(f"unknown fields: {sorted(unknown)}")
    name = data["name"]
    version = data["version"]
    entry = data["entry"]
    if not isinstance(name, str) or not name:
        raise ManifestError("name must be non-empty string")
    if not isinstance(version, str) or not version:
        raise ManifestError("version must be non-empty string")
    if not isinstance(entry, str) or not entry:
        raise ManifestError("entry must be non-empty string")
    trust_tier = data.get("trust_tier", "untrusted")
    if trust_tier not in {"trusted", "manifest", "untrusted"}:
        raise ManifestError(f"invalid trust_tier: {trust_tier}")
    lifecycle = data.get("lifecycle", "owned")
    from runtime.lifecycle import is_valid as _lv_valid
    if not _lv_valid(lifecycle):
        raise ManifestError(f"invalid lifecycle: {lifecycle}")
    abi_major = data.get("abi_major", 2)
    abi_minor = data.get("abi_minor", 1)
    if not isinstance(abi_major, int) or not isinstance(abi_minor, int):
        raise ManifestError("abi_major/abi_minor must be ints")
    dependencies = data.get("dependencies", [])
    if not isinstance(dependencies, list) or not all(isinstance(x, str) for x in dependencies):
        raise ManifestError("dependencies must be list of strings")
    metadata = data.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ManifestError("metadata must be object")
    return AppManifest(
        name=name, version=version, entry=entry,
        digest=str(data.get("digest", "")),
        trust_tier=trust_tier, arch=str(data.get("arch", "x86_64")),
        abi_major=abi_major, abi_minor=abi_minor,
        dependencies=list(dependencies), lifecycle=lifecycle,
        metadata=dict(metadata),
    )


def parse_manifest_json(text: str) -> AppManifest:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ManifestError(f"invalid JSON: {e}")
    return validate_manifest(data)


def compute_digest(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


__all__ = ["AppManifest", "ManifestError", "validate_manifest",
           "parse_manifest_json", "compute_digest", "REQUIRED_FIELDS", "OPTIONAL_FIELDS"]
