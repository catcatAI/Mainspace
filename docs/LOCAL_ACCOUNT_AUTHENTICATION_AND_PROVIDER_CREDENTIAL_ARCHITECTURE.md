# Local Account Authentication, Provider Credentials and Settings Architecture

- Work package: W7.10-D6
- Status: SPECIFIED — architecture only; no runtime implementation yet.
- Authority: plans/MAINSPACE_MASTER_EXECUTION_PLAN.md remains the sole global work-order authority.

## 1. Product decision

The end-user Demo must have a real first-run and returning-user path:
- One local account per installation initially; profile IDs and generations allow a future multi-profile model.
- Offline registration, login, lock, logout and recovery. No email, cloud account or internet dependency.
- Registration recoverably creates LocalAccountRef, UserProfileRef, exactly one primary PersonalAIRef/PersonalPairRef, private Workspace owner and default settings.
- Returning launch requires unlock before private Workspace, app, diagnostics or checkpoint data is exposed.
- Settings is an OS-owned, always reachable route, not an ordinary app and not dependent on AI availability.
- Provider API keys are optional. Local apps remain usable without an external AI provider.
- Having a key does not authorize sending user data to a provider; data disclosure and external tool calls require separate consent/policy.

This is a local account for one installation, not a cloud identity, remote SSO or secure multi-user OS boundary.

## 2. Separate identity domains and owners

| Domain | Canonical owner | Purpose |
|---|---|---|
| LocalAccountRef | LocalAccountOwner | Login name, password verifier, recovery metadata, account lifecycle |
| UserProfileRef | UserProfileOwner | Authenticated profile identity and generation |
| MainspaceSessionRef | AuthSessionOwner | Revocable session bound to one profile generation |
| PersonalAIRef / PersonalPairRef | PersonalPairAuthority | Stable one-to-one user/Personal AI binding |
| WorkspaceRef | Workspace owner | Private files/documents under exact profile owner/generation |
| UserSettingsRef | UserSettingsOwner | User preferences and configuration revision |
| SystemSettingsRef | SystemSettingsOwner | OS-wide configuration and recovery-safe settings |
| ProviderConnectionRef | ProviderConnectionOwner | Provider/model metadata, endpoint policy and status |
| SecretRef | SecretStore | Opaque provider credential handle; secret bytes never enter UI/API state |
| ModelExecutionRef | Model adapter/runtime | One provider/model invocation; never replaces PersonalAIRef |
| AppInstanceRef | GraphApplicationSupervisor | Running app instance bound to authenticated profile/workspace |

LocalAccountOwner verifies credentials. AuthSessionOwner issues a session only after successful authentication. UserProfileOwner resolves the exact profile. PersonalPairAuthority resolves its primary pair. The composition root activates profile-owned Workspace/settings/permissions. Apps consume scoped views. Provider adapters receive only an opaque SecretRef after owner and policy checks.

No app, HTTP handler, browser field, display name, email, provider/model name or caller-supplied ID can mint authenticated identity.

## 3. First-run and returning-user paths

First run:
UNINITIALIZED → REGISTRATION_OPEN → ACCOUNT_COMMITTING → PROFILE_READY → PAIR_READY → WORKSPACE_READY → SETTINGS_READY → UNLOCKED

Registration is available only while no account exists. It is idempotent under one onboarding operation ID. D6.1 commits the account, profile, PersonalAI and PersonalPair identity in one versioned atomic record; the composition root must not expose the installation as initialized before read-back succeeds. Workspace and settings activation are later owner-binding work in D6.2/D6.4. A crash before publication leaves registration available; a crash after publication resumes the same identity and must not create duplicate profile/pair IDs. Unlock occurs only after every owner resolves the same exact profile generation and pair. Credential recovery/password reset is D6.5, not silently claimed by D6.1.

Returning user:
LOCKED → VERIFYING → SESSION_ISSUED → PROFILE_RESOLVED → PAIR_RESOLVED → OWNERS_ACTIVATED → UNLOCKED

Lock revokes the session and clears transient browser/editor/model/provider context. Logout revokes the session but does not delete account/profile/pair/workspace/credentials. Restart requires unlock. Checkpoint integrity is not authentication.

## 4. HTTP authentication boundary

The current CSRF token is not an authenticated session.

Public allowlist:
- GET / and login/register static assets.
- GET /api/bootstrap: installation state only; no workspace/app/diagnostic/checkpoint data.
- POST /api/auth/register: only while no account exists.
- POST /api/auth/login.
- Narrowly specified offline recovery endpoint, if required by the recovery contract.

Authenticated routes:
- GET /api/session returns safe session/profile/pair status, never raw session token.
- Every existing private route requires a valid MainspaceSessionRef: status, apps, workspace, checkpoint, doctor, metrics, events, why, app start/invoke/stop and shutdown.
- New profile/settings/provider/credential routes use the same middleware and owner binding.
- Logout/lock/password change/credential mutation require authenticated session and session-bound CSRF.
- No permissive CORS; retain Host/Origin checks; authentication and CSRF are separate gates.
- No private route silently creates a guest identity.
- Session tokens are high-entropy opaque random values; store only a keyed/hashed verifier server-side, bind to account/profile generation, expiry, activity, revocation and session generation. Rotate on login/privilege changes; revoke on lock/logout/password change.
- Never place tokens in URL, localStorage, Workspace or checkpoint.
- Cookie attributes and loopback HTTP behavior must be tested in a real browser. If a safe HttpOnly cookie cannot be established, do not move tokens into JavaScript storage; use an explicitly reviewed local bridge/HTTPS loopback design.

## 5. Password and recovery requirements

Use a reviewed memory-hard password KDF. Argon2id is preferred; stdlib scrypt is a candidate only after parameters are benchmarked on minimum supported hardware and stored versioned. D6.1 uses versioned stdlib scrypt (N=32768, r=8, p=1, 32-byte output, 64 MiB maxmem) provisionally: a read-only benchmark on the current development host measured about 64 ms per derivation and the configured memory work factor is approximately 32 MiB. This is not a minimum-hardware benchmark; before product release, benchmark the slowest supported target and tune/version the parameters. If the KDF cannot run within the configured resource cap, registration/login fails closed. D6.1 uses versioned stdlib scrypt (N=32768, r=8, p=1, 32-byte output, 64 MiB maxmem) provisionally: a read-only benchmark on the current development host measured about 64 ms per derivation and the configured memory work factor is approximately 32 MiB. This is not a minimum-hardware benchmark; before product release, benchmark the slowest supported target and tune/version the parameters. If the KDF cannot run within the configured resource cap, registration/login fails closed. Random salt, constant-time verification, bounded input/resource use, rate limiting and generic failure messages are mandatory. Never persist plaintext passwords or derived keys.

Recovery is offline. A high-entropy recovery code/key is shown once and not stored plaintext. Define whether it can reset login credentials, rewrap the secret vault, or only restore account metadata. A password reset without vault recovery material must not pretend encrypted provider keys are recoverable; safe recovery may require key re-entry. Password and vault KDFs have separate purposes and salts.

## 6. Provider credentials and SecretStore

ProviderConnectionOwner stores provider ID, endpoint policy, model metadata, selected model/routing policy, connection state and opaque SecretRef. SecretStore owns credential bytes and supports put/replace/delete/provider-scoped use; it exposes no general-purpose secret getter to UI/apps.

- Browser sends a key only on a write endpoint; response returns metadata only. Clear the input after successful submission.
- Provider test is an explicit action; report status/error class/latency, never request headers or key contents.
- Rotation/revocation advances credential generation; in-flight requests revalidate before dispatch/publication.
- API keys, OAuth refresh tokens, recovery material, password hashes and derived keys are restricted. Never put them in GET responses, logs, diagnostics, Workspace, CAS, checkpoints, autosave settings or browser persistent storage.
- Prefer a verified OS credential vault adapter: Linux Secret Service, macOS Keychain, Windows Credential Manager.
- If unavailable, use only a separately reviewed encrypted local vault with audited crypto, memory-hard KDF, authenticated encryption, key wrapping, recovery and atomic rotation.
- If neither backend is available/unlocked, provider credential storage is unavailable. Fail closed. Never plaintext JSON/environment/workspace/checkpoint fallback.

Current development-host observation is read-only: gnome-keyring-daemon is running; the Secret Service D-Bus endpoint responds; the default alias resolves to the persistent Default_5fKeyring collection; login/default/session collections report Locked=false. Python keyring, SecretStorage, jeepney and secret-tool are absent, while the libsecret GI typelib is present. No credential was searched/read/written/deleted, no collection was created/unlocked and no package was installed. D6.3 selects explicit OS backend classes through keyring (Linux SecretService, macOS Keychain, Windows Credential Locker), never its automatic backend selector; if the explicit backend is unavailable or locked, it fails closed. Live write/delete verification remains blocked pending separate user authorization. See records/W7_10_D6_3_PROVIDER_SECRETSTORE_SOURCE_READINESS_2026-12-09.md.

## 7. Settings ownership and route

Settings is a system surface reachable without ordinary apps or AI, keyboard/accessibility operable and recoverable.

| Area | Owner | Scope |
|---|---|---|
| Account/profile | LocalAccountOwner + UserProfileOwner | Active local profile |
| Login/lock/logout/recovery | AuthSessionOwner + LocalAccountOwner | Installation/account |
| Personal AI identity/pair | PersonalPairAuthority | One profile ↔ one stable pair |
| AI provider/API keys/model | ProviderConnectionOwner + SecretStore | Profile-owned connection |
| Privacy/consent/external actions | Canonical Policy/Consent owners | Per action, purpose, target and data class |
| App permissions | PolicyModule and app capability owner | Exact app instance/profile generation |
| Workspace/storage preferences | Workspace owner + UserSettingsOwner | Profile/workspace |
| Appearance/language/accessibility | SystemSettingsOwner + UserSettingsOwner | OS/profile preference scope |

Do not put every setting into one generic JSON object. Each owner validates schema, revision and scope. Settings UI is a projection/command surface, not source of truth.

Existing runtime/policy.py and runtime/policy_capability.py only provide typed WindowManager/Workspace capability policy; they do not authenticate human accounts or authorize provider disclosure. runtime/trust.py app TrustManifest is not signature verification, account identity or process sandbox. docs/SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md already requires a stable OS-owned accessibility settings route and classifies credentials/recovery material as restricted. docs/AI_PERSONAL_PAIRING_AND_CONTEXT_CONTINUITY_CONTRACT.md is the normative pair foundation but remains design-only.

D6.1 implementation evidence: records/W7_10_D6_1_LOCAL_ACCOUNT_PROFILE_AND_AUTH_SESSION_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md. D6.1 provides the owner layer only; no HTTP route is authenticated until D6.2. The wider cross-cutting gap register is records/W7_10_D6_CROSS_CUTTING_DEMO_READINESS_GAP_AUDIT_2026-12-09.md.

## 8. Implementation slices and acceptance

| Slice | Deliverable | Acceptance |
|---|---|---|
| D6.1 | LocalAccountOwner, UserProfileOwner, AuthSessionOwner and atomic/idempotent first-run transaction | register/login/lock/logout/restart; no duplicate partial onboarding; session tokens are process-memory only |
| D6.2 | HTTP auth gate and profile owner binding | every private GET/POST rejects missing/stale session; Workspace/app/checkpoint owner cannot be caller-forged |
| D6.3 | ProviderConnectionOwner + SecretStore | write-only key flow, rotate/revoke, no secret leakage, unavailable vault fails closed |
| D6.4 | First-run and OS-owned Settings UI | profile/provider/privacy/permissions/storage/accessibility integration |
| D6.5 | Migration/recovery/security matrix and browser E2E | real-browser full lifecycle, restart, secret redaction, denial tests and offline operation |

No LAN bind, cloud account, remote SSO/OAuth, cloud sync, external AI invocation, multi-user OS isolation, kernel/driver/hardware or VM work is included. D6.0 is architecture only; each implementation slice gets an exact allowlist before code changes.


## 9. D6.2 implementation status (2026-12-09)

D6.2 HTTP/auth and profile owner binding is implemented and accepted. The local HTTP server starts locked and exposes only static shell/bootstrap/register/login publicly. /api/bootstrap returns the account-initialized flag, a boolean legacy-data flag and a rotating bootstrap CSRF nonce; registration and login require exact loopback Host/Origin and that nonce. Successful login sets a host-only HttpOnly/SameSite=Strict cookie with an eight-hour Max-Age. The raw session token is never returned in JSON or browser storage. /api/session is private and returns safe profile/PersonalPair status plus a session-bound CSRF token. Every existing private GET/POST route is authenticated; mutations also require exact Origin and session-bound CSRF.

The profile Host is created lazily after login. Workspace and Checkpoint roots are derived from the owner-issued Profile ID/generation; WorkspaceRef owner and Graph supervisor owner/generation match that profile. The logical app workspace namespace remains user for compatibility with bundled app descriptors. CAS/Registry remains installation-level. Logout saves/tears down the Host before revoking all sessions; failed cleanup does not report successful logout. Process restart returns to locked state and requires login again.

The first Demo remains HTTP loopback-only, so the session cookie does not set Secure; this is not a remote-web deployment design. Existing anonymous workspace/checkpoints are not adopted or modified; bootstrap reveals only a boolean migration-available flag. D6.2 evidence: records/W7_10_D6_2_HTTP_AUTH_AND_PROFILE_BINDING_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md. Visual login/register and Settings UI remain D6.4; provider SecretStore/API-key management remains D6.3; recovery/browser security acceptance remains D6.5.


## 10. D6.3 implementation progress (2026-12-09)

The D6.3 code slice is implemented inside its frozen allowlist. pyproject.toml declares keyring>=25.7,<26 and Linux-only SecretStorage>=3.3,<4. After explicit approval, those dependencies were installed only into /tmp/mainspace-d6-3-vault-packages; the system Python was not modified. runtime/secret_store.py lazily loads only the explicit Linux Secret Service, macOS Keychain or Windows Credential Locker backend; it rejects KEYRING_PROPERTY_* or KEYCHAIN_PATH environment overrides, never uses automatic backend selection, a process-global keyring backend or a plaintext/environment fallback. If the backend package is absent, credential writes fail closed. runtime/provider_connections.py stores only profile-generation-scoped metadata and opaque SecretRefs in a private atomic metadata file; secret values are stored only through SecretStore. ui/server.py exposes private GET /api/providers and write-only POST credential set/delete routes protected by the existing session/Origin/CSRF gates. Provider IDs and endpoint IDs are fixed; no custom URL, model routing, provider network request or key validity test exists.

The selected D6.1/D6.2/D6.3 regression suite reports 102 passed; py_compile and git diff --check pass. Tests use an in-memory fake vault only. After explicit user authorization, keyring 25.7.0 and SecretStorage 3.5.0 plus dependencies were installed into /tmp/mainspace-d6-3-vault-packages via pip --target; system Python was not modified. With that target on PYTHONPATH, the explicit Linux Secret Service backend loads and a SecretStorage D-Bus connection succeeds. This does not verify credential operations. The actual temporary write/read/delete command was blocked by the execution safety gate before execution; no vault item was created/read/deleted. Without the temporary PYTHONPATH, the system interpreter still lacks keyring and provider credential writes fail closed with 503. D6.3 remains open; do not bypass the execution gate. Evidence: records/W7_10_D6_3_PROVIDER_SECRETSTORE_IMPLEMENTATION_PROGRESS_2026-12-09.md.


## 11. D6.4 onboarding and Settings UI progress (2026-12-09)

The local UI now has first-run registration and returning-user login views backed by the existing bootstrap/register/login endpoints. Private Demo surfaces remain hidden until the authenticated /api/session succeeds. The authenticated shell displays profile and PersonalPair identity, exposes logout/lock and an OS Settings surface, and clears private UI state on logout or a private-route 401. Password inputs are cleared after submission; session tokens and passwords are not written to browser storage.

Provider metadata is projected from the authenticated /api/providers route. The API-key input is write-only and password-typed, but deliberately remains disabled even if the Python backend imports: D6.3 live OS-vault write/read/delete acceptance was deferred and is still a Demo release blocker. No provider call or key validation occurs. Privacy/consent, app permissions, full storage preferences, appearance/language/accessibility are shown as not implemented because their canonical owners are not yet integrated; no fake toggles or generic settings persistence were added.

D6.4 exact scope and acceptance evidence: records/W7_10_D6_4_ONBOARDING_SETTINGS_UI_SOURCE_READINESS_2026-12-09.md and records/W7_10_D6_4_IMPLEMENTATION_ALLOWLIST_2026-12-09.md. Real-browser E2E, recovery, legacy migration and live vault operation remain unverified and are not claimed.
\n\n## 12. D6.5.0 recovery and legacy import contract\n\nThe accepted docs-only contract is docs/LOCAL_ACCOUNT_RECOVERY_AND_LEGACY_IMPORT_CONTRACT.md. It defines one-time offline recovery codes with salted verifiers, versioned account schema v2, atomic account updates and session revocation; recovery does not restore OS keyring/provider secrets. Legacy import is explicit, copy-only, bounded and hash-verified; original anonymous workspace/checkpoints remain untouched and old checkpoints are not adopted. Runtime implementation is split into D6.5.1 recovery and D6.5.2 legacy workspace import, each with a separate allowlist. Real-browser E2E is D6.5.3 and remains blocked until a supported approved automation path exists.

## 13. D6.5.1 recovery HTTP + instance-lock progress (2026-12-09)

D6.5.1 is ACCEPTED bounded (Linux-verified): the recovery HTTP/failure-injection matrix is executed and `ui/server.py` now enforces one exclusive Demo server per canonical state root (registry + POSIX `fcntl.flock` / Windows `msvcrt.locking`, permanent lock file) with a single shutdown coordinator (`shutdown_and_release_instance_lock`) used by production `main()` and all test fixtures; direct `server_close()` never releases ownership. Selected regression 83 passed; real-CLI loopback smoke exit 0 with same-root restart. Windows/macOS lock execution is implemented but unverified; browser E2E remains D6.5.3. Evidence: `records/W7_10_D6_5_1_RECOVERY_HTTP_AND_INSTANCE_LOCK_ACCEPTANCE_2026-12-09.md`. Legacy import remains D6.5.2 (source review + frozen allowlist first).


## 14. D6.5.2 legacy import + D6.5.3 browser E2E + Demo A progress (2026-12-09)

D6.5.2 is ACCEPTED bounded: `LegacyWorkspaceImportOwner` previews the anonymous installation workspace with bounded no-follow traversal, copies through the profile DemoWorkspace API into a staged `legacy-imports/` tree, verifies canonical manifests, and publishes idempotently; source and legacy checkpoints are never modified. Private preview/import/cancel routes and a Settings card expose it only after explicit user action. D6.5.3 browser E2E (Playwright/Chromium headless, 20 steps) and the Demo A runbook execution are ACCEPTED bounded on automated evidence; a killed server process leaves the pre-existing runtime.lock held (fail-closed restart limitation, clean shutdown verified). Demo B remains blocked on D6.3 live-vault approval and consent/provider slices. Evidence: records/W7_10_D6_5_2_LEGACY_IMPORT_ACCEPTANCE_2026-12-09.md, records/W7_10_D6_5_3_BROWSER_E2E_ACCEPTANCE_2026-12-09.md, records/W7_10_DEMO_A_ACCEPTANCE_2026-12-09.md.


## 15. D6.3 live vault acceptance + Demo B next slice (2026-12-09)

The D6.3 live OS Vault round-trip is ACCEPTED on Linux freedesktop Secret Service under explicit user approval (temporary random secret: absent, put, read-back match, delete, absent; value never printed). Settings credential save remains deliberately disabled (`liveVaultAccepted=false`) until the Demo B credential-save/consent slice; the user elected no external provider call for now, and any future credential must be entered through the local UI only. Next slice (source review + allowlist first, fake-first): credential-save enablement decision, consent receipt owner, and provider-invocation interface without external calls. Evidence: records/W7_10_D6_3_PROVIDER_SECRETSTORE_IMPLEMENTATION_PROGRESS_2026-12-09.md section 5.


## 16. D6.6 consent + fake-first invocation progress (2026-12-09)

Credential save/delete is now enabled in Settings only when the server reports `live_roundtrip_verified` (freedesktop Secret Service backend; the Linux round-trip-verified combination) — other platforms remain disabled and unverified, with no fallback. A durable consent owner (`runtime/provider_consent.py`) issues profile-bound receipts (provider, purpose, `workspace.read`/`workspace.write` scopes, mandatory expiry, revocation) persisted as strict bounded metadata; authorization fails closed on unknown/revoked/expired/mismatched receipts. The invocation interface (`runtime/provider_invocation.py`) checks consent before resolving any credential through the internal SecretStore hook, bounds prompt/context, and calls only an injected transport whose default fails closed — no live transport or external call exists in this build, and invocation output is proposal text only (no automatic write-back). Evidence: records/W7_10_D6_6_DEMO_B_PREREQUISITE_ACCEPTANCE_2026-12-09.md (148 selected tests, browser E2E consent flow). Next: Demo B real-invocation slice, blocked on a user-entered credential (local UI only) and explicit authorization.


## 17. D6.7 live transport progress (2026-12-09)

`LiveProviderTransport` implements the fixed-provider HTTP shapes behind the D6.6 consent+credential gates: HTTPS-only defaults (HTTP only for loopback stubs), auth headers only, no redirects, bounded chunked reads with cancel/deadline checks, and status-only sanitized errors. The server defaults to it; injected fakes still win in tests. Verification is loopback-stub only (12 transport tests + HTTP chain test) — no real external call has been made and default model ids are unverified configuration until the first authorized real call. Evidence: records/W7_10_D6_7_LIVE_TRANSPORT_ACCEPTANCE_2026-12-09.md.


## 18. First real invocation + D6.8 write-back progress (2026-12-09)

The first authorized real Google invocation succeeded through the shipped chain (consent receipt `demo-b-first-call` + vault credential + live transport): model `gemini-3.5-flash-lite` (the previous `gemini-1.5-flash` default is shut down and was corrected), 1.57s elapsed. D6.8 adds single-use invocation proposals: the UI may confirm-write a proposal only after consent re-authorization for `workspace.write` at write time, writes go exclusively through the profile DemoWorkspace with checkpointing, and proposals expire/die with the session. Comparative validation beyond the native arm and Demo C localization/installer work remain open; see records/W7_10_D6_7_FIRST_REAL_CALL_2026-12-09.md, records/W7_10_D6_8_WRITE_BACK_ACCEPTANCE_2026-12-09.md, records/W7_10_DEMO_B_COMPARATIVE_VALIDATION_2026-12-09.md and records/W7_10_DEMO_C_RELEASE_AUDIT_2026-12-09.md.


## 19. D6.9/D6.10 UI completion progress (2026-12-09)

The browser UI is now a spatial shell rather than a panel stack: a SystemRail (launchers, Start, workspace/save toggles, conversation, settings, sign-out), a WorkspaceCanvas hosting draggable AppCapsules for the calculator/editor/file-manager/workspace/checkpoint panels (visibility synced from existing panel state, layout persisted as non-sensitive localStorage), a Start Folder overlay, and a conversation dock whose composer sends through the existing consent+credential-gated invoke route with in-memory-only history. Localization provides a zh-Hant/English toggle (static chrome fully translated; main dynamic flows translated; editor/file-manager internal messages remain zh-Hant in English mode), accessibility hardening adds a skip link, single-h1 semantics, focus-visible and reduced-motion handling, and `scripts/install-demo.sh` provisions dependencies into a prefix target with a generated launcher (smoke-verified). Evidence: records/W7_10_D6_9_UI_COMPLETION_ACCEPTANCE_2026-12-09.md and records/W7_10_D6_10_SPATIAL_SHELL_ACCEPTANCE_2026-12-09.md.


## 20. D6.11 default UI dual-path progress (2026-12-09)

The default browser UI now ships through both W4.19 delivery paths: the Traditional Bootstrap path (repo `ui/index.html` served directly, always available, no resolver dependency) and a Native Resource Package (`ui-package/` with a strict manifest, pinned PackageRef, compatibility/integrity verification, and an atomic candidate switch at server construction with Traditional fallback on any failure — never a mixed half-switch). The packaged snapshot is served from memory after one-time verification, so post-startup tampering cannot affect serving. Placeholder UI was eliminated in the same slice: notice-only settings cards were removed or replaced with live consent-summary and real appearance/language controls, and the shipped page contains no `尚未實作` placeholder text. Evidence: records/W7_10_D6_11_DEFAULT_UI_PATHS_ACCEPTANCE_2026-12-09.md.


## 21. D6.12 default UI package completion progress (2026-12-09)

The default Native Resource Package now carries the full section-7.1 minimum structure: entries with stable ids/revisions/hashes/sizes/media types/semantic tags and required flags (document + a theme entry extracted from the shipped CSS), required/optional dependency declarations, an explicit conflict list, a trust declaration (`unsigned-development`, signature null), provenance, and named profiles with a validated default profile and parameter snapshot. The resolver verifies every required entry at resolve time and optional entries only when pinned; required dependencies, conflicts, and signed packages fail closed to the Traditional Bootstrap UI rather than being ignored. The checked-in `ui-package/` was rebuilt under this schema and the live server serves its verified snapshot. Evidence: records/W7_10_D6_12_UI_PACKAGE_SPEC_COMPLETION_ACCEPTANCE_2026-12-09.md.


## 22. D6.13 visual-system completion progress (2026-12-09)

The shipped stylesheet is now token-driven: every palette color is a `--ms-*` custom property defined in `:root` (dark defaults byte-identical to the previous palette), with `[data-theme]` light/high-contrast blocks and a `[data-density="compact"]` block consumed by panel/control padding and body font-size. The appearance settings card gained a working profile select (persisted only as a non-sensitive preference), supported by an inline SVG icon sprite used across the rail, launchers, file entries and capsule controls, plus component-state styling (hover/active/disabled/pressed/focus-within) and reduced-motion handling. The Native Resource Package manifest completed its §7.1 structure — semantic tags and required flags per entry, required/optional dependency declarations, an explicit conflict list, a trust declaration (`unsigned-development`, signature null), provenance, and named profiles with a validated default profile and parameter snapshot. The resolver verifies every required entry at resolve time and optional entries only when pinned; required dependencies, conflicts, and signed packages fail closed to the Traditional Bootstrap UI rather than being ignored. Evidence: records/W7_10_D6_13_VISUAL_SYSTEM_ACCEPTANCE_2026-12-09.md.


## 23. D6.15 spatial canvas redraw progress (2026-12-09)

The browser shell now follows the written spatial contract instead of a sketch-only approximation: a bottom SystemRail (raised parallelogram Start tab, launchers, toggles, settings/sign-out) under a WorkspaceCanvas woven with two diagonal axis families whose gradient tails fade at the ends; pointer branch proximity floats the active axis and sinks the other, the crossing center is neutral (wheel does nothing there), and wheel events route by hit region (axes outside scrollable descendants, folder viewport and conversation history keep their own scrolling). AppCapsules anchor at lattice intersection nodes (node buttons launch/focus) with drag/keyboard movement and minimized recall preserved. The Start Folder is a horizontal slot extending from the X center toward the conversation column with a parallel tab spine, containing app launchers and draggable workspace file chips; dropping a chip on the composer creates a pending attachment (source untouched, folder references labelled non-expanding, removable, failed sends mark attachments failed) with keyboard equivalents. The conversation surface is a left overlay column: vertical timeline line with node markers and timestamps, top fade mask that relaxes on focus-within, accent display-name for user entries, sparkle for AI entries, info icon for system entries, and a pinned composer with return-glyph hint. A separate SystemTray surface (live status projections, own focus lifecycle with restore-on-close) and a ContextDock for the current workspace selection complete the L1-L3 surfaces. Evidence: records/W7_10_D6_15_SPATIAL_CANVAS_MD_REDRAW_ACCEPTANCE_2026-12-09.md.
