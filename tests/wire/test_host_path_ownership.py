"""Mocked socket-path ownership tests; no OS socket or filesystem is used."""

import stat
import threading
from types import SimpleNamespace

import pytest

import runtime.wire.host as wire_host_module
from runtime.wire.host import WireHost


class FakeSocket:
    def __init__(self):
        self.bound = False
        self.closed = False

    def bind(self, path):
        self.bound = True

    def listen(self, backlog):
        pass

    def settimeout(self, timeout):
        pass

    def close(self):
        self.closed = True


class FakeThread:
    def __init__(self, target, daemon):
        self.target = target
        self.daemon = daemon
        self.started = False

    def start(self):
        self.started = True

    def join(self, timeout=None):
        pass


def fake_stat(dev, ino, mode=stat.S_IFSOCK):
    return SimpleNamespace(st_dev=dev, st_ino=ino, st_mode=mode)


def test_start_refuses_to_unlink_an_existing_socket_path(monkeypatch):
    host = WireHost(object(), "occupied.sock")
    unlinks = []
    monkeypatch.setattr(wire_host_module.os, "lstat", lambda path: fake_stat(1, 2))
    monkeypatch.setattr(wire_host_module.os, "unlink", lambda path: unlinks.append(path))
    monkeypatch.setattr(
        wire_host_module.socket, "socket",
        lambda *args: pytest.fail("must not create socket when path already exists"),
    )

    with pytest.raises(FileExistsError, match="refusing to replace"):
        host.start()
    assert unlinks == []


@pytest.mark.parametrize("current_stat, should_unlink", [
    (fake_stat(7, 9), True),
    (fake_stat(7, 10), False),
    (fake_stat(7, 9, stat.S_IFREG), False),
])
def test_stop_unlinks_only_the_socket_path_with_matching_identity(
    monkeypatch, current_stat, should_unlink
):
    host = WireHost(object(), "owned.sock")
    sock = FakeSocket()
    stats = iter([FileNotFoundError(), fake_stat(7, 9), current_stat])
    unlinks = []

    def lstat(path):
        item = next(stats)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(wire_host_module.os, "lstat", lstat)
    monkeypatch.setattr(wire_host_module.os, "unlink", lambda path: unlinks.append(path))
    monkeypatch.setattr(wire_host_module.socket, "socket", lambda *args: sock)
    monkeypatch.setattr(wire_host_module.threading, "Thread", FakeThread)

    host.start()
    assert host._socket_identity == (7, 9)
    host.stop()
    assert unlinks == (["owned.sock"] if should_unlink else [])
    assert host._socket_identity is None
    assert sock.closed
