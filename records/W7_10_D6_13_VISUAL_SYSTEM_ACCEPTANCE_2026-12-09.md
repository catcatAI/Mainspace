# W7.10-D6.13 Default UI Visual System Completion — Acceptance

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)** — the shipped design is now actually drawn: token-driven CSS with working Light/High-Contrast/Compact profiles, a real SVG icon set used across rail/start/capsules/lists, component-state styling, and a completed resource-package schema (multi-entry, profiles, parameter definitions, trust, dependency structure). Gaps that remain are declared unsupported and fail closed (signed packages, dependency resolution, parameter consumption beyond theme/density), not silently skipped.
- Source review + allowlist: `records/W7_10_D6_13_VISUAL_SYSTEM_SOURCE_READINESS_2026-12-09.md`, `records/W7_10_D6_13_IMPLEMENTATION_ALLOWLIST_2026-12-09.md`
- Trigger: user audit that the D6.11/D6.12 package was a skeleton relative to W4.19 sections 7.1-7.4 and that the UI must be genuinely drawn, not placeholder panels re-labelled complete.

## Implemented

- CSS custom-property architecture: every palette hex in the stylesheet now lives only inside variable-definition blocks (`:root` dark defaults byte-identical to the previous palette, `[data-theme="light"]`, `[data-theme="high-contrast"]`, `[data-density="compact"]`); all component rules consume `var(--ms-*)`, including panel/control padding and body font-size variables consumed by the density parameter.
- Profiles are real and selectable: Settings appearance card gains a profile select (Default/Light/High-Contrast/Compact) applying `data-theme`/`data-density` with persistence in the non-sensitive `mainspace-ui-profile` preference; E2E verifies computed background changes dark→light→default.
- Icon set: inline SVG sprite (14 symbols: grid/folder/file/save/chat/sliders/lock/power/calc/pen/check/alert/info/minus/app) used by rail buttons, app launchers, file entries (replacing emoji markers), and capsule minimize controls. The packaged `icons` entry is extracted from the document sprite by the builder, so it cannot drift from what renders.
- Component states and decoration: hover/active/disabled button states, pressed toggle states (`aria-pressed` synced for workspace/checkpoint/conversation toggles), focus-visible outlines, focused-capsule accent border/shadow, layered canvas/body surfaces from variables, reduced-motion reset.
- Package schema completion: entries carry semantic tags + required flags; four entries (`system-ui`, `theme`, `icons`, `pointers`) with the theme entry structured as default tokens + per-profile token sets + density tokens extracted from the shipped CSS; `parameter_definitions` declare typed `theme`/`density` enums with defaults/fallbacks; four validated profiles with effective-parameter merging in the resolver; dependency declarations are required/optional maps (required non-empty, conflicts, and signatures fail closed as unsupported in this runtime — declared, not ignored); trust status is explicit (`unsigned-development`).

## Evidence

```
python3 -m pytest -q <selected files incl. tests/test_ui_resource_package.py (14 tests)>
# 182 passed (incl. test_shipped_css_variables_match_package_theme_tokens consistency gate)

PYTHONPATH=/tmp/opencode/pw python3 tests/demo_browser_e2e.py
# E2E_ALL_OK (29 steps incl. ui_profile_light_switch with computed-style assertions)

python3 -m runtime.ui_resource_package verify --package-dir ui-package  # rc 0
# rebuilt default package reference org.mainspace.default-ui@1.0.0#sha256:c5e49394…:system-ui

Live server restarted onto the rebuilt package; served bytes verified equal to the packaged asset (modulo CSP nonce).
Out-of-definition hex audit: zero hex literals remain outside variable-definition blocks in the shipped stylesheet.
```

Gate mapping: builder/resolver completion (round-trip, deterministic, tamper/theme-tamper, optional laziness, dependency/trust/profile/parameter validation, CLI); CSS↔theme consistency gate (dark/light/high-contrast tokens and density values compared against parsed CSS blocks, pointers vs CSS cursor declarations); HTTP packaged/traditional/tamper/missing fallbacks; browser profile switch computed-style verification; placeholder absence maintained (`尚未實作` count 0 in document and package).

## Limitations (declared)

- Parameter consumption is theme+density only; profiles cannot yet override individual components (Customize Components layer from §7.4 is a future slice), and parameters beyond theme/density are not declared.
- Signed packages, multi-package dependency resolution and composition remain unsupported and fail closed to Traditional.
- Editor/file-manager internal dynamic messages remain zh-Hant in English mode (from D6.9).
- The checked-in package must be rebuilt after any `ui/index.html` edit (one CLI command); until rebuilt, hash verification fails safe to Traditional by design.
