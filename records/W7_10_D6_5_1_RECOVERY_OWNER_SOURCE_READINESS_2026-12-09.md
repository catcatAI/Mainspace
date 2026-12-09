# W7.10-D6.5.1 Account Recovery Owner and Routes — Source Readiness

- Date: 2026-12-09
- Status: SOURCE REVIEW COMPLETE; D6.5.1 IMPLEMENTATION ALLOWLIST FROZEN
- Contract: docs/LOCAL_ACCOUNT_RECOVERY_AND_LEGACY_IMPORT_CONTRACT.md
- D6.5.0 contract review: records/W7_10_D6_5_0_RECOVERY_LEGACY_CONTRACT_REVIEW_2026-12-09.md

## 1. Exact source findings

### runtime/local_identity.py
- STORE_SCHEMA is mainspace.local-account/1. _AtomicAccountStore._validate_record enforces one exact v1 field set; unknown/additional fields fail closed.
- _AtomicAccountStore exposes load() and publish_first() only. publish_first uses no-replace hard-link publication and read-back. There is no atomic update/replace/CAS method.
- LocalAccountOwner owns an in-process RLock, password scrypt verifier and process-local login throttle. It exposes initialized(), register() and verify_password(); no recovery enrollment, verifier, password reset or record update.
- AuthenticatedSession binds LocalAccountRef including account generation, UserProfileRef and PersonalPairRef. UserProfileOwner compares all current references with the session, so incrementing account generation invalidates old sessions even before explicit revocation.
- AuthSessionOwner.revoke_all() clears all in-memory sessions. No session survives process restart.

### ui/server.py
- Public bootstrap/register/login routes are already separated from private routes.
- Bootstrap CSRF is process-rotated and POST requires exact Host/Origin plus X-Mainspace-Bootstrap-CSRF.
- Private mutations require authenticated session plus session-bound CSRF and Origin.
- _close_active_host() saves a session-lock checkpoint before closing the Host; on failure it returns false and retains fail-closed state.
- A recovery reset must validate/prepare the recovery operation before closing the Host, then close the Host before account commit. After a committed or uncertain account update, revoke all sessions, clear active-session/CSRF/provider-owner state and clear the presented session cookie. If Host close fails, do not commit the password reset.
- Existing _handle_exception() maps authentication and validation failures to generic codes. New recovery errors must not expose whether recovery is enabled or whether a supplied code matched.

### ui/index.html
- D6.4 has login form and Settings panel; no recovery entry, enrollment, one-time code display or reset UI exists.
- The current UI does not persist passwords/tokens. Recovery UI must follow the same rule; only the one-time code may appear transiently in the DOM after authenticated enrollment.
- Registration is already complete for existing installations; those accounts must enroll recovery only after login and current-password reauthentication.

### Tests
- tests/test_local_identity.py covers v1 registration, password validation, login throttle, session expiry/revocation, restart and corrupt-schema rejection.
- tests/test_demo_server.py covers bootstrap CSRF, login/logout, cookie, private route gates and locked restart. It has a reusable authenticated server fixture.
- Add fault injection for account update publication stages and HTTP tests for recovery enrollment/reset, generic failures, Host/Origin/bootstrap CSRF, cookie clearing, session revocation and host-cleanup failure.

## 2. Frozen D6.5.1 implementation allowlist

Allowed files:
- runtime/local_identity.py
- ui/server.py
- ui/index.html
- tests/test_local_identity.py
- tests/test_demo_server.py
- docs/LOCAL_ACCOUNT_RECOVERY_AND_LEGACY_IMPORT_CONTRACT.md
- docs/LOCAL_ACCOUNT_AUTHENTICATION_AND_PROVIDER_CREDENTIAL_ARCHITECTURE.md
- this source-readiness record
- records/W7_10_D6_5_1_IMPLEMENTATION_ALLOWLIST_2026-12-09.md
- new D6.5.1 implementation/acceptance record
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- PROJECT_STATUS.md
- docs/README.md, records/README.md, ui/README.md

Allowed behavior:
1. Support exact v1 read and v2 read/write. New registration emits v2 with recovery disabled.
2. Add bounded canonical atomic account-record update with expected record revision and account generation checks; same-directory private temp, fsync, atomic replace, parent fsync, exact read-back and explicit uncertain-commit handling.
3. Add authenticated recovery enrollment/rotation requiring current password; generate 256-bit code; store only independent salted/versioned scrypt verifier; return plaintext only once.
4. Add a prepared recovery-reset transaction: validate code and prepare new password verifier before Host teardown; commit only after successful Host close; single-use code consumption, account generation increment, recovery generation increment and session revocation.
5. Add POST /api/auth/recovery/enroll (private session + session CSRF + current password) and POST /api/auth/recovery/reset (public bootstrap CSRF + exact Host/Origin + bounded exact fields). Recovery reset creates no session.
6. Add Settings enrollment/one-time display/acknowledgement UI and login-page recovery reset UI. Clear password and recovery inputs immediately after submission; never persist them.
7. Add focused owner, failure-injection and HTTP tests.

## 3. Explicit exclusions

- No legacy workspace import in D6.5.1; that is D6.5.2.
- No browser driver installation or claim of real-browser E2E; that is D6.5.3 and currently blocked.
- No OS SecretStore changes, live keyring mutation, provider invocation, password-derived vault encryption, OS credential reset/recovery, account deletion/export, multi-user OS isolation, cloud/LAN/SSO, package/system installation, hardware/kernel/driver/VM, commit/push.
- Do not alter account/profile/PersonalAI/PersonalPair IDs during recovery.
- Do not disclose recovery-enabled state or recovery-code correctness through public errors.

## 4. Acceptance gates

- v1 account reads and logs in; migration occurs only on explicit enrollment and preserves all identity IDs/generations.
- v2 strict schema validates enabled/disabled recovery state and rejects malformed/unknown fields.
- Enrollment requires valid current password and session; verifier only at rest; code shown once; rotation invalidates prior code.
- Recovery reset generic-fails on invalid/disabled/expired/malformed inputs; valid code works exactly once; old password/code fail; new password succeeds.
- Password reset increments account generation, consumes recovery verifier, revokes all sessions and clears active Host/cookie state. Profile/pair IDs remain unchanged.
- Fault injection around temp write, file fsync, replace, parent fsync and read-back never publishes a partial record or silently double-consumes a code.
- Host cleanup failure prevents account reset commit.
- No recovery operation reads/writes OS provider secrets or calls an external service.
- Exact selected tests, py_compile and git diff --check pass. Real-browser E2E remains D6.5.3.


## 2026-12-09 revision — installation-wide process ownership

Follow-up source review found the server's single-threaded guarantee is per process only; account CAS and AuthSessionOwner are process-local. Decision: enforce one server owner per canonical state root using a standard-library OS advisory lock. Exact design, lifecycle ordering, exclusions and test matrix are in `docs/D6_5_1_INSTALLATION_INSTANCE_LOCK_DECISION.md`. The D6.5.1 allowlist is additively revised to permit only `ui/server.py`, `tests/test_demo_server.py` and the associated planning/evidence docs already listed. No new runtime module or dependency. Implementation and platform verification remain pending.
