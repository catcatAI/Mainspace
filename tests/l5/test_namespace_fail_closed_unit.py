"""Mock-only tests for strict namespace setup failure handling."""

import errno

from runtime.l5 import namespace


def test_namespace_stops_when_id_map_setup_fails(monkeypatch):
    monkeypatch.setattr(namespace, "namespace_available", lambda: True)
    monkeypatch.setattr(namespace.libc, "unshare", lambda *_: 0)
    monkeypatch.setattr(namespace, "_write_id_maps", lambda: False)
    mounts = []
    monkeypatch.setattr(namespace.libc, "mount", lambda *args: mounts.append(args) or 0)
    result = namespace.apply_minimal_namespace()
    assert result["ok"] is False
    assert "uid/gid" in result["reason"]
    assert mounts == []


def test_namespace_stops_when_private_mount_propagation_fails(monkeypatch):
    monkeypatch.setattr(namespace, "namespace_available", lambda: True)
    monkeypatch.setattr(namespace.libc, "unshare", lambda *_: 0)
    monkeypatch.setattr(namespace, "_write_id_maps", lambda: True)
    def fail_mount(*_args):
        namespace.ctypes.set_errno(errno.EPERM)
        return -1
    monkeypatch.setattr(namespace.libc, "mount", fail_mount)
    result = namespace.apply_minimal_namespace(make_proc=False)
    assert result["ok"] is False
    assert "private mount propagation" in result["reason"]


def test_namespace_stops_when_proc_mount_fails(monkeypatch):
    monkeypatch.setattr(namespace, "namespace_available", lambda: True)
    monkeypatch.setattr(namespace.libc, "unshare", lambda *_: 0)
    monkeypatch.setattr(namespace, "_write_id_maps", lambda: True)
    calls = []
    def mount(*args):
        calls.append(args)
        if len(calls) == 1:
            return 0
        namespace.ctypes.set_errno(errno.EPERM)
        return -1
    monkeypatch.setattr(namespace.libc, "mount", mount)
    result = namespace.apply_minimal_namespace(make_proc=True)
    assert result["ok"] is False
    assert "proc mount failed" in result["reason"]
