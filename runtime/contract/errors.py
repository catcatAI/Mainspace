"""回導契約錯誤碼（卷十 §5、卷十六 §6）。

錯誤碼是封閉集合；新增必須在文件與此處同步。
每個錯誤碼有穩定整數值（供 GateResult.status 使用）。
"""

from __future__ import annotations

from enum import Enum


class MsError(str, Enum):
    # handle 生命週期
    MS_E_BAD_HANDLE = "MS_E_BAD_HANDLE"
    MS_E_STALE_HANDLE = "MS_E_STALE_HANDLE"
    MS_E_REVOKING = "MS_E_REVOKING"
    # 權限 / 策略
    MS_E_RIGHTS = "MS_E_RIGHTS"
    MS_E_POLICY = "MS_E_POLICY"
    # job / 容量 / 記憶體
    MS_E_JOB_GONE = "MS_E_JOB_GONE"
    MS_E_NOSPACE = "MS_E_NOSPACE"
    MS_E_QUOTA = "MS_E_QUOTA"
    MS_E_NOMEM = "MS_E_NOMEM"
    # 契約 / 描述子
    MS_E_TOO_MANY = "MS_E_TOO_MANY"
    MS_E_NOTSUP = "MS_E_NOTSUP"
    # IO / 重啟 / 降級
    MS_E_IO = "MS_E_IO"
    MS_E_REENTRANT = "MS_E_REENTRANT"
    MS_E_RESTART = "MS_E_RESTART"
    MS_E_DEGRADED = "MS_E_DEGRADED"
    MS_E_BUSY = "MS_E_BUSY"
    # 硬體能力（卷十九）
    MS_E_DEVICE_UNAVAILABLE = "MS_E_DEVICE_UNAVAILABLE"

    @property
    def code(self) -> int:
        return _CODES[self]


# 穩定整數碼（1-based；0 = OK）
_CODES: dict["MsError", int] = {
    MsError.MS_E_BAD_HANDLE: 1,
    MsError.MS_E_STALE_HANDLE: 2,
    MsError.MS_E_REVOKING: 3,
    MsError.MS_E_RIGHTS: 4,
    MsError.MS_E_POLICY: 5,
    MsError.MS_E_JOB_GONE: 6,
    MsError.MS_E_NOSPACE: 7,
    MsError.MS_E_QUOTA: 8,
    MsError.MS_E_NOMEM: 9,
    MsError.MS_E_TOO_MANY: 10,
    MsError.MS_E_NOTSUP: 11,
    MsError.MS_E_IO: 12,
    MsError.MS_E_REENTRANT: 13,
    MsError.MS_E_RESTART: 14,
    MsError.MS_E_DEGRADED: 15,
    MsError.MS_E_BUSY: 16,
    MsError.MS_E_DEVICE_UNAVAILABLE: 17,
}

_CODE_TO_ERR: dict[int, "MsError"] = {v: k for k, v in _CODES.items()}


def code_of(err: MsError) -> int:
    return _CODES[err]


def from_code(code: int) -> MsError | None:
    return _CODE_TO_ERR.get(code)


# 可重試集合（卷十六 §6）
RETRYABLE: set[MsError] = {
    MsError.MS_E_REVOKING,
    MsError.MS_E_RESTART,
    MsError.MS_E_DEGRADED,
    MsError.MS_E_BUSY,
    MsError.MS_E_NOSPACE,
}


def is_retryable(err: MsError) -> bool:
    return err in RETRYABLE
