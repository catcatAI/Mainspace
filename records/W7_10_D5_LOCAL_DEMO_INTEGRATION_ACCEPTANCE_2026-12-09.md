# W7.10-D5 — Fresh Local Demo Launch, Three-App Integration and Restart Acceptance

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — real software-launched local Demo and restart smoke passed  
**Parent:** records/W7_10_D4_CHECKPOINT_AUTOSAVE_ACCEPTANCE_2026-12-09.md

## 1. Real local launch

- Started the real python -m ui.server entrypoint with the default real Mainspace Runtime Supervisor and MainspaceDemoHost, not the FakeRuntime used by unit tests.
- Used a fresh isolated temporary data root under /tmp/mainspace-demo-d5-final-*/state; no existing user workspace or project runtime data was used.
- Server bound only to 127.0.0.1. The smoke client used only loopback HTTP requests; no cloud, external API, remote model or external service was configured.
- GET /api/status returned Host READY and exactly three registered applications.
- GET / served the UI containing Calculator, Text Editor, File Manager and Checkpoint panels with the runtime CSP nonce substituted.

## 2A. Accepted host and bundle identities

Host used for the real integration run:
- OS/kernel: Linux 7.0.0-44-generic, x86_64, glibc 2.39.
- Python: 3.12.3.
- Repository HEAD at acceptance: 7b4b3ab3f0f118c327f734275076d1422f30e1c3. The D0–D5 source changes were in the uncommitted working tree; no commit/push was made.
- Execution path: native trusted first-party Python bundles → Graph/CAS/Registry → GraphApplicationSupervisor in-process → localhost UI adapter at 127.0.0.1.
- User data root: a fresh temporary root under /tmp for the acceptance run; production runbook default is .runtime-state/demo under the repository root.

Resolved immutable bundle identity (SHA-256 fields):

| App ID | Version | Artifact digest | Catalog hash | Plan hash | Descriptor fingerprint |
|---|---|---|---|---|---|
| org.mainspace.engineering-calculator | 1.0.0 | dfda5ebea6faa40180c893394efb442d229aef917e1ac2843320b166f3cad293 | 80b1714f6a9476a3d90fbf79e2b68a37914603b7ec8e4939ba3d1561cc15a1d6 | f46fcdd893cf6ffaa59bf1654b6dadbc35634546efa897746ceb8cdc83aff814 | 4ccb4e48a3b69bada2bd98e13f063a75179385d54a8f9bf7d2cbebcc5648f9c5 |
| org.mainspace.file-manager | 1.0.0 | d72ff44f2e56e0d29bdcc1c7aaec4b2d2d5b2ed77b3405d2d0f82279966d02c7 | d7362520360493225655d4de9011b76c38b5d35a2316d66b1ca540f8374275ee | 1d14049932e21bddfa4b2631ce51ce854d1f9b434b6c69df1c7b75cb8a1d80ea | 23e56d438e9bc0bc591651024ccfa782b19eaf38d39ea68b5656ea020b619310 |
| org.mainspace.text-editor | 1.0.0 | d72ff44f2e56e0d29bdcc1c7aaec4b2d2d5b2ed77b3405d2d0f82279966d02c7 | 7241c4434736919caf5ba8ddd353a6e28e4cc88f82e31a1488294645e029d3f5 | 4cda1a441bf0fabcb3a650545a448363f2d951ac7580155f68201263afc643a7 | 3e545eac4f75c8007bac0ac1b9dae7e85f6841a2454deb6faf9e504548226c77 |

The Text Editor and File Manager share the same source artifact manifest digest because both are built from the same reviewed first-party app module/static table; their Graph catalog and plan identities remain distinct.

## 2. Three-app end-to-end

- Started Engineering Calculator, Text Editor and File Manager as real Graph application instances.
- Text Editor saved demo-note.txt through document.save.
- File Manager read the same bytes through workspace.read, then renamed it to renamed-note.txt.
- Engineering Calculator evaluated force with inputs 10 and 9.81; returned 98.1.
- Immediate app/workspace commits advanced checkpoint generation to at least 3; checkpoint status reported verified.
- Orderly shutdown completed with process exit code 0.

## 3. Restart and persistence

- Restarted the same Demo root using a fresh server process.
- Host returned READY; checkpoint startup verification reported recovery_status=verified.
- Started File Manager and read renamed-note.txt; content exactly matched the pre-shutdown bytes.
- Second orderly shutdown completed with process exit code 0.
- A third restart simulated a newer Workspace content revision while Mainspace was stopped. Startup reported workspace_changed_since_checkpoint, preserved and read the newer document without rollback, and manual checkpoint reconciled the manifest to verified before clean shutdown.

## 4. Validation evidence

- D4/D3 combined selected suite: 119 passed.
- Real Runtime/Host loopback integration: first launch PASS; all three apps PASS; immediate checkpoint PASS; clean shutdown PASS; restart/recovery PASS; workspace persistence PASS.
- HTML/CSP/no-inline-handler/no-style audit PASS.
- Node inline JavaScript syntax check PASS.
- Exact Python py_compile list PASS.
- git diff --check PASS.
- Relevant Markdown relative links: 0 broken.
- Master Plan and PROJECT_STATUS each contain exactly one NEXT.

## 5. Boundaries and remaining limitations

- This is the first software-launched local Demo, not a hardware-booted operating system.
- Offline dependency evidence is a loopback-only integration run with no configured external dependency plus source-boundary review. It is not a host-wide network namespace/firewall isolation test.
- Browser UI was served and its JavaScript syntax/CSP were checked; no automated real-browser click/visual regression suite was run.
- Apps are in-process and capability facades are not OS sandboxing.
- Text Editor is UTF-8 plain text; its 1.2-second debounced autosave can still lose a buffer during the debounce/in-flight window.
- Checkpoint is local publication/read-back integrity only, not proven power-loss durable, cross-process safe or system-wide crash recovery. W1.11-G2/W2.16 remain separate.
- No AWS/E0 VM/Guest/kernel/driver/device/GPU/display/audio hardware or physical boot was used.
- No commit or push was performed.

## 6. Final disposition

**W7.10 Local Demo D0–D5 is ACCEPTED as a usable software-launched, local-first Demo.** It can start on the existing software Runtime, list and launch its three first-party Graph apps, edit/manage shared local documents, calculate through Graph, publish local checkpoints, shut down cleanly and restart with workspace data preserved.

This acceptance does not claim general Windows/Linux application compatibility, hostile-code sandboxing, power-loss durability or hardware OS readiness.
