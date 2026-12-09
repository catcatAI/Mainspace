# W7.10-D6.17 Demo A re-acceptance, full UI localization, cross-app fault matrix and fixed acceptance script

- Date: 2026-12-09
- Status: **Demo A ACCEPTED (bounded) again on fresh evidence** after the D6.16 shell corrections. Demo B and Demo C are **not** accepted and are not claimed.
- Supersedes the Demo A evidence bundle of `records/W7_10_DEMO_A_ACCEPTANCE_2026-12-09.md` for the current source. The runbook rule says a pass is inherited only for the exact previously accepted source; the UI changed after that bundle, so this run is the valid one.
- Preceding slice: `records/W7_10_D6_16_PLACEHOLDER_UI_AND_SHELL_FIX_2026-12-09.md` (placeholder UI removal, shell layout and CSP fixes).

## 1. What this slice changed

1. **UI localization completed.** Before this slice the documentation recorded "editor/file-manager internal messages remain zh-Hant in English mode". Now every user-visible dynamic string of the three bundled apps, the workspace panel, the consent list, prompts, confirm dialogs, status messages and the generated account label pass through the page translator. All 5 previously missing `t()` keys and 27 raw literals were fixed; a checker script reports zero missing keys and zero untranslated literals. Placeholder text now switches both ways (zh-Hant ↔ English).
2. **Cross-app fault matrix (RG-10).** The browser E2E now stops the calculator while the Text Editor and File Manager are running, then proves the other two apps and the shared workspace still work: it creates and saves a new document after the stop, lists it through the File Manager, and verifies the workspace list still contains the renamed file.
3. **Diagnostics privacy boundary (RG-15, partial).** The E2E asserts `GET /api/doctor` returns 401 before login and that the denial body contains no password/secret material. The UI exposes no diagnostics control, so no inert control can imply one.
4. **Fixed acceptance script (A7).** `scripts/acceptance-demo-a.sh` runs, in order: host prerequisites, UI package manifest verification plus byte-identity with `ui/index.html`, `node --check` on the page script, the focused regression list, and the browser E2E on a fresh temporary root. It prints `Demo A acceptance: PASS` or exits non-zero. `--no-e2e` runs the regression half only.

## 2. Evidence (this run)

```
scripts/acceptance-demo-a.sh   # with MAINSPACE_E2E_PYTHONPATH set to the Playwright target dir
PASS  python >= 3.11 and demo entry points present
PASS  package manifest verified and byte-identical to ui/index.html
PASS  focused regression                     # 235 passed in 19.31s
PASS  browser E2E                            # E2E_ALL_OK, 34 steps
Demo A acceptance: PASS (regression + browser E2E)
exit=0
```

Focused regression list: demo_server, demo_host, demo_workspace, demo_checkpoint, demo_contracts, demo_file_apps, demo_bundled_apps, ui_resource_package, local_identity, legacy_workspace_import, secret_store, provider_connections, provider_consent.

Browser E2E steps added or extended in this slice:

- `private_diagnostics_denied_before_login` — 401 and no secret fields before authentication.
- `language_toggle_en_zh` — English chrome **and** calculator result labels, then a re-run in zh-Hant, proving dynamic messages follow the language.
- `cross_app_fault_matrix` — calculator stop leaves Editor/File Manager usable and workspace data intact.

English-mode check by hand (headless Chromium, 1440×900): rail, conversation surface, composer placeholder, editor panel, status pill and `已登入` label all render in English; console has zero errors.

## 3. Demo A gates after this slice

| Gate | State | Evidence |
|---|---|---|
| A1 launch/first-run/shutdown | PASS | E2E clean root + clean shutdown exit 0 |
| A2 register→apps→save→restart→continuity | PASS | E2E (survives restart with exact document content) |
| A3 profile/session isolation | PASS | E2E private-route denial + register/login/logout; focused identity tests |
| A4 app lifecycle and error paths | PASS | E2E three apps + stop/relaunch + cross-app stop matrix |
| A5 workspace bounds/persistence/checkpoint | PASS | E2E checkpoint generation, restart verification; workspace tests |
| A6 settings/UI truthfulness | PASS | E2E settings truthfulness + no placeholder strings; manual audit of every visible control |
| A7 acceptance script + focused regression | PASS | `scripts/acceptance-demo-a.sh`, exit 0 |
| A8 release notes/prerequisites/limits | PASS | `ui/README.md`, runbook, this record |

## 4. Not done, and why (no false completion)

- **Demo B comparative proof** requires an IDE AI arm and an external-AI-over-VM arm. No IDE client and no approved VM exist on this host. The comparison cannot be produced without them, so Demo B is not accepted.
- **Demo C** requires all Demo A+B gates, human/Firefox/screen-reader accessibility passes, installer update/rollback/uninstall lifecycle and the W7.7 release audit. Screen-reader and Firefox passes were not run; update/rollback and the audit are not implemented. Demo C is not accepted.
- Checkpoint remains local-process publication with read-back verification. It is not a backup and not power-loss durable.
- A killed (SIGKILL) server still leaves the runtime lock held; SIGTERM now takes the clean drain path (D6.18), and a stale lock produces an actionable login message instead of a bare error code.
- The work is the browser presentation layer of the accepted semantic contracts. Native WindowManager/IME/focus runtime remains a separate gated workstream.

## 5. Files touched

- `ui/index.html` — localization keys and `t()` wrapping, placeholder two-way mapping, account-label refresh on language change.
- `ui-package/` — rebuilt (manifest rehashed; asset byte-identical to source).
- `tests/demo_browser_e2e.py` — new diagnostics, localization and cross-app steps.
- `scripts/acceptance-demo-a.sh` — new fixed acceptance script.
- Documentation: gap matrix, runbook, master plan NEXT and project status updated with this evidence.
