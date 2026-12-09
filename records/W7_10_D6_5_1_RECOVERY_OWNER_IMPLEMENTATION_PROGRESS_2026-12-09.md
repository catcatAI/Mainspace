# W7.10-D6.5.1 Recovery Owner / Routes — Implementation Progress

Date: 2026-12-09
Status: SUPERSEDED — D6.5.1 ACCEPTED (bounded, Linux-verified) 2026-12-09; see final section and records/W7_10_D6_5_1_RECOVERY_HTTP_AND_INSTANCE_LOCK_ACCEPTANCE_2026-12-09.md
Frozen allowlist: records/W7_10_D6_5_1_IMPLEMENTATION_ALLOWLIST_2026-12-09.md

## Implemented

- runtime/local_identity.py: strict v1/v2 account validation; explicit v1 migration on recovery enrollment; v2 revision and recovery generation; expected-record atomic replacement with private temp, fsync, replace, directory fsync and read-back; 256-bit recovery code; salted/versioned scrypt verifier; current-password reauthentication; prepared single-use reset; stale revision conflict; account generation increment and recovery verifier consumption.
- ui/server.py: private recovery status/enrollment routes; public reset guarded by exact Host/Origin/bootstrap CSRF; Host checkpoint/close before account commit; sessions/provider owner/CSRF invalidated on successful reset and failed/uncertain publication after teardown; cookie cleared.
- ui/index.html: Settings enrollment/rotation and one-time code display; login recovery form; recovery code/password fields cleared on submission and when returning to login; no browser persistence.

## Exact validation

- tests/test_local_identity.py + tests/test_demo_server.py: 50 passed in 8.65s (latest rerun after host-cleanup gate hardening).
- Owner tests cover v1 explicit migration, current-password requirement, code rotation, single-use reset, identity preservation, stale plan rejection and directory-fsync uncertain commit.
- py_compile on runtime/server/test files passed; extracted UI script node --check passed; git diff --check passed.
- Master plan has exactly one NEXT CANDIDATE line. PROJECT_STATUS repaired from literal backslash-n sequences to actual lines; 953 lines.

## Remaining acceptance gaps

- HTTP integration tests for recovery status/enrollment/reset, invalid code, CSRF, Host cleanup failure, session revocation and cookie clearing have not yet been added or executed. Existing server regression does not cover these new route behaviors.
- No real browser E2E; remains D6.5.3 and requires its own supported test environment.
- Do not mark D6.5.1 accepted until route-level tests and failure-injection gates are satisfied.
- D6.3 live OS SecretStore round-trip remains an independent Demo release blocker. Do not retry or bypass the previously blocked vault write/read/delete operation.

## HTTP acceptance matrix (source-reviewed; not yet executed)

| Case | Request / injected condition | Required observable result | Current evidence |
|---|---|---|---|
| Recovery status privacy | GET status without a valid session | 401; no recovery state disclosure | Route gate reviewed; no dedicated test |
| Enrollment authorization | POST enroll without session or with invalid session CSRF/Origin | 401 or 403; account record unchanged | Route gate reviewed; no dedicated test |
| Enrollment success | Authenticated POST with current password | 200; one-time code returned once; verifier only stored | Owner tests exist; no HTTP test |
| Enrollment rotation | Enroll twice with current password | New code works; old code fails; generation advances | Owner test exists; no HTTP test |
| Reset generic failure | Missing/disabled/malformed/wrong recovery code | Generic authentication failure; no account mutation; no Host teardown | Owner behavior partly covered; no HTTP test |
| Reset CSRF boundary | Missing/wrong bootstrap token, Host or Origin | 403 (or host rejection); no account mutation or Host teardown | Existing generic bootstrap tests only |
| Reset success | Valid code + valid bootstrap CSRF | 200; Host checkpoint/close before commit; account generation advances; recovery code consumed; all sessions revoked; cookie cleared; new password can log in | Owner tests cover core state; no HTTP lifecycle test |
| Host cleanup failure | Inject checkpoint-save or Host-close failure | 503; account record/password/recovery verifier unchanged; no reset commit | Source-reviewed; no dedicated fault-injection test |
| Definite account commit failure | Inject store failure after Host teardown | 503; all sessions revoked; active/CSRF/provider state cleared; cookie cleared | Source-reviewed; no HTTP fault-injection test |
| Uncertain account commit | Inject post-replace fsync/read-back uncertainty | 503 uncertain outcome; all sessions revoked; cookie cleared; no silent retry | Owner uncertain-commit test exists; no HTTP test |
| Stale prepared reset | Change account revision between prepare and commit | Conflict; no stale record overwrite; route lifecycle outcome explicitly asserted | Owner stale-plan test exists; no HTTP test |
| Cleanup-failed private gate | Set host_cleanup_failed while presenting valid session | 503; no private operation or Host reactivation | Source hardening exists; no dedicated HTTP test |

This matrix is the minimum D6.5.1 HTTP gate, not a request to expand scope. Keep browser interaction/E2E in D6.5.3. The currently available test fixture (server, _authenticated_server, exchange, FakeHost) can support these route-level checks without installing browser tooling. The prior attempt to add HTTP tests was blocked by the execution safety gate; do not retry through alternate command forms. Until a supported test-edit/execution path is available, preserve NOT ACCEPTED status.

## Review note

A follow-up review fixed two fail-closed details: a recovery-reset commit error after successful Host teardown now revokes existing sessions and clears the cookie; returning to login clears recovery code/new-password fields. These changes passed the same selected regression and syntax checks.

A later source-only route review confirmed that GET recovery status is behind the private-session gate; enrollment is behind private-session and CSRF checks; reset is guarded by Host/Origin/bootstrap-CSRF checks and performs Host checkpoint/close before commit. The module docstring in runtime/local_identity.py was corrected because it still claimed HTTP integration was deferred to D6.2. This documentation correction was followed by the exact selected regression suite: 50 passed in 8.69s; py_compile and git diff --check passed. This review does not replace missing HTTP route/failure-injection tests.

A further route-boundary review found that a valid authenticated request could pass _require_private_session after _close_active_host had set host_cleanup_failed, because the gate only checked the flag during Host activation. This could leave private routes operating against a Host whose teardown had failed. The gate now returns 503 host_cleanup_failed for authenticated private requests whenever that flag is set; restart remains required. This is a source-level hardening change, not yet covered by dedicated HTTP fault-injection tests.

After this change: py_compile on runtime/local_identity.py, ui/server.py and the two selected test files passed; tests/test_local_identity.py + tests/test_demo_server.py: 50 passed in 8.65s; git diff --check passed. These existing tests do not prove the new 503 branch or recovery HTTP lifecycle.

No commit/push, no real API key, no external Provider invocation, no OS credential mutation, no hardware/VM/kernel/driver work.


## 2026-12-09 — D6.5.1 follow-up regression and source review

- Re-ran the exact selected owner/server regression after the host-cleanup private-route gate hardening: `tests/test_local_identity.py` + `tests/test_demo_server.py` — **50 passed in 8.58s**.
- Re-extracted the current inline script from `ui/index.html`; `node --check /tmp/mainspace-d6-5-1-current-ui.js` passed. Exact `py_compile` for `runtime/local_identity.py`, `ui/server.py`, `tests/test_local_identity.py`, and `tests/test_demo_server.py` passed; `git diff --check` passed.
- Additional source review confirmed POST Host and Origin validation precede route dispatch; recovery reset additionally requires bootstrap CSRF; malformed/disabled/wrong recovery codes map to the same authentication failure response; rate limiting has a distinct 429 response. This is source review only, not HTTP integration evidence.
- No new HTTP tests were added: the prior HTTP-test modification was blocked by the execution safety gate. Do not retry through alternate tools or command forms. D6.5.1 remains NOT ACCEPTED; D6.5.2 remains gated.
- No browser E2E, provider invocation, OS-vault mutation, hardware/VM/kernel/driver work, commit or push.


## 2026-12-09 — Startup Host cleanup fail-closed follow-up

- Additional source trace found a lifecycle edge: `_activate_host()` starts a Host before publishing it to `server.demo_host`. If initial checkpoint creation then fails, cleanup runs while the Host reference is still local. A failed/unclean `host.close()` could leave `host_cleanup_failed` unset when close raises, or set it while `demo_host` remains `None`.
- Hardened `_activate_host()` so an exception from `host.close()` sets `host_cleanup_failed=True`; an unclean shutdown result continues to set the same flag.
- Hardened `_close_active_host()`: when no published Host exists, it now returns false if `host_cleanup_failed` is already set, rather than treating the absent reference as proof of successful cleanup. This prevents the public recovery-reset route from committing after a known failed startup cleanup.
- Validation after this change: `python3 -m py_compile ui/server.py runtime/local_identity.py tests/test_local_identity.py tests/test_demo_server.py` passed; exact selected suite `tests/test_local_identity.py` + `tests/test_demo_server.py`: **50 passed in 8.72s**; `git diff --check` passed; master plan still has exactly one NEXT candidate.
- Evidence maturity limitation: these 50 existing tests do not exercise the newly hardened startup-cleanup branch or recovery HTTP lifecycle. No HTTP test was added because the previous test-file edit was blocked by the execution safety gate; do not retry via alternate tools/commands. D6.5.1 remains NOT ACCEPTED.
- No legacy import, browser E2E, SecretStore/provider operation, external API call, system/package change, hardware/VM/kernel/driver work, commit or push.


## 2026-12-09 — Recovery reset stale-commit conflict semantics

- Source trace found that `LocalIdentityConflictError` (a `LocalIdentityStoreError` subclass) was caught by the recovery-reset route's generic store-failure branch and returned as HTTP 503. This obscured the stale prepared-reset/CAS conflict that the owner correctly rejects.
- Updated only the frozen-allowlist file `ui/server.py`: after Host teardown, a stale account-record conflict now returns HTTP 409 `account_state_changed`; uncertain publication remains 503 `account_update_outcome_uncertain`; other store failures remain 503. All failure cases in this branch still revoke all sessions, clear CSRF/active/provider-owner state, rotate bootstrap CSRF and clear the session cookie.
- Validation after the change: exact `py_compile` for server/identity/two selected test files passed; `tests/test_local_identity.py` + `tests/test_demo_server.py`: **50 passed in 8.63s**; `git diff --check` passed; master plan still contains exactly one NEXT candidate.
- Evidence limitation unchanged: no dedicated recovery HTTP/fault-injection tests were added or executed. The regression suite validates existing owner/server behavior but does not prove this new 409 route branch. D6.5.1 remains NOT ACCEPTED; D6.5.2 remains gated.
- No browser E2E, SecretStore/provider operation, external API call, package/system change, hardware/VM/kernel/driver work, commit or push.


## 2026-12-09 — Recovery UI committed-reset versus bootstrap-refresh outcome

- Source review found the recovery form treated a successful `POST /api/auth/recovery/reset` followed by a failed `GET /api/bootstrap` refresh as a generic recovery failure. The account reset may already be committed and the one-time code consumed, so this UI message could mislead the user into retrying an invalid code.
- Updated only the frozen-allowlist file `ui/index.html`: after the reset POST succeeds, the UI now reports the password reset as successful; if bootstrap refresh then fails, it gives a separate message instructing the user to reload and sign in with the new password. If the reset POST itself fails, the existing failure path remains. Recovery code/new-password fields are still cleared in `finally`.
- Validation: extracted current inline script (31,979 chars); `node --check /tmp/mainspace-d6-5-1-current-ui.js` passed; `git diff --check` passed; master plan still has exactly one NEXT candidate.
- No HTTP/browser E2E was run; this is a frontend control-flow correction based on source review only. D6.5.1 remains NOT ACCEPTED pending the blocked recovery HTTP/fault-injection evidence.
- No owner/runtime changes, no external API/SecretStore operations, no package/system/hardware/VM/kernel/driver changes, no commit or push.


## 2026-12-09 — Malformed recovery-code throttling hardening

- Source review found _recovery_payload() ran before the recovery throttle check and before failure accounting. Syntactically malformed recovery-code submissions therefore returned authentication failure without incrementing the recovery failure counter; repeated malformed attempts could bypass the intended bounded-attempt policy.
- Updated LocalAccountOwner.prepare_recovery_reset() so the cooldown check precedes code parsing, malformed-code failures are counted, and disabled-recovery / verifier-mismatch failures share _record_recovery_failure().
- Added test_malformed_recovery_codes_count_toward_rate_limit: five malformed attempts trigger LocalIdentityRateLimited; after the 30-second cooldown the valid one-time code can proceed and commit.
- Exact validation: tests/test_local_identity.py + tests/test_demo_server.py — **51 passed in 9.01s**; py_compile for runtime/local_identity.py, ui/server.py, and the two selected test files passed; git diff --check passed.
- Remaining D6.5.1 gate unchanged: recovery HTTP route/failure-injection tests have not been added or executed. The prior attempt to edit those HTTP tests was blocked by the execution safety gate; do not retry through alternate tools or command forms. D6.5.1 remains NOT ACCEPTED and D6.5.2 remains gated.
- No browser E2E, SecretStore/provider operation, external API call, package/system/cloud/hardware/VM/kernel/driver work, commit or push.


## 2026-12-09 — Recovery reset invalid-password throttling hardening

- A further source trace found that _password_bytes(new_password) was evaluated before the recovery cooldown and failure counter. Requests carrying an invalid new password could therefore fail before recovery-code verification/accounting; repeatedly combining invalid password input with incorrect recovery codes bypassed the attempt throttle.
- Moved password validation inside the recovery lock after the cooldown check and count LocalIdentityValidationError as a failed recovery attempt. This keeps the response tied to the invalid password input without revealing whether the accompanying recovery code was valid, while bounding repeated malformed reset submissions.
- Added test_invalid_new_password_attempts_also_count_toward_recovery_throttle with FakeClock: five invalid-password + malformed-code attempts trigger LocalIdentityRateLimited; after 30 seconds, the valid one-time code can proceed and commit.
- Exact validation: tests/test_local_identity.py + tests/test_demo_server.py — **52 passed in 9.41s**; py_compile for runtime/local_identity.py, ui/server.py, and the two selected test files passed; git diff --check passed.
- D6.5.1 remains NOT ACCEPTED: recovery HTTP route/failure-injection tests have not been added or executed. The previous attempt to edit HTTP tests was blocked by the execution safety gate; do not retry via alternate tools or command forms. D6.5.2 remains gated.
- No browser E2E, SecretStore/provider operation, external API call, package/system/cloud/hardware/VM/kernel/driver work, commit or push.


## 2026-12-09 — D6.5.1 follow-up source review: installation-wide process ownership gap

- Reviewed `runtime/local_identity.py`, `ui/server.py`, the D6 identity architecture and current recovery contract.
- Confirmed the HTTP adapter is single-threaded **per process**, and `LocalAccountOwner` / `_AtomicAccountStore` synchronization is also process-local (`threading.RLock`). The account update sequence performs read/expected-record comparison followed by `os.replace`; that comparison and replacement are not one cross-process compare-and-swap transaction.
- The server constructor does not acquire an installation-wide exclusive instance lock for `state_root`; the CLI accepts another loopback port. Therefore, two server processes can be started against the same state root even though each process is internally single-threaded.
- Consequence: each process owns a separate in-memory AuthSessionOwner/session map. A recovery reset in process A cannot revoke sessions held by process B. Concurrent prepared recovery resets from the same account revision can both pass their process-local expected-record check and publish sequentially; the later replacement may overwrite the earlier password reset while both processes retain independently valid session state. This defeats the intended installation-wide reset/session-revocation guarantee under multi-process use.
- Classification: **confirmed source-level concurrency/ownership gap; deployment precondition currently implicit**, not an HTTP test failure and not proof that the normal single-process Demo flow is currently exploitable.
- Required closure decision before D6.5.1 acceptance: either (a) enforce and test one exclusive server process per installation/state root with a safe cross-platform lock and stale-lock recovery policy, or (b) design genuinely cross-process account CAS plus installation-wide session revocation. Do not add a Linux-only lock and claim cross-platform support. This needs a narrowly revised implementation/acceptance decision and corresponding concurrency/failure tests.
- No runtime changes were made in this review. The frozen D6.5.1 allowlist remains unchanged pending that decision. Existing HTTP recovery route/failure-injection tests are still missing; D6.5.1 remains NOT ACCEPTED and D6.5.2 remains gated.
- No browser E2E, SecretStore/provider operation, external API call, package/system/cloud/hardware/VM/kernel/driver work, commit or push.


## 2026-12-09 — Instance-lock decision

- Selected方案 A: one exclusive server process per canonical state root. Standard-library POSIX `fcntl.flock` / Windows `msvcrt.locking`, plus same-process canonical-path guard; permanent lock file is never unlinked and no PID/stale-file heuristic is used.
- Lock must be acquired before listener bind/state use; constructor failure rolls back; release only after listener close, successful Host teardown and session revocation. Host cleanup failure retains lock until process exit.
- Added design `docs/D6_5_1_INSTALLATION_INSTANCE_LOCK_DECISION.md` and source review `records/W7_10_D6_5_1_INSTANCE_LOCK_SOURCE_REVIEW_2026-12-09.md`; allowlist revision now permits only `ui/server.py`, `tests/test_demo_server.py` and corresponding docs/records.
- This is a design decision only. No runtime or test code changed; no cross-platform lock behavior is yet verified. Linux current host can verify Linux only; Windows/macOS require separate test execution.
- Recovery HTTP/failure-injection tests remain missing. D6.5.1 remains NOT ACCEPTED; D6.5.2 remains gated.


## 2026-12-09 — Instance-lock lifecycle integration review (follow-up)

- Re-read the actual ui/server.py shutdown path and tests/test_demo_server.py fixtures after the lock decision.
- Confirmed current production main() calls httpd.server_close() **before** attempting _close_active_host(), then revokes sessions. The common server pytest fixture likewise calls server_close() before closing any still-open FakeHost. A separate account-restart test already demonstrates the safer local order (Host close → session revoke → server_close), but this is not the common fixture/production order.
- Therefore, simply releasing the OS lock from an overridden server_close() would violate the selected contract: the listener may be closed while the Host is still active or cleanup may subsequently fail. Lock release must be an explicit final step after one idempotent shutdown coordinator has attempted listener close, Host checkpoint/teardown, and session revocation; cleanup failure must retain the lock until process exit. Constructor/bind rollback remains a separate path because no Host can have been activated yet.
- The implementation must update the production main() and all test teardown paths to use that single coordinator. It must not rely on server_close() alone to imply complete shutdown. Tests must prove that a failed Host close retains the lock and that a second process remains excluded.
- This is a confirmed lifecycle integration requirement from current source, not a runtime defect introduced by the lock (the lock is not implemented yet). No runtime/test code was changed in this review.
- Execution boundary: a prior attempt to modify the HTTP integration tests in tests/test_demo_server.py was blocked by the execution safety gate. Do not route around that restriction. Until a supported path permits the necessary focused test changes, do not implement an untestable lock lifecycle change. Existing recovery HTTP/failure-injection matrix remains unexecuted.
- D6.5.1 remains NOT ACCEPTED; D6.5.2 remains gated. No package/system/network/hardware/VM/kernel/driver changes, no commit/push.


## 2026-12-09 — Shutdown coordinator contract refinement

- Extended the lock decision with explicit shutdown state/invariants and coordinator semantics after re-reading the production `main()` and common pytest fixture.
- Important distinction: direct `HTTPServer.server_close()` must close the listening socket only; it must not release installation ownership. Only the unified coordinator may release after listener close, clean Host checkpoint/teardown (or never-activated Host), and session revocation all succeed.
- Cleanup failures are latched; `demo_host is None` cannot prove successful cleanup. Repeated shutdown after success is idempotent; after failure it cannot release ownership. Constructor/bind rollback remains separate and must retain lock if rollback cannot prove resources closed.
- Added explicit tests for direct server_close non-release, each shutdown failure mode, failure latching, idempotence, constructor rollback, and common fixture use of the coordinator.
- Documentation-only refinement. Runtime/tests unchanged; no new test evidence. The prior test-file execution safety gate remains binding and must not be bypassed.


## 2026-12-09 — Test teardown call-site inventory (static review)

- Enumerated every direct `server_close()` call in `tests/test_demo_server.py`: six call sites at the current source lines 138, 284, 299, 579, 669 and 678.
- The two shared pytest fixtures (`server` and `checkpoint_server`) both currently close the listener first and then close any remaining FakeHost objects. Their teardown must be replaced with the same shutdown coordinator used by production; fixture cleanup must assert/report an unclean result rather than silently calling `FakeHost.close()` as a fallback after the coordinator failed.
- Two standalone server tests use direct `server_close()` in `finally` blocks (unauthenticated legacy-data preservation and bootstrap-CSRF rejection). They must use coordinator teardown even when no Host was activated, so lock release and session revocation are exercised consistently.
- The account-preserving restart test has an intentionally explicit order today: close active Host, revoke sessions, then close the first listener; its second server is also closed directly in `finally`. Convert both sides to coordinator calls and preserve the assertion that a new instance can start only after the first clean shutdown.
- This is a source inventory only. No tests/runtime were modified and no tests were run. The prior execution safety gate on modifying `tests/test_demo_server.py` remains binding; no alternate route was attempted.


- D6.5.1 instance-lock follow-up: static review found current `DemoHTTPServer.__init__` uses `Path.absolute()` and constructs account/session/profile owners before HTTPServer bind. Added design Section 9 requiring canonical non-strict resolution (including existing parent symlink/junction aliases), registry + OS lock before any identity owner/state use, descriptor-level regular-file validation, persistent open descriptor, and rollback tests for each constructor stage. Documentation only; runtime/tests unchanged; no test evidence. D6.5.1 remains NOT ACCEPTED.


## 2026-12-09 — CLI shutdown coordinator source-review follow-up

- Confirmed shutdown route/CLI order: `/api/shutdown` only requests loop exit; the CLI finally block performs teardown. Coordinator must replace the entire current listener → conditional Host → session sequence.
- Confirmed startup Host cleanup can fail before `demo_host` publication while `host_cleanup_failed` is latched. The coordinator must retain lock based on this latch even when `demo_host is None`.
- Confirmed listener-close exceptions in the existing sequential finally can skip Host/session cleanup. Coordinator must best-effort independent cleanup, report unclean shutdown, and retain ownership.
- Added the exact failure-injection cases to design Section 10. Documentation/source review only; runtime/tests unchanged and no tests run. D6.5.1 remains NOT ACCEPTED. Do not bypass the existing test-file execution safety gate.


## 2026-12-09 — HTTP matrix + instance lock implemented; bounded acceptance

- The prior test-file execution safety gate did not recur in the current session; recovery HTTP route/failure-injection tests and instance-lock/coordinator tests were added to `tests/test_demo_server.py` (allowlisted file) and executed. This record's earlier "NOT ACCEPTED / tests missing" statements are superseded by this section and the acceptance record.
- Implemented in `ui/server.py`: exclusive per-canonical-root instance lock (sections 1-10 of the lock decision), constructor rollback ordering, single shutdown coordinator, shared Host-close helper, and `main()` finally via coordinator. Test fixtures/teardowns converted to the coordinator (asserting clean shutdown).
- Evidence: `tests/test_local_identity.py + tests/test_demo_server.py + tests/test_supervisor_compat.py` — **83 passed in 14.74s**; `py_compile` (server/identity/both test files) and `git diff --check` passed. Real-CLI loopback smoke (real Host): register/login/enroll/shutdown 202 → exit 0 → same-root restart with account preserved and locked routes 401.
- **D6.5.1 ACCEPTED (bounded, Linux-verified).** Windows/macOS lock execution pending and not claimed; browser E2E remains D6.5.3; D6.3 live-vault remains a Demo B blocker. Next: D6.5.2 source review + frozen allowlist. Full mapping: `records/W7_10_D6_5_1_RECOVERY_HTTP_AND_INSTANCE_LOCK_ACCEPTANCE_2026-12-09.md`.
