# W7.10-D6.16 Placeholder UI removal and spatial shell implementation fix

- Date: 2026-12-09
- Status: **ACCEPTED (bounded, browser presentation layer)**. Corrects the D6.15 shell presentation and removes the remaining placeholder/leftover UI. No new contract: this follows `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md` §2.2 (L0–L5), §2.2.1 (rail/tray as separate OS surfaces), §3.4.1 (timeline/composer) and §3.10 (two diagonal axes, four branches, neutral centre).
- Spec history checked: `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md` has only semantic-contract commits (bb4db55 → 9dff809 → 589919f → bb66e37). No geometry or requirement was rewritten to match the implementation; the deviations were in `ui/index.html`, not in the MD.

## Implementation errors found and fixed

1. **Leftover stacked panels outside the shell.** The old status, checkpoint, workspace and app panels were still direct children of the shell, so they rendered below the rail and got clipped (page scroll = 924 px in a 900 px viewport).
   - The status section now moves into the SystemTray; `#checkpoint-panel` and `.columns` live in a hidden `#panel-store` until a capsule claims them; the trailing "本機軟體執行環境…" paragraph moved into the tray.
2. **Fat header inside the canvas.** `#canvas-header` (title + duplicate status pills + refresh/shutdown + account row) broke the sketch's empty background. Removed; the rail now holds the account label, settings and sign-out; refresh/shutdown live in the tray.
3. **Rail wrapped to two rows**, pushing settings/sign-out under the rail. Rail is one row (`flex-wrap: nowrap`, horizontal overflow), view toggles are icon buttons with accessible names, and the language selector moves into the rail while the shell is open.
4. **Stateful capsules opened by themselves.** Workspace and checkpoint capsules were visible on login, overlapped each other and were positioned with the hidden-canvas fallback (negative/clipped geometry). They now start collapsed and are recalled from the rail; every capsule position is clamped to the canvas; `max-height` is computed from the clamped top; slot-anchored capsules re-anchor after the canvas gets its real size instead of keeping the 1200×600 fallback coordinates.
5. **Placeholder launcher labels.** The rail printed the raw descriptor key: `app.engineering-calculator.title (1.0.0)`. Launchers now show the localized names (計算機 / 文字編輯器 / 檔案總管) and keep `data-app-id` as the stable selector.
6. **Placeholder axis art.** The "weave" drew 20+ parallel lines that had no relation to the app nodes. It is now the specified X: two diagonal axes through one centre, four arms with gradient-faded tails, a neutral centre marker, active-axis depth via layer opacity, and app nodes placed on the arms with visible labels and capsules anchored to their node.
7. **CSP silently broke axis geometry.** The axis gradients used `style=` attributes (and the icon sprite used an inline `style`), which `style-src 'nonce-…'` blocks. Gradient colours now use presentation attributes read from the theme; the sprite style moved to CSS. Console is clean.
8. **Oversized composer.** The conversation input inherited the global `textarea { min-height: 220px }`. It is now 44–96 px, so history and composer share the column.
9. **Narrow-screen layout collapsed** (`height: auto` in the 760 px media query left the shell ~450 px tall). Small viewports keep full height, a single scrollable rail and the hidden axis field.
10. **User-visible status moved out of reach.** `#message` (app launch, checkpoint, save feedback) is now a fixed status pill above the rail instead of inside the hidden tray, and reports the app display name instead of an instance id.

## Evidence

```
python3 -m pytest -q tests/test_demo_server.py tests/test_ui_resource_package.py
# 80 passed

PYTHONPATH=<playwright> python3 tests/demo_browser_e2e.py
# E2E_ALL_OK (clean root, restart/recovery, legacy import, consent, write-back)

python3 runtime/ui_resource_package.py build --source ui/index.html --out ui-package
# ui-package/assets/index.html byte-identical to ui/index.html; manifest rehashed

node --check on the extracted page script; py_compile ui/server.py; git diff --check: passed
Browser console: no errors at 1440x900 and 720x900; document scroll height == viewport height
```

E2E selectors updated for the new structure (not weakened): app launch uses `#apps button[data-app-id$=…]`, `focus_capsule` recalls a collapsed capsule through its rail toggle, and the shutdown steps open the tray first, because host status and shutdown are tray-owned surfaces.

## Limitations

- Conversation history is still session-memory only.
- Exact axis angles/spacing remain the first interactive prototype, not a frozen geometry (the MD leaves this open).
- Native WindowManager/IME/focus runtime is still a separate gated workstream.
- The change is in the presentation layer only; no runtime, capability or storage behaviour changed.
