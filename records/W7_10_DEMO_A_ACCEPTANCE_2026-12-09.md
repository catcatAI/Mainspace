# Demo A — Local Runnable System Acceptance

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)** — automated execution of the Demo A runbook steps at browser-E2E + HTTP level on Linux; no human manual run was performed and no Demo B/C claim is made.
- Authority: `docs/MAINSPACE_DEMO_RELEASE_DEFINITION.md` Demo A gates A1-A8; runbook `docs/MAINSPACE_DEMO_A_ACCEPTANCE_RUNBOOK.md`.
- Evidence bundle: `records/W7_10_D6_5_3_BROWSER_E2E_ACCEPTANCE_2026-12-09.md` (script `tests/demo_browser_e2e.py`, run root `/tmp/mainspace-e2e-eaqfpmto`, `E2E_ALL_OK`), D6.5.1/D6.5.2 acceptance records, selected regression below.
- Host facts: Linux 7.0.0-44-generic x86_64; Python 3.12.3; Chromium 159.0.8154.6 headless (Playwright 1.65.3, driver only in `/tmp/opencode/pw`); repository HEAD `415cbb0` plus the uncommitted D6.5.1/D6.5.2/E2E working tree (no commit per standing authorization). Fresh uniquely-named roots under `/tmp`; loopback only; no cloud/provider keys configured.

## Gate mapping

- **A1 launch/shutdown/first-run:** registration form on clean root, no private data visible pre-login; UI shutdown exit 0 twice (clean scenario) — E2E steps `first_run_registration_visible`, `ui_shutdown_exit_0`, `second_ui_shutdown_exit_0`.
- **A2 register→login→apps→save/checkpoint→logout→restart→login→continuity:** full clean scenario executed end-to-end including renamed-document exact content after process restart (`restart_locked_login_checkpoint_and_content_intact`).
- **A3 profile/generation isolation + private-route authorization:** D6.2 bounded acceptance plus `tests/test_demo_server.py` private-gate/denial/CSRF/cookie suite (61 tests) and owner suite; single-profile Demo scope (no cross-profile UI flow exists to exercise).
- **A4 app lifecycle/core functions incl. error paths:** Calculator force result 98.1 with node/plan provenance shown; Text Editor create/save/open; File Manager list/rename; stop/relaunch via panels; error paths at HTTP level (invalid routes/fields, auth failures) in the selected suite.
- **A5 workspace bounds/persistence/checkpoint + explicit crash/restart:** bounds enforced by DemoWorkspace + D6.5.2 limit suite (26 owner tests); checkpoint manual save verified in UI; clean restart continuity verified. **Crash case (explicit):** after SIGTERM/SIGKILL the pre-existing existence-style `runtime.lock` remains and restart fails closed at login (`demo_host_startup_failed`, "another runtime instance holds the lock") until the lock file is removed manually; no workspace/account data corruption was observed (account and files intact on the diagnostic root), but restart does not auto-recover. Stale runtime-lock reclamation was already recorded as not race-free accepted (B0 records) and is **not** fixed by this acceptance; supported restart path is clean shutdown (UI shutdown or Ctrl+C/SIGINT, both verified exit 0).
- **A6 settings/UI truthfulness:** provider key disabled, privacy/permission/storage/accessibility placeholders explicit, legacy card aggregate-only — E2E `settings_truthfulness` + UI contract tests.
- **A7 exact script/regression/checks:** `tests/demo_browser_e2e.py` (manual script), selected regression `tests/test_local_identity.py + tests/test_demo_server.py + tests/test_legacy_workspace_import.py + tests/test_supervisor_compat.py` = **113 passed**; `py_compile` and `git diff --check` passed; evidence maturity labeled per layer in the linked records.
- **A8 release notes/prerequisites/limitations:** this record plus runbook; prerequisites are Python 3.12 + stdlib only for the server (Playwright only for the E2E harness, not for running the Demo). Recovery instructions: clean shutdown before restart; if a prior process was killed, remove `<state-root>/runtime/runtime.lock` only after confirming no Demo process is running, then restart (fail-closed behavior above).

## Known limitations (Demo A disclosure)

- Clean-restart continuity only; killed-process restart blocked by the stale runtime lock (above). Checkpoint is not backup/power-loss durability.
- Recovery and instance lock are Linux-verified; Windows/macOS execution pending.
- Legacy import is acceptance-tested but excluded from the clean-state runbook path (separate seeded scenario in the same E2E run); legacy checkpoints are never imported.
- No human manual run, no Firefox/WebKit pass, no screen-reader/localization verification (Demo C scope).
- Provider/SecretStore remains disabled/fail-closed (Demo B gate); no external AI is called.

Demo A is accepted within these bounds. Demo B remains blocked on D6.3 live OS Vault round-trip approval, the consent/provider-invocation slices, and a user-authorized provider credential presented through the local UI (never via chat/logs).
