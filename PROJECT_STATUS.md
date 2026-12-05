# Mainspace Project Status

**基準日期：2026-12-05**  
**狀態原則：** 只記錄已由程式、測試或可追溯研究支持的狀態。

> **排序權威提醒：** 本文件較早段落包含各工作包完成當時的歷史性「下一步」描述；目前全專案唯一 NEXT 只以 plans/MAINSPACE_MASTER_EXECUTION_PLAN.md 第 4 節為準。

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

- FS 下一階段設計計畫已建立：plans/MAINSPACE_FS_CAPABILITY_BOUNDARY_PLAN.md。目標轉為 RootCapability + FileDescription + injected backend，先做純記憶體 MockFsBackend，再抽離 path-based 相容層，最後才在獨立 VM 評估 Linux openat2。規劃 aggregate quota reservation ledger、物件 finalizer close-once 與鎖序；未執行任何真實核心呼叫。

- FS-C1 純記憶體後端已實作：`runtime/services/fs_backend.py` 提供 RootCapability、FileDescription、DirectoryDescription 與 MockFsBackend；以 Python dict/bytearray 模擬檔案樹，不呼叫 OS filesystem。涵蓋獨立 OPEN offset/rights、append、seek、fstat、目錄清單上限、路徑限制與 close-once；聚焦測試 **9 passed**。這是行為模型，不是 Linux openat2 或核心安全性驗證；尚未接入 FsService。見 `records/FS_C1_MOCK_BACKEND_2026-12-05.md`。

- 新增系統資源優先權與顯示自持規格：OS critical path 優先、Presentation continuity 次之且有最低保留預算、一般應用最後；定義壓力狀態機、畫面 last-known-good/fallback、降級順序、優先權反轉防護及驗收條件。這是架構規格，尚未實作 scheduler/compositor/device integration。見 `docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md`，並已納入 Presentation 與 Master Execution Plan。

- P1 Resource Priority Arbiter 已完成：`runtime/resource_priority.py` + `tests/test_resource_priority.py`，聚焦測試 **17 passed**。具 OS_CRITICAL、PRESENTATION_CONTROL、PRESENTATION_QUALITY、APP_INTERACTIVE、APP_BACKGROUND 五類；NORMAL/CONSTRAINED/OS_CRITICAL/RECOVERY 四狀態；升級立即、降級使用較低退出門檻與 dwell；壓力下保留顯示控制預算與 last-known-good 契約旗標，逐步降低動畫／特效／資產解碼。這些 CPU share 是 advisory simulation，不是 kernel quota；未接 host metrics、scheduler、compositor 或裝置。見 `records/RESOURCE_PRIORITY_ARBITER_P1_2026-12-05.md`。P2 已由 `runtime/presentation_supervisor.py` 完成；目前下一步為 P3 合成時間下的 frame lifecycle/deadline 與 priority-inversion 模擬。

- P2 Presentation Supervisor 軟體模型已完成：`runtime/presentation_supervisor.py` + `tests/test_presentation_supervisor.py`。與 P1 合計聚焦測試 **30 passed**。具 system-owned shell、每 App last-known-good SceneFrame、App stall/failure bounded fallback descriptor、resume、每 App coalescing、全域 queue cap、frame generation/command/app limits；STATIC policy 凍結新 App frame 並保留既有畫面。此為單一 owner 序列化的 Python 狀態模型，無像素渲染、無 compositor/GPU/DRM/顯示裝置操作。見 `records/PRESENTATION_SUPERVISOR_P2_2026-12-05.md`。下一步 P3 為合成時間下的 frame lifecycle/deadline 與 priority-inversion 模擬。

- P3 Frame Deadline Scheduler / Priority Inversion model 已完成：新增 `runtime/frame_scheduler.py`，使用合成時間與 bounded in-memory queue，支援 OS→Presentation→App 優先序、expired/deadline-missed/deferred 分類、同 App 最新 frame coalescing、合成 priority inheritance 與 bounded critical-section 分析。P1/P2/P3 聚焦回歸 **42 passed in 0.07s**；py_compile 與 git diff --check 通過。沒有 host scheduler、真實 mutex、display/GPU/device 呼叫。見 `records/PRESENTATION_P3_FRAME_DEADLINE_2026-12-05.md`。下一步 P4 為 injected metrics provider + dry-run decision stream，先只使用 synthetic/replay provider。

- P4a Multi-Resource Budget & Bandwidth Arbitration 已完成純軟體模型：新增 `runtime/resource_budget.py`，依 contention domain 管理 CPU time、memory capacity/bandwidth、storage bandwidth/IOPS/queue slots、network bandwidth；先保留 OS-critical / Presentation-control minimum，最低保留不可行時 fail closed，剩餘容量按優先級分配、同級 water-filling。P1 pressure metrics 增加 storage bandwidth/IOPS/queue/tail-latency、memory bandwidth、network bandwidth。P1–P4a 聚焦測試 **57 passed in 0.07s**；py_compile 與 git diff --check 通過。全部使用 synthetic units，沒有讀取 host metrics 或操作 cgroups/block device/NIC/memory controller。見 `records/PRESENTATION_P4A_MULTI_RESOURCE_BUDGET_2026-12-05.md`。下一步 P4b：injected metrics provider + replayable dry-run decision stream。


- P4b synthetic/replay resource decision pipeline 已實作：新增 `runtime/resource_decision.py` 與 `tests/test_resource_decision.py`。Immutable MetricsSnapshot 綁定 monotonic sequence/timestamp、aggregate PressureMetrics、contention-domain metrics、synthetic capacities/demands；SyntheticMetricsProvider 僅接受有界 tuple replay。Domain pressure 使用 max aggregation，單一飽和 domain 不會被其他健康 domain 平均掉。Decision pipeline 依序連接 P1 priority → P4a resource budgets → P2 Presentation Supervisor → P3 frame scheduler，並輸出 schema v1 DecisionTrace / ReplayReport。CPU_TIME allocation 轉成 OS / Presentation / App interactive / App background 獨立 class budgets，Scheduler 同時受總量與 class ceiling 約束。Resource budget infeasible 時 fail closed、保留既有畫面且 suppress dispatch。Trace bounded ring 超限丟棄最舊事件並計數；snapshot、domain、demand、capacity、frame inputs 均有界。P1–P4b focused regression **71 passed in 0.11s**；py_compile 與 git diff --check 通過。純 synthetic/in-memory，未讀 host metrics，未操作 OS scheduler/cgroups/block device/NIC/display/GPU/audio。見 records/PRESENTATION_P4B_REPLAYABLE_DECISION_PIPELINE_2026-12-05.md。


- P5 Asset manifest / bounded CAS raw-blob loader / license provenance 已實作：新增 runtime/assets.py、tests/test_assets.py。AssetManifest schema v1 canonical JSON（64 KiB cap、strict fields/version、duplicate-key rejection），metadata 可映射為 ART_ASSET GraphNode 並 round-trip 驗證 identity/content hash；LicenseProvenance 保存 creator/source/attribution/review record，預設只允許 APPROVED status；AssetLoader 使用 injected bounded blob reader，檢查 media type、license、per-asset/total bytes/asset count、SHA-256 與 byte length，LoadedAsset 可轉為既有 AssetRef。runtime/cas.py 新增 get_blob_bounded()，對 raw CAS blob 使用 O_NOFOLLOW/O_NONBLOCK、fstat regular-file/size check、最多讀取 max_bytes+1；沒有實際 CAS filesystem integration test，使用 syscall mock 驗證 bounded read 行為。P5 focused regression 79 passed in 0.23s；py_compile 與 git diff --check 通過。限制：chunk-manifest streaming、decoder、asset upload/pin lifecycle、跨執行緒 cache、GPU/audio/display backend 未實作；未執行實際 CAS filesystem 測試、L5、VM 或硬體測試。見 records/PRESENTATION_P5_ASSET_SCHEMA_CAS_LICENSE_2026-12-05.md。


- P6a CPU-only geometry rasterizer 已實作：新增 runtime/rasterizer.py；SceneNode/DrawCommand 可攜帶 optional RGBA fill color，SoftwareRasterizer.render_scene() 可將 SceneFrame solid-fill commands 轉為像素。支援 RGBA8 premultiplied surface、穩定 z-order、alpha/opacity compositing、per-command clipping、affine transform（translation/scale/rotation inverse mapping）、pixel-center coverage；RasterLimits 限制 width/height/pixels/bytes/commands/estimated pixel operations，先做工作量預檢再配置輸出 buffer。Asset-backed scene commands 目前明確拒絕，直到 image decoder 存在。P1–P6a Presentation/Graph focused regression **157 passed in 0.21s**；py_compile 與 git diff --check 通過。純記憶體 CPU 模型，沒有 image/font decoder、text shaping、antialiasing、color management/HDR、GPU/DRM/display output；不代表實體顯示鏈路已驗證。見 records/PRESENTATION_P6A_CPU_GEOMETRY_RASTERIZER_2026-12-05.md。


- Mainspace Storage Fabric 架構基線已建立：`docs/MAINSPACE_STORAGE_FABRIC_ARCHITECTURE.md`、`plans/MAINSPACE_STORAGE_FABRIC_PLAN.md`。定義虛擬儲存介面、實體裝置/故障域、獨立 pool、可解釋 placement planner、交易式遷移、完整性/復原與一般/專家模式。這是 SPECIFIED/PLANNED，尚無實體裝置整合。以使用者提供的硬體清單為案例：SATA SPCC 碟承載 EFI/root，Crucial NVMe 仍需確認分割區、掛載、swapfile 歸屬及可用容量；不假設其空白或可接管。禁止自動 RAID/條帶化/格式化/重分割/搬移日用主機資料。見 `records/STORAGE_FABRIC_ARCHITECTURE_2026-12-05.md`。

- Storage Fabric SF0 靜態盤點已完成：確認 CAS 是單一 root 的 SHA-256 blob store、dmcache 僅 tier metadata model、Migration 是 in-memory byte-copy simulator、Snapshot/GC 尚未與多裝置 extent/replica/lease 完整整合；另記錄 dmcache promotion/manifest 與 Snapshot accounting callback 等整合風險。未做硬體探測或測試。見 `research/MAINSPACE_STORAGE_FABRIC_SF0_AUDIT_2026-12-05.md`。下一步 SF1 定義純資料契約。


- 轉譯與硬體 Bring-up 長期計畫已建立：`plans/MAINSPACE_TRANSLATION_AND_HARDWARE_BRINGUP_PLAN.md`，定義 T0–T7，分開 HLE、syscall、DBT、裝置命令適配、Device Backend、專用設備 Bring-up 與 Early OS Gate。此為 SPECIFIED/PLANNED；目前沒有成熟 DBT 整合、GPU/Audio/Input/Storage translator 或正式 Device Backend，亦未執行 VM/實體硬體驗證。日用主機 A 級限制不變。


## 唯一執行計畫與全域下一步（2026-12-05）

全專案排序唯一權威：plans/MAINSPACE_MASTER_EXECUTION_PLAN.md。其他 plans 文件只保留專項技術細節、契約與測試矩陣，不得另行決定跨子系統優先順序。主計畫已將工作包統一編為 W0–W8，並登錄現有 FS-C、SF、T、U、B2、Presentation P 系列工作包與所有主要計畫/研究/規格文件。

**目前全域 NEXT：W1.11 — ResMgr child-manager ownership、callback 外移、lock-order 與跨程序協定收斂。** 此項阻擋 B3 模組拆分與 FS-C2 FsService backend injection。其後須完成 W1.12 ABI golden compatibility，再依核准批次執行 B0–B7 模組拆分；詳細依賴、狀態與後續順序以主計畫為準。

本次僅整併文件排序與索引，未執行測試、runtime、Guest、VM、KVM 或硬體操作；未 commit/push。
