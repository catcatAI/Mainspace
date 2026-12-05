"""Pure startup-policy tests; no fork, guest, namespace, or device access."""

import os

import pytest

from runtime.l5.supervisor import _namespace_setup_ok, _validate_sandbox_root


def test_namespace_requires_explicit_success():
    assert _namespace_setup_ok({"ok": True}) is True
    assert _namespace_setup_ok({"ok": False}) is False
    assert _namespace_setup_ok({"available": False}) is False
    assert _namespace_setup_ok(None) is False
    assert _namespace_setup_ok(True) is False


def test_sandbox_root_requires_absolute_existing_directory(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    assert _validate_sandbox_root(str(root)) == os.path.realpath(root)
    with pytest.raises(ValueError):
        _validate_sandbox_root("relative/workspace")
    with pytest.raises(FileNotFoundError):
        _validate_sandbox_root(str(tmp_path / "missing"))
    file_path = tmp_path / "file"
    file_path.write_text("not a directory")
    with pytest.raises(ValueError):
        _validate_sandbox_root(str(file_path))


def test_sandbox_root_validation_does_not_create_missing_path(tmp_path):
    missing = tmp_path / "must-not-be-created"
    with pytest.raises(FileNotFoundError):
        _validate_sandbox_root(str(missing))
    assert not missing.exists()


def test_sandbox_root_symlink_is_canonicalized(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(real, target_is_directory=True)
    assert _validate_sandbox_root(str(alias)) == os.path.realpath(real)


def test_pinned_workspace_fd_is_opened_without_symlink_resolution(tmp_path, monkeypatch):
    import os
    import ctypes
    import stat
    from types import SimpleNamespace
    from runtime.l5 import supervisor

    root = tmp_path / "workspace"
    root.mkdir()
    real_fd = os.open(root, os.O_PATH | os.O_DIRECTORY)
    calls = []
    def fake_syscall(nr, dirfd, path, how_ptr, size):
        how = supervisor._OpenHow.from_buffer_copy(ctypes.string_at(how_ptr, size))
        calls.append((nr, dirfd, path, how.flags, how.resolve,
                      os.readlink(f"/proc/self/fd/{dirfd}")))
        return real_fd
    with monkeypatch.context() as patch:
        patch.setattr(supervisor.libc, "syscall", fake_syscall)
        patch.setattr(supervisor.os, "access", lambda *a, **k: True)
        patch.setattr(supervisor.os, "fstat",
                      lambda _fd: SimpleNamespace(st_mode=stat.S_IFDIR | 0o700,
                                                  st_uid=os.getuid()))
        fd = supervisor._open_pinned_sandbox(str(root))
        assert fd == real_fd
        assert calls[0][0] == 437
        assert calls[0][1] >= 3
        assert calls[0][2] == str(root).lstrip("/").encode()
        assert calls[0][4] == (0x02 | 0x04 | 0x08)
        assert calls[0][5] == "/"
    os.close(real_fd)


def test_sandbox_root_rejects_filesystem_and_shared_system_roots(tmp_path):
    from runtime.l5.supervisor import _validate_sandbox_root
    import pytest

    with pytest.raises(ValueError):
        _validate_sandbox_root("/", profile="hardware_safe")
    with pytest.raises(ValueError):
        _validate_sandbox_root("/tmp", profile="hardware_safe")
