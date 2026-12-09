import json

import pytest

from runtime.provider_connections import ProviderConnectionError, ProviderConnectionOwner
from runtime.secret_store import SecretStore


class FakeKeyring:
    priority = 1

    def __init__(self):
        self.values = {}
        self.fail_delete = False

    def get_password(self, service, username):
        return self.values.get((service, username))

    def set_password(self, service, username, password):
        self.values[(service, username)] = password

    def delete_password(self, service, username):
        if self.fail_delete:
            raise RuntimeError("injected delete failure")
        self.values.pop((service, username), None)


def make_owner(tmp_path, profile_id="profile_alpha", generation=1, backend=None):
    profile_root = tmp_path / "profiles" / profile_id / str(generation)
    profile_root.mkdir(parents=True, mode=0o700, exist_ok=True)
    return ProviderConnectionOwner(tmp_path, profile_id, generation,
                                   SecretStore(backend=backend or FakeKeyring()))


def test_provider_credential_is_write_only_and_metadata_never_contains_secret(tmp_path):
    backend = FakeKeyring()
    owner = make_owner(tmp_path, backend=backend)
    secret = "provider-key-value-that-must-not-escape"
    result = owner.set_credential("google", secret)
    assert "credential_present" in str(result)
    assert secret not in json.dumps(result)
    metadata = owner.path.read_text(encoding="utf-8")
    assert secret not in metadata
    assert owner.list_status()["providers"][0]["credential_present"] is True


def test_replace_advances_generation_and_cleans_old_secret(tmp_path):
    backend = FakeKeyring()
    owner = make_owner(tmp_path, backend=backend)
    owner.set_credential("openai", "first-key")
    assert len(backend.values) == 1
    owner.set_credential("openai", "second-key")
    assert len(backend.values) == 1
    row = next(x for x in owner.list_status()["providers"] if x["provider_id"] == "openai")
    assert row["credential_generation"] == 2
    assert "second-key" not in owner.path.read_text(encoding="utf-8")


def test_delete_removes_metadata_reference_before_secret_cleanup(tmp_path):
    backend = FakeKeyring()
    owner = make_owner(tmp_path, backend=backend)
    owner.set_credential("anthropic", "anthropic-key")
    owner.delete_credential("anthropic")
    row = next(x for x in owner.list_status()["providers"] if x["provider_id"] == "anthropic")
    assert row["credential_present"] is False
    assert backend.values == {}


def test_profiles_have_separate_metadata_and_secret_namespaces(tmp_path):
    backend = FakeKeyring()
    alpha = make_owner(tmp_path, "profile_alpha", backend=backend)
    beta = make_owner(tmp_path, "profile_beta", backend=backend)
    alpha.set_credential("google", "alpha-secret")
    assert alpha.list_status()["providers"][0]["credential_present"] is True
    assert beta.list_status()["providers"][0]["credential_present"] is False
    assert not beta.path.exists()
    with pytest.raises(Exception):
        SecretStore(backend=backend)._resolve_for_provider_execution(
            "profile_beta", 1, "google", "missing-secret-ref"
        )


def test_old_secret_cleanup_failure_is_recorded_as_orphan_without_reverting_new_key(tmp_path):
    backend = FakeKeyring()
    owner = make_owner(tmp_path, backend=backend)
    owner.set_credential("google", "first-secret")
    backend.fail_delete = True
    owner.set_credential("google", "second-secret")
    assert owner.list_status()["cleanup_pending"] is True
    assert "second-secret" not in owner.path.read_text(encoding="utf-8")
    backend.fail_delete = False
    owner.cleanup_orphans()
    assert owner.list_status()["cleanup_pending"] is False


def test_metadata_owner_mismatch_fails_closed(tmp_path):
    alpha = make_owner(tmp_path, "profile_alpha")
    alpha.set_credential("google", "not-persisted-in-file")
    beta_root = tmp_path / "profiles" / "profile_beta" / "1"
    beta_root.mkdir(parents=True, mode=0o700)
    beta_provider = beta_root / "providers"
    beta_provider.mkdir(mode=0o700)
    (beta_provider / "connections.json").write_bytes(alpha.path.read_bytes())
    (beta_provider / "connections.json").chmod(0o600)
    with pytest.raises(ProviderConnectionError):
        ProviderConnectionOwner(tmp_path, "profile_beta", 1, SecretStore(backend=FakeKeyring()))


def test_ambiguous_vault_write_failure_keeps_only_opaque_pending_reference(tmp_path):
    class FailingVault(FakeKeyring):
        def set_password(self, service, username, password):
            raise RuntimeError("vault write failed")
    owner = make_owner(tmp_path, backend=FailingVault())
    with pytest.raises(Exception):
        owner.set_credential("google", "never-write-this-to-metadata")
    metadata = owner.path.read_text(encoding="utf-8")
    assert "never-write-this-to-metadata" not in metadata
    assert owner.list_status()["cleanup_pending"] is True
    assert "secret_ref" in metadata
