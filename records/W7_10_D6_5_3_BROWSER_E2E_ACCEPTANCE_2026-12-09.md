# W7.10-D6.5.3 Browser E2E — Acceptance

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)** — automated headless-Chromium E2E executed against the real Demo server; this is browser automation evidence, not a human manual run and not screen-reader/accessibility verification.
- Script: `tests/demo_browser_e2e.py` (manual, not collected by pytest; requires Playwright)
- Environment: Linux 7.0.0-44-generic x86_64, Python 3.12.3; Playwright 1.65.3 + greenlet 3.5.6 installed only into `/tmp/opencode/pw` via pip `--target` from the local wheel cache (no system modification); Chromium 159.0.8154.6 (playwright chromium-1255, pre-existing local browser cache — no browser download was needed).
- Run: `PYTHONPATH=/tmp/opencode/pw python3 tests/demo_browser_e2e.py` → `E2E_ALL_OK` (20 step markers, root `/tmp/mainspace-e2e-eaqfpmto`).

## Coverage executed

Clean-state scenario: first-run registration visible and private shell hidden → register/login with HttpOnly session cookie and zero localStorage/sessionStorage → reload returns to login form (current session contract) → Calculator force 10×9.81 = 98.1 → Text Editor create/save marker document → File Manager list + rename via prompt dialogs → manual Checkpoint generation published → Settings truthfulness (provider key disabled, placeholders explicit, clean root legacy status) → recovery enrollment UI (one-time code shown and dismissed) → logout locks shell and clears editor → recovery reset UI (old password fails, new succeeds) → renamed document content exact → UI shutdown exit 0 → fresh-process restart on same root: locked, login, checkpoint status present, document content intact → second clean shutdown exit 0.

Legacy scenario (second seeded root): settings detects legacy workspace → preview → explicit import → imported file readable in Text Editor at `legacy-imports/<id>/docs/legacy-note.txt` → cancel on a fresh preview disables import and publishes nothing → on-disk invariants: source file byte-identical, legacy checkpoint marker intact and never imported.

## Findings during execution (all in test harness, no product defect)

- Page CSP (`script-src 'nonce-…'`) blocks Playwright string-predicate `wait_for_function`; the script polls DOM text/values from Python instead.
- Editor `document.new` clears the textarea asynchronously; the script waits for its completion marker before typing (an initial race saved a 0-byte file in the harness, product behavior correct).
- Legacy seeding must create the data root itself at 0700 (`mkdir(parents=True)` creates intermediates with umask modes, which DemoHost refuses).
- Harness cleanup uses SIGINT (clean coordinator shutdown). SIGTERM/SIGKILL leaves the legacy `runtime.lock` existence lock held and the same root then fails closed at startup ("another runtime instance holds the lock"); stale-lock reclamation was already recorded as not race-free accepted in the B0 records and remains a known limitation (see Demo A record), not changed by this slice.

## Limitations

- Headless Chromium only; no Firefox/WebKit pass, no human manual run, no screen-reader or full accessibility/localization verification (Demo C RG-14 remains open).
- Single-profile happy paths plus targeted failure UI states; exhaustive negative browser flows remain covered at HTTP level by `tests/test_demo_server.py`.

D6.5.3 gates (contract section 5) are satisfied within this bounded scope: first registration, one-time recovery display, login/reload/restart-locked/logout/recovery, HttpOnly cookie with no token in JSON/URL/browser storage (asserted in the clean scenario), private-route denial at HTTP level (existing suite), and workspace/editor/settings clearing on logout.
