"""Hardware-safe profile contract and seccomp-policy unit tests."""

import stat
from types import SimpleNamespace

import pytest

from runtime.l5 import landlock, supervisor


def _translator(root):
    return SimpleNamespace(sandbox_root=str(root), landlock=None, listener_fd=-1)


def test_hardware_safe_profile_forces_required_isolation(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    sup = supervisor.L5Supervisor(translator=_translator(root), profile="hardware_safe")
    assert sup.profile == "hardware_safe"
    assert sup.landlock is True
    assert sup.namespace is True
    sup.sandbox_fd = 77
    policy = sup._landlock_policy()
    assert policy["required_abi"] == 5
    assert policy["handled_access"] == landlock.LANDLOCK_FS_ALL_ABI5
    assert (77, landlock.HARDWARE_SAFE_WORKSPACE) in policy["path_rules"]
    assert policy["allowed_write"] == []


@pytest.mark.parametrize("kwargs", [
    {"landlock": False},
    {"landlock": {"allowed_read": ["/"], "allowed_write": ["/"]}},
    {"namespace": False},
])
def test_hardware_safe_rejects_disabled_or_custom_isolation(tmp_path, kwargs):
    root = tmp_path / "workspace"
    root.mkdir()
    with pytest.raises(ValueError):
        supervisor.L5Supervisor(translator=_translator(root), profile="hardware_safe", **kwargs)


def test_hardware_safe_requires_explicit_sandbox_root():
    with pytest.raises(ValueError):
        supervisor.L5Supervisor(profile="hardware_safe")


def test_hardware_safe_filter_denies_ioctl_and_device_control_syscalls():
    prog = supervisor.build_filter("hardware_safe")
    instructions = [prog.filter[i] for i in range(prog.len)]
    for nr in supervisor.HARDWARE_SAFE_DENY_SYSCALLS:
        match = next(i for i, ins in enumerate(instructions)
                     if ins.code == (supervisor.BPF_JEQ | supervisor.BPF_K) and ins.k == nr)
        target = match + 1 + instructions[match].jt
        action = instructions[target]
        assert action.code == (supervisor.BPF_RET | supervisor.BPF_K)
        assert action.k == (supervisor.SECCOMP_RET_ERRNO | 1)


def test_legacy_filter_does_not_add_hardware_safe_denials():
    prog = supervisor.build_filter("legacy")
    instructions = [prog.filter[i] for i in range(prog.len)]
    assert not any(ins.code == (supervisor.BPF_JEQ | supervisor.BPF_K)
                   and ins.k == supervisor.IOCTL_NR for ins in instructions)


def test_stdio_policy_allows_pipe_and_dev_null_but_rejects_other_devices(monkeypatch):
    safe_modes = [stat.S_IFIFO, stat.S_IFCHR, stat.S_IFCHR]
    with monkeypatch.context() as patch:
        patch.setattr(supervisor.os, "fstat",
                      lambda fd: SimpleNamespace(st_mode=safe_modes[fd]))
        patch.setattr(supervisor.os, "readlink",
                      lambda path: "/dev/null" if path.endswith("/1") else "/dev/pts/2")
        assert supervisor._stdio_fds_safe() is True

        patch.setattr(supervisor.os, "fstat",
                      lambda _fd: SimpleNamespace(st_mode=stat.S_IFREG))
        assert supervisor._stdio_fds_safe() is False

        patch.setattr(supervisor.os, "fstat",
                      lambda _fd: SimpleNamespace(st_mode=stat.S_IFCHR))
        patch.setattr(supervisor.os, "readlink",
                      lambda _path: "/dev/sda")
        assert supervisor._stdio_fds_safe() is False


def test_hardware_safe_platform_gate():
    assert supervisor._hardware_safe_platform_supported("x86_64") is True
    assert supervisor._hardware_safe_platform_supported("aarch64") is False


def test_hardware_safe_filter_rejects_other_arch_and_x32_abi():
    prog = supervisor.build_filter("hardware_safe")
    instructions = [prog.filter[i] for i in range(prog.len)]
    assert instructions[0].k == 4
    assert instructions[1].k == supervisor.AUDIT_ARCH_X86_64
    arch_mismatch_target = 1 + 1 + instructions[1].jf
    assert instructions[arch_mismatch_target].k == (supervisor.SECCOMP_RET_ERRNO | 1)
    x32_check = next(i for i, ins in enumerate(instructions)
                     if ins.code == (supervisor.BPF_JSET | supervisor.BPF_K))
    assert instructions[x32_check].k == supervisor.X32_SYSCALL_BIT
    assert instructions[x32_check + 1].k == (supervisor.SECCOMP_RET_ERRNO | 1)


def test_hardware_safe_landlock_workspace_rule_uses_pinned_fd(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    sup = supervisor.L5Supervisor(translator=_translator(root), profile="hardware_safe")
    sup.sandbox_fd = 77
    policy = sup._landlock_policy()
    assert (77, landlock.HARDWARE_SAFE_WORKSPACE) in policy["path_rules"]
    assert (str(root), landlock.HARDWARE_SAFE_WORKSPACE) not in policy["path_rules"]


def test_hardware_safe_denies_metadata_mutation_through_fd(tmp_path, monkeypatch):
    from runtime.l5.translator import Translator
    from runtime.mainspace import Mainspace
    trans = Translator(Mainspace(), job_id="deny-metadata", sandbox_root=str(tmp_path),
                       profile="hardware_safe", sandbox_fd=91)
    assert trans.handle_chmod_chown_family(1, [4, 0o600], supervisor.FCHMOD_NR) == (False, 0, 13, False)
    assert trans.handle_chmod_chown_family(1, [4, 1000, 1000], supervisor.FCHOWN_NR) == (False, 0, 13, False)


def test_hardware_safe_blocks_network_socket_creation_but_keeps_listener_transfer():
    assert {41, 42, 43, 44, 45, 47, 48, 49, 50, 51, 52, 53, 54, 55, 288}.issubset(
        supervisor.HARDWARE_SAFE_DENY_SYSCALLS)
    # sendmsg is needed once, before exec, to return the seccomp listener FD.
    # No socket can be created and inherited socket descriptors are rejected.
    assert 46 not in supervisor.HARDWARE_SAFE_DENY_SYSCALLS
