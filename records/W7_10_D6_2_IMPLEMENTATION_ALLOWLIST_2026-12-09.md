# W7.10-D6.2 Implementation Allowlist

- Status: **FROZEN BEFORE D6.2 RUNTIME CHANGES**
- Readiness evidence: records/W7_10_D6_2_HTTP_AUTH_AND_PROFILE_BINDING_SOURCE_READINESS_2026-12-09.md

## Exact allowlist

1. runtime/local_identity.py — add a non-secret installed identity snapshot accessor only if required for composition; keep token/session owner semantics stable.
2. runtime/demo_host.py — accept validated profile identity/generation; derive profile-private Workspace path; bind WorkspaceRef and GraphApplicationSupervisor owner to exact profile; preserve installation-level CAS/Registry.
3. ui/server.py — locked bootstrap, lazy profile host activation, strict public/private route allowlist, HttpOnly session cookie, session-bound CSRF, login/register/logout API, private-route middleware, lock/shutdown lifecycle.
4. tests/test_local_identity.py — only if the identity accessor requires focused coverage.
5. tests/test_demo_host.py — profile-derived workspace root and Graph owner identity.
6. tests/test_demo_checkpoint.py — profile-specific checkpoint owner/root binding and mismatch denial.
7. tests/test_demo_server.py — authenticated fixtures, public route allowlist, every private route denial matrix, cookie/CSRF/Origin/Host/session/logout/restart/legacy isolation.
8. docs/LOCAL_ACCOUNT_AUTHENTICATION_AND_PROVIDER_CREDENTIAL_ARCHITECTURE.md — route/session/owner details and transitional UI boundary.
9. records/W7_10_D6_2_HTTP_AUTH_AND_PROFILE_BINDING_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md — evidence and closure.
10. plans/MAINSPACE_MASTER_EXECUTION_PLAN.md, PROJECT_STATUS.md, docs/README.md, records/README.md — phase status/index only.

## Excluded

- ui/index.html and visual login/settings UI (D6.4).
- ProviderConnectionOwner/SecretStore, keyring, credential write endpoints (D6.3).
- Recovery/password reset, account deletion/export (D6.5/post-Demo).
- Automatic legacy workspace adoption; old workspace/checkpoints must remain untouched. Explicit copy/import UI is later.
- New dependencies, LAN bind, CORS, OAuth/cloud, external AI, hardware/kernel/driver/VM.
- Changes to runtime/session.py, checkpoint schema, app descriptors, app code, or unrelated subsystems.

## Acceptance scope

Implement every route and owner-binding oracle in the D6.2 source-readiness record. Keep the HTTP server single-threaded. No compatibility bypass for tests or local callers. Private routes fail closed before owner access. Profile-derived storage paths accept only owner-issued validated IDs. Legacy anonymous data is preserved and inaccessible until an explicit migration action is implemented later.


## Result

ACCEPTED 2026-12-09. The exact allowlist was implemented; no excluded files/features were pulled into D6.2. Evidence: records/W7_10_D6_2_HTTP_AUTH_AND_PROFILE_BINDING_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md.
