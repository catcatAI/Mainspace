# W7.10-D5.1 — Identity, Account, Credential and Settings Gap Audit

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — source-backed gap audit; implementation NOT STARTED  
**Scope:** Local Demo and the existing identity/session/provider/configuration foundations. This audit does not add login, account registration, API-key storage, or network exposure.

## 1. Executive finding

W7.10-D0–D5 is a usable **local software pilot**, not a complete end-user OS/product onboarding flow. The Demo currently has no login, registration, account/profile switch, logout/lock, recovery, provider/API-key management, or integrated user settings screen.

There are isolated lower-level mechanisms, but none is an end-to-end account/authentication system:

| Existing mechanism | What it actually does | What it does not do |
|---|---|---|
| runtime/session.py / SessionManager | In-process BOOT/USER/KIOSK session lifecycle and resource metadata | No password, account store, login, authentication, authorization, persistence, or mapping to Demo HTTP requests |
| runtime/wire/identity.py | Linux AF_UNIX SO_PEERCRED same-effective-UID peer authentication for WireHost | Not web login, not account registration, not a portable identity service, not provider credential storage |
| Demo /api/session | Returns a process-random CSRF token | Not a user session, bearer credential, identity, or authentication |
| Demo Host/Graph app identity | Application/version/instance/workspace owner identity | Not human user identity; does not bind a logged-in user or Personal AI pair |
| Demo loopback/Host/Origin/CSRF/CSP checks | Local HTTP surface restriction and browser request/markup hardening | Not authentication, authorization, same-OS-user isolation, sandboxing, or protection from local malware |

## 2. Direct source evidence

### 2.1 Demo UI and HTTP adapter

- ui/index.html has Workspace, Checkpoint, Engineering Calculator, Text Editor and File Manager panels. There is no login/register/profile/settings/provider/key panel.
- Front-end startup obtains /api/session and stores the returned csrf_token in a JavaScript variable. It immediately calls /api/status, /api/apps and /api/workspace; no authenticated principal is established.
- ui/server.py generates one process-lifetime CSRF token in DemoHTTPServer. GET /api/session returns it.
- do_GET serves status, app catalog, workspace, doctor, metrics, events and diagnostics without checking a user session/principal.
- do_POST checks exact Host, Origin and the process CSRF token. This is useful browser-origin/CSRF hardening, but any caller that obtains the token is not thereby authenticated as a user.
- The server deliberately binds only to 127.0.0.1. This prevents direct LAN binding but does not authenticate local callers or isolate processes under the same OS account.
- There is no account-specific owner namespace in Demo startup; the host creates one local workspace owner for the process/root.

### 2.2 Existing identity/session source

- runtime/session.py stores mutable in-memory Session objects in a dict keyed by caller-provided session_id. open() returns an existing object for a duplicate ID. There is no credential verifier or authenticated source for that ID. It is a resource/session lifecycle helper only.
- runtime/wire/identity.py obtains kernel peer PID/UID/GID from SO_PEERCRED, enforces one expected UID and derives a local UID principal for an AF_UNIX connection. This is a real local transport identity mechanism, but only for that Wire socket boundary.
- docs/AI_PERSONAL_PAIRING_AND_CONTEXT_CONTINUITY_CONTRACT.md specifies the intended canonical domains: UserProfileRef, PersonalAIRef, PersonalPairRef, Conversation/Task/Agent/Model execution refs. It explicitly says one user profile ↔ one stable Personal AI pair, and multi-user/context isolation are separate. Its status remains design only; Runtime implementation is not authorized.
- The identity/persona reference in Unified-AI-Project (docs/03-technical-architecture/identity-and-workshop-persona.md) demonstrates per-user identity naming and an explicit handover path, but uses a user_id request context and JSON identity store; it is not a credential authentication system and must not be copied as one.

### 2.3 Provider keys and settings

- The Demo source tree has no provider key vault, API-key CRUD route, keyring adapter, secret redaction policy for UI/API responses, provider connection test, or provider/model selection UI.
- pyproject.toml declares only project metadata and the CLI entry point; it declares no cryptographic/keyring dependency.
- runtime/session.py resource quotas are not user preferences or application settings.
- Demo checkpoint stores workspace manifest and app-state markers. It must never become a place to serialize provider secrets, password hashes, login tokens, or encryption master keys.

## 3. Risk classification

| ID | Finding | Severity for a local pilot | Required response |
|---|---|---:|---|
| ID-01 | No account creation/login/unlock/logout/lock/recovery | High product gap | Add a coherent local account lifecycle before calling onboarding complete |
| ID-02 | Demo API has no authenticated principal; GET and POST are not bound to a user | High security/ownership gap | Add server-side session authentication and require it on every private route |
| ID-03 | CSRF token is incorrectly easy to mistake for a login/session token | High design-confusion risk | Keep CSRF separate and bind it to an authenticated server-side session |
| ID-04 | One process workspace is not partitioned by UserProfileRef | High multi-user/data-isolation gap | Bind workspace, settings, app instances and PersonalPair to authenticated profile owner/generation |
| ID-05 | No API-key/credential vault or provider configuration flow | High AI integration gap | Add secret-store interface + platform adapter; secrets never round-trip to browser or checkpoint |
| ID-06 | No profile/preferences/settings owner or settings UI | Medium/high product gap | Add versioned per-user settings with canonical owners and typed routes |
| ID-07 | No role/permission/consent/action-approval integration | High authority gap for later external tools | Bind capabilities and approvals to authenticated principal/profile/pair; default deny |
| ID-08 | No browser real-user flow tests | Medium acceptance gap | Test register/login/lock/logout/restart/recovery and route authorization with deterministic fixtures |
| ID-09 | No provider status/connection test/model routing UI | Medium AI usability gap | Keep provider metadata separate from secrets; show availability/errors/provenance |
| ID-10 | No migration/backup/export/recovery contract for account and secret metadata | Medium/high continuity gap | Specify backup, restore, password reset, key rotation and schema migration before release |

## 4. Required identity and credential separation

The next implementation must not conflate:

1. Local account authentication — verifies a human unlocking/signing into this Mainspace installation.
2. UserProfileRef — canonical Mainspace user/profile identity and generation after authentication.
3. PersonalAIRef / PersonalPairRef — one stable personal AI relationship per user profile; model/provider changes do not replace it.
4. Mainspace SessionRef — a revocable authenticated session with expiry and server-side owner binding.
5. Provider credential — API key/OAuth token owned by a provider connection and scoped to a user/profile; never the user's login password.
6. ModelExecutionRef — provider/model invocation identity; not a user or PersonalAI identity.
7. App/Workspace owner identity — app instance and workspace authority must be bound to the authenticated profile, not caller-supplied strings.

A CSRF token, session ID, email address, display name, provider name, model name, AppInstanceRef or caller-supplied user_id must never authenticate a user.

## 5. Required system path (target, not yet implemented)

First launch
  → Local account registration OR unlock existing local account
  → Password verification / optional OS-native unlock
  → authenticated Mainspace SessionRef
  → resolve exact UserProfileRef + generation
  → resolve exactly one PersonalPairRef for that profile
  → activate that profile's Workspace/settings/permissions
  → Mainspace Shell / app launcher / Graph apps
  → Settings
       ├─ Profile & identity
       ├─ Login, lock, logout, recovery
       ├─ AI provider connections
       │    ├─ add/update/delete key (write-only secret input)
       │    ├─ test connection
       │    ├─ select model / routing policy
       │    └─ revoke/rotate credential
       ├─ Privacy, consent & external-tool approvals
       ├─ Application permissions
       ├─ Workspace/storage preferences
       └─ Appearance/accessibility/language

Registration and first-run setup must create the account, UserProfileRef, PersonalAIRef/PersonalPairRef, initial private Workspace owner and default settings as one recoverable onboarding transaction (or an explicitly staged flow with a resumable journal). A partial failure must not leave an account that cannot unlock or a profile whose workspace/pair belongs to another identity.

For this local-first Demo, the initial scope should be one local account per installation, with architecture fields that can support multiple profiles later. Do not claim secure multi-user OS isolation: separate OS users/process sandboxing are future platform boundaries.

## 6. Security requirements before implementation

- Passwords: use a reviewed password KDF (Argon2id preferred; scrypt only if a dependency/compatibility review justifies it); per-account random salt, versioned parameters, constant-time verification, bounded login rate and generic failure messages. Never log or store plaintext passwords.
- Session: high-entropy opaque random token; server-side hashed token record; expiry, idle timeout, rotation on login/privilege changes, revoke on logout/lock/password change; HttpOnly, SameSite=Strict cookie and CSRF bound to the session. Do not put auth tokens in localStorage or URLs.
- HTTP: every private GET and POST route must require a valid session; public routes are an explicit allowlist (static login page, bootstrap status, login/register endpoints). Validate Origin/Host; no permissive CORS; reject unauthenticated access by default.
- Secret storage: use OS credential vault where available (Linux Secret Service, macOS Keychain, Windows Credential Manager) behind one typed SecretStore interface. If unavailable, fail closed until a separately reviewed encrypted-vault/passphrase flow exists. Never fall back to plaintext JSON, environment dumps, workspace files, logs, checkpoint payloads or browser-readable responses.
- API key UI: masked/write-only; after save return metadata only (provider, label, last four chars if policy permits, validation status, creation/rotation time). Never provide a “show full key” endpoint.
- Provider actions: explicit user approval for external calls; distinguish credential presence from permission to send data. Bind provider, model, purpose, data classification, consent and action provenance.
- Data isolation: profile owner/generation must be validated on every workspace, setting, conversation, Personal AI, app instance and credential lookup. Switching profile clears old UI/transient context before publishing the new profile.
- Recovery: local password reset/recovery key, vault backup/restore and credential re-entry behavior must be specified. Do not claim encrypted backup if the key material is not recoverable.
- Audit: record security events without secrets (registration, login success/failure, lock/unlock, logout, credential add/replace/revoke, provider test, permission grants/revokes).

## 7. Demo completion impact

D0–D5 remain correctly accepted as the earlier local runtime pilot. They do not become false failures, but the phrase “Demo complete” must be qualified: the current artifact is a local three-app runtime/workspace/checkpoint pilot, not a complete first-run user product.

The user has now made account login/registration, API-key/provider management and integration with system functions explicit acceptance requirements. Therefore a new W7.10-D6 work package is required before the user's requested Demo can be called end-user usable.

D6 should be split into:
- D6.0 architecture/source-readiness review and exact implementation allowlist;
- D6.1 local account/profile/session owner and first-run registration/login/lock/logout;
- D6.2 authenticated route enforcement and owner binding across Workspace, app lifecycle, settings and checkpoint;
- D6.3 provider connection + write-only API key management backed by an approved SecretStore;
- D6.4 Settings UI and first-run onboarding integration (profile, AI provider, privacy/permissions, storage and appearance);
- D6.5 migration/recovery/security test matrix and real-browser end-to-end acceptance.

No network exposure, cloud sync, external OAuth, multi-user OS isolation, real external AI calls, or OS keychain mutation should be added without the exact design/adapter review and separate scope authorization.

## 8. Acceptance checklist

- [ ] First run presents Create local account / Unlock existing account.
- [ ] Registration creates exactly one profile and one PersonalPair; duplicate account and partial-failure recovery are covered.
- [ ] Login establishes an authenticated session; wrong password, expired/replayed/revoked session fail closed.
- [ ] Lock/logout revoke access and clear transient UI/context; restart requires unlock.
- [ ] Every private GET/POST route rejects missing/invalid session, including status, apps, workspace, metrics, events and checkpoint.
- [ ] CSRF is session-bound and is not accepted as identity.
- [ ] Workspace/app/settings/checkpoint/credentials are owner-bound to UserProfileRef generation.
- [ ] Provider credentials can be added/replaced/revoked/tested; secret values never appear in GET responses, logs, UI DOM after submission, Workspace, checkpoints or crash reports.
- [ ] Provider/model selection changes ModelExecutionRef, not PersonalAIRef/PersonalPairRef.
- [ ] External tool/provider calls require explicit policy/consent and have provenance.
- [ ] Settings changes persist, validate schema/revision, and are scoped to the active profile.
- [ ] Backup/recovery, migration, password reset and key rotation have deterministic tests.
- [ ] Real browser flow covers registration → logout → login → provider key setup → app operation → lock → restart/unlock.
- [ ] No LAN/cloud dependency is required for local account and local Demo operation.

## 9. Source boundaries and references

- Mainspace canonical pair contract: docs/AI_PERSONAL_PAIRING_AND_CONTEXT_CONTINUITY_CONTRACT.md (W5.0 design only).
- Mainspace session helper: runtime/session.py and tests/test_session.py.
- Local Wire peer identity: runtime/wire/identity.py and tests/wire/test_identity_policy.py.
- Demo HTTP and UI: ui/server.py, ui/index.html, tests/test_demo_server.py.
- Unified-AI-Project identity/persona source: docs/03-technical-architecture/identity-and-workshop-persona.md, reviewed as a per-user identity/name/handover pattern only; not a password authentication or credential vault solution.
- Unified AI detailed source review: records/W5_0_UNIFIED_AI_PROJECT_REFERENCE_REVIEW_2026-12-08.md.
- Product/UI and account-management comparisons must be added to docs/MAINSPACE_REFERENCE_CATALOG.md when D6.0 performs its source review; do not treat the current catalog's AI pairing entries as a login UI design.
