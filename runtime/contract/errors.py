"""回導契約錯誤碼（卷十 §5、卷十六 §6）。

錯誤碼是封閉集合；新增必須在文件與此處同步。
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
