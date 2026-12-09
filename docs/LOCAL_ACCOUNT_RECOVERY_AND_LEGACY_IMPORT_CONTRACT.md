# Local Account Recovery and Legacy Workspace Import Contract

- Work package: W7.10-D6.5.0
- Status: CONTRACT DRAFT 1.0 — DOCS ONLY
- Date: 2026-12-09
- Global order authority: plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- Scope: offline local-account recovery and explicit copy-only import of the pre-account anonymous workspace.
- Non-goal: OS account recovery, OS keyring recovery, external provider credential recovery, destructive migration or general backup/restore.

## 1. Canonical ownership

| Concern | Canonical owner | Authority |
|---|---|---|
| Local account record and credential generations | LocalAccountOwner | Account schema, password verifier, recovery verifier and atomic account-record update |
| Session issuance/revocation | AuthSessionOwner | Session validity and global revocation after password reset |
| Profile/pair identity | UserProfileOwner / existing PersonalPair identity in account record | Stable profile/pair references; never recreated by recovery |
| Recovery workflow | LocalAccountOwner via authenticated enrollment and narrow public recovery command | Issues one-time recovery code, verifies it and resets local password |
| Legacy source inventory/import | New isolated LegacyWorkspaceImportOwner (proposed) | Read-only source preview, bounded copy, staged destination publication and import receipt |
| Destination files | Profile-owned DemoWorkspace | Imported files become ordinary workspace content under the authenticated profile |
| Legacy checkpoint data | No import owner in this slice | Preserved at source; never adopted as active profile checkpoint |

No UI, HTTP handler or caller-supplied ID may mint account/profile/pair identity or bypass these owners.

## 2. Offline recovery semantics

### 2.1 Recovery code lifecycle

- Recovery is optional and local/offline. No email, SMS, cloud account, remote support override or hidden master password.
- Generate 256 bits of cryptographically secure random material. Display a grouped human-copyable recovery code exactly once after successful enrollment.
- The browser must not store the recovery code in localStorage, sessionStorage, IndexedDB, cookies, Workspace, Checkpoint, logs, diagnostics or URL. Clear it when leaving the one-time display surface.
- Store only an independently salted, versioned scrypt verifier; never store the plaintext code. Recovery verifier parameters are versioned separately from the password verifier even if the same KDF family is used.
- Enrollment requires a valid authenticated session and explicit user action. Rotating an existing code requires a clear warning that the previous code becomes invalid.
- Existing v1 accounts have no recovery verifier. They remain login-capable; recovery is unavailable until the user logs in and explicitly enrolls a code. No default/reset bypass is allowed.
- Recovery code is single-use. A successful reset consumes it atomically; the user must log in with the new password and enroll a new recovery code if desired.
- Invalid code, disabled recovery, unknown schema and account-store errors return generic public errors. Rate-limit recovery attempts; do not reveal whether a recovery code is configured.

### 2.2 Account schema evolution and atomicity

- Preserve v1 record readability. New registrations use a versioned v2 record. Exact v2 additions: positive record_revision; positive recovery_generation; recovery_kdf and recovery_kdf_version; recovery_salt and recovery_verifier. Disabled recovery uses null KDF/version/salt/verifier; enabled recovery requires the supported KDF/version and correctly sized independent salt/verifier. A v1 record is interpreted as record_revision=1 and recovery disabled until an explicit atomic v2 migration.
- v1 → v2 migration is staged and atomic. It preserves account/profile/PersonalAI/PersonalPair IDs, their generations, display name and creation time. Migration must not silently reset the password or create a recovery code.
- Account updates require a single LocalAccountOwner serialization boundary, expected account generation and record_revision revalidation, bounded canonical serialization, private same-directory temporary file, file fsync, atomic replace, directory fsync and read-back verification. This is a single-process owner guarantee only; no cross-process lock/fencing is claimed.
- If publication outcome is uncertain, reread and compare exact expected revision/content before retrying. Never blindly replay a reset or code consumption.
- Recovery enrollment increments recovery generation but does not change profile/pair IDs. Password reset increments account generation, changes password salt/verifier, consumes the recovery verifier and revokes every active session. Existing profile/pair/workspace identity remains stable.
- Password reset does not unlock, rewrap, rotate or recover OS Secret Service/Keychain/Credential Locker contents. Provider credentials remain governed by the OS vault; if unavailable, the user may need to re-enter them after D6.3 is accepted.
- Recovery restores only the ability to authenticate to this Mainspace installation. It is not an OS-user boundary; another process running as the same OS user is outside this account's isolation guarantee.

### 2.3 HTTP/UI boundary

- Recovery enrollment is authenticated and session-CSRF protected. The one-time recovery code is returned only in that enrollment response and never from GET.
- Password recovery is a narrow public POST route, protected by exact loopback Host/Origin and bootstrap CSRF, with exact fields and bounded body. It creates no session.
- Successful recovery rotates the bootstrap CSRF nonce, invalidates all active sessions and clears the browser cookie if one was presented. The user must then perform normal login. Recovery enrollment and rotation require session CSRF plus current-password reauthentication.
- The UI must display a one-time warning and explicit save acknowledgement. A lost one-time response cannot be retrieved; the authenticated user may generate a new code, invalidating the previous one.
- No account deletion, account export, password change, OS credential vault recovery or multi-account selection is included.

## 3. Legacy workspace import semantics

### 3.1 Source and user consent

- The only initial source is the installation-root anonymous workspace detected by the current bootstrap flag. Legacy checkpoints are excluded.
- Preview is read-only and authenticated. It reports bounded aggregate counts/bytes and a content manifest digest; file names may be displayed only inside the authenticated local UI. It does not expose file contents.
- Import requires a separate explicit user action after preview. No automatic import on registration/login.
- Source workspace and legacy checkpoints are never modified, moved, renamed, deleted or cleaned by import. The user may continue to use the source as a recovery copy.

### 3.2 Supported entries and limits

- Accept only directories and regular files. Reject symlinks, sockets, FIFOs, devices, unreadable entries, invalid names, unsupported path depth and source identity/owner changes. Never follow symlinks.
- Initial hard limits: at most 4096 total entries, at most 1024 entries per directory, path depth at most 64 components, 64 MiB aggregate file bytes and 1 MiB per file. The per-file cap matches the current DemoWorkspace default read/write limit so imported files remain usable by the current UI. Limits are enforced during both preview and copy; growth after preview fails closed.
- Preserve relative hierarchy and file bytes. Imported files receive safe default private permissions; do not preserve executable bits, ownership, ACLs or special metadata.
- Do not import legacy checkpoints, app process state, auth sessions, provider secrets, caches, logs or runtime directories.

### 3.3 Staged publication and idempotency

- Import is copy-only into a uniquely named reserved directory below the authenticated profile workspace (for example, legacy-imports/<import_id>); never merge directly into the user's existing root and never overwrite an existing path.
- The owner issues import_id and binds it to exact profile ID/generation, source identity and preview manifest digest.
- Copy into a private same-filesystem staging directory beneath the destination workspace. Hash each file while copying; build a canonical manifest and compare with the preview digest. Revalidate source identity and all entry types.
- Publish the complete directory with one atomic same-filesystem rename, then fsync the destination parent and read back the published manifest. A partial tree must never appear as a completed import.
- A retry with the same import_id is idempotent: if the final directory exists, verify its exact manifest and return the prior receipt; if a stage remains, resume only after full validation or safely clean only that import owner's stage. Never overwrite an unrelated directory.
- If final rename may have occurred but directory fsync/read-back fails, report COMMIT_UNCERTAIN and reconcile by checking the final manifest before any retry. Keep source untouched.
- Cancellation before publication removes only the import owner's own staging directory. If cleanup cannot be proven safe, quarantine/report the stage and do not claim cancellation completed.
- Receipt records source manifest digest, destination relative path, entry count, byte total, profile ID/generation, import ID and publication status. No source absolute path is exposed to apps or diagnostics.

### 3.4 Checkpoint disposition

- Legacy checkpoints remain untouched at their original installation-level path.
- Do not copy old checkpoint manifests or latest/previous pointers into the new profile checkpoint root. Their owner/generation and WorkspaceRef differ.
- A future checkpoint migration would require a separate converter that validates every source generation, file hash, app state schema and owner transition. It is not part of D6.5.2.

## 4. Threat and failure model

| Threat/failure | Required behavior |
|---|---|
| Recovery code brute force | 256-bit random code, salted verifier, bounded attempts and generic failures |
| Lost/replayed recovery code | Single-use consumption in same atomic account update as password replacement |
| Concurrent recovery/login/enrollment | Owner serialization and expected account generation/revision checks; no stale publish |
| Crash during account update | Old record remains or new record is fully published; reconcile uncertain commit by read-back |
| Account schema corruption/unknown version | Fail closed; preserve original file for diagnosis/recovery |
| OS keyring unavailable after password reset | Local login may recover; provider key status remains unavailable; never claim key recovery |
| Legacy symlink/special file/path traversal | Reject without following or mutating source |
| Source changes after preview | Manifest mismatch; abort before publication |
| Disk full/permission failure during copy | No completed destination; source untouched; stage cleanup/reconciliation explicit |
| Crash around directory rename | Reconcile stage/final by import_id and exact manifest; never blindly duplicate |
| Destination collision | Reject or issue a new import_id; never overwrite |
| Session expires during import | Revalidate profile generation before final publication; abort if stale |
| Browser loses one-time recovery code response | Code is not retrievable; authenticated user must rotate/enroll a new code |

## 5. Required acceptance matrix for future slices

### D6.5.1 recovery
- v1 account remains readable and can log in.
- v1→v2 migration preserves all canonical identity references.
- New enrollment stores only salted verifier; plaintext appears only in one response and UI display.
- Wrong code, malformed code, rate limit and recovery-disabled state have generic failures.
- Correct code resets password exactly once, increments account generation, consumes code and revokes every session.
- Crash/fault injection before/after temp write, fsync, replace and directory fsync never produces a partial valid record or double consumption.
- Old password and old recovery code fail after success; new password succeeds.
- Recovery does not expose or claim OS vault credential recovery.

### D6.5.2 legacy import
- Empty, nested, Unicode, maximum-size, oversized, per-directory overflow, depth overflow, collision, symlink, special-file, unreadable, source mutation and cancellation cases.
- Preview and import manifest equality; byte-for-byte destination verification.
- Source workspace and checkpoints remain unchanged across success and all failure injection points.
- Partial stage never appears as final import; retry is idempotent; uncertain commit reconciles by manifest.
- Profile switch/logout/session expiry prevents stale-owner publication.

### D6.5.3 browser/security
- First registration, one-time recovery code display/acknowledgement, login, reload, restart locked, logout, recovery, expired session and private route denial.
- Verify HttpOnly/SameSite cookie behavior, no token in JSON/URL/browser storage, CSRF and Origin denial, Host rejection, CSP, no-store and secret redaction.
- Verify private workspace/editor/settings UI clears on logout and 401.
- Record exact browser/version/driver/launch mode and raw test evidence. If a supported automation path is unavailable, E2E remains BLOCKED.

## 6. Explicit release gates

- D6.3 live OS-vault write/read/delete remains an independent release blocker. D6.5 cannot waive it.
- Real-browser E2E is not accepted by static UI tests or HTTP unit tests.
- No remote/LAN/cloud/SSO, hostile same-UID process isolation, OS account recovery, power-loss durability beyond demonstrated fsync semantics, or full backup/restore is claimed.
