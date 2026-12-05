"""Unit tests for closing inherited host descriptors before guest exec."""

import errno
import resource

import pytest

from runtime.l5 import supervisor


def test_close_inherited_fds_uses_close_range(monkeypatch):
    calls = []
    monkeypatch.setattr(supervisor.libc, "syscall",
                        lambda *args: calls.append(args) or 0)
    monkeypatch.setattr(supervisor.os, "listdir",
                        lambda *_: pytest.fail("fallback must not run"))
    supervisor._close_inherited_fds()
    assert calls == [(supervisor.CLOSE_RANGE_NR, 3,
                      supervisor.CLOSE_RANGE_MAX, 0)]


def test_close_inherited_fds_falls_back_when_syscall_unavailable(monkeypatch):
    calls = []
    def unavailable(*_args):
        supervisor.ctypes.set_errno(errno.ENOSYS)
        return -1
    def close(fd):
        calls.append(fd)
    monkeypatch.setattr(supervisor.libc, "syscall", unavailable)
    monkeypatch.setattr(supervisor.os, "listdir",
                        lambda _path: ["0", "1", "2", "3", "7"])
    monkeypatch.setattr(supervisor.os, "close", close)
    supervisor._close_inherited_fds()
    assert calls == [3, 7]


def test_close_inherited_fds_fails_closed_on_unexpected_error(monkeypatch):
    def denied(*_args):
        supervisor.ctypes.set_errno(errno.EPERM)
        return -1
    monkeypatch.setattr(supervisor.libc, "syscall", denied)
    with pytest.raises(OSError) as exc:
        supervisor._close_inherited_fds()
    assert exc.value.errno == errno.EPERM


def test_close_inherited_fds_fails_closed_if_fallback_close_fails(monkeypatch):
    def unavailable(*_args):
        supervisor.ctypes.set_errno(errno.ENOSYS)
        return -1
    def denied(_fd):
        raise OSError(errno.EIO, "injected close failure")
    monkeypatch.setattr(supervisor.libc, "syscall", unavailable)
    monkeypatch.setattr(supervisor.os, "listdir", lambda _path: ["3"])
    monkeypatch.setattr(supervisor.os, "close", denied)
    with pytest.raises(OSError) as exc:
        supervisor._close_inherited_fds()
    assert exc.value.errno == errno.EIO
