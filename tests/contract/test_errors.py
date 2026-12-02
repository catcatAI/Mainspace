from runtime.contract.errors import MsError, is_retryable


def test_error_codes_exist():
    for name in ["MS_E_BAD_HANDLE", "MS_E_STALE_HANDLE", "MS_E_REVOKING",
                 "MS_E_RIGHTS", "MS_E_POLICY", "MS_E_DEVICE_UNAVAILABLE"]:
        assert MsError[name]


def test_retryable():
    assert is_retryable(MsError.MS_E_REVOKING)
    assert is_retryable(MsError.MS_E_BUSY)
    assert not is_retryable(MsError.MS_E_BAD_HANDLE)
