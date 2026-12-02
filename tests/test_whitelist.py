from runtime.l5.whitelist import (classify_syscall, SyscallClass, is_direct,
                                 is_denied, name_of, DIRECT_SYSCALLS)


def test_direct_syscalls():
    for nr in [0, 1, 3, 5, 9, 11, 12, 217, 231, 318]:
        assert classify_syscall(nr) == SyscallClass.DIRECT
        assert is_direct(nr) is True


def test_intercept_syscalls():
    for nr in [2, 257, 262, 59, 322, 87, 90]:
        assert classify_syscall(nr) == SyscallClass.INTERCEPT
        assert is_direct(nr) is False


def test_deny_syscalls():
    for nr in [101, 165, 166, 175]:
        assert classify_syscall(nr) == SyscallClass.DENY
        assert is_denied(nr) is True


def test_unknown_intercept():
    assert classify_syscall(9999) == SyscallClass.INTERCEPT


def test_name_of():
    assert name_of(0) == "read"
    assert name_of(257) == "openat"
    assert name_of(12345).startswith("syscall_")


def test_direct_set_nonempty():
    assert len(DIRECT_SYSCALLS) > 10
    assert 0 in DIRECT_SYSCALLS
