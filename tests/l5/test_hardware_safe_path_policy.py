"""Hardware-safe path profile tests; these exercise pure policy only."""

import os

from runtime.l5.policy import PathDecision, classify_path, classify_exec
from runtime.l5.translator import Translator
from runtime.mainspace import Mainspace


def test_hardware_safe_allows_only_readonly_system_prefixes_and_dev_null(tmp_path):
    root = str(tmp_path / "workspace")
    cases = {
        "/usr/bin/python3": PathDecision.PASSTHROUGH,
        "/lib/x86_64-linux-gnu/libc.so.6": PathDecision.PASSTHROUGH,
        "/etc/ld.so.cache": PathDecision.PASSTHROUGH,
        "/proc/self/status": PathDecision.PASSTHROUGH,
        "/dev/null": PathDecision.PASSTHROUGH,
        "/dev/kvm": PathDecision.REMAP,
        "/dev/dri/card0": PathDecision.REMAP,
        "/sys/class/hwmon/hwmon0/temp1_input": PathDecision.REMAP,
        "/tmp/host-file": PathDecision.REMAP,
        "/home/user/.ssh/id_rsa": PathDecision.REMAP,
        "/var/run/docker.sock": PathDecision.REMAP,
    }
    for path, expected in cases.items():
        verdict = classify_path(path, root, profile="hardware_safe")
        assert verdict.decision == expected, (path, verdict)
        if expected == PathDecision.REMAP:
            assert verdict.resolved.startswith(os.path.realpath(root) + os.sep)


def test_hardware_safe_relative_paths_are_confined(tmp_path):
    root = str(tmp_path / "workspace")
    safe = classify_path("project/data.txt", root, profile="hardware_safe")
    assert safe.decision == PathDecision.REMAP
    assert safe.resolved == os.path.join(os.path.realpath(root), "project/data.txt")
    escaped = classify_path("../../etc/shadow", root, profile="hardware_safe")
    assert escaped.decision == PathDecision.DENY


def test_hardware_safe_normalizes_before_system_prefix_matching(tmp_path):
    root = str(tmp_path / "workspace")
    verdict = classify_path("/tmp/../dev/kvm", root, profile="hardware_safe")
    assert verdict.decision == PathDecision.REMAP
    assert verdict.resolved.startswith(os.path.realpath(root) + os.sep)


def test_hardware_safe_exec_uses_same_path_boundary(tmp_path):
    root = str(tmp_path / "workspace")
    assert classify_exec("/usr/bin/python3", root, profile="hardware_safe")[0] is True
    assert classify_exec("/home/user/evil", root, profile="hardware_safe")[0] is False


def test_hardware_safe_translator_uses_profile_policy(tmp_path):
    trans = Translator(Mainspace(), job_id="safe-path", sandbox_root=str(tmp_path),
                       profile="hardware_safe")
    assert trans._should_passthrough("/usr/bin/env") is True
    assert trans._should_passthrough("/tmp/outside") is False
    assert trans._should_passthrough("relative.txt") is False
    assert trans._remap_safe("relative.txt") == os.path.join(os.path.realpath(tmp_path), "relative.txt")


def test_open_workspace_uses_pinned_dirfd_and_beneath_resolution(tmp_path, monkeypatch):
    import ctypes
    from runtime.l5 import translator as translator_module

    root = tmp_path / "workspace"
    root.mkdir()
    trans = Translator(Mainspace(), job_id="pinned-open", sandbox_root=str(root),
                       profile="hardware_safe", sandbox_fd=91)
    calls = []
    def fake_syscall(nr, dirfd, path, how_ptr, size):
        how = ctypes.cast(how_ptr, ctypes.POINTER(trans._OpenHow)).contents
        calls.append((nr, dirfd, path, how.flags, how.resolve, size))
        return 123
    monkeypatch.setattr(translator_module.libc, "syscall", fake_syscall)
    fd = trans._open_workspace(str(root / "data" / "file.txt"), os.O_RDONLY)
    assert fd == 123
    assert calls[0][0:3] == (437, 91, b"data/file.txt")
    assert calls[0][4] == (trans.RESOLVE_BENEATH | trans.RESOLVE_NO_MAGICLINKS |
                           trans.RESOLVE_NO_XDEV)


def test_open_workspace_rejects_paths_outside_pinned_root(tmp_path):
    import pytest
    root = tmp_path / "workspace"
    root.mkdir()
    trans = Translator(Mainspace(), job_id="pinned-deny", sandbox_root=str(root),
                       profile="hardware_safe", sandbox_fd=91)
    assert trans._workspace_relative(str(tmp_path / "outside")) is None
    assert trans._workspace_relative(str(root / ".." / "outside")) is None


def _hardware_translator_for_mutation(tmp_path, monkeypatch):
    trans = Translator(Mainspace(), job_id="safe-mutation", sandbox_root=str(tmp_path),
                       profile="hardware_safe", sandbox_fd=88)
    monkeypatch.setattr("runtime.l5.translator.read_tracee_str",
                        lambda _pid, ptr: {1: str(tmp_path / "victim"),
                                            2: str(tmp_path / "renamed"),
                                            3: str(tmp_path / "newdir")}[ptr])
    def parent(path):
        fd = os.open(tmp_path, os.O_PATH | os.O_DIRECTORY)
        return fd, os.path.basename(path)
    monkeypatch.setattr(trans, "_open_workspace_parent", parent)
    return trans


def test_hardware_safe_unlink_uses_parent_dirfd(tmp_path, monkeypatch):
    victim = tmp_path / "victim"
    victim.write_text("x")
    trans = _hardware_translator_for_mutation(tmp_path, monkeypatch)
    result = trans.handle_unlink_family(1, [1], 87)
    assert result == (False, 0, 0, False)
    assert not victim.exists()


def test_hardware_safe_rename_uses_source_and_destination_dirfds(tmp_path, monkeypatch):
    source = tmp_path / "victim"
    source.write_text("x")
    trans = _hardware_translator_for_mutation(tmp_path, monkeypatch)
    result = trans.handle_rename_family(1, [1, 2], 82)
    assert result == (False, 0, 0, False)
    assert not source.exists()
    assert (tmp_path / "renamed").read_text() == "x"


def test_hardware_safe_mkdir_uses_parent_dirfd(tmp_path, monkeypatch):
    trans = _hardware_translator_for_mutation(tmp_path, monkeypatch)
    result = trans.handle_mkdir_family(1, [3, 0o700], 83)
    assert result == (False, 0, 0, False)
    assert (tmp_path / "newdir").is_dir()
