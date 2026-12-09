# W7.10-D6.10 Spatial Shell UI — Acceptance

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)** — the browser UI is now a spatial shell (rail + canvas capsules + conversation dock + start folder) instead of a scrolling panel stack, with every pre-existing ID, handler and backend route preserved. This is the web presentation of the W4.10a contract surface, not the native WindowManager/IME runtime.
- Source review + allowlist: `records/W7_10_D6_10_SPATIAL_SHELL_SOURCE_READINESS_2026-12-09.md`, `records/W7_10_D6_10_IMPLEMENTATION_ALLOWLIST_2026-12-09.md`

## Implemented

- SystemRail: app launchers (existing `loadApps` list moved into the rail), Start, Workspace/Save toggles, Conversation toggle, Settings and Sign-out (moved, listeners preserved), language select stays in the always-visible top row.
- WorkspaceCanvas: Calculator/Text Editor/File Manager/Workspace/Checkpoint panels live in draggable AppCapsules (pointer drag, keyboard arrows, focus raises z-order, minimize-to-rail with refocus-on-relaunch, position/size persisted in non-sensitive localStorage layout). Capsule visibility syncs from the existing `loadStatus` panel-hidden truth in one place, with focus-on-show so newly launched apps come to front.
- Start Folder overlay mirroring rail launchers (cloned buttons dispatch to the originals) with Workspace/Save/Conversation shortcuts and Esc close.
- Conversation dock: in-memory timeline (explicitly not persisted) whose composer sends through the existing consent+credential-gated invoke route using the provider card's selection; denied sends render as system entries. No new backend route.
- Settings became a fixed overlay; mobile fallback stacks capsules statically.

## Evidence

Browser E2E (23 steps, `E2E_ALL_OK`) now additionally proves: rail/canvas presence, language toggle, capsule drag (bounding-box delta), minimize + rail refocus, start-folder open/close, conversation denied-send entry, and the in-process write-back browser flow (save fake credential → grant read+write → invoke → confirm write → file readable in the workspace capsule). Selected pytest regression passes (see master plan record). A product bug found by the E2E conversation step — settings-close clearing the consent purpose used by the conversation sender — was fixed by persisting the granted purpose in page memory and not clearing it on settings close (lock still clears all transient state).

## Limitations

- Conversation history is session-memory only by design; no persistence/sync (Unified AI runtime remains a separate workstream).
- Capsule overlap is real windowing behavior: occluded controls require focusing the capsule first (header/body click), which E2E exercises via dispatcher events.
- Native WindowManager/DisplayMapping/Input runtimes, docking/snapping, and multi-monitor behavior are not claimed; this is the browser presentation layer of the accepted spatial contract.
