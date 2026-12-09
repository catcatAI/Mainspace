# D6.5.1 安裝實例獨占鎖設計決策

- Work package: W7.10-D6.5.1
- Decision: **方案 A — 每個 canonical state root 僅允許一個 Demo Server 實例**
- Status: IMPLEMENTED + LINUX VERIFIED (bounded D6.5.1 acceptance 2026-12-09); WINDOWS/macOS EXECUTION PENDING — not cross-platform verified
- Date: 2026-12-09

## 1. 根因與決策

目前 `DemoHTTPServer` 單執行緒只保證單一 server 物件／進程內請求序列化。帳戶 owner 的 `threading.RLock`、帳戶 CAS 比對與 `AuthSessionOwner` 的 session map 都不是跨進程權威。相同 state root 若由兩個進程開啟，復原流程無法撤銷另一進程的 session，prepared reset 也可能競爭覆寫。

Demo 目前的產品邊界是單一安裝、單一本機帳戶，並不需要多進程同時服務同一 state root。因此先採最小切割：**在任何帳戶／Host／HTTP 使用前，取得該安裝資料根目錄的獨占 OS 檔案鎖；鎖持有期間該進程是唯一合法 owner。** 不引入 SQLite、跨進程 session broker 或第二套 revision authority。

## 2. 鎖語義

1. 將 state root 轉為 canonical absolute path（解析既有父層 symlink/junction；Windows 路徑比較使用平台正規化），避免相對路徑或一般 symlink 別名繞過同一根目錄的鎖。
2. 在 state root 內保留固定名稱的 `.mainspace-instance.lock`。這是穩定鎖 inode/file identity；**正常關閉或異常退出後都不刪除鎖檔**，避免 unlink 後不同進程鎖住不同 inode。鎖檔不是 PID lock，不依賴 PID 存活檢查或 stale-lock 清除。
3. Python 標準庫平台實作：POSIX 使用 `fcntl.flock(LOCK_EX | LOCK_NB)`；Windows 使用 `msvcrt.locking(LK_NBLCK)` 鎖定固定 byte range。以進程內 canonical-path registry 防止同一進程重複建立第二個 server owner；OS lock 負責跨進程互斥。
4. Lock file 以 private mode 建立（POSIX 0600；Windows 依父目錄 ACL），拒絕非一般檔案；Windows byte-range lock 需要至少一個 byte。若平台 API 不可用、鎖被佔用、路徑無法 canonicalize 或 lock file 檢查失敗，一律 fail closed，不啟動 HTTP、不啟動 Host、不建立 account/session owner 的可用服務。
5. 取得鎖必須早於 HTTP listener bind 和任何私有狀態操作。若後續初始化/bind 失敗，立即釋放鎖。
6. 鎖涵蓋完整 server lifetime：接受請求、Host checkpoint/teardown、session revoke、listener close。只有 listener 關閉且 Host 清理成功（或 Host 從未啟動）後才能釋放。Host cleanup 失敗時維持 fail-closed，鎖至少持有到進程退出；不得讓第二進程趁第一進程仍可能寫入而接管。
7. OS 會在持鎖進程正常退出、崩潰或被終止時釋放 advisory lock。下一個進程可直接取得鎖；保留的空鎖檔不是 stale lock，不需要刪除或人工解鎖。
8. 第一個 Demo 只支援本機檔案系統。NFS/SMB/同步資料夾/不保證 advisory lock 語義的網路或虛擬檔案系統不列為受支援部署目標；未驗證前拒絕宣稱跨主機互斥。
9. 同 UID 惡意進程、可任意刪改 state root 的程序、核心/檔案系統不遵守鎖語義等不在此鎖的安全邊界內。此鎖解決意外重複啟動與協作進程競爭，不是 OS sandbox 或 hostile-process isolation。

## 3. 生命周期與關閉順序

Canonical order:

`canonicalize root → acquire lock → initialize account/server → bind listener → serve → close listener → checkpoint/close Host → revoke sessions → release lock`

- Constructor 必須在 acquire lock 後才呼叫 HTTPServer bind；若 bind/constructor 失敗，清理 socket/handle 並 release。
- `server_close()` 不可在 Host teardown 前直接放掉 lock。關閉流程應集中到一個 idempotent shutdown/close path，成功完成 Host cleanup 後才 release。
- Host cleanup 失敗：listener 可關閉，但 lock 不釋放；記錄 shutdown failure，等待進程終止由 OS 回收 lock。
- Recovery reset 仍維持原本順序：prepare → Host checkpoint/close → account commit → revoke in-process sessions。獨占鎖保證同一 state root 不存在另一個 server session map。
- 不可手動刪除 lock file 來「解鎖」。若 handle/OS lock 釋放異常，重啟進程或 OS 回收，不採用 PID 判斷和自動 unlink。

## 4. 實作白名單修訂

允許在既有 D6.5.1 白名單中：
- `ui/server.py`：加入私有 instance-lock owner/helper、canonical root、constructor acquire/rollback、集中關閉與釋放順序。
- `tests/test_demo_server.py`：增加同進程重複 owner、子進程競爭、不同 state root、symlink/relative alias（平台支援時）、持鎖進程異常退出後可重新取得、bind/init failure rollback、Host cleanup failure 不釋鎖、正常 shutdown 後可重新啟動等測試。
- D6.5.1 allowlist、source-readiness、progress、master plan、PROJECT_STATUS、README indexes：同步記錄決策與驗收。

不新增 runtime module、不加第三方依賴、不改 `runtime/local_identity.py` 的帳戶格式或 CAS owner、不新增資料庫、不做跨主機鎖服務。

## 5. 必要驗收矩陣

| Case | 預期 |
|---|---|
| 同 state root、同進程第二個 server | 第二個拒絕；第一個繼續服務 |
| 同 state root、不同進程第二個 server | 第二個 fail closed；不得建立 session/Host |
| 不同 state root | 可同時啟動 |
| 相對路徑／symlink alias 指向同一 root | canonicalize 後互斥（平台支援條件下） |
| 第一個進程正常 shutdown | Host teardown、session revoke、listener close 後 lock release |
| 第一個進程 Host cleanup 失敗 | 不釋鎖；第二個仍無法接管 |
| 第一個進程 crash/kill | OS 回收鎖；第二個可取得鎖；鎖檔保留 |
| constructor/listener bind 失敗 | 已取得鎖必須 rollback，不留下活鎖 |
| lock API 不支援／檔案異常 | fail closed，不降級成 PID file 或無鎖啟動 |
| recovery reset + 第二 server | 第二 server 在第一 server 持鎖時無法啟動；reset 後舊 session 不存在於另一個 server |

## 6. 證據與限制

- 本次只完成 source review 與設計決策，未修改 runtime/test code。
- 當前開發機是 Linux；即使 Linux focused tests 通過，也只能標記 Linux VERIFIED。Windows/macOS 必須在對應 CI/實機執行相同測試後才可標記 VERIFIED。
- 若未取得 Windows/macOS 測試環境，D6.5.1 可標記「Linux verified; other platforms implementation pending/unverified」，不可聲稱完整跨平台驗收。
- 先前 recovery HTTP route/failure-injection 測試仍缺；此鎖的測試不得取代該矩陣。
- D6.5.1 未驗收前 D6.5.2 不啟動；D6.5.3 browser E2E 仍分開處理。


## 7. Official platform API references

The selected primitives are documented by Python:
- POSIX `fcntl.flock`: https://docs.python.org/3.12/library/fcntl.html
- Windows `msvcrt.locking`: https://docs.python.org/3.12/library/msvcrt.html

The documentation establishes API shape and error behavior only. It does not establish support on network/sync filesystems or verify Mainspace's cross-platform implementation. See catalog entry R-PLATFORM-001.


## 8. Shutdown coordinator contract (implementation prerequisite)

The coordinator is the only normal-lifecycle path allowed to release the instance lock. Calling the inherited `HTTPServer.server_close()` directly must close the listener only; it must never implicitly release the installation lock.

Required observable state and invariants:

- `lock_acquired`: the process owns the OS lock and its canonical-path registry entry.
- `listener_closed`: the listening socket has been closed (or was never successfully bound).
- `host_cleanup_complete`: Host was never activated, or checkpoint + Host close returned cleanly. A missing `demo_host` is not sufficient when `host_cleanup_failed` is already latched.
- `sessions_revoked`: `AuthSessionOwner.revoke_all()` completed.
- `shutdown_complete`: all three shutdown obligations above completed and the lock was released exactly once.
- `shutdown_failed`: any listener-close, checkpoint/Host-close, or session-revocation failure. Once Host cleanup is known incomplete, do not clear that failure merely because a later call sees `demo_host is None`.

Coordinator order:

1. Mark shutdown as started so no new request/Host activation is admitted.
2. Close the listener and record success/failure; continue best-effort cleanup even if this step reports an error.
3. If a Host is active, checkpoint it and close it using the existing fail-closed helper. If no Host was ever activated and no cleanup failure is latched, this obligation is already satisfied.
4. Revoke all in-process AuthSessions and clear session-bound CSRF, active-session and provider-owner references. Record success/failure independently.
5. Release the process-local canonical-path registry entry and OS file lock only if listener close, Host cleanup and session revocation all succeeded. Otherwise retain both ownership claims until process exit; return/report unclean shutdown and never advertise that another server may safely start.
6. Repeated coordinator calls after successful completion are no-ops. Repeated calls after failure may retry only operations known safe/idempotent, but must never release the lock based solely on missing in-memory Host references or a closed listener.

Constructor/bind rollback is separate: before a server object is published or requests can be accepted, close any partially created listener/handle and release the just-acquired lock. If rollback itself cannot prove the resources are closed, retain the lock until process exit.

Required tests beyond the lock matrix in section 5:

- Direct `server_close()` closes the socket but does not release the instance lock.
- The normal CLI/finally path invokes the coordinator and releases only after clean Host teardown and session revocation.
- A Host checkpoint exception, Host close exception, unclean close result, or session-revocation exception prevents release.
- Host cleanup failure remains latched when `demo_host` is `None`; repeated shutdown does not convert failure to success.
- Repeated clean shutdown is idempotent and does not double-close/release.
- Constructor/bind failure rolls back lock ownership; failure during rollback retains ownership until process exit.
- The common pytest fixture uses the same coordinator; fixture cleanup failure is asserted rather than silently hidden.

Implementation must preserve existing public recovery-reset semantics: its pre-commit Host cleanup remains a Host lifecycle operation, not a full server shutdown; it must not release the installation lock while the server is still serving bootstrap/recovery routes.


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


## 10. Existing CLI shutdown and startup-cleanup latch

A further source trace of `main()`, `Handler._activate_host()`, and `Handler._close_active_host()` establishes these implementation constraints:

- `/api/shutdown` only sets `shutdown_requested`; the single-threaded CLI loop exits after the request handler returns, and the CLI `finally` block owns actual teardown. Preserve this response-before-teardown behavior.
- `main()` currently calls `server_close()` first, then calls `_close_active_host()` only when `demo_host is not None`, then calls `auth_sessions.revoke_all()`. The coordinator must replace this sequence as one unit; do not leave a second partial cleanup path in `main()`.
- `_activate_host()` can start a Host and fail before assigning it to `demo_host`. If that cleanup fails or returns unclean, it latches `host_cleanup_failed=True` while `demo_host` remains `None`. The coordinator must treat this latch as failed Host cleanup and retain the instance lock; checking only whether `demo_host` exists is incorrect.
- A failure in `server_close()` currently would interrupt the remaining sequential `finally` statements. The coordinator must record listener-close failure but still attempt independent safe cleanup (Host and session revocation), then retain lock and report unclean shutdown.
- The coordinator must remain idempotent and must not retry a Host close that the existing lifecycle marks unsafe unless the retry contract is explicitly proven safe. No new request or Host activation may be admitted after shutdown begins.

Required additional failure-injection cases: startup Host fails before publication and cleanup succeeds (Host obligation satisfied, normal shutdown can proceed); startup Host fails before publication and cleanup fails/returns unclean (latch retained, no lock release); listener close raises but Host/session cleanup is still attempted; shutdown request returns its accepted response before coordinator teardown. These are acceptance tests, not current test evidence.

This is documentation/source-review only. Runtime and test files remain unchanged; D6.5.1 is NOT ACCEPTED.

## 11. Implementation and bounded acceptance (2026-12-09)

Implemented in `ui/server.py` only (plus `tests/test_demo_server.py`): `_DemoInstanceLock` (canonical root, in-process registry, permanent lock file, descriptor validation, POSIX/Windows branches), constructor acquire-before-owner/bind ordering with rollback, `DemoHTTPServer.shutdown_and_release_instance_lock()` coordinator, shared `_close_active_demo_host()` helper, and `main()` finally replaced by the coordinator. Section 10's CLI sequence (`server_close` → conditional Host close → session revoke) no longer exists in production code.

Evidence: `tests/test_local_identity.py + tests/test_demo_server.py + tests/test_supervisor_compat.py` — **83 passed**; `py_compile` and `git diff --check` passed; real-CLI loopback smoke with a real Host exited 0 on `/api/shutdown` and the same root restarted cleanly. Full gate mapping: `records/W7_10_D6_5_1_RECOVERY_HTTP_AND_INSTANCE_LOCK_ACCEPTANCE_2026-12-09.md`.

Accepted scope is Linux-verified only. The Windows/macOS branches are implemented but unexecuted; cross-platform verification remains an open follow-up gate and must not be claimed. D6.5.1 is ACCEPTED within this bounded scope; D6.5.2 is unblocked as the next slice; D6.5.3 browser E2E remains separately gated.
