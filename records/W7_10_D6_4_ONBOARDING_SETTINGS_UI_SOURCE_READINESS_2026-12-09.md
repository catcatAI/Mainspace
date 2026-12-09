# W7.10-D6.4 Onboarding and OS Settings UI — Source Readiness

- Date: 2026-12-09
- Status: SOURCE REVIEW COMPLETE; IMPLEMENTATION ALLOWLIST FROZEN
- Global order authority: plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- Depends on: D6.1 ACCEPTED, D6.2 ACCEPTED; D6.3 code slice exists but live OS-vault acceptance is deferred and remains a release blocker.

## 1. Existing source facts

- ui/server.py already serves a public static shell and GET /api/bootstrap; bootstrap exposes only account_initialized, legacy_data_available boolean and a rotating bootstrap CSRF token.
- POST /api/auth/register requires exact fields display_name/password/operation_id and bootstrap CSRF; it creates account/profile/pair and rotates bootstrap CSRF. It does not issue a session.
- POST /api/auth/login requires password and bootstrap CSRF; it activates the profile Host, sets an HttpOnly/SameSite=Strict cookie, and returns a session CSRF token plus safe profile metadata.
- GET /api/session is private and returns safe profile/pair identity plus session CSRF. All private app/workspace/checkpoint/status/provider routes require session and mutation CSRF/Origin.
- POST /api/auth/logout closes the active Host before revoking sessions and clearing the cookie.
- GET /api/providers, POST /api/providers/credential, and POST /api/providers/credential/delete already exist behind private auth/CSRF. Credential writes fail closed if the OS vault backend is unavailable. No provider invocation exists.
- ui/index.html currently boots directly into /api/session; it has no first-run/login screen, no logout/account surface, no Settings route, and no provider UI.
- D6.3 selected tests cover fake-vault behavior and API redaction. A real OS-vault write/read/delete round-trip remains blocked by the execution safety gate; do not attempt alternate operations to bypass it.

## 2. D6.4 exact implementation allowlist

1. ui/index.html: add first-run registration and returning-user login views; use only existing bootstrap/register/login/session/logout endpoints; no token or password persistence; clear password inputs after use.
2. ui/index.html: keep all private Demo surfaces hidden until /api/session succeeds; hide/clear private state after logout or session expiry.
3. ui/index.html: add an always-reachable-in-authenticated-shell OS Settings surface with account/profile status and provider connection metadata.
4. ui/index.html: provider API-key input is password type, write-only, never prefilled, cleared after submit; only enable credential mutation when secret_store.backend_available is true. Show fail-closed reason/status otherwise. Delete requires explicit confirmation. No provider test/invocation.
5. ui/index.html: show privacy/consent, app permissions, storage and accessibility sections as clearly marked owner-not-yet-implemented/read-only notices. Do not add fake toggles or persist generic settings without canonical owners.
6. tests/test_demo_server.py: add static UI contract tests for onboarding/settings presence, no browser persistence primitives, and write-only provider input. Existing HTTP tests remain authoritative for route auth/CSRF/cookie behavior.
7. docs/LOCAL_ACCOUNT_AUTHENTICATION_AND_PROVIDER_CREDENTIAL_ARCHITECTURE.md, this readiness/allowlist, implementation/acceptance record, plans/MAINSPACE_MASTER_EXECUTION_PLAN.md, PROJECT_STATUS.md, README indexes: update status/evidence and deferred D6.3 release gate.

## 3. Explicit exclusions

- No changes to account/session/SecretStore/provider runtime owners or HTTP routes unless a concrete source defect blocks the listed UI flow; any such defect requires a revised allowlist before code changes.
- No password recovery/reset, legacy-data import, account deletion/export, multiple accounts/profiles, cloud identity, OAuth, LAN binding, browser persistent storage, external provider test/call, API key validation, arbitrary endpoints/model routing.
- No fake persistence for privacy/permissions/storage/accessibility; their canonical owners and schemas do not yet exist.
- No real OS-vault mutation, DBus/secret-tool/UI workaround, package/system installation, system settings change, hardware/kernel/driver/VM, commit or push.

## 4. Acceptance criteria

- Fresh install: bootstrap chooses registration; registration succeeds once; UI then offers login and refreshes bootstrap CSRF before login.
- Returning install: bootstrap chooses login; successful login establishes cookie and private session before any private route is requested.
- Invalid login/register errors are generic and do not expose internal details; password fields clear after submission.
- Authenticated shell shows profile identity and Settings; logout uses existing API and returns to locked public shell; no private workspace/app state remains visible.
- Provider list/status is fetched only after login. Key input is never fetched/rendered back; mutation disabled when vault unavailable; failed write preserves no key in UI and displays fail-closed status; no provider network call.
- Other settings categories explicitly communicate unavailable owner rather than displaying inert controls.
- Exact selected tests and py_compile pass; git diff --check passes. Real-browser end-to-end, OS-vault live operation, recovery and full security matrix remain D6.5/release gates.

## 5. Reference review

- D6.0 architecture: docs/LOCAL_ACCOUNT_AUTHENTICATION_AND_PROVIDER_CREDENTIAL_ARCHITECTURE.md — adopted as normative boundary.
- D6.1/D6.2 acceptance records — verified existing identity/session and HTTP contracts; no reimplementation.
- D6.3 source/progress records — provider endpoints exist, but live vault verification is blocked; UI must visibly fail closed.
- Unified-AI-Project provider/key manager — not adopted; prior audit found plaintext persistence and unsafe URL key patterns.
- No unrelated UI framework or third-party frontend dependency is introduced.
