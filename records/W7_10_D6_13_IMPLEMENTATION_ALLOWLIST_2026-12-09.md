# W7.10-D6.13 Visual System Completion — Implementation Allowlist

Status: FROZEN BEFORE RUNTIME CHANGES — 2026-12-09
Source review: records/W7_10_D6_13_VISUAL_SYSTEM_SOURCE_READINESS_2026-12-09.md

Allowed:
- `runtime/ui_resource_package.py` — completed manifest schema (parameter_definitions, profiles with validated parameters, icons/pointers entries, structured theme tokens with per-profile sets), builder extraction of theme/icons/pointers from the shipped document, resolver effective-parameter computation.
- `ui/index.html` — CSS custom-property refactor with light/high-contrast/compact variable blocks, inline SVG icon sprite + icon'd rail/start/capsule controls, profile select + application logic, component-state and window-decoration CSS. No handler/ID/behaviour changes beyond profile application and aria-pressed sync on toggles.
- `ui-package/` — rebuilt default package under the completed schema.
- `tests/test_ui_resource_package.py` — schema/profile/parameter/theme-consistency tests.
- `tests/test_demo_server.py` — CSS-variable/theme consistency assertions and updated storage-key allowlist (profile preference key).
- `tests/demo_browser_e2e.py` — profile-switch computed-style step and icon presence assertions.
- D6.13 acceptance record, architecture section, master plan, PROJECT_STATUS, README indexes.

Forbidden:
- Placeholder assets or profiles that do not measurably render; signed/dependency-resolution claims; serving unverified assets; any `尚未實作`/notice-only UI; commit/push.

Acceptance follows the source-readiness matrix. Any file beyond this list requires a revised allowlist before editing.
