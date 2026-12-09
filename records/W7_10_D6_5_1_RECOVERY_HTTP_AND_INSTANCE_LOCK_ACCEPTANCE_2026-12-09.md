# W7.10-D6.5.1 Recovery HTTP Routes + Installation Instance Lock — Acceptance

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)** — recovery owner/routes/UI previously implemented, HTTP route/failure-injection matrix executed, and the installation-wide instance lock + shutdown coordinator implemented and verified **on Linux**. Windows/macOS lock execution remains unverified (see Limitations); this acceptance does not claim cross-platform verification.
- Contract: `docs/LOCAL_ACCOUNT_RECOVERY_AND_LEGACY_IMPORT_CONTRACT.md` (D6.5.0)
- Lock design: `docs/D6_5_1_INSTALLATION_INSTANCE_LOCK_DECISION.md` sections 1-10
- Allowlist: `records/W7_10_D6_5_1_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` (+ Revision 1)
- Prior progress: `records/W7_10_D6_5_1_RECOVERY_OWNER_IMPLEMENTATION_PROGRESS_2026-12-09.md`
- References consulted this slice: R-GOV-001 (host-safety/test-boundary governance; only exact selected tests and loopback smoke were run), R-PLATFORM-001 (`docs/MAINSPACE_REFERENCE_CATALOG.md` lines 310-317; official Python `fcntl`/`msvcrt` API shape only), R-APP-001 catalog entry only (no Graph/Registry lifecycle surface changed; the full application-model source was not re-read for this slice). Standing authorization: `docs/PRE_DEMO_STANDING_AUTHORIZATION_POLICY.md`.

## Implemented in this slice

Only allowlisted files changed: `ui/server.py`, `tests/test_demo_server.py`, plus docs/records/status sync.

1. **Exclusive instance lock** (`_DemoInstanceLock` in `ui/server.py`): canonical non-strict state-root resolution, in-process canonical-path registry, permanent `.mainspace-instance.lock` file (never unlinked), descriptor-level regular-file validation with `O_NOFOLLOW` where available, POSIX `fcntl.flock(LOCK_EX|LOCK_NB)` / Windows `msvcrt.locking(LK_NBLCK)` on a persistent descriptor, fail-closed on unsupported API or any OS error.
2. **Constructor ordering** per design section 9: address/argument validation → canonicalize → registry + OS lock → account/session/profile owners → HTTP bind. Bind and owner-construction failures roll back lock ownership; rollback that cannot prove closure retains ownership until process exit.
3. **Shutdown coordinator** `DemoHTTPServer.shutdown_and_release_instance_lock()` per design sections 8/10: the only normal release path. Order is stop-admissions → listener close → Host checkpoint/close (honoring the `host_cleanup_failed` latch when `demo_host is None`) → session revocation + session-bound state clearing → registry/OS release. Each step is best-effort independent; any failure latches `shutdown_failed` and retains the lock. Direct `server_close()` closes only the listener and never releases ownership. `Handler._close_active_host()` now delegates to the shared `_close_active_demo_host()` helper so recovery-reset and shutdown share one fail-closed Host-teardown implementation.
4. **CLI** `main()` finally block replaced by the single coordinator call (response-before-teardown for `/api/shutdown` preserved).
5. **Test fixtures** (`server`, `checkpoint_server`, standalone teardowns, restart test) now use the coordinator and assert clean shutdown; no silent `FakeHost.close()` fallback remains. A latent fixture defect was found and fixed: the factory `mkdir` lacked `exist_ok=True`, which surfaced when a post-recovery re-login re-activated a Host.

## Evidence — exact commands and results

```
python3 -m pytest -q tests/test_local_identity.py tests/test_demo_server.py tests/test_supervisor_compat.py
# 83 passed in 14.74s  (test_local_identity 22 + test_demo_server 57 + test_supervisor_compat 4)

python3 -m py_compile ui/server.py runtime/local_identity.py tests/test_local_identity.py tests/test_demo_server.py
# passed

git diff --check
# passed
```

Real CLI smoke (throwaway script outside the repo, loopback only, temporary state root, real `MainspaceDemoHost`): register 201 → login 200 → recovery enroll 200 → `POST /api/shutdown` 202 → process exit 0 → restart same root `account_initialized=true`, locked `/api/status` 401. This exercises the production `main()` coordinator path with a real Host; it is not browser E2E.

## Gate mapping

Recovery HTTP matrix (`..._RECOVERY_OWNER_IMPLEMENTATION_PROGRESS_...` table) — all rows executed:

| Gate | Evidence |
|---|---|
| Status privacy (401 unauthenticated) | `test_recovery_status_gate_and_enrollment_authorization` |
| Enrollment authorization (session/CSRF/current password) | same test |
| Enrollment success / rotation invalidates old code | same + `test_recovery_enrollment_rotation_invalidates_previous_code` |
| Reset generic failure (malformed/wrong code, no Host teardown) | `test_recovery_reset_success_single_use_and_session_revocation` |
| Reset CSRF boundary (403, no mutation) | same test |
| Reset success: Host close before commit, generation +1, code consumed, sessions revoked, cookie cleared, new password logs in, old password/code fail | same test + owner `test_recovery_reset_is_single_use_rotates_account_generation_and_preserves_profile_pair` |
| Host checkpoint failure blocks commit (503, verifier intact, same code succeeds after repair) | `test_recovery_reset_host_checkpoint_failure_blocks_commit` |
| Definite commit failure after teardown (503, sessions revoked, cookie cleared) | `test_recovery_reset_commit_failure_after_teardown_revokes_sessions` (parameterized: store error) |
| Uncertain commit (503 `account_update_outcome_uncertain`) | same test (route mapping) + owner `test_recovery_account_update_reports_uncertain_commit_after_directory_fsync_failure` (durable reconciliation) |
| Stale prepared reset (409 `account_state_changed`) | same parameterized test (route mapping) + owner `test_recovery_reset_plan_rejects_stale_account_revision` |
| Cleanup-failed private gate (503 while latched, no private operation) | `test_recovery_private_gate_fails_closed_while_host_cleanup_failed` |
| Malformed code / invalid new password throttling | owner `test_malformed_recovery_codes_count_toward_rate_limit`, `test_invalid_new_password_attempts_also_count_toward_recovery_throttle` |
| v1→v2 migration preserves identities; only on enrollment | owner `test_v1_account_migrates_to_v2_only_when_recovery_is_enrolled` |

Instance-lock matrix (design sections 5, 8-10):

| Case | Evidence |
|---|---|
| Same root, same process: second rejected, first keeps serving | `test_second_server_same_root_rejected_other_root_allowed`, restart test |
| Same root, different process: second fail-closed; crash/kill releases, lock file retained | `test_cross_process_lock_excludes_then_crash_releases` (subprocess, SIGKILL) |
| Different roots coexist | `test_second_server_same_root_rejected_other_root_allowed` |
| Relative / symlink alias canonicalization | `test_symlink_and_relative_alias_of_same_root_are_rejected` |
| Direct `server_close()` does not release | `test_direct_server_close_does_not_release_instance_lock` |
| Host close exception / unclean result retains lock (latched, repeat refuses) | `test_host_close_exception_retains_lock_until_clean_retry`, `test_unclean_host_close_result_retains_lock` |
| Listener-close failure still cleans Host + sessions, retains lock | `test_listener_close_failure_still_cleans_host_and_sessions` |
| Session-revocation failure retains lock | `test_session_revocation_failure_retains_lock` |
| Startup Host failure before publication: cleanup fails → latch, no release; cleanup succeeds → release allowed | `test_startup_host_cleanup_failure_before_publication_retains_lock`, `test_startup_host_cleanup_success_before_publication_allows_release` |
| Bind failure and owner-construction failure roll back lock | `test_constructor_bind_failure_rolls_back_lock`, `test_constructor_owner_failure_rolls_back_lock` |
| Rollback release failure retains ownership | `test_constructor_rollback_release_failure_retains_ownership` |
| Unsupported lock API / lock path directory / FIFO / symlink fail closed | `test_unsupported_lock_api_fails_closed`, `test_lock_path_directory_fails_closed_then_recovers`, `test_lock_path_fifo_fails_descriptor_validation`, `test_lock_path_symlink_fails_closed` |
| `main()` finally uses coordinator exactly once; unclean → exit 1 | `test_main_finally_uses_shutdown_coordinator` (fake server) + real CLI smoke (real Host, exit 0) |
| Recovery + second server: second server cannot start while the owner serves recovery | assertion in `test_recovery_reset_success_single_use_and_session_revocation` |

## Limitations and explicit non-claims

- **Linux only verified.** The Windows `msvcrt.locking` branch (seek to locked byte, `LK_NBLCK`/`LK_UNLCK`) and macOS execution were not run on this host. Per design section 6 this slice is marked "Linux verified; other platforms implementation pending/unverified" and must not be described as complete cross-platform acceptance. Running the same focused tests on Windows/macOS remains a follow-up gate.
- Real-Host failure injection used `FakeHost`; the real `MainspaceDemoHost.close()` FAILED-state semantics were read from source (`runtime/demo_host.py`) but not fault-injected. The real-Host clean path was exercised by the CLI smoke.
- Browser E2E remains D6.5.3 (separately gated; no driver installed). D6.3 live OS SecretStore round-trip remains an independent Demo B release blocker, untouched by this slice.
- Lock guarantee scope is unchanged: local filesystem, cooperative processes; network filesystems and hostile same-UID processes remain outside the guarantee. The lock file is intentionally permanent.
- No commit/push (standing authorization excludes it). Legacy import (D6.5.2) not started in this slice.

## Disposition

D6.5.1 acceptance gates in the source-readiness record section 4 and the lock decision sections 5/8-10 are satisfied within the bounded Linux scope above. The sole global NEXT moves to W7.10-D6.5.2 (legacy workspace import), whose first step is its own source review + frozen allowlist under the D6.5.0 contract; D6.5.3 browser E2E remains separately gated.
