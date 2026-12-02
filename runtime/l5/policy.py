"""L5 路徑邊界策略（軟體層，第一階段）。

把 tracee 請求的路徑分類為三種決策：

- PASSTHROUGH：系統路徑（或無 sandbox 時的相對路徑），直接放行，
  由核心處理真實 fd。
- REMAP：收斂到 sandbox_root 內的絕對路徑，由監督者以 ADDFD 注入 fd。
- DENY：路徑穿越 / 逃逸 sandbox（或無 sandbox 時的非系統絕對路徑），
  回傳 EACCES。

此模組是**純函式**，不碰 process_vm / seccomp，可單元測試。
translator 與 supervisor 皆透過此處取得決策，避免策略散落。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum
from typing import Optional

# 系統前綴：直接放行（含 dot 後綴，如 /etc/ld.so.cache）。
PASSTHROUGH_PREFIXES: tuple[str, ...] = (
    "/lib", "/lib64", "/usr/lib", "/usr/bin", "/bin", "/sbin", "/usr/sbin",
    "/etc/ld.so", "/proc", "/dev", "/sys", "/usr/share", "/etc/alternatives",
    "/tmp", "/home", "/root", "/opt", "/var", "/run", "/etc",
)


class PathDecision(str, Enum):
    PASSTHROUGH = "passthrough"
    REMAP = "remap"
    DENY = "deny"


@dataclass(frozen=True)
class PathVerdict:
    decision: PathDecision
    resolved: Optional[str] = None   # REMAP 時為 sandbox 內絕對路徑
    reason: str = ""


def _norm(p: str) -> str:
    return os.path.normpath(p)


def classify_path(path: str, sandbox_root: str | None = None) -> PathVerdict:
    """分類一個 tracee 路徑。

    規則（依序）：
    1. 空/非字串 → PASSTHROUGH（交由核心，避免誤拒）。
    2. 相對路徑：
       - 無 sandbox → PASSTHROUGH。
       - 有 sandbox → confinement 檢查；在 sandbox 內 → REMAP，否則 DENY。
    3. 絕對路徑：
       - 命中系統前綴（含 dot 後綴）→ PASSTHROUGH。
       - 有 sandbox → remap 進 sandbox；逃逸 → DENY。
       - 無 sandbox → REMAP 到原路徑（保持既有寬鬆行為，由 os.open 直開）。
    """
    if not isinstance(path, str) or path == "":
        return PathVerdict(PathDecision.PASSTHROUGH, None, "empty/invalid -> kernel decides")

    if not path.startswith("/"):
        if not sandbox_root:
            return PathVerdict(PathDecision.PASSTHROUGH, None, "relative without sandbox -> passthrough")
        root = _norm(sandbox_root)
        candidate = _norm(os.path.join(root, path))
        if candidate == root or candidate.startswith(root + os.sep):
            return PathVerdict(PathDecision.REMAP, candidate, "relative confined to sandbox")
        return PathVerdict(PathDecision.DENY, None, "relative path escapes sandbox")

    for p in PASSTHROUGH_PREFIXES:
        if path == p or path.startswith(p + "/") or path.startswith(p + "."):
            return PathVerdict(PathDecision.PASSTHROUGH, None, f"system prefix {p}")

    if sandbox_root:
        root = _norm(sandbox_root)
        if path.startswith(sandbox_root):
            candidate = path
        else:
            candidate = os.path.join(root, path.lstrip("/"))
        norm = _norm(candidate)
        if norm == root or norm.startswith(root + os.sep):
            return PathVerdict(PathDecision.REMAP, norm, "remapped into sandbox")
        return PathVerdict(PathDecision.DENY, None, "path escapes sandbox")

    # 無 sandbox：非系統絕對路徑仍允許（寬鬆，符合既有行為）
    return PathVerdict(PathDecision.REMAP, path, "no sandbox -> open directly")


def classify_exec(path: str | None, sandbox_root: str | None = None) -> tuple[bool, str]:
    """execve/execveat 的路徑邊界決策（純函式）。

    回傳 `(allow, reason)`：`allow=False` 時監督者以 EACCES 拒絕，不讓
    exec 成為繞過 open 路徑策略的路徑。

    規則：
    - 空/不可讀路徑（None 或 ""）→ 允許，交由核心決定。
    - 相對路徑 → 允許（核心以 tracee 真實 cwd 解析；L5 不知 cwd）。
    - PASSTHROUGH → 允許（系統路徑直接執行）。
    - DENY → 拒絕（逃逸 sandbox）。
    - REMAP 且 resolved == 請求路徑（已在 sandbox 內）→ 允許。
    - 其餘 REMAP（需要改寫 argv 路徑才能執行）→ 拒絕（fail-closed）。
      此函式用於 AT_EMPTY_PATH 情境（無路徑字串可改寫），故仍 fail-closed；
      一般 execve 路徑改寫由 translator._exec_rewrite_path 處理。
    """
    if not path:
        return (True, "empty/invalid -> kernel decides")
    if not path.startswith("/"):
        return (True, "relative -> kernel cwd")
    v = classify_path(path, sandbox_root)
    if v.decision == PathDecision.PASSTHROUGH:
        return (True, v.reason)
    if v.decision == PathDecision.DENY:
        return (False, v.reason)
    if v.resolved is not None and _norm(v.resolved) == _norm(path):
        return (True, "already inside sandbox")
    return (False, "exec path would need rewrite; fail-closed")
