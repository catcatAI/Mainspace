# W7.10-D6.10 Spatial Shell UI — Source Readiness

- Date: 2026-12-09
- Status: SOURCE REVIEW COMPLETE; IMPLEMENTATION ALLOWLIST FROZEN (companion record)
- User direction this session: the current UI is only a placeholder panel stack; build the real spatial UI. This supersedes the i18n-only framing of the just-applied D6.9 script (localization/accessibility edits already landed and remain: language toggle, skip link, focus-visible, reduced-motion, aria-label fix).

## Findings

- The shipped `ui/index.html` lays out auth + settings + status + checkpoint + app panels + workspace in a scrolling column. All backend wiring (apps, workspace, checkpoint, settings/provider/consent/legacy, recovery) works through stable element IDs and `request()` helpers; E2E drives the same IDs. Any visual redesign must preserve every ID and handler.
- Accepted contracts exist for the target experience (W4.10a Spatial Desktop Shell: WorkspaceCanvas, SystemRail, Start Folder, AppCapsule, Conversation Timeline/Composer, focus/opacity) at specification maturity; no browser runtime implements them. This slice implements that contract surface in the existing single-file UI, reusing the same backend routes — it does not implement the native WindowManager/DisplayMapping/Input runtimes (separate gated work).
- App panels are toggled via the `hidden` attribute by `loadStatus()` from running-instance state; a capsule layer must sync visibility from that single source of truth, never from a parallel state.

## Design decisions

1. Layout: left SystemRail (app launchers rendered by existing `loadApps`, Start, Workspace/Save toggles, Conversation toggle, Settings/Sign-out moved into rail), top canvas header (account/status moved in), central WorkspaceCanvas, bottom Conversation dock (toggleable), Settings remains a fixed overlay.
2. AppCapsule: each existing panel (calculator/editor/file-manager) plus Workspace and Checkpoint panels are moved into draggable capsules (header drag via pointer events, keyboard arrow movement, focus raises z-order, minimize-to-rail state, position persisted in localStorage as non-sensitive layout only). Capsule visibility synchronizes from panel `hidden` state in `loadStatus` with a minimized flag that resets on fresh show.
3. Start Folder: overlay grid mirroring the rail launchers (cloned buttons dispatching to the originals) plus Workspace/Save/Conversation shortcuts; Esc closes.
4. Conversation dock: in-memory timeline (no persistence, labeled as such) whose composer sends through the existing consent+credential-gated `/api/providers/invoke` using the provider card's provider/purpose/consent selection; errors render as system entries. No new backend route and no automatic context inclusion.
5. Everything else (auth flow, settings logic, E2E selectors by ID) is unchanged; the mobile fallback stacks capsules statically.

## Acceptance matrix to execute

- Visual/runtime (browser E2E): rail + canvas visible after login; launching calculator shows its capsule on canvas; dragging capsule header moves it (bounding box changes) and layout persists across reload (localStorage); minimize hides capsule while app stays running, rail relaunch refocuses; Start Folder opens/closes and launches; conversation dock opens, denied send (no credential) renders a system entry; checkpoint/workspace toggles show/hide capsules.
- Existing flows: full prior E2E scenarios (clean + legacy + consent) still pass by ID; selected pytest regression unchanged.
- Accessibility spot checks: capsule headers keyboard-operable (arrows), skip link and focus-visible CSS present, unlabeled-input count remains 0.

## Explicit exclusions

- Native spatial runtime (WindowManager/IME/DisplayMapping integration), multi-window docking/snap physics, conversation persistence/sync, new backend routes, and any change to auth/provider/workspace semantics.
