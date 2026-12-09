import sys

import pytest

from runtime.secret_store import SecretStore, SecretStoreOperationError, SecretStoreUnavailable


class FakeKeyring:
    priority = 1

    def __init__(self):
        self.values = {}

    def get_password(self, service, username):
        return self.values.get((service, username))

    def set_password(self, service, username, password):
        self.values[(service, username)] = password

    def delete_password(self, service, username):
        self.values.pop((service, username), None)


def test_secret_store_put_resolve_delete_uses_profile_scoped_opaque_account():
    backend = FakeKeyring()
    store = SecretStore(backend=backend)
    store.put("profile_alpha", 1, "google", "opaque-secret-ref", "never-echo-this")
    assert store._resolve_for_provider_execution(
        "profile_alpha", 1, "google", "opaque-secret-ref"
    ) == "never-echo-this"
    with pytest.raises(SecretStoreOperationError):
        store._resolve_for_provider_execution(
            "profile_beta", 1, "google", "opaque-secret-ref"
        )
    store.delete("profile_alpha", 1, "google", "opaque-secret-ref")
    assert backend.values == {}


def test_secret_store_rejects_bad_profile_provider_and_secret_ref():
    store = SecretStore(backend=FakeKeyring())
    with pytest.raises(SecretStoreOperationError):
        store.put("../profile", 1, "google", "ref", "secret")
    with pytest.raises(SecretStoreOperationError):
        store.put("profile_alpha", 1, "unknown", "ref", "secret")
    with pytest.raises(SecretStoreOperationError):
        store.put("profile_alpha", 1, "google", "", "secret")


def test_unavailable_platform_backend_fails_closed_without_default_or_file_fallback(monkeypatch):
    monkeypatch.setattr(sys, "platform", "freebsd")
    store = SecretStore()
    assert store.available is False
    assert store.status()["backend"] == "unavailable" and store.status()["backend_available"] is False
    with pytest.raises(SecretStoreUnavailable):
        store.put("profile_alpha", 1, "google", "ref", "secret")


def test_explicit_linux_backend_ignores_global_keyring_backend_override(monkeypatch):
    import types
    import runtime.secret_store as module

    root = types.ModuleType("keyring")
    root.__path__ = []
    backends = types.ModuleType("keyring.backends")
    backends.__path__ = []
    selected = types.ModuleType("keyring.backends.SecretService")
    selected.Keyring = FakeKeyring
    monkeypatch.setitem(sys.modules, "keyring", root)
    monkeypatch.setitem(sys.modules, "keyring.backends", backends)
    monkeypatch.setitem(sys.modules, "keyring.backends.SecretService", selected)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("PYTHON_KEYRING_BACKEND", "keyring.backends.null.Keyring")
    name, backend = module._build_explicit_os_backend()
    assert name == "freedesktop-secret-service"
    assert isinstance(backend, FakeKeyring)


def test_explicit_macos_and_windows_backend_class_paths(monkeypatch):
    import types
    import runtime.secret_store as module

    root = types.ModuleType("keyring")
    root.__path__ = []
    backends = types.ModuleType("keyring.backends")
    backends.__path__ = []
    mac = types.ModuleType("keyring.backends.macOS")
    mac.Keyring = FakeKeyring
    windows = types.ModuleType("keyring.backends.Windows")
    windows.WinVaultKeyring = FakeKeyring
    monkeypatch.setitem(sys.modules, "keyring", root)
    monkeypatch.setitem(sys.modules, "keyring.backends", backends)
    monkeypatch.setitem(sys.modules, "keyring.backends.macOS", mac)
    monkeypatch.setitem(sys.modules, "keyring.backends.Windows", windows)
    monkeypatch.setattr(sys, "platform", "darwin")
    assert module._build_explicit_os_backend()[0] == "macos-keychain"
    monkeypatch.setattr(sys, "platform", "win32")
    assert module._build_explicit_os_backend()[0] == "windows-credential-locker"


def test_keyring_backend_property_environment_override_fails_closed(monkeypatch):
    monkeypatch.setenv("KEYRING_PROPERTY_APPID", "untrusted-application-id")
    store = SecretStore()
    assert store.available is False
    assert store.status()["backend"] == "unavailable"


def test_macos_custom_keychain_path_override_fails_closed(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("KEYCHAIN_PATH", "/tmp/untrusted-keychain")
    store = SecretStore()
    assert store.available is False


def test_status_live_roundtrip_verified_only_for_secret_service_backend():
    injected = SecretStore(backend=FakeKeyring())
    assert injected.status()["backend_available"] is True
    assert injected.status()["live_roundtrip_verified"] is False
    verified = SecretStore(
        backend=FakeKeyring(), backend_name="freedesktop-secret-service"
    )
    assert verified.status()["live_roundtrip_verified"] is True
    assert verified.status()["backend"] == "freedesktop-secret-service"
