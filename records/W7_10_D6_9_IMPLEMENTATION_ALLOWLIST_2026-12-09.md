# W7.10-D6.9 UI Completion — Implementation Allowlist

Status: FROZEN BEFORE RUNTIME CHANGES — 2026-12-09
Source review: records/W7_10_D6_9_UI_COMPLETION_SOURCE_READINESS_2026-12-09.md

Allowed:
- `ui/index.html` — language toggle + static/dynamic translation dictionary application, skip link, single-h1 semantics, focus-visible/reduced-motion CSS. No behaviour/gate changes.
- NEW `scripts/install-demo.sh` — prefix-based venv provisioning + launcher generation for the local Demo.
- `tests/test_demo_server.py` — UI contract markers for localization/accessibility/launcher-visible copy.
- `tests/demo_browser_e2e.py` — language-toggle step, accessibility DOM assertions, in-process write-back browser scenario.
- D6.9 acceptance record, architecture section, master plan, PROJECT_STATUS, gap matrix RG-13/RG-14 sync, README indexes.

Forbidden:
- Server/runtime behaviour changes beyond serving the updated static UI; any credential handling by the agent; system-wide package installation (prefix venv only); OS packaging/signing claims; commit/push.

Acceptance follows the source-readiness matrix. Any file beyond this list requires a revised allowlist before editing.
