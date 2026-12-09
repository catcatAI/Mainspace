# W7.10 Demo C — Release Audit (2026-12-09, bounded)

- Date: 2026-12-09
- Status: **AUDIT EXECUTED (bounded); Demo C NOT PASSED** — license/secret/history checks pass with noted items; localization, installer/update lifecycle and full accessibility verification remain open.

## License / dependency inventory

- Repo: Apache-2.0 (`LICENSE`).
- Declared runtime dependencies (`pyproject.toml`): keyring MIT (License-Expression MIT); SecretStorage BSD-3-Clause (Linux only). Transitives present in the isolated /tmp install include cryptography (Apache-2.0 OR BSD-3-Clause), cffi (MIT-0), jeepney (MIT) — metadata read from installed dist-info, 2026-12-09.
- Playwright/greenlet are **not** shipped dependencies: they exist only in the /tmp test harness (`/tmp/opencode/pw`) for E2E evidence and are not in `pyproject.toml`.
- No vendored third-party JS/fonts/assets in the repo UI (single self-contained `ui/index.html`).

## Secret scan

- Current tree (excluding .git/caches/runtime-state): zero hits for OpenAI-style keys (`sk-` + 20+), Google API keys (`AIza` + 20+), or PEM private-key blocks.
- Git history (251 commits, `git grep` per commit for the same patterns): zero commits with hits.
- Test fixtures use obviously fake values (`test-key-value-123`, `test-password-strong`, fake vaults) — classified test-only, never real credentials. The D6.3/D6.7 operator scripts live in /tmp only and contain no secrets.
- Absolute local path `/home/cxuo/` appears in 8 current files (PROJECT_STATUS, GRAPH_TEXT docs/plan, records incl. prior public-release audit and evidence hash lists). These are internal-record references; a public Demo C publication must scrub or explicitly accept them — recorded here as an open publication item, not silently passed.

## Accessibility (actual UI, automated subset)

Automated DOM checks in headless Chromium against the real UI (logged-in settings state), 2026-12-09:

- `lang="zh-Hant"` present; 43 buttons all have discernible text; 23 inputs with exactly 1 unlabeled control found and fixed in this slice (`text-editor-content` gained `aria-label`; the workspace editor already had a `<label for>`).
- Sampled contrast ratios: body text 15.87:1, subtle text 8.98:1 (computed against transparent background — treat as approximate), primary button 5.68:1, auth-error 12.58:1. All sampled pairs exceed WCAG AA 4.5:1 for normal text on these approximations.
- Not covered: screen-reader pass, keyboard-only task completion, focus-order/visible-focus audit, reduced-motion behavior in the browser UI. RG-14 remains open for those.

## Localization and installer

> **2026-12-09 correction (D6.9/D6.17/D6.21):** the two findings below were true when this audit ran and are now superseded. Localization exists (zh-Hant/English toggle over chrome, app panels and dynamic messages), and a prefix installer with install/update/rollback/uninstall exists. The remaining Demo C gaps are the ones stated in the corrected lines.

- Localization (superseded): the zh-Hant/English toggle covers static chrome, app panels, prompts and dynamic status messages (D6.17); the browser E2E checks the language round-trip. Screen-reader, Firefox and reduced-motion passes remain open (RG-14).
- Installer/update/rollback/uninstall (superseded): `scripts/install-demo.sh` provides `install`, `update`, `rollback`, `uninstall` and `status` with lifecycle tests (D6.21). It is not an OS package, signing, automatic update or dependency rollback, and Windows/macOS was not run — RG-13 stays PARTIAL.
