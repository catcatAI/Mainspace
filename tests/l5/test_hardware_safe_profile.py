"""Hardware-safe L5 profile: pure policy and mocked Landlock boundary tests."""

from runtime.l5.supervisor import L5Supervisor
from runtime.l5 import landlock


def test_default_landlock_profile_denies_device_tree_except_null():
    policy = L5Supervisor(landlock=True)._landlock_policy()
    assert isinstance(policy, dict)
    assert "/dev" not in policy["allowed_read"]
    assert "/dev" not in policy["allowed_write"]
    assert "/sys" not in policy["allowed_read"]
    assert "/tmp" not in policy["allowed_read"]
    assert "/tmp" not in policy["allowed_write"]
    assert "/home" not in policy["allowed_read"]
    assert "/var" not in policy["allowed_read"]
    assert policy["required_abi"] == 5
    assert policy["handled_access"] & landlock.LANDLOCK_ACCESS_FS_IOCTL_DEV
    assert ("/dev", landlock.LANDLOCK_ACCESS_FS_READ_DIR) not in policy["path_rules"]
    assert ("/proc", landlock.READ_ONLY) not in policy["path_rules"]
    assert any(path == "/proc/self" for path, _rights in policy["path_rules"])
    assert ("/dev/null", landlock.LANDLOCK_ACCESS_FS_READ_FILE |
            landlock.LANDLOCK_ACCESS_FS_WRITE_FILE) in policy["path_rules"]
    assert all(path not in ("/dev/kvm", "/dev/dri", "/dev/sda")
               for path, _rights in policy["path_rules"])


def test_hardware_safe_profile_fails_closed_on_old_landlock_abi(monkeypatch):
    monkeypatch.setattr(landlock, "landlock_abi_version", lambda: 4)
    monkeypatch.setattr(landlock, "create_ruleset",
                        lambda *_: (_ for _ in ()).throw(AssertionError("must not create ruleset")))
    result = landlock.apply_sandbox(required_abi=5)
    assert result["ok"] is False
    assert result["available"] is True
    assert result["abi"] == 4
    assert "required" in result["reason"]


def test_custom_path_rules_are_installed_with_exact_rights(monkeypatch):
    calls = []
    monkeypatch.setattr(landlock, "landlock_abi_version", lambda: 6)
    monkeypatch.setattr(landlock, "create_ruleset", lambda _mask: 123)
    monkeypatch.setattr(landlock, "add_path_rule",
                        lambda _fd, path, rights: calls.append((path, rights)))
    monkeypatch.setattr(landlock, "restrict_self", lambda _fd: None)
    monkeypatch.setattr(landlock.os, "close", lambda _fd: None)
    result = landlock.apply_sandbox(
        handled_access=landlock.READ_WRITE | landlock.LANDLOCK_ACCESS_FS_IOCTL_DEV,
        path_rules=[("/dev/null", landlock.LANDLOCK_ACCESS_FS_READ_FILE |
                     landlock.LANDLOCK_ACCESS_FS_WRITE_FILE)],
        required_abi=5,
    )
    assert result["ok"] is True
    assert calls == [
        ("/dev/null", landlock.LANDLOCK_ACCESS_FS_READ_FILE |
         landlock.LANDLOCK_ACCESS_FS_WRITE_FILE),
    ]


def test_landlock_add_path_rule_reuses_caller_owned_fd(monkeypatch):
    calls = []
    monkeypatch.setattr(landlock, "_syscall", lambda *args: (calls.append(args) or 0, 0))
    monkeypatch.setattr(landlock.os, "open", lambda *_: (_ for _ in ()).throw(AssertionError("must reuse fd")))
    monkeypatch.setattr(landlock.os, "close", lambda *_: (_ for _ in ()).throw(AssertionError("must not close caller fd")))
    landlock.add_path_rule(44, 123, landlock.READ_ONLY)
    attr = calls[0][3]._obj
    assert attr.parent_fd == 123
