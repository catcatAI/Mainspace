# W7.10-D6.5.1 Instance Lock Source Review and Decision

- Date: 2026-12-09
- Status: DECISION ACCEPTED FOR IMPLEMENTATION; NOT RUNTIME ACCEPTANCE
- Source: `ui/server.py`, `runtime/local_identity.py`, `tests/test_demo_server.py`, D6 identity/recovery contracts.

## Findings

- `DemoHTTPServer` is single-threaded per object, not installation-exclusive.
- Account store CAS and LocalAccountOwner locking are process-local.
- AuthSessionOwner sessions are held in process memory; another server process cannot revoke them.
- CLI accepts a configurable port, so another process can point at the same state root.
- Existing tests create a new server after the first server closes its Host and listener; lifecycle tests will need to assert that lock ownership ends only after the complete shutdown sequence.

## Decision

Choose A: one server owner per canonical state root. Use standard-library OS advisory file locks (POSIX `fcntl.flock`; Windows `msvcrt.locking`) plus a process-local canonical-path registry. Keep a permanent lock file and never unlink it. OS releases the lock on process exit/crash; no PID/stale-file heuristics. Acquire before listener bind/state use; rollback on initialization failure; release only after listener close and successful Host teardown/session revocation. Cleanup failure retains the lock until process exit.

This is the smallest product-aligned cut: the Demo promises one local installation/account, not concurrent multi-process serving. It closes the source-level precondition behind cross-process session revocation and prepared-reset races without adding a database or a second authority.

## Scope and evidence

- Revised design: `docs/D6_5_1_INSTALLATION_INSTANCE_LOCK_DECISION.md`.
- Runtime implementation remains pending; no runtime/test code changed in this decision step.
- Existing recovery HTTP/failure-injection tests are still missing.
- Linux is the current development platform. Windows/macOS cannot be marked verified without running the focused process-lock tests there.
- Network filesystems and hostile same-UID processes are explicitly outside the first Demo lock guarantee.
- D6.5.1 remains NOT ACCEPTED; D6.5.2 remains gated.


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


## 9. Constructor ordering and canonical-path implementation constraints

A fresh source read of `DemoHTTPServer.__init__` found that the current code assigns `Path(state_root).absolute()` and constructs `LocalAccountOwner`, `AuthSessionOwner`, and `UserProfileOwner` before calling `HTTPServer.__init__`. This is the pre-lock initialization order today; it must be changed as part of the implementation, not copied into the new lock path.

Required order for the revised constructor:

1. Validate bind address, mutually exclusive Host/factory arguments, and required state_root without touching account data.
2. Canonicalize the state root using a non-strict resolution strategy so a not-yet-created leaf is supported while existing parent symlink/junction aliases resolve. Apply platform path normalization/case normalization for the in-process registry key (Windows case-insensitive semantics included).
3. Ensure/create the root with restrictive permissions, then acquire the process-local registry claim and OS lock before constructing any account/session/profile owner or reading/writing identity state.
4. Only after ownership is established, construct owners and call `HTTPServer.__init__` to bind. If any step fails, unwind in reverse order; release claims only when all partially created listener/handles are demonstrably closed. Otherwise retain ownership until process exit.

Lock-file open/validation requirements to make the decision testable:

- Open the persistent lock file without following a final-component symlink where the platform supports it; verify the opened descriptor refers to a regular file (descriptor-level metadata, not only a prior path check).
- Keep the file descriptor open for the full lock lifetime. Do not close/reopen the file between lock acquisition and release.
- On POSIX, use nonblocking exclusive `flock` on that descriptor; on Windows, ensure the locked byte exists and lock/unlock the same byte range on the same open descriptor. Fail closed for unsupported platforms/APIs.
- Treat canonicalization, directory creation, descriptor validation, registry acquisition, OS locking, owner construction, and listener bind as distinct failure points in tests. In particular, an owner-construction failure after lock acquisition must rollback just like a bind failure.
- Do not claim this prevents hostile same-UID replacement of the lock file; that remains outside the stated threat boundary. The descriptor check is to reject accidental/suspicious malformed lock paths and avoid path-only validation races.

This is a source-grounded implementation refinement only: current `Path.absolute()` does not by itself implement the selected symlink/junction canonicalization contract, and account/session owners currently initialize before listener bind. No runtime/test code was changed and no tests were run.


## 2026-12-09 — CLI shutdown and unpublished-Host cleanup latch review

- Re-read `main()`, `Handler._activate_host()`, `Handler._close_active_host()`, and the shutdown route.
- `/api/shutdown` sets `shutdown_requested`; the single-threaded CLI loop returns from the handler, exits its loop, and performs teardown in `finally`. The response-before-teardown sequence must be preserved.
- Current `main()` closes the listener, conditionally calls Host cleanup only if `demo_host is not None`, then revokes sessions. This must be replaced by one coordinator; no residual partial cleanup branch should remain.
- Confirmed a startup edge: `_activate_host()` may start a Host and fail before publishing it to `demo_host`. If that Host's cleanup fails or reports unclean, `host_cleanup_failed=True` is latched while `demo_host` remains `None`. The coordinator must honor the latch and retain lock ownership.
- A listener-close exception in the current sequential `finally` would prevent later cleanup statements. The coordinator must capture that failure, still attempt independent safe Host/session cleanup, and retain the lock.
- Added required failure cases to design Section 10. Source review only: no runtime/tests changed and no test evidence. D6.5.1 remains NOT ACCEPTED; the earlier test-file execution safety gate remains binding and must not be bypassed.
