# W7.10-D6.1 — Local Account, Profile and Authenticated Session

- Status: **ACCEPTED — owner layer only**
- Allowlist: records/W7_10_D6_1_IMPLEMENTATION_ALLOWLIST_2026-12-09.md (frozen before runtime changes)
- Architecture: docs/LOCAL_ACCOUNT_AUTHENTICATION_AND_PROVIDER_CREDENTIAL_ARCHITECTURE.md

## Implemented

- Added runtime/local_identity.py with LocalAccountOwner, UserProfileOwner and AuthSessionOwner.
- One local account per installation. First registration atomically publishes one bounded versioned record containing account/profile/PersonalAI/PersonalPair references and the password verifier. A single immutable publication prevents partially-created identity stages; a crash before publication leaves first-run open, while a crash after publication resumes the same identities.
- Registration is idempotent only for the same operation ID, display name and password; a competing registration cannot overwrite the first account.
- Account store path is traversed with descriptor-relative O_NOFOLLOW directory opens. The final directory must be owned by the current UID and private (0700). Account record must be a regular current-UID file with private permissions and bounded size. Publication uses a same-directory exclusive temporary file, 0600 mode, file fsync, atomic no-overwrite hard-link publication, directory fsync and read-back validation.
- Passwords are never stored. The verifier uses stdlib scrypt N=32768/r=8/p=1, random 16-byte salt, 32-byte output, 64 MiB maxmem and constant-time comparison. KDF schema/version is explicit.
- Current development-host read-only benchmark: approximately 64 ms per derivation at N=32768/r=8/p=1; memory work factor approximately 32 MiB. This is not a minimum-supported-hardware benchmark. Parameters remain provisional pending slowest-target measurements.
- Login returns a 256-bit random opaque token once; only SHA-256 verifier is retained in memory. Session binds account/profile/pair generations, expires using monotonic time, and supports logout, lock/revoke-all and bounded active sessions (8).
- Login failures are generic and process-local throttling applies after five failures for 30 seconds. Restart naturally invalidates all sessions because no session token/verifier is persisted.
- UserProfileOwner requires a token verified by AuthSessionOwner before resolving current account/profile/pair and rejects stale/forged token references.
- Existing runtime/session.py and SessionManager were not modified; resource sessions remain separate from human authentication.

## Focused verification

- py_compile runtime/local_identity.py tests/test_local_identity.py: PASS
- pytest -q tests/test_local_identity.py tests/test_session.py: **29 passed**
- Coverage includes first-run identity publication, same-operation idempotency, competing registration, password validation and rejection, verifier secrecy, 0600 file mode, symlink and permissive-directory rejection, corrupt schema fail-closed, authenticated profile resolution, token opacity/logout/lock/expiry/restart, bounded login throttling and active-session cap.
- git diff --check: PASS at phase close.

## Explicit limitations / handoff

- D6.1 is owner-layer implementation only. It is not yet connected to MainspaceDemoHost or ui/server.py. No HTTP endpoint is authenticated until D6.2.
- Workspace, AppInstance and Checkpoint are still bound to the existing fixed Demo owner. D6.2 must bind every owner and reject profile-generation mismatch before any private data is served.
- Login throttling is process-local and resets on restart; this is not a defence against a hostile process running as the same OS user.
- This is not OS login or same-UID process isolation. Local administrator/root or another process with the same UID remains outside the threat boundary.
- Password recovery/reset, password change, account deletion/export and secret-vault recovery are not implemented. Credential recovery is D6.5; provider vault is D6.3.
- No UI, cookie, CSRF middleware, session persistence, provider key, SecretStore, network bind, external AI call, hardware or OS keyring operation was added.
- The account store currently uses a single local record; cross-process concurrent startup is protected against duplicate first publication, but multi-process session sharing is deliberately unsupported.

## Phase closure findings and wider Demo-readiness audit

Confirmed gaps and owners:

1. **D6.2 — HTTP authentication and owner binding:** all private GET/POST routes remain unauthenticated; CSRF is not identity. The fixed mainspace-demo-host/user/1 Workspace identity and Checkpoint owner must be replaced by profile-derived owner generations. Existing data migration must be explicit and non-destructive; never silently attach old workspace data to an account.
2. **D6.3 — provider credential lifecycle:** no SecretStore or ProviderConnectionOwner. Must prove usable OS vault or select a reviewed encrypted vault; no plaintext fallback.
3. **D6.4 — system settings and consent:** no OS-owned Settings/login/register UI. Provider-key presence must remain separate from permission to disclose data or call external tools. Privacy, app permissions, provider/model and accessibility settings need distinct owners.
4. **D6.5 — lifecycle recovery/security:** password reset/recovery, vault re-entry/recovery semantics, lock/logout transient-context clearing, browser cookie/CSRF/origin tests, restart and failure injection remain unverified.
5. **Post-Demo product hardening (not to be silently folded into D6):** account deletion and user data export; workspace backup/restore and versioned schema migration; checkpoint power-loss/cross-process durability; installer/launcher/update/uninstall; app document trash/undo; resource quotas and bandwidth governance; full keyboard/screen-reader/high-contrast/localization acceptance; diagnostics privacy/retention. The current three apps are trusted bundled in-process code, not an arbitrary hostile-app sandbox or general package manager.
6. **Accepted Demo limitations:** one account per installation; no multi-user OS isolation; no cloud/SSO/sync; no hardware boot; no general Windows/Linux binary compatibility; no claim of superiority over app-native AI or external AI+VM workflows without measured comparisons.

D6.1 is closed. The only next candidate is W7.10-D6.2.
