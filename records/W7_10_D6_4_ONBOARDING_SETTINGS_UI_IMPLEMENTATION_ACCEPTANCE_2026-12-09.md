# W7.10-D6.4 Onboarding and OS Settings UI — Implementation Acceptance

- Date: 2026-12-09
- Scope: bounded first-run/login/logout shell, profile surface and OS Settings projection.
- Source readiness: records/W7_10_D6_4_ONBOARDING_SETTINGS_UI_SOURCE_READINESS_2026-12-09.md
- Frozen allowlist: records/W7_10_D6_4_IMPLEMENTATION_ALLOWLIST_2026-12-09.md
- Status: **IMPLEMENTED + SELECTED TESTED; BOUNDED D6.4 SLICE ACCEPTED**
- Global next-work authority: plans/MAINSPACE_MASTER_EXECUTION_PLAN.md

## 1. Implemented

1. First-run bootstrap chooses registration only when no local account exists; returning installs show login.
2. Registration uses the existing bootstrap CSRF contract and a fresh operation ID. It does not auto-login; the UI refreshes bootstrap state and asks the user to log in.
3. Login uses the existing bootstrap CSRF contract, receives the HttpOnly session cookie, then resolves /api/session before exposing any private app/workspace/checkpoint UI.
4. The authenticated shell displays the owner-issued profile identity and PersonalPair identity. Logout invokes the existing teardown/revocation route and returns to the locked public shell.
5. A private-route 401 clears private UI/editor state and returns to the public authentication shell. No password/session token is written to localStorage, sessionStorage, IndexedDB or document.cookie.
6. Settings provides account/pair status and provider metadata. API-key field is password-typed and write-only; the input clears before network completion and is never populated from GET data.
7. Provider key mutation is deliberately disabled even when backend import status is true: D6.3 live OS-vault write/read/delete acceptance remains deferred and is a Demo release blocker. No provider invocation or key validity check.
8. Privacy/consent, app permissions, full storage preferences and appearance/language/accessibility are explicitly marked not implemented because their canonical owners are not integrated. No fake toggles or generic settings persistence were added.

## 2. Exact verification

- python3 -m py_compile ui/server.py tests/test_demo_server.py — PASS.
- node --check on extracted inline UI script — PASS.
- Selected suite:
  python3 -m pytest -q tests/test_demo_server.py tests/test_local_identity.py tests/test_session.py tests/test_secret_store.py tests/test_provider_connections.py tests/test_demo_host.py tests/test_demo_checkpoint.py
  — **104 passed in 7.61s**.
- git diff --check — PASS.
- Static UI contract tests verify onboarding/settings elements, no browser persistent storage primitives, password key input and hard-disabled live vault mutation.

## 3. Acceptance boundary and residuals

Accepted: UI implementation slice and its static/HTTP integration contracts.

Not claimed:
- No real browser E2E was executed. D6.5 must test first-run, returning login, logout, restart/locked state, expired session and private route denial in a real supported browser.
- D6.3 live OS credential round-trip remains deferred and blocks Demo release. The UI intentionally cannot store provider keys.
- Recovery/password reset, legacy anonymous workspace/checkpoint import, account deletion/export and backup/restore remain D6.5 or later.
- Privacy/consent, app permission, storage and accessibility settings owners remain unimplemented; the UI states this rather than exposing nonfunctional controls.
- No external provider call, real API key, cloud/LAN, system setting, package/system Python, hardware/kernel/driver/VM change.
- No commit or push.

## 4. Phase-end issue register

- Confirmed release blocker: D6.3 live OS-vault write/read/delete acceptance cannot be completed through the current execution channel. Preserve fail-closed behavior and disabled key UI; do not seek a bypass.
- Confirmed coverage gap: no real-browser E2E for onboarding/session-cookie/UI lifecycle; assigned to D6.5.
- Confirmed product-owner gap: canonical owners for privacy/consent, app permissions, full storage preferences and accessibility settings are not integrated; keep their controls absent.
- Accepted limitation: local single-installation account is not multi-user OS isolation or remote identity.
- No new runtime/server API defect was found that required expanding the frozen D6.4 allowlist.

## 5. Next

Proceed to W7.10-D6.5 recovery, legacy-data decision/migration, browser E2E and security acceptance. D6.3 remains a separate release blocker; D6.5 cannot silently waive it.
