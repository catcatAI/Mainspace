# W7.10-D6.4 Implementation Allowlist

Status: FROZEN BEFORE CODE CHANGES — 2026-12-09
Source review: records/W7_10_D6_4_ONBOARDING_SETTINGS_UI_SOURCE_READINESS_2026-12-09.md

Allowed files:
- ui/index.html
- tests/test_demo_server.py
- docs/LOCAL_ACCOUNT_AUTHENTICATION_AND_PROVIDER_CREDENTIAL_ARCHITECTURE.md
- records/W7_10_D6_4_ONBOARDING_SETTINGS_UI_SOURCE_READINESS_2026-12-09.md
- records/W7_10_D6_4_IMPLEMENTATION_ALLOWLIST_2026-12-09.md
- New D6.4 implementation/acceptance record
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- PROJECT_STATUS.md
- docs/README.md, records/README.md, ui/README.md

Allowed behavior: client-side onboarding/login/logout and Settings projection using existing authenticated endpoints; profile display; provider metadata and write-only credential form gated by vault availability; honest unavailable notices for settings owners not implemented.

Forbidden: changes to runtime auth/secret/provider owners and server routes, persistent browser storage, password/token caching, generic unowned settings persistence, real provider invocation, live vault mutation, alternate route around execution safety gate, system/package/hardware changes, commit/push.

Acceptance: follow readiness record section 4; exact selected tests only; no real-browser/OS-vault claim without evidence.
