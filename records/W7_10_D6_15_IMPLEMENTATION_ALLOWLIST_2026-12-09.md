# W7.10-D6.15 Spatial Canvas MD-Faithful Redraw — Implementation Allowlist

Status: FROZEN BEFORE RUNTIME CHANGES — 2026-12-09
Source review: records/W7_10_D6_15_SPATIAL_CANVAS_MD_REDRAW_SOURCE_READINESS_2026-12-09.md
Normative: docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md sections 2.2, 2.3.1, 3.4.1, 3.10, 3.10.1, 3.10.2

Allowed:
- `ui/index.html` — bottom rail geometry, woven-axis SVG layer with branch hit-testing/depth states/wheel routing, lattice node buttons, Start Folder slot+parallel tab redraw with draggable file chips, pending attachment list in the conversation composer, conversation timeline redraw (fade mask, timestamps, node markers, sparkle/name/system entries), ContextDock bar, SystemTray surface, focus-restoration for overlays. All existing IDs/handlers/routes preserved.
- `tests/demo_browser_e2e.py` — MD-detail assertions (neutral-center wheel no-op, axis scroll translation, tray focus restore, folder drag-drop pending attachment, context dock appearance).
- `tests/test_demo_server.py` — UI contract markers for tray/context-dock/pending-attachments/axis layers.
- D6.15 acceptance record, architecture section, master plan, PROJECT_STATUS, README indexes.

Forbidden:
- Backend behaviour/route changes; attachment auto-send or source mutation; conversation persistence claims; placeholder/decorative-only controls (every new control must function); commit/push.

Acceptance follows the source-readiness matrix. Any file beyond this list requires a revised allowlist before editing.
