# W7.10-D6.13 Default UI Visual System Completion — Source Readiness

- Date: 2026-12-09
- Status: SOURCE REVIEW COMPLETE; IMPLEMENTATION ALLOWLIST FROZEN (companion record)
- User direction this session: do not re-label skeleton work as complete; the MD designs must actually be drawn/implemented and usable, with no placeholder UI.
- Contract: `plans/MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md` sections 7.1 (minimum structure), 7.3 (version layers + typed parameters), 7.4 (multi-entry packages, profiles, apply/customize), 7.2 (atomic publication, deterministic resolution, safe fallback).

## Gap audit of the shipped default package (D6.12) against §7.1-7.4

- Entries: only `system-ui` + `theme`; no Icon Set / Pointer Set entries (§7.4 named subsets), and the theme entry is a passive snapshot nothing renders from.
- Profiles/parameters (§7.3-7.4): manifest declares one empty-parameter profile; no typed parameter definitions, no Light/High-Contrast/Compact presets, and no Apply-Profile surface in the UI. The page CSS hardcodes palette hexes everywhere, so no profile could change rendering.
- Component states (§7.4): hover/active/disabled/selected/focused variants are mostly browser defaults; window decoration is minimal (plain header bar).
- Typography/backgrounds (§7.4): font stack is implicit browser default text; canvas background is a flat dot grid with hardcoded color.

## Design decisions for this slice

1. **Token-driven CSS**: refactor the shipped stylesheet to CSS custom properties (one `--ms-*` variable per palette role, dark values byte-identical to today's palette). `[data-theme="light"]` and `[data-theme="high-contrast"]` blocks redefine the same variables; `[data-density="compact"]` redefines padding/font-size variables actually consumed by panel/button/body rules. Every hex literal outside the variable-definition blocks is eliminated (test-enforced), so profiles genuinely re-skin the page.
2. **Manifest completion**: entries gain the §7.4 subsets that are real assets — `icons` (SVG sprite extracted from the document, used by rail/capsule/start buttons) and `pointers` (cursor map mirrored by CSS cursor rules) alongside `system-ui` and `theme` (now structured as default tokens + per-profile token sets). `parameter_definitions` declare `theme` and `density` as typed enums with defaults/fallbacks; four profiles (`default`, `light`, `high-contrast`, `compact`) carry validated parameter snapshots; resolver merges defaults and returns effective parameters. Required dependencies/conflicts/signatures remain fail-closed unsupported (declared, never silently ignored).
3. **Profile application in UI**: an Appearance-card select applies the profile client-side (`data-theme`/`data-density` on `<html>`, persisted as the non-sensitive `mainspace-ui-profile` preference); packaged and Traditional paths render identically because both serve the same document whose variables switch.
4. **Visual system details**: inline SVG icon set (grid/folder/save/chat/sliders/lock/power/calc/edit/check/alert/info/minus/generic-app) used in rail, start folder, app launchers and capsule minimize; component-state CSS (hover/active/disabled/selected/focus-visible), focused-capsule decoration, canvas surface gradients from variables.
5. **Consistency gates in tests**: theme.json token sets must match the CSS variable blocks; every non-definition hex in CSS must be a declared token; pointer JSON must match CSS cursor declarations; icon sprite entry must byte-match the document sprite. Drift fails tests instead of silently diverging.

## Acceptance matrix to execute

- Builder/resolver: four-entry package round-trip; theme/icons/pointers tamper rejection; parameter-definition and profile-parameter validation (unknown key, bad enum); effective parameters merged from defaults; optional-entry laziness retained.
- Browser: profile switch changes computed body background (dark→light→back); icons render in rail (svg use elements present); capsule focus-within styling present by construction; language toggle still works after CSS refactor; full prior E2E flows unchanged.
- Placeholder audit: no `尚未實作`, no unused theme/profile declarations (each profile measurably changes rendering), checked-in package rebuilt byte-identical in document entry.

## Explicit exclusions

- Signed packages, multi-package composition, dependency resolution against other packages, user parameter overrides beyond the four shipped profiles, and native (non-browser) rendering. Parameters beyond theme/density are a future slice; the schema validates and records them when added.
