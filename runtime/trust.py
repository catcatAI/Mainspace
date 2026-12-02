"""Phase 4 trust_tier：manifest 標記 + PO_EXEC 檢查（軟體層）。

manifest 標記應用的信任等級；PO_EXEC 在執行前檢查 tier 與 allowlist。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class TrustTier(str, Enum):
    TRUSTED = "trusted"          # 完全信任（系統/簽章）
    MANIFEST = "manifest"         # 依 manifest 宣告
    UNTRUSTED = "untrusted"      # 預設不信任


@dataclass
class TrustManifest:
    app_id: str
    version: str
    tier: TrustTier
    entry: str = ""
    digest: str = ""
    allowed_paths: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "app_id": self.app_id,
            "version": self.version,
            "tier": self.tier.value,
            "entry": self.entry,
            "digest": self.digest,
            "allowed_paths": list(self.allowed_paths),
            "extra": dict(self.extra),
        }


def parse_manifest(data: dict[str, Any]) -> TrustManifest:
    if not isinstance(data, dict):
        raise ValueError("manifest must be a dict")
    app_id = data.get("app_id")
    version = data.get("version")
    tier_raw = data.get("tier", "untrusted")
    if not app_id or not version:
        raise ValueError("manifest requires app_id and version")
    tier = TrustTier(tier_raw)
    return TrustManifest(
        app_id=str(app_id),
        version=str(version),
        tier=tier,
        entry=str(data.get("entry", "")),
        digest=str(data.get("digest", "")),
        allowed_paths=list(data.get("allowed_paths", []) or []),
        extra={k: v for k, v in data.items()
               if k not in {"app_id", "version", "tier", "entry", "digest", "allowed_paths"}},
    )


def check_exec(manifest: TrustManifest | None, *, requested_path: str = "",
              allow_untrusted: bool = False) -> dict[str, Any]:
    """PO_EXEC 檢查：回傳 {allowed, reason, tier}。"""
    if manifest is None:
        if allow_untrusted:
            return {"allowed": True, "reason": "no manifest, allow_untrusted", "tier": None}
        return {"allowed": False, "reason": "no manifest", "tier": None}
    if manifest.tier == TrustTier.TRUSTED:
        return {"allowed": True, "reason": "trusted", "tier": manifest.tier.value}
    if manifest.tier == TrustTier.UNTRUSTED:
        if allow_untrusted:
            return {"allowed": True, "reason": "untrusted but allowed", "tier": manifest.tier.value}
        return {"allowed": False, "reason": "untrusted", "tier": manifest.tier.value}
    # MANIFEST tier: path must be in allowed_paths (or entry)
    if requested_path:
        allowed = (requested_path == manifest.entry
                   or requested_path in manifest.allowed_paths)
        if not allowed:
            return {"allowed": False, "reason": "path not in manifest allowlist",
                    "tier": manifest.tier.value}
    return {"allowed": True, "reason": "manifest ok", "tier": manifest.tier.value}


__all__ = ["TrustTier", "TrustManifest", "parse_manifest", "check_exec"]
