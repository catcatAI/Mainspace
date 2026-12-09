# W7.10-D6.10 Spatial Shell UI — Implementation Allowlist

Status: FROZEN BEFORE RUNTIME CHANGES — 2026-12-09
Source review: records/W7_10_D6_10_SPATIAL_SHELL_SOURCE_READINESS_2026-12-09.md
Note: the D6.9 i18n/accessibility script was applied before this slice was scoped; its edits remain and this allowlist covers the spatial restructuring on top of it.

Allowed:
- `ui/index.html` — spatial shell markup (rail/canvas/conversation dock/start folder), layout CSS, capsule management JavaScript, conversation composer wiring to the existing invoke route. All existing element IDs and handlers preserved.
- `tests/demo_browser_e2e.py` — spatial assertions (rail/canvas/capsule drag+minimize, start folder, conversation denied-send) and write-back in-process scenario if included.
- `tests/test_demo_server.py` — UI contract markers for spatial shell elements.
- `scripts/install-demo.sh` (from D6.9 scope, still pending) — prefix venv installer + launcher, smoke-verified.
- D6.9/D6.10 acceptance records, architecture section, master plan, PROJECT_STATUS, gap matrix, README indexes.

Forbidden:
- Backend behaviour/route/schema changes; new persistence of conversation content; credential handling by automation; commit/push.

Acceptance follows the source-readiness matrix. Any file beyond this list requires a revised allowlist before editing.
