# W7.10-D6.14 Spatial Canvas Redraw — Implementation Allowlist

Status: FROZEN BEFORE RUNTIME CHANGES — 2026-12-09
Source review: records/W7_10_D6_14_SPATIAL_CANVAS_REDRAW_SOURCE_READINESS_2026-12-09.md

Allowed:
- `ui/index.html` — bottom system rail geometry, axis SVG layer + wheel routing, lattice-anchored capsules + node buttons, conversation column redraw (fade timeline, sparkle entries, composer), start-tab styling. All existing IDs/handlers preserved.
- `tests/demo_browser_e2e.py` — spatial assertions (bottom rail, axis layers respond to wheel, node focus, conversation entry styles by class).
- `tests/test_demo_server.py` — UI contract markers for the redrawn shell elements.
- D6.14 acceptance record, architecture section, master plan, PROJECT_STATUS, README indexes.

Forbidden:
- Backend behaviour/route/schema changes; conversation persistence; any placeholder/decorative-only controls (every visible control must work); commit/push.

Acceptance follows the source-readiness matrix. Any file beyond this list requires a revised allowlist before editing.
