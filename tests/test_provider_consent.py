import pytest

from runtime.provider_consent import (
    ConsentError, ConsentExpiredError, ConsentNotFoundError, ConsentRequiredError,
    ConsentRevokedError, ConsentValidationError, ProviderConsentOwner,
)

PROFILE_ID = "profile_consent_test"
PROFILE_GENERATION = 1
NOW0 = 1_700_000_000_000_000_000


class FakeClock:
    def __init__(self, now=NOW0):
        self.now = now

    def __call__(self):
        return self.now


def make_owner(tmp_path, clock=None):
    profile_root = tmp_path / "state" / "profiles" / PROFILE_ID / str(PROFILE_GENERATION)
    profile_root.mkdir(parents=True, mode=0o700)
    return ProviderConsentOwner(
        tmp_path / "state", PROFILE_ID, PROFILE_GENERATION,
        wall_clock_ns=clock or FakeClock(),
    )


def grant(owner, **overrides):
    args = {
        "provider_id": "openai",
        "purpose": "summarize my file",
        "data_scopes": ["workspace.read"],
        "expires_in_seconds": 3600,
    }
    args.update(overrides)
    return owner.grant(**args)


def test_grant_list_authorize_and_persistence(tmp_path):
    clock = FakeClock()
    owner = make_owner(tmp_path, clock)
    receipt = grant(owner)
    assert receipt["status"] == "active"
    assert receipt["provider_id"] == "openai"
    assert receipt["data_scopes"] == ["workspace.read"]
    assert receipt["expires_at_unix_ns"] == NOW0 + 3600 * 1_000_000_000
    assert receipt["revoked_at_unix_ns"] is None
    listed = owner.list_receipts()
    assert [r["receipt_id"] for r in listed] == [receipt["receipt_id"]]
    authorized = owner.authorize("openai", "summarize my file", {"workspace.read"})
    assert authorized["receipt_id"] == receipt["receipt_id"]
    # Persistence: a fresh owner over the same directory loads the receipt.
    reopened = ProviderConsentOwner(
        tmp_path / "state", PROFILE_ID, PROFILE_GENERATION, wall_clock_ns=FakeClock()
    )
    assert reopened.list_receipts()[0]["receipt_id"] == receipt["receipt_id"]


def test_authorize_denies_wrong_provider_purpose_and_scope(tmp_path):
    owner = make_owner(tmp_path)
    grant(owner)
    with pytest.raises(ConsentRequiredError):
        owner.authorize("anthropic", "summarize my file", {"workspace.read"})
    with pytest.raises(ConsentRequiredError):
        owner.authorize("openai", "a different purpose", {"workspace.read"})
    with pytest.raises(ConsentRequiredError):
        owner.authorize("openai", "summarize my file", {"workspace.write"})
    # A superset grant satisfies a narrower requirement.
    other = grant(owner, purpose="second", data_scopes=["workspace.write", "workspace.read"])
    assert owner.authorize("openai", "second", {"workspace.read"})["receipt_id"] == other["receipt_id"]


def test_revoked_consent_denied_and_revoke_is_idempotent(tmp_path):
    clock = FakeClock()
    owner = make_owner(tmp_path, clock)
    receipt = grant(owner)
    clock.now += 60 * 1_000_000_000
    revoked = owner.revoke(receipt["receipt_id"])
    assert revoked["status"] == "revoked"
    assert revoked["revoked_at_unix_ns"] == NOW0 + 60 * 1_000_000_000
    again = owner.revoke(receipt["receipt_id"])
    assert again["revoked_at_unix_ns"] == revoked["revoked_at_unix_ns"]
    with pytest.raises(ConsentRevokedError):
        owner.authorize("openai", "summarize my file", {"workspace.read"})
    with pytest.raises(ConsentRevokedError):
        owner.authorize(
            "openai", "summarize my file", {"workspace.read"},
            receipt_id=receipt["receipt_id"],
        )


def test_expired_consent_denied(tmp_path):
    clock = FakeClock()
    owner = make_owner(tmp_path, clock)
    receipt = grant(owner, expires_in_seconds=60)
    clock.now += 61 * 1_000_000_000
    assert owner.list_receipts()[0]["status"] == "expired"
    with pytest.raises(ConsentExpiredError):
        owner.authorize("openai", "summarize my file", {"workspace.read"})
    with pytest.raises(ConsentExpiredError):
        owner.authorize(
            "openai", "summarize my file", {"workspace.read"},
            receipt_id=receipt["receipt_id"],
        )


def test_unknown_receipt_revoke_and_authorize(tmp_path):
    owner = make_owner(tmp_path)
    with pytest.raises(ConsentNotFoundError):
        owner.revoke("consent-" + "0" * 32)
    with pytest.raises(ConsentRequiredError):
        owner.authorize(
            "openai", "summarize my file", {"workspace.read"},
            receipt_id="consent-" + "0" * 32,
        )


def test_grant_validation_bounds(tmp_path):
    owner = make_owner(tmp_path)
    bad_calls = [
        {"provider_id": "unknown"},
        {"purpose": ""},
        {"purpose": "  padded  "},
        {"purpose": "x" * 129},
        {"data_scopes": []},
        {"data_scopes": ["workspace.admin"]},
        {"data_scopes": "workspace.read"},
        {"expires_in_seconds": 0},
        {"expires_in_seconds": -5},
        {"expires_in_seconds": 30 * 24 * 3600 + 1},
        {"expires_in_seconds": True},
        {"expires_in_seconds": "3600"},
    ]
    for overrides in bad_calls:
        with pytest.raises(ConsentValidationError):
            grant(owner, **overrides)
    assert owner.list_receipts() == []


def test_receipt_capacity_fail_closed(tmp_path):
    owner = make_owner(tmp_path)
    ids = [grant(owner, purpose=f"purpose {i}")["receipt_id"] for i in range(64)]
    with pytest.raises(ConsentValidationError):
        grant(owner, purpose="one too many")
    owner.revoke(ids[0])
    # Revoked receipts still occupy capacity; freeing requires a new profile
    # lifecycle, so a further grant is still refused rather than evicting.
    with pytest.raises(ConsentValidationError):
        grant(owner, purpose="still full")


def test_corrupt_and_oversized_metadata_fail_closed(tmp_path):
    owner = make_owner(tmp_path)
    grant(owner)
    path = tmp_path / "state" / "profiles" / PROFILE_ID / str(PROFILE_GENERATION) / "providers" / "consents.json"
    path.write_text("not json", encoding="utf-8")
    path.chmod(0o600)
    with pytest.raises(ConsentError):
        ProviderConsentOwner(tmp_path / "state", PROFILE_ID, PROFILE_GENERATION)
    path.write_bytes(b"x" * (64 * 1024 + 1))
    path.chmod(0o600)
    with pytest.raises(ConsentError):
        ProviderConsentOwner(tmp_path / "state", PROFILE_ID, PROFILE_GENERATION)


def test_profile_generation_mismatch_on_reopen_rejected(tmp_path):
    owner = make_owner(tmp_path)
    grant(owner)
    other_root = tmp_path / "state" / "profiles" / PROFILE_ID / "2"
    other_root.mkdir(parents=True, mode=0o700)
    # Point a generation-2 owner at generation-1 metadata via symlink-free copy.
    import shutil
    src = tmp_path / "state" / "profiles" / PROFILE_ID / "1" / "providers"
    dst = other_root / "providers"
    shutil.copytree(src, dst)
    with pytest.raises(ConsentError):
        ProviderConsentOwner(tmp_path / "state", PROFILE_ID, 2)
