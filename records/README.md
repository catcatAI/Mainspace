# Records — 實作與驗收紀錄

此目錄保存可追溯的工程事實：變更範圍、檔案、測試命令、測試結果、已知限制、未完成風險與對應 commit。

## 記錄規則

- 計畫中的「預期」不能寫成「已完成」。
- 每個測試結果要寫清楚測試範圍；聚焦測試不能冒充全套測試。
- Mock、純函式、tmp_path 測試不能冒充 OS/kernel/device integration。
- 每筆紀錄要對應工作包 ID 與實際程式檔案。
- 不在此目錄保存未審核研究假說；研究請放 `research/`。

- `G0_SUPERVISOR_BOUNDARY_CORRECTION_2026-12-05.md`：記錄 legacy OS Supervisor 與 Graph Application Supervisor 的模組路徑衝突及修正。
- `G0_RESMGR_ACCOUNTING_CORRECTION_2026-12-05.md`：ResMgr 回呼、資源帳本缺陷重現、修正與拆分前置條件。
- `G0_SUPERVISOR_LIFECYCLE_CORRECTION_2026-12-05.md`：Supervisor 鎖所有權修正與持久化/啟停生命週期審查。
- `G0_MAINSPACE_OWNERSHIP_AUDIT_2026-12-05.md`：Mainspace Object/Handle/Gate 所有權與安全邊界盤點。
- `B2_1_HANDLE_TABLE_CONTRACT_2026-12-05.md`：HandleTable 狀態正確性與不可變檢視 API。
- `B2_2_NAMESPACE_OWNERSHIP_2026-12-05.md`：PER_JOB/PER_TENANT/PERSONA_PRIVATE/GLOBAL_RO 所有權與索引修正。
- `B2_3_OBJECT_REFERENCE_LEDGER_2026-12-05.md`：跨 Job Object 引用帳本、逐 Handle 回收與 draining 基礎。
- `B2_4_GATE_OPERATION_LEASES_2026-12-05.md`：唯一 HandleLease、Gate 方法契約、例外安全釋放與自動 drain reap。
- `B2_5_JOB_DRAIN_BARRIER_2026-12-05.md`：Job ACTIVE/DRAINING/DESTROYED、限時排空與逾時 tombstone。
- `B2_6_POLICY_GATE_ENFORCEMENT_2026-12-05.md`：Gate 方法 policy points、fail-closed 決策與可信 Job 身分。
- `B2_7_SERVICE_FINALIZERS_MEM_ACCOUNTING_2026-12-05.md`：Object finalizer、MemService slot 生命週期與 ResMgr X 帳本整合。
- `B2_7_SERVICE_FINALIZERS_ACCOUNTING_2026-12-05.md`：物件 finalizer、SHM 最後引用回收與 ResMgr X-ledger 對帳。
- `B2_8_SYNCHRONIZATION_AND_RACE_TESTS_2026-12-05.md`：Mainspace、HandleTable、MemService、ResMgr 同步與併發測試；含 A 級測試邊界偏差紀錄。
- `TEST_BOUNDARY_DEVIATION_2026-12-05.md`：記錄一次不應執行的真實 namespace 測試呼叫、觀察到的結果與後續測試隔離措施。
- `B2_9_FS_OBJECT_OPEN_ROLLBACK_2026-12-05.md`：FS/Object OPEN 的 Handle grant 失敗回滾與截斷授權順序。
- `B2_10_OBJECT_SERVICE_LEAST_PRIVILEGE_2026-12-05.md`：ObjectService 相容唯讀 OPEN、新版 rights-request OPEN 與型別權限上限。

- `B2_11_CALLBACK_LOCK_BOUNDARY_2026-12-05.md`：ResMgr 使用者 verifier 鎖外執行、版本重驗證與自訂 copier 暫時拒絕。
- `B2_12_FS_BOUNDED_IO_2026-12-05.md`：FS 單次 I/O、單檔、目錄與路徑上限。
- `FS_C1_MOCK_BACKEND_2026-12-05.md`：純記憶體 MockFsBackend、FileDescription 與 DirectoryDescription。
- `PRESENTATION_P3_FRAME_DEADLINE_2026-12-05.md`：Frame deadline、coalescing 與 priority-inversion 軟體模型。
- `PRESENTATION_P4A_MULTI_RESOURCE_BUDGET_2026-12-05.md`：多資源預算與保留量分配模型。
- `PRESENTATION_P4B_REPLAYABLE_DECISION_PIPELINE_2026-12-05.md`：synthetic/replay 資源決策管線與 bounded trace。
- `PRESENTATION_P5_ASSET_SCHEMA_CAS_LICENSE_2026-12-05.md`：Asset manifest、bounded CAS loader 與 license provenance。
- `PRESENTATION_P6A_CPU_GEOMETRY_RASTERIZER_2026-12-05.md`：CPU-only 幾何光柵化原型與限制。
- `STORAGE_FABRIC_ARCHITECTURE_2026-12-05.md`：Storage Fabric 架構決策與 SF0 靜態盤點紀錄。
- `PUBLIC_RELEASE_AUDIT_2026-12-05.md`：公開發布前稽核範圍、發現、修正與阻擋條件。

- `W1_13_B1_F3_C6_DISPOSABLE_VM_EXECUTION_2026-12-06.md`：F3-C6 raw/chunk blob symlink 與 FIFO 四項測試的隔離 VM 執行、準備偏差、證據與限定驗收。
- `W1_13_B1_F6_PERSISTED_CATALOG_FIXTURES_MATRIX_2026-12-06.md`：F6 persisted graph-catalog `/1` 有效 golden fixture 與 malformed root/shard 十項測試矩陣；等待獨立 VM 授權。
