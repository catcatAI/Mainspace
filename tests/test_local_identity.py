import json
import stat
import pytest
from runtime.local_identity import (
    AuthSessionOwner, LocalAccountOwner, LocalIdentityAlreadyInitialized,
    LocalIdentityAuthenticationError, LocalIdentityConflictError, LocalIdentityRateLimited,
    LocalIdentityStoreError, LocalIdentityValidationError, UserProfileOwner,
)
PASSWORD = "correct horse battery staple"

class FakeClock:
    def __init__(self): self.value = 100.0
    def __call__(self): return self.value
    def advance(self, seconds): self.value += seconds

def make_owner(tmp_path):
    return LocalAccountOwner(tmp_path / "identity" / "account.json")

def test_registration_commits_account_profile_and_one_personal_pair_atomically(tmp_path):
    owner = make_owner(tmp_path)
    snapshot = owner.register("Local User", PASSWORD, operation_id="first-install")
    assert owner.initialized()
    assert snapshot.account.generation == snapshot.profile.generation == snapshot.pair.generation == 1
    assert snapshot.pair.profile == snapshot.profile
    record = json.loads((tmp_path / "identity" / "account.json").read_text())
    assert "password" not in record and PASSWORD not in json.dumps(record)
    assert stat.S_IMODE((tmp_path / "identity" / "account.json").stat().st_mode) == 0o600

def test_registration_same_operation_is_idempotent_and_does_not_duplicate_pair(tmp_path):
    owner = make_owner(tmp_path)
    first = owner.register("Local User", PASSWORD, operation_id="operation-1")
    assert owner.register("Local User", PASSWORD, operation_id="operation-1") == first
    with pytest.raises(LocalIdentityAlreadyInitialized):
        owner.register("Other", PASSWORD, operation_id="operation-2")

def test_different_operation_cannot_claim_existing_account(tmp_path):
    owner = make_owner(tmp_path)
    owner.register("Local User", PASSWORD, operation_id="operation-1")
    with pytest.raises(LocalIdentityAlreadyInitialized):
        owner.register("Local User", PASSWORD, operation_id="operation-2")

def test_password_validation_and_wrong_password(tmp_path):
    owner = make_owner(tmp_path)
    with pytest.raises(LocalIdentityValidationError):
        owner.register("User", "short", operation_id="op")
    owner.register("User", PASSWORD, operation_id="op")
    with pytest.raises(LocalIdentityAuthenticationError):
        owner.verify_password("incorrect horse battery staple")
    assert owner.verify_password(PASSWORD).profile.profile_id

def test_login_session_is_opaque_bound_and_logout_revokes(tmp_path):
    owner = make_owner(tmp_path)
    owner.register("User", PASSWORD, operation_id="op")
    sessions = AuthSessionOwner(owner, session_ttl_seconds=60)
    login = sessions.login(PASSWORD)
    assert len(login.token) >= 40 and login.token not in login.session.session_id
    assert sessions.authenticate(login.token) == login.session
    assert UserProfileOwner(owner).resolve_authenticated(login.token, sessions).profile == login.session.profile
    assert sessions.logout(login.token) is True
    with pytest.raises(LocalIdentityAuthenticationError): sessions.authenticate(login.token)

def test_lock_revokes_all_sessions_and_expiry_is_enforced(tmp_path):
    owner = make_owner(tmp_path)
    owner.register("User", PASSWORD, operation_id="op")
    clock = FakeClock()
    sessions = AuthSessionOwner(owner, session_ttl_seconds=60, monotonic=clock)
    first, second = sessions.login(PASSWORD), sessions.login(PASSWORD)
    assert sessions.active_count() == 2
    assert sessions.lock() == 2
    with pytest.raises(LocalIdentityAuthenticationError): sessions.authenticate(first.token)
    clock.advance(61)
    with pytest.raises(LocalIdentityAuthenticationError): sessions.authenticate(second.token)

def test_restart_does_not_restore_old_sessions(tmp_path):
    path = tmp_path / "identity" / "account.json"
    first_owner = LocalAccountOwner(path)
    first_owner.register("User", PASSWORD, operation_id="op")
    token = AuthSessionOwner(first_owner).login(PASSWORD).token
    second_sessions = AuthSessionOwner(LocalAccountOwner(path))
    with pytest.raises(LocalIdentityAuthenticationError): second_sessions.authenticate(token)
    assert second_sessions.login(PASSWORD).session.profile == first_owner.verify_password(PASSWORD).profile

def test_login_throttle_is_bounded_and_resets_after_success(tmp_path):
    owner = make_owner(tmp_path)
    owner.register("User", PASSWORD, operation_id="op")
    clock = FakeClock()
    owner._monotonic = clock
    for _ in range(5):
        with pytest.raises(LocalIdentityAuthenticationError): owner.verify_password("wrong password value")
    with pytest.raises(LocalIdentityRateLimited): owner.verify_password(PASSWORD)
    clock.advance(31)
    assert owner.verify_password(PASSWORD).profile.profile_id

def test_symlink_account_record_is_rejected(tmp_path):
    root = tmp_path / "identity"
    root.mkdir(mode=0o700)
    outside = tmp_path / "outside.json"
    outside.write_text("{}")
    (root / "account.json").symlink_to(outside)
    with pytest.raises(LocalIdentityStoreError): LocalAccountOwner(root / "account.json").initialized()

def test_permissive_store_directory_is_rejected(tmp_path):
    root = tmp_path / "identity"
    root.mkdir(mode=0o755)
    root.chmod(0o755)
    with pytest.raises(LocalIdentityStoreError): LocalAccountOwner(root / "account.json")

def test_corrupt_or_unknown_schema_record_fails_closed(tmp_path):
    owner = make_owner(tmp_path)
    owner.register("User", PASSWORD, operation_id="op")
    path = tmp_path / "identity" / "account.json"
    record = json.loads(path.read_text())
    record["unexpected"] = True
    path.write_text(json.dumps(record))
    path.chmod(0o600)
    with pytest.raises(LocalIdentityStoreError): owner.initialized()

def test_profile_owner_rejects_stale_or_forged_profile_reference(tmp_path):
    owner = make_owner(tmp_path)
    owner.register("User", PASSWORD, operation_id="op")
    sessions = AuthSessionOwner(owner)
    login = sessions.login(PASSWORD)
    profile_owner = UserProfileOwner(owner)
    assert profile_owner.resolve_authenticated(login.token, sessions).profile == login.session.profile
    with pytest.raises(LocalIdentityAuthenticationError):
        profile_owner.resolve_authenticated("forged-token", sessions)

def test_concurrent_first_run_has_one_atomic_winner(tmp_path):
    import threading
    path = tmp_path / "identity" / "account.json"
    owners = [LocalAccountOwner(path), LocalAccountOwner(path)]
    barrier = threading.Barrier(2)
    outcomes = []
    def register(owner, operation):
        barrier.wait()
        try:
            outcomes.append(("ok", owner.register("User", PASSWORD, operation_id=operation)))
        except LocalIdentityAlreadyInitialized:
            outcomes.append(("exists", None))
    workers = [threading.Thread(target=register, args=(owners[i], f"op-{i}")) for i in range(2)]
    for worker in workers: worker.start()
    for worker in workers: worker.join()
    assert sorted(item[0] for item in outcomes) == ["exists", "ok"]
    assert owners[0].initialized() and owners[1].initialized()

def test_session_owner_enforces_bounded_active_session_count(tmp_path):
    owner = make_owner(tmp_path)
    owner.register("User", PASSWORD, operation_id="op")
    sessions = AuthSessionOwner(owner)
    logins = [sessions.login(PASSWORD) for _ in range(8)]
    assert sessions.active_count() == 8
    with pytest.raises(LocalIdentityRateLimited):
        sessions.login(PASSWORD)
    sessions.logout(logins[0].token)
    assert sessions.active_count() == 7
    assert sessions.login(PASSWORD).session.profile == logins[0].session.profile

def test_idempotent_registration_requires_same_display_name(tmp_path):
    owner = make_owner(tmp_path)
    owner.register("Local User", PASSWORD, operation_id="same-op")
    with pytest.raises(LocalIdentityAlreadyInitialized):
        owner.register("Changed Name", PASSWORD, operation_id="same-op")


def test_v1_account_migrates_to_v2_only_when_recovery_is_enrolled(tmp_path):
    path = tmp_path / "identity" / "account.json"
    owner = LocalAccountOwner(path)
    original = owner.register("Legacy User", PASSWORD, operation_id="v1-upgrade")
    record = json.loads(path.read_text())
    for key in ("record_revision", "recovery_generation", "recovery_kdf",
                "recovery_kdf_version", "recovery_salt", "recovery_verifier"):
        record.pop(key)
    record["schema"] = "mainspace.local-account/1"
    path.write_text(json.dumps(record, sort_keys=True))
    path.chmod(0o600)

    legacy_owner = LocalAccountOwner(path)
    assert legacy_owner.recovery_status() == {"enabled": False, "generation": 0}
    assert legacy_owner.verify_password(PASSWORD).profile == original.profile
    assert json.loads(path.read_text())["schema"] == "mainspace.local-account/1"

    enrolled = legacy_owner.enroll_recovery(PASSWORD)
    upgraded = json.loads(path.read_text())
    assert upgraded["schema"] == "mainspace.local-account/2"
    assert upgraded["record_revision"] == 2
    assert upgraded["recovery_kdf"] == "scrypt"
    assert enrolled.snapshot.account == original.account
    assert enrolled.snapshot.profile == original.profile
    assert enrolled.snapshot.pair == original.pair
    assert enrolled.recovery_code.startswith("MSR1-")
    assert enrolled.recovery_code not in path.read_text()
    assert legacy_owner.recovery_status()["enabled"] is True


def test_recovery_enrollment_requires_current_password_and_rotation_invalidates_old_code(tmp_path):
    owner = make_owner(tmp_path)
    owner.register("Recovery User", PASSWORD, operation_id="recovery-enroll")
    before = json.loads((tmp_path / "identity" / "account.json").read_text())
    with pytest.raises(LocalIdentityAuthenticationError):
        owner.enroll_recovery("incorrect current password")
    assert json.loads((tmp_path / "identity" / "account.json").read_text()) == before

    first = owner.enroll_recovery(PASSWORD)
    second = owner.enroll_recovery(PASSWORD)
    assert first.recovery_code != second.recovery_code
    with pytest.raises(LocalIdentityAuthenticationError):
        owner.prepare_recovery_reset(first.recovery_code, "new secure password 1")
    plan = owner.prepare_recovery_reset(second.recovery_code, "new secure password 2")
    owner.commit_recovery_reset(plan)


def test_recovery_reset_is_single_use_rotates_account_generation_and_preserves_profile_pair(tmp_path):
    owner = make_owner(tmp_path)
    original = owner.register("Recovery User", PASSWORD, operation_id="recovery-reset")
    sessions = AuthSessionOwner(owner)
    old_login = sessions.login(PASSWORD)
    enrollment = owner.enroll_recovery(PASSWORD)

    plan = owner.prepare_recovery_reset(enrollment.recovery_code, "new secure password 3")
    updated = owner.commit_recovery_reset(plan)
    sessions.revoke_all()

    assert updated.account.account_id == original.account.account_id
    assert updated.account.generation == original.account.generation + 1
    assert updated.profile == original.profile
    assert updated.pair == original.pair
    assert owner.recovery_status()["enabled"] is False
    with pytest.raises(LocalIdentityAuthenticationError):
        owner.verify_password(PASSWORD)
    assert owner.verify_password("new secure password 3").profile == original.profile
    with pytest.raises(LocalIdentityAuthenticationError):
        owner.prepare_recovery_reset(enrollment.recovery_code, "another secure password 4")
    with pytest.raises(LocalIdentityAuthenticationError):
        sessions.authenticate(old_login.token)
    with pytest.raises(LocalIdentityConflictError):
        owner.commit_recovery_reset(plan)


def test_malformed_recovery_codes_count_toward_rate_limit(tmp_path):
    owner = make_owner(tmp_path)
    owner.register("Recovery User", PASSWORD, operation_id="recovery-malformed-throttle")
    enrollment = owner.enroll_recovery(PASSWORD)
    clock = FakeClock()
    owner._monotonic = clock

    for _ in range(5):
        with pytest.raises(LocalIdentityAuthenticationError):
            owner.prepare_recovery_reset("not-a-valid-recovery-code", "new secure password 6")
    with pytest.raises(LocalIdentityRateLimited):
        owner.prepare_recovery_reset(enrollment.recovery_code, "new secure password 6")

    clock.advance(30)
    plan = owner.prepare_recovery_reset(enrollment.recovery_code, "new secure password 6")
    owner.commit_recovery_reset(plan)


def test_invalid_new_password_attempts_also_count_toward_recovery_throttle(tmp_path):
    owner = make_owner(tmp_path)
    owner.register("Recovery User", PASSWORD, operation_id="recovery-invalid-password-throttle")
    enrollment = owner.enroll_recovery(PASSWORD)
    clock = FakeClock()
    owner._monotonic = clock

    for _ in range(5):
        with pytest.raises(LocalIdentityValidationError):
            owner.prepare_recovery_reset("not-a-valid-recovery-code", "short")
    with pytest.raises(LocalIdentityRateLimited):
        owner.prepare_recovery_reset(enrollment.recovery_code, "new secure password 7")

    clock.advance(30)
    plan = owner.prepare_recovery_reset(enrollment.recovery_code, "new secure password 7")
    owner.commit_recovery_reset(plan)


def test_recovery_reset_plan_rejects_stale_account_revision(tmp_path):
    owner = make_owner(tmp_path)
    owner.register("Recovery User", PASSWORD, operation_id="recovery-cas")
    first = owner.enroll_recovery(PASSWORD)
    plan = owner.prepare_recovery_reset(first.recovery_code, "new secure password 5")
    owner.enroll_recovery(PASSWORD)
    from runtime.local_identity import LocalIdentityConflictError
    with pytest.raises(LocalIdentityConflictError):
        owner.commit_recovery_reset(plan)


def test_recovery_account_update_reports_uncertain_commit_after_directory_fsync_failure(tmp_path, monkeypatch):
    from runtime.local_identity import LocalIdentityCommitUncertainError
    owner = make_owner(tmp_path)
    owner.register("Recovery User", PASSWORD, operation_id="recovery-uncertain")
    original_fsync = __import__("os").fsync
    calls = {"count": 0}

    def fail_directory_fsync(fd):
        calls["count"] += 1
        if calls["count"] == 2:
            raise OSError("injected directory fsync failure")
        return original_fsync(fd)

    monkeypatch.setattr("runtime.local_identity.os.fsync", fail_directory_fsync)
    with pytest.raises(LocalIdentityCommitUncertainError):
        owner.enroll_recovery(PASSWORD)
    assert owner.recovery_status()["enabled"] is True
    assert owner.verify_password(PASSWORD).profile.profile_id
