# W7.10-D6.15 Spatial Canvas MD-Faithful Redraw — Acceptance

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)** — the shell now implements the written contract surface from `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md` (sections 2.2, 2.3.1, 3.4.1, 3.10-3.10.2) as drawn in the user's sketches, superseding the D6.14 sketch-only interpretation (which was never accepted on its own). Native WindowManager/IME runtime remains a separate gated workstream; this is the browser presentation of the same semantic contract.
- Source review + allowlist: `records/W7_10_D6_15_SPATIAL_CANVAS_MD_REDRAW_SOURCE_READINESS_2026-12-09.md`, `records/W7_10_D6_15_IMPLEMENTATION_ALLOWLIST_2026-12-09.md`

## Implemented per the MD (not from sketches alone)

- **Layers (§2.2):** L0 canvas with woven axis field; L1 bottom SystemRail (Start tab raised parallelogram, launchers, toggles, settings/sign-out at rail end — OS-owned geometry above canvas, below overlays); L3 conversation surface as a left overlay column; L4 capsules; L5 settings/start-folder/tray overlays with focus capture.
- **SystemTray (§2.2.1):** separate recallable OS surface (rail button) with its own focus lifecycle, showing live projections (host/runtime, configured credentials, active consent count) fetched from existing routes; closing restores prior focus.
- **X Navigator (§3.10):** two diagonal SVG axis families with gradient-faded tails; pointer branch hit-testing floats the active axis and sinks the other (dataset-driven opacity/width), crossing-center and off-branch space are neutral (no scroll, no depth change); wheel routes only to the active axis while scrollable descendants (capsule bodies, conversation list, folder card, textareas) keep native scrolling; leaving the canvas returns to neutral. App nodes sit at lattice intersections with capsules extending right as ribbons.
- **Start Folder (§3.10.1):** horizontal slot anchored left-of-center extending toward the conversation side, parallel tab spine sharing the folder material/border, app chips plus workspace file chips; folder scrolling is viewport-local and never routed to the axes.
- **Folder → Conversation handoff (§3.10.2):** draggable file chips (dragstart/dragover-accept/drop/dragend with cancel-safe cleanup), keyboard-equivalent add buttons, pending attachment chips (name/size/source path/remove, folder references labelled non-expanding), send-time inclusion only for file attachments through the existing gated invoke (server reads via DemoWorkspace), failed sends mark attachments failed and keep them, successful sends clear submitted file attachments; sources are never mutated.
- **Conversation timeline (§3.4.1):** vertical timeline line with per-entry node markers and timestamps, top fade mask that relaxes while focus is inside the list, accent display-name for user entries, sparkle icon for AI entries, info icon for system entries, composer pinned at the bottom with sparkle + return glyph; history scroll and axis scroll are routed by hit region and never cross-trigger.
- **ContextDock (§2.2 L2/§3.3):** contextual bar appears with a workspace selection (path label from the real selection state) offering add-to-conversation (same pending-attachment path), focus-workspace, and delete-through-existing-flow actions; hidden with no selection.
- **Focus restoration (§2.3.1):** Settings, Start Folder and Tray capture the previously focused element on open and restore it on close (fallback to their rail opener).

## Evidence

```
python3 -m pytest -q <selected files>
# 182 passed

PYTHONPATH=/tmp/opencode/pw python3 tests/demo_browser_e2e.py
# E2E_ALL_OK (32 steps incl. axis_node_and_wheel_scroll with neutral-center no-op + branch transform assertion,
# system_tray_open_close_focus_restore, context_dock_and_folder_handoff, writeback_browser_invoke_confirm)

Live server restarted onto the rebuilt package; served bytes verified equal to the packaged asset (modulo CSP nonce).
py_compile / node --check / git diff --check: passed
```

Bugs found by the new E2E coverage and fixed in this slice: slot anchoring computed while the canvas was hidden (negative/clipped positions — now falls back to reference dimensions and clamps), wheel over neutral/capsule-header areas leaking page scroll (now routed: scrollable descendants keep native scroll, everything else over the canvas is preventDefaulted by region), and settings-close clearing the consent purpose used by the conversation sender (purpose now persisted in page memory at grant time).

## Limitations (declared)

- Conversation history remains session-memory only (no persistence backend yet); folder attachments are reference-only until send-time server reads.
- Axis geometry (angles/spacing/topology) follows the sketch proportions; the MD explicitly leaves exact geometry to interactive prototyping — this is the first interactive prototype, not a frozen geometric spec.
- Native focus arbitration/IME/WindowManager runtimes remain separate gated workstreams (W4.11/W4.13); browser focus behavior is the presentation-layer equivalent for this Demo surface.
