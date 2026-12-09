# W7.10-D6.0 — Local Account, Authentication, Provider Credential and Settings Architecture Review

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — architecture/source-readiness review only  
**Implementation:** NOT STARTED  
**Normative design:** docs/LOCAL_ACCOUNT_AUTHENTICATION_AND_PROVIDER_CREDENTIAL_ARCHITECTURE.md

## Findings

1. D5.1 gap audit is confirmed. No account authentication or provider secret vault is present in the Demo.
2. runtime/session.py is an in-process resource/session tracker; runtime/wire/identity.py authenticates same-UID Linux AF_UNIX peers only. Neither is a browser account system.
3. runtime/policy.py and runtime/policy_capability.py provide typed WindowManager/Workspace capability policy only. They do not authenticate human principals or authorize external provider disclosure.
4. runtime/trust.py is an app trust manifest/path allowlist, not package signature verification, account identity or sandbox.
5. W5.0 Personal AI contract defines canonical UserProfileRef ↔ PersonalAIRef/PersonalPairRef continuity, but remains design-only.
6. SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT requires an OS-owned stable settings route and classifies credentials/recovery material as restricted.
7. Exact Demo HTTP inventory:
   - GET: /, /api/session, /api/checkpoint, /api/status, /api/apps, /api/workspace, /api/doctor, /api/metrics, /api/events, /api/why.
   - POST: /api/checkpoint/save, /api/checkpoint/configure, /api/apps/start, /api/apps/invoke, /api/apps/stop, /api/workspace/list, /api/workspace/read, /api/workspace/write, /api/workspace/create-file, /api/workspace/create-directory, /api/workspace/rename, /api/workspace/delete, /api/shutdown.
   Every private route currently lacks a Mainspace authenticated principal. D6.2 must gate every route, not just the visible UI.
8. Current host dependency observation (read-only): cryptography importable; gnome-keyring-daemon executable present; DBUS_SESSION_BUS_ADDRESS set; secret-tool, Python keyring, secretstorage, argon2 and bcrypt absent. This does not prove an unlocked/usable Secret Service. No credential/keyring item was read/written and no package was installed.
9. pyproject.toml has no explicit runtime cryptography/keyring/KDF dependency declaration. D6.3 must freeze supported dependency/version/platform matrix before implementing secret storage.

## Architecture decision

- First-run local registration and returning-user unlock are mandatory for end-user Demo.
- LocalAccountRef, UserProfileRef, MainspaceSessionRef, PersonalAIRef/PersonalPairRef, WorkspaceRef, ProviderConnectionRef, SecretRef and ModelExecutionRef are separate identities.
- Initial Demo is one local account per installation. No claim of secure multi-user OS isolation.
- Registration recoverably binds account → profile → one PersonalPair → Workspace → settings before unlocking the shell.
- Every private GET/POST route requires a server-side authenticated session. CSRF remains separate.
- Provider metadata and secret bytes are separate owners. API key input is write-only; secrets never enter Workspace, CAS, Checkpoint, logs, GET responses or browser persistent storage.
- Prefer verified OS credential vault adapters. If unavailable, use only a separately reviewed encrypted local vault; otherwise provider key storage fails closed. Never plaintext fallback.
- Settings is OS-owned and reachable without AI/apps; canonical profile/provider/consent/policy/Workspace/accessibility owners retain authority.

## Exact next slices

- D6.1 LocalAccountOwner/UserProfileOwner/AuthSessionOwner and recoverable first-run transaction.
- D6.2 All-route authentication gate + authenticated profile owner binding for Workspace/app/checkpoint.
- D6.3 ProviderConnectionOwner + SecretStore and provider connection/key lifecycle.
- D6.4 Login/register/unlock and OS-owned Settings UI.
- D6.5 migration/recovery/security matrix and real-browser E2E acceptance.

## Exclusions

No LAN bind, cloud account, remote SSO/OAuth, sync, external AI invocation, OS keychain mutation, multi-user OS isolation, VM, kernel, driver or hardware work. D6.0 is architecture only.

## Validation

- Source inspection and exact route inventory — PASS.
- Host keyring/dependency availability check was read-only — PASS; availability is inconclusive for a usable unlocked Secret Service.
- git diff --check — PASS.
- Master Plan and PROJECT_STATUS each contain exactly one NEXT.
