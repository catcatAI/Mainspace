# W7.10-D6.15 Spatial Canvas MD-Faithful Redraw — Source Readiness

- Date: 2026-12-09
- Status: SOURCE REVIEW COMPLETE; IMPLEMENTATION ALLOWLIST FROZEN (companion record)
- User direction this session: the details are written in the MD — do not ignore them again; a sketch-guided redraw that ignores the written contract is not completion.
- Normative sources read in full: `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md` (v0.6), with its referenced contracts `SPATIAL_START_NAVIGATOR_CONTRACT.md`, `SPATIAL_CONVERSATION_TIMELINE_CONTRACT.md`, `SPATIAL_STATE_AND_FOCUS_CONTRACT.md`, `SPATIAL_COMPONENT_CONTRACTS.md` as the acceptance authority for the points below.

## Gap audit: shipped shell (D6.14) vs the written contract

- Layers (§2.2): shipped layout is a left rail + floating capsules; the contract layers are L0 Canvas, L1 Persistent SystemRail, L2 ContextDock, L3 Conversation & History Surface, L4 Application Surfaces, L5 System Overlay. The shipped UI has no ContextDock and no SystemTray at all, and its rail mixes navigation with account actions.
- SystemRail vs SystemTray (§2.2.1, §3.2/§3.10): Tray is a **separate** OS-owned surface with independent identity/focus lifecycle, recalled from the Rail; shipped UI has no tray surface.
- X Navigator depth semantics (§3.10): pointer entering a branch floats that whole axis and sinks the other; crossing center and off-axis space are neutral (same depth, **no wheel scrolling**); wheel scrolls only the active axis; leaving returns to neutral. Shipped implementation always picks the nearer axis (including at center) and has no depth float/sink.
- Start Folder (§3.10.1): anchored near the X center and extending toward the conversation direction as a long horizontal slot, with a FolderParallelTab identifying the same folder component; shipped folder is a centered modal grid — wrong geometry and semantics.
- Folder → Conversation handoff (§3.10.2): drag file(s) to the composer creates **pending attachments only** (no auto-send, source untouched, folder references not recursively expanded, removable, stale/denied states visible, keyboard/touch equivalents required). Shipped UI has no handoff at all.
- Conversation timeline (§3.4.1): vertical timeline rail with semantic markers (not decoration), fade boundary that never deletes/reorders history and never alpha-hides the keyboard-focused/current item, author identity not by color alone, composer as a separate fixed input (not scrolling with history), wheel routing separated between history scroll and spatial axes. Shipped dock has a plain list and a generic input.
- Focus (§2.3.1): one keyboard focus owner; overlays take focus on open and restore the prior target (or OS safe anchor) on close, using identity-scoped restoration. Shipped overlays focus on open but do not restore.
- Overview (§3.7): a supported all-capsules overview/recall action with non-graphic equivalents. Shipped UI has minimize/recall per capsule but no overview reset.

## Design decisions for this slice

1. Bottom SystemRail per the sketches and §2.2 optionality (edge position may vary; stability is the invariant): parallelogram clip-path buttons, raised Start tab, tray entry, toggles with `aria-pressed`, settings/sign-out at the rail end; the rail stays OS-owned above the canvas layer and below L5 overlays.
2. Woven axis canvas: two SVG diagonal families with gradient-faded tails; pointer hit-testing by branch distance with a neutral center zone (no scroll, no depth change); wheel routed only to the active axis; active axis floats (opacity/width) while the other sinks, with transitions disabled under reduced motion. Capsule layer translates by the combined axis vector so lattice intersections stay registered; app nodes sit at lattice slots with capsules extending right as ribbons.
3. Start Folder redrawn as a horizontal slot anchored left-of-center extending toward the conversation column, with a parallel tab spine (same component, ::before tab), app chips plus workspace file chips; folder scrolling is routed to the folder viewport, never to the axes.
4. Folder→Composer handoff: draggable file chips (HTML5 drag with dragstart/dragover-accept/drop/dragend semantics, Esc-safe, no ghost state), keyboard/touch equivalent buttons ("加入至對話" per chip and in ContextDock), pending attachment chips with name/size/source/remove, folder references labelled non-expanding, send-time context inclusion only for file attachments via the existing gated invoke (server reads via DemoWorkspace), failed sends keep attachments visible with a failed state, successful sends clear submitted file attachments.
5. Conversation column redrawn as the left overlay surface: vertical artistic timeline line with per-entry node markers and timestamps, top fade mask that relaxes while focus is inside the list, accent display-name for user entries, sparkle icon for AI entries, info icon for system entries, composer pinned at the bottom with sparkle + return glyph hint. History scrolling remains independent from axis scrolling (wheel exclusion zones).
6. SystemTray as a separate recallable surface (rail button, fixed panel) showing live projections (host/runtime/checkpoint, credential presence, active consent count) fetched from existing routes; open/close participates in focus restoration.
7. ContextDock: a slim contextual bar over the canvas bottom that appears with a workspace selection and offers real actions (加入至對話 pending attachment, focus workspace capsule, delete via the existing selected-file flow); hidden with no selection.
8. Focus restoration: overlays (Settings, Start Folder, Tray) capture the previously focused element on open and restore it on close (fallback to their rail opener, then body), per §2.3.1.

## Acceptance matrix to execute

- Axis semantics: wheel at canvas center changes nothing; wheel near an X branch translates only the X layer (capsule bbox moves along the X direction); axis becomes visually active (data attribute) on branch hover and neutral on leave.
- Folder/handoff: drag a workspace file chip to the composer → pending chip appears, source file unchanged, nothing sent until Send; remove chip leaves source intact; folder chip adds a non-expanding reference; Esc/drag-out leaves no ghost; keyboard "加入至對話" adds the same pending chip; denied send keeps attachments with failed state.
- Tray/focus: tray opens from rail, shows live status projections, closes and restores focus to the tray button; settings close also restores prior focus.
- ContextDock: selecting a workspace file shows the dock with its path; 加入至對話 creates the pending attachment; clearing selection hides it.
- Regressions: full prior E2E flows (clean/legacy/consent/write-back) and selected pytest suite still pass by element ID.

## Explicit exclusions

- Native WindowManager/IME/focus runtime (browser presentation only), conversation persistence across sessions/processes, folder recursive expansion, and any new backend route (handoff reuses existing workspace-read + invoke gates).
