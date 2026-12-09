# W7.10-D6.5 Recovery, Legacy Data and Browser Security — Source Readiness

- Date: 2026-12-09
- Status: SOURCE AUDIT COMPLETE; D6.5 SPLIT INTO BOUNDED SUBSLICES
- Global authority: plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- Depends on: D6.1–D6.4 bounded slices; D6.3 live OS-vault acceptance remains an independent Demo release blocker.

## 1. Confirmed account/recovery source facts

- runtime/local_identity.py has one strict account record schema, mainspace.local-account/1. The schema contains account/profile/PersonalAI/PersonalPair IDs and generations, display name, creation time, scrypt KDF metadata, salt and password verifier.
- _AtomicAccountStore validates an exact field set and exposes load() plus publish_first(). Publication is atomic no-replace first-install publication; there is no safe record-update/replace transaction.
- LocalAccountOwner exposes initialized(), register() and verify_password(). There is no recovery-code owner, password-reset API, password-change API, account deletion/export or recovery verifier.
- Registration operation_id idempotency is only for the original first-run operation; it is not a recovery mechanism.
- AuthSessionOwner issues in-memory sessions, enforces expiry and supports logout/lock/revoke_all. Sessions do not survive process restart. The account owner's login failure throttle is process-local and resets on restart.
- HTTP currently exposes bootstrap/register/login/logout only. No recovery/reset/change-password route exists. Login sets an HttpOnly/SameSite=Strict cookie; Secure is absent because this first Demo is loopback HTTP only. Host/Origin/CSRF and private-route checks are enforced by D6.2.
- The account password is not used as an OS-vault encryption key. Recovery may restore local account access only; it must not claim to recover OS keyring contents or external provider credentials.

## 2. Confirmed legacy-data facts

- GET /api/bootstrap checks only whether installation-root workspace and checkpoints paths exist or are symlinks, then returns a boolean legacy_data_available flag.
- It does not enumerate, open, parse, hash, copy, move, delete or restore legacy data.
- No legacy import/preview API or UI exists. Existing anonymous workspace/checkpoints are intentionally preserved and are not visible to the authenticated profile.
- Legacy checkpoint references are tied to the old anonymous owner and cannot simply be copied into a new profile checkpoint root and treated as valid.
- D6.5 migration must be explicit, copy-only, staged and hash-verified. Source paths must remain unchanged; symlinks/special files, collisions, size/count overflow and malformed checkpoint state must fail closed. A checkpoint should not be imported as an active profile checkpoint unless its owner/generation/content manifest is fully reconciled; safer initial scope is workspace file import only, leaving legacy checkpoints untouched.

## 3. Browser/security source facts

- Existing tests/test_demo_server.py cover loopback-only binding, bootstrap CSRF, HttpOnly cookie, login/logout, locked restart, private-route denial, Host/Origin/CSRF, request limits, CSP/security headers and credential redaction.
- D6.4 added static UI contract checks, not real-browser execution.
- Development host has Firefox 161.0 and xvfb-run. No geckodriver, chromedriver, Playwright or Selenium package was found during this audit. Do not install a browser driver or use an alternate command path without an approved bounded dependency plan.
- HTTP server emits no-store, nosniff, no-referrer, frame denial and nonce CSP. Session cookie is HttpOnly/SameSite=Strict; Secure is omitted for loopback HTTP. This is not a remote deployment design.
- UI must not persist credentials/session tokens in localStorage/sessionStorage/IndexedDB/cookie JavaScript APIs. Real-browser tests must inspect cookie attributes, navigation/reload behavior, logout, expired session, CSRF and private-data non-disclosure.

## 4. D6.5 sub-slice proposal

### D6.5.0 — Recovery and legacy-import contracts (DOCS ONLY)
- Decide recovery-code lifecycle, one-time display, verifier storage, rate limiting, account/session generation rotation and exact non-claims.
- Decide legacy workspace import as copy-only staged transaction; preserve source and legacy checkpoints; define collision/limit/hash verification and cancellation behavior.
- Freeze threat model, schema migration and acceptance matrix before runtime changes.

### D6.5.1 — Account recovery owner and routes
- Only after D6.5.0 contract acceptance: add versioned account-record migration/update transaction, recovery enrollment/verification, password reset and session revocation.
- Recovery restores local login only. It does not unlock/reset OS keyring or recover provider keys.
- Existing accounts without recovery material must be told recovery is not configured; no backdoor reset.

### D6.5.2 — Legacy workspace import
- Only after D6.5.0 contract acceptance: read-only preview and explicit copy-only staged import to the authenticated profile workspace.
- Keep source workspace/checkpoints untouched; never import old checkpoints as active profile checkpoints in this slice.
- Verify manifest/content hashes before publication; collision/unsupported entry/limit errors leave destination unpublished and source unchanged.

### D6.5.3 — Browser E2E and security acceptance
- Use an explicitly approved, supported browser automation path. If no driver is available, report E2E blocked rather than claiming HTTP/static tests suffice.
- Cover first-run, login, restart locked, logout, idle/expired session, CSRF/Origin/Host denial, provider secret redaction and private UI clearing.
- D6.3 live OS-vault round-trip remains an independent release gate; D6.5 cannot waive it.

## 5. Reference review

- D6.0 architecture and D6.1–D6.4 acceptance records: adopted as the current identity/session and UI contract.
- Existing LocalAccountOwner/HTTP source: direct source inspection; no recovery or update primitive found.
- Existing DemoWorkspace/Checkpoint contracts: legacy import must preserve dirfd/no-follow and bounded file semantics; checkpoint owner binding forbids naive reuse.
- No external auth/recovery framework or new dependency is selected.
