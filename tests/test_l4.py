"""Host-safe unit tests for the KVM wrapper.

These tests mock the device boundary. They never open /dev/kvm, issue a real
KVM ioctl, create a VM, or execute a guest on the development host.
"""

import errno


from runtime import l4


def test_kvm_available_returns_false_when_device_is_absent(monkeypatch):
    opened = []

    monkeypatch.setattr(l4.os.path, "exists", lambda path: False)
    monkeypatch.setattr(l4.os, "open", lambda *args, **kwargs: opened.append(args))

    assert l4.kvm_available() is False
    assert opened == []


def test_kvm_api_version_returns_negative_when_device_is_absent(monkeypatch):
    opened = []

    monkeypatch.setattr(l4.os.path, "exists", lambda path: False)
    monkeypatch.setattr(l4.os, "open", lambda *args, **kwargs: opened.append(args))

    assert l4.kvm_api_version() == -1
    assert opened == []


def test_kvm_available_uses_mocked_device_boundary(monkeypatch):
    calls = []
    monkeypatch.setattr(l4.os.path, "exists", lambda path: path == "/dev/kvm")
    monkeypatch.setattr(l4.os, "open", lambda path, flags: calls.append(("open", path, flags)) or 41)
    monkeypatch.setattr(l4.fcntl, "ioctl", lambda fd, request, arg: calls.append(("ioctl", fd, request)) or 12)
    monkeypatch.setattr(l4.os, "close", lambda fd: calls.append(("close", fd)))

    assert l4.kvm_available() is True
    assert calls == [
        ("open", "/dev/kvm", l4.os.O_RDWR),
        ("ioctl", 41, l4.KVM_GET_API_VERSION_N),
        ("close", 41),
    ]


def test_kvm_api_version_closes_mocked_device(monkeypatch):
    calls = []
    monkeypatch.setattr(l4.os.path, "exists", lambda path: True)
    monkeypatch.setattr(l4.os, "open", lambda path, flags: 42)
    monkeypatch.setattr(l4.fcntl, "ioctl", lambda fd, request, arg: 12)
    monkeypatch.setattr(l4.os, "close", lambda fd: calls.append(fd))

    assert l4.kvm_api_version() == 12
    assert calls == [42]


def test_kvm_status_is_fully_mocked(monkeypatch):
    monkeypatch.setattr(l4.os.path, "exists", lambda path: True)
    monkeypatch.setattr(l4.os, "open", lambda path, flags: 43)
    monkeypatch.setattr(l4.fcntl, "ioctl", lambda fd, request, arg: 12)
    monkeypatch.setattr(l4.os, "close", lambda fd: None)

    assert l4.kvm_status() == {
        "kvm_available": True,
        "api_version": 12,
        "dev_kvm_exists": True,
    }


def test_kvm_runner_setup_fails_without_opening_real_device(monkeypatch):
    attempted = []

    def deny_open(path, flags):
        attempted.append((path, flags))
        raise OSError(errno.ENOENT, "mock device unavailable")

    monkeypatch.setattr(l4.os, "open", deny_open)
    runner = l4.KVMRunner()

    assert runner.setup() is False
    assert attempted == [("/dev/kvm", l4.os.O_RDWR)]
    assert runner.kvm_fd == -1
    runner.cleanup()
