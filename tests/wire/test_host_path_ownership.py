"""Pure mocked socket-path ownership and permission-policy tests."""

import os
import stat
from types import SimpleNamespace

import pytest

import runtime.wire.host as wire_host_module
from runtime.wire.host import WireHost


class FakeSocket:
    def __init__(self):
        self.closed = False

    def bind(self, path): pass
    def listen(self, backlog): pass
    def settimeout(self, timeout): pass
    def close(self): self.closed = True


class FakeThread:
    def __init__(self, target, daemon): self.started = False
    def start(self): self.started = True
    def join(self, timeout=None): pass
    def is_alive(self): return False


def fake_stat(dev=1, ino=2, mode=None, uid=None):
    if mode is None:
        mode = stat.S_IFDIR | 0o700
    return SimpleNamespace(st_dev=dev, st_ino=ino, st_mode=mode,
                           st_uid=os.geteuid() if uid is None else uid)


class FakeIdentityPolicy:
    def bind(self, conn): raise AssertionError("not used by start-only tests")
    def release(self, identity): return True


def make_host(path="/secure/runtime/ms.sock"):
    return WireHost(object(), path, identity_policy=FakeIdentityPolicy())


def test_socket_parent_requires_real_directory_owned_by_runtime_uid(monkeypatch):
    host = make_host()
    monkeypatch.setattr(wire_host_module.os, "lstat", lambda path: fake_stat(mode=stat.S_IFLNK | 0o777))
    with pytest.raises(PermissionError, match="real directory"):
        host._validate_socket_parent("/secure/runtime")

    monkeypatch.setattr(wire_host_module.os, "lstat", lambda path: fake_stat(uid=os.geteuid() + 1))
    with pytest.raises(PermissionError, match="owned"):
        host._validate_socket_parent("/secure/runtime")


def test_socket_parent_rejects_group_or_world_writable_directory(monkeypatch):
    host = make_host()
    monkeypatch.setattr(wire_host_module.os, "lstat", lambda path: fake_stat(mode=stat.S_IFDIR | 0o770))
    with pytest.raises(PermissionError, match="writable"):
        host._validate_socket_parent("/secure/runtime")


def test_start_refuses_to_unlink_an_existing_socket_path(monkeypatch):
    host = make_host("/secure/runtime/occupied.sock")
    unlinks = []
    def lstat(path):
        if path == "/secure/runtime": return fake_stat()
        return fake_stat(mode=stat.S_IFSOCK | 0o600)
    monkeypatch.setattr(wire_host_module.os, "lstat", lstat)
    monkeypatch.setattr(wire_host_module.os, "unlink", lambda path: unlinks.append(path))
    monkeypatch.setattr(wire_host_module.socket, "socket", lambda *args: pytest.fail("must not create socket"))
    with pytest.raises(FileExistsError, match="refusing to replace"):
        host.start()
    assert unlinks == []


@pytest.mark.parametrize("current_stat, should_unlink", [
    (fake_stat(7, 9, stat.S_IFSOCK | 0o600), True),
    (fake_stat(7, 10, stat.S_IFSOCK | 0o600), False),
    (fake_stat(7, 9, stat.S_IFREG | 0o600), False),
])
def test_stop_unlinks_only_the_owned_socket_path(monkeypatch, current_stat, should_unlink):
    host = make_host("/secure/runtime/owned.sock")
    sock = FakeSocket()
    sequence = [
        fake_stat(),                    # parent directory
        FileNotFoundError(),            # path absent before bind
        fake_stat(7, 9, stat.S_IFSOCK | 0o600),  # after bind
        fake_stat(7, 9, stat.S_IFSOCK | 0o600),  # after chmod verification
        current_stat,                   # stop cleanup ownership check
    ]
    unlinks = []
    def lstat(path):
        item = sequence.pop(0)
        if isinstance(item, Exception): raise item
        return item
    monkeypatch.setattr(wire_host_module.os, "lstat", lstat)
    chmod_calls = []
    monkeypatch.setattr(wire_host_module.os, "chmod", lambda *a, **k: chmod_calls.append((a, k)))
    monkeypatch.setattr(wire_host_module.os, "unlink", lambda path: unlinks.append(path))
    monkeypatch.setattr(wire_host_module.socket, "socket", lambda *args: sock)
    monkeypatch.setattr(wire_host_module.threading, "Thread", FakeThread)
    host.start()
    assert host._socket_identity == (7, 9)
    assert chmod_calls == [((host.socket_path, 0o600), {"follow_symlinks": False})]
    host.stop()
    assert unlinks == ([host.socket_path] if should_unlink else [])
