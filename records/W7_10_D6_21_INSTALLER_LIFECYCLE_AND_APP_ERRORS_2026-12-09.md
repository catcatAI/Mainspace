# W7.10-D6.21 — Installer lifecycle and app error messages

Date: 2026-12-09
Status: **ACCEPTED (bounded, Linux local host)** — installer install/update/rollback/uninstall implemented and tested; app-level raw error text replaced by localized messages; full Demo A acceptance re-run passes.

## 1. Scope

Closed two items that the release documents still listed as open, and one defect found by a real trial run:

1. RG-13 (installer is not just a first install): `scripts/install-demo.sh` now has explicit `install`, `update`, `rollback`, `uninstall` and `status` actions. `--purge-data` is required to delete the Demo data root, and unsafe roots (empty, `/`, `$HOME`, the repository) are refused.
2. App error text: the Text Editor and File Manager showed raw internal errors such as `open parent directory: entry not found or parent is not a directory`. They now show a short localized message, and a missing parent folder gets a direct instruction.
3. English/Chinese mapping for the new messages is part of the existing `I18N_EN` dictionary, so both languages work.

## 2. Files

- `scripts/install-demo.sh` — installer verbs, install manifest (`share/install.json`), previous launcher/manifest kept for rollback, `MAINSPACE_DEMO_PIP_CMD` test seam, data-root safety checks.
- `tests/test_install_demo_script.py` — new; installer lifecycle tests with a stub pip.
- `scripts/acceptance-demo-a.sh` — adds `tests/test_install_demo_script.py` to the fixed regression list.
- `ui/index.html` — `appErrorText()` / `isMissingParent()` helpers, mapped app-invoke errors, missing-parent hint, new `I18N_EN` entries.
- `ui-package/` — rebuilt; asset `sha256:889d5ce95f5bfc536a974173c034a2f478fe31dc1d0e896640cd278a77da751c`, byte-identical to `ui/index.html`.

## 3. Evidence

Installer lifecycle (automated):

```
$ python3 -m pytest -q tests/test_install_demo_script.py
2 passed in 0.27s
```

Real installer run on this host (real `pip`, no stub):

```
$ MAINSPACE_DEMO_PREFIX=/tmp/ms-install-trial scripts/install-demo.sh
Installed launcher: /tmp/ms-install-trial/bin/mainspace-demo
Revision:           790b814
```

The installed launcher started against `MAINSPACE_DEMO_ROOT=/tmp/ms-trial-data3` and `MAINSPACE_DEMO_PORT=8781`; `GET /` returned `200` from the launcher path.

Real trial in headless Chromium against that installed launcher (account, all three apps):

- calculator `10,9.81` → `98.10000000000001` with node and plan provenance;
- editor save to `drafts/hello.txt` with no `drafts` folder → `上層資料夾不存在。請先在檔案總管建立資料夾，或改用根目錄檔名。` (previously a raw English OSError);
- file manager created `drafts`, listed `hello.txt`;
- editor save then reported `已自動保存 34 bytes`;
- settings overlay opened and closed.

Full fixed acceptance (run after the self-trial fixes):

```
$ MAINSPACE_E2E_PYTHONPATH=/tmp/opencode/pw scripts/acceptance-demo-a.sh
... 246 passed in 20.13s
E2E_ALL_OK
crash recovery: PASS
Demo A acceptance: PASS (regression + browser E2E + crash recovery)
```

Static checks: `bash -n scripts/install-demo.sh`, extracted UI `node --check`, `git diff --check` all pass.

## 3.1 Self-trial findings and fixes

A scripted user session (fresh account, real browser, installed launcher) exercised calculator, editor, file manager, workspace panel, checkpoint panel, settings, tray, logout/login and a server restart. It found these defects, now fixed:

1. **The context dock blocked panel controls.** With an item selected, `#context-dock` covered the bottom of a capsule and took the pointer, so clicks on workspace rows and buttons did nothing. The pill now uses `pointer-events: none` with `pointer-events: auto` on its buttons.
2. **The dock could disappear under a focused capsule.** Capsule z-index increases per focus and could pass the dock's old z-index 45. The dock now sits at 58 with pointer events only on its buttons, so it stays usable and never blocks the panel under it. Capsule geometry was left unchanged; an earlier attempt to shrink capsules above the dock moved them into each other and broke the browser E2E, so it was reverted.
3. **File Manager rename/delete ignored the path field.** Both opened a separate path prompt, so a path typed in the field was ignored. Rename now uses the field as the source and asks only for the target; delete uses the field. Both refresh the parent folder and show a success message, instead of leaving a stale error toast.
4. **Non-empty folder delete message** now reads `資料夾不是空的；本版不支援遞迴刪除。` instead of raw text.

Self-trial result: 15/15 checks passed in the final run. Restart check: the saved document text and checkpoint generation came back after a server stop/start, and the 15-minute interval persisted.

## 4. Limitations

- The installer is a local prefix installer. It is not an OS package, signed artifact, service manager, automatic updater or uninstall entry. `update` re-installs into the same prefix and records the previous launcher; it does not download or verify a different release.
- `rollback` restores the previous launcher and manifest only. The Python dependency set is re-installed by `update`, not version-snapshotted, so a dependency rollback is not provided.
- `uninstall` removes the prefix launcher, manifest and installed dependencies; the Demo data root is kept unless `--purge-data` is given.
- Windows/macOS installer execution was not tested.
- Error mapping covers the workspace error strings the apps can produce today. An unknown error still shows `操作未完成：` plus the raw text.

## 5. Effect on release tracks

- RG-13 moves from NOT IMPLEMENTED to IMPLEMENTED and tested for the local prefix installer; the Demo C requirement of a supported-host installation/update/rollback lifecycle is still not accepted as a whole (no OS packaging, no dependency rollback, no Windows/macOS run).
- Demo A and Demo B claims are unchanged. No Demo C acceptance is claimed.
