# W7.10-D6.5.0 Recovery and Legacy Import Contract Review

- Date: 2026-12-09
- Status: **CONTRACT REVIEWED AND ACCEPTED — DOCS ONLY**
- Contract: docs/LOCAL_ACCOUNT_RECOVERY_AND_LEGACY_IMPORT_CONTRACT.md
- Source readiness: records/W7_10_D6_5_RECOVERY_LEGACY_BROWSER_SOURCE_READINESS_2026-12-09.md
- Frozen allowlist: records/W7_10_D6_5_IMPLEMENTATION_ALLOWLIST_2026-12-09.md

## 1. Decisions accepted

1. Offline recovery is a 256-bit one-time recovery code. Store only a versioned, independently salted verifier; show plaintext only in an explicit one-time authenticated enrollment response.
2. Enrollment/rotation requires a valid session plus current-password reauthentication. A successful password reset consumes the recovery code in the same atomic account-record update, increments account generation and revokes all sessions. Profile/PersonalAI/PersonalPair identities remain stable.
3. New registrations use account schema v2 with recovery disabled until explicit enrollment. Existing v1 accounts remain readable and login-capable; v1→v2 migration occurs only during explicit recovery enrollment and preserves all canonical IDs/generations.
4. Recovery restores only Mainspace local login. It does not recover OS credentials, provider keys, OS login or same-UID process isolation.
5. Legacy import is an explicit authenticated copy-only workspace import. Original anonymous workspace and checkpoints remain untouched. Old checkpoints are not imported into the new profile.
6. Import uses bounded preview, manifest digest, unique import ID, private same-filesystem staging, byte hashing, atomic directory publication and read-back receipt. Source mutation, unsupported entries, collision, limit overflow, stale profile or uncertain publication fail closed.
7. Limits are aligned to existing DemoWorkspace behavior: 4096 total entries, 1024 per directory, 64 path components, 64 MiB aggregate and 1 MiB per file. A source review initially considered 16 MiB per file, but this exceeds the current DemoWorkspace default read/write limit; it was reduced to 1 MiB so imported files remain usable.
8. D6.5.3 real-browser E2E remains blocked until a supported browser automation path is available and separately approved. Firefox installation alone is not browser automation evidence.

## 2. Dependency and owner review

- Account schema migration/update belongs only to LocalAccountOwner; HTTP handlers must not write account JSON directly.
- Session invalidation belongs to AuthSessionOwner; password reset increments account generation and revokes all sessions.
- Profile/pair IDs are preserved; recovery does not mint a new PersonalAI or PersonalPair.
- Legacy source traversal/copy belongs to a dedicated LegacyWorkspaceImportOwner; destination writes must bind to exact profile generation and use existing DemoWorkspace confinement semantics.
- Legacy checkpoint owner binding prevents treating old checkpoint metadata as valid new-profile state.
- No new external dependency is selected.

## 3. Required future allowlists

- D6.5.1: runtime/local_identity.py, ui/server.py, ui/index.html, tests/test_local_identity.py, tests/test_demo_server.py and exact records. Add account schema v2, safe atomic update/CAS, recovery enrollment and reset routes/UI, fault-injection tests.
- D6.5.2: dedicated legacy import owner, ui/server.py, ui/index.html, focused import/server tests and exact records. Implement read-only preview and staged copy-only import; no source mutation.
- D6.5.3: supported browser test harness only after browser driver availability, dependency plan and authorization are resolved. No driver installation under current allowlist.

## 4. Acceptance

The contract identifies canonical owners, versioned schema, recovery-code lifecycle, account/session generation changes, atomic publication, legacy source preservation, bounded resource limits, failure/retry/cancel semantics, checkpoint disposition and future acceptance matrices. No runtime changes were made in D6.5.0. The exact next implementation scope remains D6.5.1 only after a separate source review and frozen allowlist.
