"""Trap 分類（卷十 §2）與 flags（卷十 §3.3）。"""

from __future__ import annotations

from enum import Enum


class TrapClass(str, Enum):
    T0 = "T0"  # 不可翻譯
    T1 = "T1"  # 未支援 syscall
    T2 = "T2"  # 載入期解析失敗（非 trap）
    T3 = "T3"  # 語意歧義
    T4 = "T4"  # 需要特權
    T5 = "T5"  # 反竄改偵測


class GateFlags(int, Enum):
    ASYNC = 1 << 0
    MAY_BLOCK = 1 << 1
    TIMED = 1 << 2
    NO_STICKY = 1 << 3
    MAY_UPCALL = 1 << 4
    PRIVILEGED = 1 << 5


# ABI 版本（卷十 §1）
MS_GATE_ABI_MAJOR = 2
MS_GATE_ABI_MINOR = 1
