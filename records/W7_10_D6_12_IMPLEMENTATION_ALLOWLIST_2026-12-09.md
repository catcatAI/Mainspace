# W7.10-D6.12 UI Package Spec Completion — Implementation Allowlist

Status: FROZEN BEFORE RUNTIME CHANGES — 2026-12-09
Source review: records/W7_10_D6_12_UI_PACKAGE_SPEC_COMPLETION_SOURCE_READINESS_2026-12-09.md

Allowed:
- `runtime/ui_resource_package.py` — completed manifest schema (tags/required, dependencies required/optional, conflicts list, profiles+default_profile, trust), theme-entry extraction in the builder, required-entry verification with lazy optional entries, profile-aware resolution result.
- `ui-package/` — regenerated default package under the completed schema (builder CLI).
- `ui/server.py` — record effective profile in package status only; no serving/gate changes.
- `tests/test_ui_resource_package.py` — completed-schema, theme-entry, laziness and dependency tests.
- `tests/test_demo_server.py` — nonexistent-package Traditional fallback assertion.
- D6.12 acceptance record, architecture section, master plan, PROJECT_STATUS, README indexes.

Forbidden:
- Claiming signed/trusted packages, dependency resolution, parameter consumption, or multi-package composition; serving unverified assets; any placeholder UI; commit/push.

Acceptance follows the source-readiness matrix. Any file beyond this list requires a revised allowlist before editing.
