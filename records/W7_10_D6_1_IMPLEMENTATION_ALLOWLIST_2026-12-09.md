# W7.10-D6.1 Implementation Allowlist

- Status: FROZEN BEFORE RUNTIME CHANGES
- Scope: local one-account registration, durable profile/pair identity, password verification, in-memory revocable authenticated sessions, restart lock, and atomic first-run publication.
- Explicitly deferred: HTTP routes/cookies/CSRF integration (D6.2), Workspace/App/Checkpoint owner rebinding (D6.2), provider credentials/SecretStore (D6.3), login/register/settings UI (D6.4), recovery-code/password-reset UX and browser/security E2E (D6.5).
- No changes to existing runtime/session.py; it remains the resource-session manager.
- No keyring access, package installation, network exposure, cloud, hardware, OS credential store, or external AI calls.

## Exact allowlist

1. runtime/local_identity.py — local account/profile/pair record, secure atomic store, scrypt password verifier, account/profile/session owners.
2. tests/test_local_identity.py — focused owner, persistence, validation, idempotency, revocation and failure tests.
3. docs/LOCAL_ACCOUNT_AUTHENTICATION_AND_PROVIDER_CREDENTIAL_ARCHITECTURE.md — clarify D6.1 recovery boundary and owner contracts.
4. records/W7_10_D6_1_LOCAL_ACCOUNT_PROFILE_AND_AUTH_SESSION_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md — implementation evidence and phase closure.
5. plans/MAINSPACE_MASTER_EXECUTION_PLAN.md — phase status and exactly one next candidate.
6. PROJECT_STATUS.md — status snapshot and next candidate.
7. docs/README.md, records/README.md — indexes only.

## Acceptance

- One account per installation; registration only on empty store.
- Atomic, private, bounded, schema-validated persistence; reject symlink/non-regular/foreign-owner/over-permissive store objects.
- Registration is idempotent for the same operation ID and cannot create duplicate profile/pair identities.
- Passwords are never persisted; versioned scrypt verifier with per-account random salt and constant-time compare.
- Login failures reveal no account-existence distinction; bounded in-process throttling.
- Auth tokens are high-entropy opaque values; only SHA-256 verifier stored in memory; bind to profile and pair generations; expiry and revoke supported.
- Restart has no valid prior session; lock/logout revoke tokens.
- SessionManager remains untouched and is not treated as authentication.
- No HTTP/UI wiring in this slice.
