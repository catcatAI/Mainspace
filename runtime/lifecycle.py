"""生命週期型別（Phase 5.6）：borrowed / owned / pinned。

在 C 邊界退為 `_checked` 執行期檢查；Python 軟體層提供型別與驗證。
"""

from __future__ import annotations

from enum import Enum
from typing import Any


class LifecycleKind(str, Enum):
    BORROWED = "borrowed"
    OWNED = "owned"
    PINNED = "pinned"


VALID_LIFECYCLE = {k.value for k in LifecycleKind}


def normalize(value: Any) -> LifecycleKind | None:
    if isinstance(value, LifecycleKind):
        return value
    if isinstance(value, str):
        v = value.strip().lower()
        for k in LifecycleKind:
            if k.value == v:
                return k
    return None


def is_valid(value: Any) -> bool:
    return normalize(value) is not None


def require(value: Any, *, context: str = "") -> LifecycleKind:
    k = normalize(value)
    if k is None:
        raise ValueError(
            f"invalid lifecycle kind {value!r}" + (f" ({context})" if context else "")
        )
    return k


# 邊界策略：borrowed 不可釋放；owned 可釋放；pinned 不可移動/釋放直到 unpinned。
TRANSFER_RULES: dict[LifecycleKind, set[LifecycleKind]] = {
    LifecycleKind.BORROWED: {LifecycleKind.BORROWED},
    LifecycleKind.OWNED: {LifecycleKind.BORROWED, LifecycleKind.OWNED},
    LifecycleKind.PINNED: {LifecycleKind.PINNED},
}


def can_transfer(src: LifecycleKind, dst: LifecycleKind) -> bool:
    return dst in TRANSFER_RULES.get(src, set())


__all__ = ["LifecycleKind", "VALID_LIFECYCLE", "normalize", "is_valid",
           "require", "can_transfer", "TRANSFER_RULES"]
