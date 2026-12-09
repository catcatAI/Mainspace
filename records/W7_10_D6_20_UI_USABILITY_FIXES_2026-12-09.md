# W7.10-D6.20 UI review fixes: focus containment, contrast, Settings layout, narrow rail, dock clarity

Date: 2026-12-09
Status: IMPLEMENTED — Demo A acceptance re-run PASS on the new tree. No commit.

## Trigger

A UI review ran the shipped Demo in headless Chromium against a fresh temporary
root (port 8766) at 1440x900 and 700x820, in dark, light and high-contrast
profiles, with English switched on. The review measured the DOM instead of only
looking at screenshots. The findings below were reproduced before any edit.

## Findings and fixes

| # | Finding (measured before) | Fix |
| --- | --- | --- |
| 1 | Settings is an overlay but not a dialog: 29 of 60 Tab presses put focus outside the panel (first escape at press 15); Escape did nothing. | `openOverlay` now binds a Tab trap per overlay; `#settings-panel` is `role="dialog" aria-modal="true"`; Escape closes Settings, the system tray and the start folder, in that order. Focus returns to the opener (`measured: 0/60 outside, Escape closes, focus -> #settings-open`). |
| 2 | Light theme: button text was `--ms-text` on the primary/danger fill. `#14202f` on `#1d4ed8` = 2.45:1; on `#b91c1c` = 2.57:1. `#start-open` and `[aria-pressed="true"]` had the same defect. | New `--ms-on-primary: #ffffff` used by `button.primary`, `button.danger`, `#start-open` and pressed toggles. Measured after: `rgb(255,255,255)` on `rgb(29,78,216)` = 6.7:1 (danger 6.4:1). |
| 3 | Settings at 1440px was 4 columns of 256px. Equal-height rows stretched cards into large blank areas, and `#settings-account` clipped its text (`scrollWidth 280 > clientWidth 226`). | `.settings-grid` is `minmax(380px, 1fr)` with `align-items: start`; cards wrap long tokens (`overflow-wrap: anywhere`). Measured after: 2 x 524px, `494 = 494` (no overflow). |
| 4 | At 700px the rail did not wrap: content was 1053px wide in 700px, and `#settings-open` sat at x=822, fully off screen (logout too). | Under 760px the rail wraps, app buttons wrap, and the account group returns to the left edge. Measured after: `700 = 700`, `#settings-open` at 162–262px. |
| 5 | Conversation dock opened empty on every login with no empty state, took 369px, and its hint said the Provider card was "above" (it is in Settings). Capsules could be dragged under the dock. | Added `#conversation-empty` (cleared when the first entry is appended and on lock). Corrected both consent texts. Dock defaults closed below 761px (`fresh narrow login: hidden=true`). Capsule layout, mouse drag and arrow-key move now clamp to `dockInset()`. Measured: dock 369px, capsule left 377px after dragging to x=20 and after 20 x Shift+ArrowLeft. |
| 6 | Red "登出／鎖定" was the heaviest element on screen; locking is not destructive. | `#logout` uses the neutral button surface and `--ms-text`; it keeps its id and label for the existing E2E checks. |
| 7 | Settings showed raw `profile_...` / `pair_...` IDs and the exception class name `ModuleNotFoundError`. | Settings shows display name and both generations only. Vault failure text maps the reason to a plain sentence ("找不到可用的憑證庫元件。"); no class name is shown. |
| 8 | Status toast never cleared and covered the composer hint on narrow screens. | `showMessage` clears the toast after 10s and cancels the timer on a new message; under 760px the toast sits at the top instead of over the rail/composer. Measured: text present, then `''` after 10.5s. |
| 9 | `scripts/crash-recovery-check.py` only stopped its server on the success path; `finally` deleted the root while the server still ran. Three orphan servers (34 min old, roots already deleted) were found and killed during the review. | Every started server is registered and terminated (SIGTERM, then SIGKILL after 20s) in `finally`. Failure-path proof: a copy of the script with a forced `AssertionError` after registration exited 1 and left no `ui/server.py --root /tmp/ms-crash-*` process. |

## Kept as is

- `#lang-toggle-btn` stays in Settings. `tests/test_demo_server.py::test_onboarding_and_settings_ui_contract_is_present_and_non_persistent` asserts that exact marker, and the test was not weakened. The language control therefore still has two entry points (rail select and Settings button).

## Verification

- `node --check` on the extracted inline script: pass.
- `python3 -m py_compile scripts/crash-recovery-check.py`: pass.
- `git diff --check`: pass.
- Browser checks in Chromium 1440x900 and 700x820: values in the table above; no console errors and no page errors.
- `MAINSPACE_E2E_PYTHONPATH=/tmp/opencode/pw ./scripts/acceptance-demo-a.sh`:
  - step 2 UI package manifest verified and byte-identical to `ui/index.html` (rebuilt package `sha256:6485b848…`);
  - step 3 focused regression `244 passed in 20.31s`;
  - step 4 browser E2E `E2E_ALL_OK`;
  - step 5 crash recovery `crash recovery: PASS`;
  - final line `Demo A acceptance: PASS (regression + browser E2E + crash recovery)`, exit 0.

## Limits

- All measurements come from headless Chromium on this host. No Firefox, screen reader or real hardware pass; Demo C stays unaccepted.
- The dock clamp caps its inset at 50% of the canvas width, so on a very narrow viewport a capsule can still overlap part of the dock.
- The toast now disappears after 10s even if the user has not read it.
- No physical power-loss test was run; it still needs an approved disposable VM.

## Files

- `ui/index.html` (CSS, overlay focus trap, conversation empty state, dock clamp, copy, vault text)
- `ui-package/` (rebuilt shipped bundle)
- `scripts/crash-recovery-check.py` (process cleanup on every exit path)
- `records/README.md`, `PROJECT_STATUS.md` (index and status)
