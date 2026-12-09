# W7.10-D6.14 Spatial Canvas Redraw (from user sketches) — Source Readiness

- Date: 2026-12-09
- Status: SOURCE REVIEW COMPLETE; IMPLEMENTATION ALLOWLIST FROZEN (companion record)
- User direction this session: the shipped UI does not match the designed UI in the sketches/plans — redraw it faithfully instead of re-labelling the panel stack.
- Sketch reading (user-provided, 2026-12-09):
  - Image 1 (conversation): a vertical artistic line on the left where the timeline lives; the line starts faded/transparent at the top, the fade scrolls away and content reappears; user messages show the display name in accent color; AI messages are preceded by a sparkle mark; the composer sits at the bottom with a sparkle and an enter-return glyph.
  - Image 2 (overall): empty background center; conversation record + input at bottom-left over blue artistic lines; artistic line tails fade in transparency; app minimize etc. are tabs along a bottom system rail; a raised slanted Start tab; the system rail occupies the bottom-right.
  - Image 3 (axes): two diagonal axis families (X up-right, Y up-left) woven across the canvas; app icons sit at axis intersections with horizontal ribbon strips extending right labelled by app; hovering an axis makes the wheel scroll that axis; app/start buttons are slanted parallelograms rising from the bottom rail.

## Design decisions for this slice

1. Bottom SystemRail replaces the left rail: horizontal bar with slanted parallelogram buttons (clip-path), raised Start tab, app launchers, workspace/save/conversation toggles (aria-pressed retained), settings/sign-out at the right end. All existing IDs/handlers preserved.
2. WorkspaceCanvas gains a real woven axis layer: an SVG with two diagonal line families (gradient-faded tails) generated from canvas size, plus wheel routing by nearest-axis hit test that scrolls the corresponding axis layer (X/Y groups translate along their directions; the capsule layer translates by the combined vector so intersections stay registered).
3. AppCapsules anchor at lattice intersection slots (node buttons with app icons at the intersections, ribbon-style capsules extending right from the node); existing drag/minimize/focus/persistence behaviour is retained on top of slot anchoring.
4. Conversation becomes a left overlay column on the canvas: vertical artistic line with top fade mask over the scrolling timeline, accent-colored display name for user entries, sparkle icon for AI entries, composer pinned at the bottom with sparkle + return glyph hint. History remains session-memory only (unchanged semantics, now visually as sketched).
5. Everything else (auth, settings overlay, profiles/i18n, backend routes) is unchanged; the mobile fallback stacks capsules statically and hides the axis SVG.

## Acceptance matrix to execute

- Browser: rail is bottom bar with Start tab present; axis SVG lines exist in both families; wheel over canvas changes axis layer transforms; app node click focuses/launches its capsule; capsule still drags/minimizes; conversation dock shows gradient-fade timeline with user/AI/system entry styles and denied send still recorded; prior E2E flows (clean/legacy/consent/write-back) still pass.
- Layout persistence: capsule moved by drag keeps position after reload (existing localStorage contract, unchanged keys).

## Explicit exclusions

- Free-form sketch fidelity beyond the described geometry (hand-drawn irregularities are not a spec); native WindowManager runtime; conversation persistence; new backend routes.
