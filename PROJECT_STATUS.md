# Mainspace Project Status

**基準日期：2026-12-05**  
**狀態原則：** 只記錄已由程式、測試或可追溯研究支持的狀態。

## 已完成（軟體範圍）

- Mainspace 原始架構卷冊與既有 runtime 基線存在；仍需持續對照設計與實作。
- L5 Hardware-Safe 路徑已完成多輪靜態/純軟體防護；未完成真實 kernel integration。
- Graph Runtime：node/relation、ExecutionPlan、lazy expansion、CAS graph catalog、lazy activation。
- CAS：root pinning、GC、runtime lease、durable metadata、write serialization。
- Application Registry：持久化 registry、immutable versions、active version、rollback。
- Graph Application Supervisor：獨立位於 `runtime/graph_supervisor.py`，不再覆蓋 OS Runtime Supervisor。
- Legacy OS Runtime Supervisor：`runtime/supervisor.py` 保留既有 boot/shutdown API。
- Engineering Calculator：物理、電學、化學與單位換算驗證樣例；有 bounded thread-pool 測試。
- Presentation：typed contracts、SceneGraph → DrawCommands、MockAudioSink policy simulation。
- Unified AI：State Container 初版契約；沒有完整 neural/lifecycle/learning/memory runtime。
- 工程文件已開始分離為 design/specification/plan/research/record。

## 進行中

- Mainspace 工程路線、依賴圖與成熟度狀態的統一治理。
- G0：從 import-only map 擴展至 call/data/lifecycle/resource/security dependency inventory；已完成 Supervisor 模組邊界與 lock ownership 修正、ResMgr accounting 第一輪缺陷修正；舊 Runtime 持久化限制與 Mainspace Object/Handle/Gate 所有權缺口已盤點；B2.1 HandleTable、B2.2 namespace ownership、B2.3 object reference ledger、B2.4 Gate operation leases、B2.5 bounded job drain、B2.6 fail-closed Policy/Gate enforcement、B2.7 service finalizers/MemService accounting、B2.8 第一輪 Mainspace/HandleTable/Policy/Sticky/Metrics/MemService/FS/ResMgr 同步與併發測試已實作；child-manager lock-order audit、FS finalizer/path-level lock 與跨程序協定仍未完成；B2.9 已修正 FS/Object OPEN 的授權失敗回滾與重複路徑 OPEN；B2.10 加入 ObjectService least-privilege OPEN。
- Unified AI 原版來源的 U0 逐模組靜態盤點；目前只完成部分元件觀察。
- Presentation Asset Pipeline、CPU rasterizer、Theme、Window Manager、Accessibility 尚待實作。

## 明確未完成／禁止宣稱完成

- L5 真實 kernel isolation、PID namespace、cgroup 資源硬限制。
- 日用主機上的 guest/KVM/namespace/mount/Landlock/device/GPU/audio/display 實驗。
- Graph Runtime 的通用語言/二進位載入器與 OS process isolation。
- Graph Catalog 跨主機一致性、簽章、完整 schema migration、索引/快取淘汰。
- Presentation 真實像素渲染、實際顯示/音訊後端、完整桌面 shell。
- Unified AI 的完整 SNN、持續學習、記憶系統、模型路由與端到端應用整合。
- 任何原版 Unified AI 資料、權重、checkpoint 或使用者記憶的遷移。

## 最新驗證

- Import regression: `runtime.cli`、`ui.server` 可匯入 legacy `Supervisor`；Graph Application Supervisor 可獨立匯入。
- Graph Supervisor / Registry / Graph Runtime / CAS / Wire reconnect 聚焦測試：75 passed in 3.59s。
- 本輪合併 Presentation/Graph/Registry/CAS/Supervisor/CLI 相容/Unified AI contracts/Calculator/Display/Input/Wire reconnect 聚焦回歸：**152 passed in 3.93s**。
- ResMgr / Update / Snapshot / GC / Migration / KeyRotation / Quarantine / Scrub / Events / Placement / Diagnostics 聚焦回歸：**176 passed in 0.24s**。
- Supervisor lock ownership / Wire reconnect / Wire protocol / Journal 聚焦測試：10 passed in 2.31s。
- 合併 ResMgr / Update / Snapshot / GC / Migration / KeyRotation / Quarantine / Scrub / Events / Placement / Diagnostics / Supervisor lock / Wire / Journal / Mainspace / Handle 回歸（B2.1/B2.2 前）：211 passed。
- B2.1/B2.2 Mainspace / Handle / Wire Gate / metrics / benchmark / L5 Translator 聚焦回歸：**54 passed**。
- B2.8/B2.9/B2.10 final reviewed non-L5 focused regression: **302 passed in 3.37s**；包含 duplicate-path OPEN、ObjectService rights、MemService/ResMgr concurrency；所有命令均排除 tests/l5。
- Python compile、`git diff --check`、40 個 Markdown 相對連結：通過，0 broken links。
- B2.9 FS/Object OPEN transaction + Mainspace/Policy/ResMgr/Wire 聚焦回歸：**127 passed**。
- Daily-host 安全測試集：`python3 -m pytest -q --ignore=tests/l5`，**678 passed**；排除全部 L5 測試，另有一項 multiprocessing fork deprecation warning。
- `git diff --check`、Python compile、35 個 Markdown 文件相對連結檢查：通過，0 broken links。
- 一次不應執行的 namespace 測試呼叫已如實記錄於 `records/TEST_BOUNDARY_DEVIATION_2026-12-05.md`；後續不再於日用主機執行任何 `tests/l5/` 測試。該次子程序成功建立 user/mount namespace，但在 uid/gid map 階段失敗，未到 mount 操作；偏差已完整記錄。
- 未執行 VM 或硬體測試；L5 真實 kernel integration 仍未驗證。
- 原 Unified-AI-Project 觀察 commit：`400b515b80480f5c1f44507a1d8311dd9f737b05`，觀察時工作樹乾淨。

## 權威入口

- 主計畫：`plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
- 依賴地圖：`plans/IMPLEMENTATION_DEPENDENCY_MAP.md`
- 模組拆分計畫：`plans/MAINSPACE_MODULE_BOUNDARY_SPLIT_PLAN.md`
- ResMgr 修正紀錄：`records/G0_RESMGR_ACCOUNTING_CORRECTION_2026-12-05.md`
- Supervisor 生命週期紀錄：`records/G0_SUPERVISOR_LIFECYCLE_CORRECTION_2026-12-05.md`
- Mainspace 所有權盤點：`records/G0_MAINSPACE_OWNERSHIP_AUDIT_2026-12-05.md`
- B2 Object/Handle/Gate 契約：`plans/MAINSPACE_OBJECT_HANDLE_GATE_CONTRACT.md`
- B2 回歸矩陣：`plans/MAINSPACE_B2_REGRESSION_MATRIX.md`
- B2.1 / B2.2 / B2.3 實作紀錄：`records/B2_1_HANDLE_TABLE_CONTRACT_2026-12-05.md`、`records/B2_2_NAMESPACE_OWNERSHIP_2026-12-05.md`、`records/B2_3_OBJECT_REFERENCE_LEDGER_2026-12-05.md`、`records/B2_4_GATE_OPERATION_LEASES_2026-12-05.md`、`records/B2_5_JOB_DRAIN_BARRIER_2026-12-05.md`、`records/B2_6_POLICY_GATE_ENFORCEMENT_2026-12-05.md`、`records/B2_7_SERVICE_FINALIZERS_ACCOUNTING_2026-12-05.md`、`records/B2_8_SYNCHRONIZATION_AND_RACE_TESTS_2026-12-05.md`、`records/B2_9_FS_OBJECT_OPEN_ROLLBACK_2026-12-05.md`、`records/B2_10_OBJECT_SERVICE_LEAST_PRIVILEGE_2026-12-05.md`、`records/TEST_BOUNDARY_DEVIATION_2026-12-05.md`、`records/B2_7_SERVICE_FINALIZERS_MEM_ACCOUNTING_2026-12-05.md`
- FS/Object Service 靜態盤點：`research/MAINSPACE_FS_OBJECT_SERVICE_AUDIT_2026-12-05.md`
- Unified AI 遷移：`plans/UNIFIED_AI_MAINSPACE_MIGRATION.md`
- 研究索引：`research/README.md`
- 實作紀錄：`records/README.md`

- B2.10 Object Service least-privilege contract已實作：舊 OPEN 固定唯讀；新增明確 rights 方法與 ObjectType 權限上限；拒絕非法 enum/rights；UUID 命名消除 len(objects) 競態。聚焦測試 36 passed。見 records/B2_10_OBJECT_SERVICE_LEAST_PRIVILEGE_2026-12-05.md。

- G0 ResMgr child-manager lock-order 靜態審查已完成：目前檢視的子管理器沒有內部 Lock/RLock，故未證實 child-lock → ResMgr-lock 反向鎖序；但自訂 migration copier、update verifier 會在 ResMgr 全域 RLock 持有期間執行，存在 callback 等待另一執行緒回呼 ResMgr 的死鎖風險；公開 child-manager 屬性亦可繞過 ResMgr 序列化。見 research/RESMGR_LOCK_ORDER_AUDIT_2026-12-05.md。下一步先定義 callback 外移/兩階段提交與 child manager 封裝，不做盲目加鎖。

- 最新日用主機安全回歸（`python3 -m pytest -q --ignore=tests/l5`）：**692 passed, 1 warning in 18.99s**；警告為 Python multiprocessing fork deprecation，未執行任何 tests/l5。
- 最新文件/靜態檢查：`py_compile runtime/services/objects.py`、`git diff --check` 通過；63 個 Markdown 文件，0 broken relative links。

- B2.11 ResMgr callback lock boundary已修正：Update verifier 改為鎖內快照、鎖外執行、鎖內版本狀態再驗證；Migration 自訂 copier 暫時由 ResMgr facade 拒絕，直到兩階段複製協定建立。聚焦測試包含跨執行緒回呼與 stale-result 防護。
- B2.12 FS 有界 I/O 已實作：READ/WRITE 單次 1 MiB、單檔寫入上限 64 MiB、LISTDIR 4096 項、路徑 4096 bytes/128 components；改用串流讀寫。仍未解決 aggregate quota 與 path TOCTOU。見 records/B2_12_FS_BOUNDED_IO_2026-12-05.md。

- B2.11/B2.12 後最新安全回歸：`python3 -m pytest -q --ignore=tests/l5` **701 passed, 1 warning in 18.49s**。警告仍為 Python multiprocessing fork deprecation；沒有執行 tests/l5。
- 最新靜態檢查：`py_compile runtime/resmgr.py runtime/services/fs.py`、`git diff --check` 通過；65 個 Markdown 文件，0 broken relative links。
