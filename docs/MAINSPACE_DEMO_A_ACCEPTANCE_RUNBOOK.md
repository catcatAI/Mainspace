# Demo A — Local Runnable System Acceptance Runbook

Date: 2026-12-09
Status: PREPARED — NOT EXECUTED; NOT RELEASE ACCEPTANCE
Authority: `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
Scope: Human-operated clean-state acceptance for the local software demo. This runbook does not replace unit, HTTP integration, browser E2E or host-integration tests.

## 1. Purpose and claim boundary

Demo A proves that the current Mainspace software can be launched by an existing host OS, authenticate one local installation account, run its three fixed trusted bundled applications, preserve bounded workspace data across a clean restart, and report limitations honestly.

It does NOT prove a hardware-booted OS, arbitrary desktop-app compatibility, hostile-app sandboxing, same-UID hostile-process isolation, power-loss durability, complete backup/restore, OS-wide resource fairness or remote deployment.

## 2. Preconditions and safe test setup

1. Use the supported development host documented by the current D5 acceptance (Linux x86_64, Python 3.12.3 at that acceptance); record actual OS/kernel/Python/repository revision for each new run.
2. Start from a newly created, uniquely named empty data root under `/tmp`. Do not point the test at `.runtime-state/demo`, a personal workspace, or any existing account data. Do not delete an existing root to make the test pass.
3. Ensure the selected port is unused. Keep the listener on 127.0.0.1 only.
4. Do not configure cloud, external AI, provider keys, remote models or network services. Do not import legacy anonymous workspace data.
5. Record test operator, date/time, root path, port, app bundle identities and any deviation. Redact passwords, session cookies, recovery codes and all secrets from logs/screenshots.

Start from repository root:

```sh
PYTHONPATH=. python3 ui/server.py --root /tmp/mainspace-demo-a-acceptance-run-YYYYMMDD-HHMMSS --port 8765
```

Open `http://127.0.0.1:8765/`. The example root name is a placeholder; choose a new unused name. If startup reports the port occupied, stop and select another unused port; do not broaden the bind address.

## 3. Acceptance sequence

### A. First-run and authentication

1. Open the root page in a fresh browser profile/private window.
2. Confirm the public shell shows registration when no local account exists; no private app/workspace/checkpoint data is visible.
3. Register one local account using a test-only password. Confirm registration does not silently expose private data before login.
4. Log in. Confirm the UI resolves the authenticated session before showing private app/workspace/checkpoint surfaces.
5. Confirm the profile and PersonalAI/PersonalPair identity are displayed as safe identity metadata; no raw session token appears in page storage, URL or JSON response.
6. Reload the page and confirm the authenticated session behaves according to the current cookie/session contract.
7. Log out. Confirm private surfaces disappear and the public locked shell returns.

Expected: registration/login/logout operate locally; private routes remain inaccessible before authentication and after logout.

### B. Bundled application workflows

After login:

1. Launch Engineering Calculator. Evaluate force with mass 10 and acceleration 9.81. Expected result: 98.1, with calculation provenance available.
2. Launch Text Editor. Create `demo-a-acceptance-note.txt` containing a unique non-secret marker, for example `Mainspace Demo A persistence check`. Save it.
3. Wait for the documented ~1.2-second debounced autosave to settle; use explicit save if available.
4. Launch File Manager. Locate and read the same file. Confirm exact content.
5. Rename it to `demo-a-acceptance-renamed.txt`. Confirm the old name is absent and the new name contains the exact bytes.
6. Exercise supported create/read/write/rename/delete behavior only within the test workspace. Do not attempt arbitrary host paths or destructive operations outside it.
7. Stop and relaunch each app. Confirm app-specific lifecycle state is clear and workspace document content remains intact.

Expected: all three fixed bundled apps run; Editor and File Manager share the same profile-owned Workspace through their bounded capabilities.

### C. Checkpoint and clean restart

1. Trigger a manual checkpoint and wait for its reported completion/verification.
2. Record checkpoint generation/status without copying internal secrets.
3. Use the UI shutdown action or Ctrl+C. Confirm clean process exit; if shutdown reports failure, mark this run failed and do not assume persistence.
4. Start a fresh server process using the same temporary root and same loopback-only policy.
5. Confirm the server starts locked; login is required again because sessions are process-memory only.
6. Log in with the test account. Confirm the renamed document still exists with exact content.
7. Confirm checkpoint startup verification status. If Workspace changed since checkpoint, verify Mainspace reports it and does not roll back newer Workspace content.
8. Shut down cleanly again.

Expected: profile Workspace data survives the tested clean restart. This is not evidence of power-loss durability or full backup/restore.

### D. Settings and honest capability presentation

1. Open Settings after login. Confirm account/profile/pair information is shown without exposing credential material.
2. Confirm provider API-key save/delete remains disabled until D6.3 live OS Vault acceptance.
3. Confirm privacy/consent, app permissions, full storage preferences and accessibility settings are explicitly marked unavailable/not implemented; no inert switch should look functional.
4. Confirm logout returns to the locked shell and private data is no longer rendered.

Expected: settings do not imply that unimplemented security/privacy controls are active.

### E. Recovery and legacy-data release gate

This section is a release blocker, not a feature to assume works.

- Current D6.5.1 recovery owner/routes/UI are implemented but NOT ACCEPTED because dedicated HTTP route and failure-injection tests are missing.
- Therefore this runbook must NOT claim recovery success.
- A Demo A candidate has only two acceptable paths:
  1. D6.5.1 passes its complete HTTP acceptance matrix; or
  2. The candidate explicitly excludes account recovery and proves both its UI entry and public recovery routes are disabled/fail-closed. Hiding only the UI is insufficient.
- Do not test recovery by changing real account data until the route-level test gate is available and approved.
- Legacy workspace import is not part of this run. It remains gated by D6.5.1 and D6.5.2 implementation/acceptance.

## 4. Required evidence bundle

For a real acceptance run, attach:
- Host facts: OS, kernel, architecture, Python, repo revision and dependency state.
- Fresh test-root path and selected loopback port (no secrets).
- Registration/login/logout/reload observations and private-route denial evidence.
- Three app workflow results and exact calculator output.
- Document marker, rename result and post-restart exact content verification.
- Checkpoint generation/status, clean shutdown exit and fresh-process restart result.
- Settings truthfulness and provider-key-disabled observation.
- Recovery release-gate disposition (D6.5.1 accepted, or both UI and public routes proven disabled).
- Exact focused test commands/results, py_compile, JS syntax, git diff check and separate evidence maturity labels.
- Known deviations, failures and cleanup instructions for the uniquely named temporary test root.

Never include passwords, raw cookies, recovery codes, provider keys, private workspace content unrelated to this test or raw secret-store records.

## 5. Pass/fail rules

- A single failed required step means Demo A is NOT ACCEPTED; record the first failing step and preserve logs.
- Unit tests do not substitute for HTTP integration. Source review does not substitute for route execution. Browser E2E is a separate evidence level.
- A manual UI run does not substitute for automated browser E2E or host integration.
- A D0–D5 pass is inherited only for the exact previously accepted source/bundle/host conditions; rerun after relevant code changes.
- Do not claim Demo A while recovery is exposed but unverified, or while visible Settings controls imply functionality that does not exist.
- A release decision must reference this exact runbook revision and its evidence bundle.

## 6. Current execution state

- D0–D5: ACCEPTED as a software-launched local-first pilot under the evidence in `records/W7_10_D5_LOCAL_DEMO_INTEGRATION_ACCEPTANCE_2026-12-09.md`.
- D6.1/D6.2: accepted bounded identity/session/profile and HTTP authorization slices.
- D6.3: real OS SecretStore round-trip not accepted; blocks Demo B, while provider key UI remains disabled for A.
- D6.4: bounded onboarding/Settings UI accepted; placeholders remain unavailable.
- D6.5.1: recovery implementation NOT ACCEPTED; HTTP route/failure-injection evidence missing. It remains the sole master-plan NEXT.
- No run of this full Demo A runbook has been executed. No Demo A release is accepted by this document.
