# Mainspace Project Status

**基準日期：2026-12-06**
**狀態原則：** 只記錄已由程式、測試或可追溯研究支持的狀態。

> **排序權威提醒：** 本文件較早段落包含各工作包完成當時的歷史性「下一步」描述；目前全專案唯一 NEXT 只以 plans/MAINSPACE_MASTER_EXECUTION_PLAN.md 第 4 節為準。
>
> **目前唯一 NEXT：W1.13-B3.6-A5.1-QUARANTINE-COMPATIBILITY-BASELINE-FIXTURES（pure/in-memory）。** B3.6-A3.2 已 ACCEPTED：KeyRotation 預設限制 16 active jobs、1,024 retained jobs、256 MiB active payload、65,536 retained object records、4,096 objects/job；容量不足 pre-publication fail-closed，terminal payload references/callbacks 釋放但 status/result 保留，需明確 acknowledgement 才釋放歷史。`ResMgrKeyRotationCoordinator` 已抽離且不持有 lock；ResMgr parent RLock 與 compatibility wrappers 保留。33 selected pure/in-memory tests passed。A4.0 靜態邊界稽核與 A4.1 compatibility baseline 已 ACCEPTED（47 selected pure/in-memory tests）；A4.2 設計契約、A4.3 bounded runtime implementation 與 A4.4 lock-free coordinator extraction 均已 ACCEPTED（A4.4 合併 60 selected pure/in-memory tests）；A5.0 Quarantine 靜態邊界稽核已 ACCEPTED；下一步凍結相容性 fixtures，不搬模組。唯一排序依據仍是 `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`。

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
- G0/W1.11：已完成 ResMgr child-manager lock/callback 靜態盤點，建立 `docs/RESMGR_OWNERSHIP_AND_LOCK_PROTOCOL.md`；`ResMgr.run_migration()` 改為每個 scheduler tick 各自持有/釋放 parent RLock，避免整段 migration 長時間佔用全域鎖。純記憶體聚焦測試 5 passed。child manager 公開屬性已改為唯讀 detached views；注入 scheduler 已改為空實例 clone 並拒絕預載 jobs；Scrubber callback 已完成 staged repair 第一版；legacy bool callback 外部副作用仍不可回滾；跨程序 lease/fencing 仍未完成；Snapshot/GC parent-accounting callback failure 已改為 fail-closed（純記憶體 pre-effect fault injection 5 項）；Snapshot/GC 已加入 in-process operation ID 帳務 ledger，並以 effect-then-raise 故障注入驗證 retry 不重複扣帳；ledger 尚不 durable/process-shared。W1.11 維持 PARTIAL / NEXT，FS-C2 仍阻擋。既有 B2.1–B2.10 成果與缺口詳見主計畫及對應 records。
- Unified AI 原版來源的 U0 逐模組靜態盤點；目前只完成部分元件觀察。
- Presentation CPU rasterizer P6a 已完成軟體模型；Theme、Window Manager、Accessibility 與正式 Art/Asset Pipeline 尚待實作。W4.17 專項計畫 `plans/MAINSPACE_PRESENTATION_ART_PIPELINE_PLAN.md` 已建立，狀態 SPECIFIED / NOT STARTED。
- Graph Text 已建立第一版架構提案與專項計畫：`docs/GRAPH_TEXT_ARCHITECTURE.md`、`plans/MAINSPACE_GRAPH_TEXT_PLAN.md`。核心分工為 AI 讀寫、人類閱讀與修改同一份圖資料；定義 TextNode/Route/Relation/Source/Revision/ChangeSet 概念、bounded read/write、來源追溯與五種人類視圖（Reading/Outline/Graph/Compare/Provenance）。W3.12/W4.18/W5.11 已登錄唯一主計畫，均為 SPECIFIED / PROPOSAL，尚未實作，不改變目前唯一 NEXT。真實資料集驗收目標已指定為 `遊戲BOX/卡片堆與遊戲整理`（唯讀盤點 360 檔、359 Markdown + 1 JSON、1,584,497 bytes）；`.gtf` 因與 Gene Transfer Format 衝突改採暫定 `.mgtf`，未來產物為來源目錄外的 `Graph Text 測試輸出/卡片堆.mgtf`。僅完成盤點與規劃，未轉換資料。
- 空間式桌面體驗已建立第一版設計規格與專項計畫：docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md、plans/MAINSPACE_SPATIAL_DESKTOP_PLAN.md。W4.10a SPECIFIED，包含 WorkspaceCanvas、SystemRail、ContextDock、Conversation Timeline（縱向訊息時間序列、Timeline Rail、viewport 邊界淡出、獨立 Composer）、Spatial Start（X 字符兩筆斜向軸、指標命中 X 任一分支時整軸前景浮起／另一軸景深下沉，交叉中心同深度中性、滾輪沿作用軸瀏覽、獨立 System Tray）、AppCapsule、Focus/Attention、Overview、Accessibility 等組件；尚未實作 shell/WindowManager。兩張使用者草圖已納入 v0.2 設計與專項計畫，並補上組件專用可重用圖像提示詞；本輪再依使用者補充加入 Start Folder：從 X 中心附近錨定、朝對話方向延伸的主容器，旁側增加朝左上分支側對齊的平行資料夾頁籤（傳統 folder body + parallel tab），非折彎軸／非第三軸，並拆分 FolderBody、FolderParallelTab、FolderContentViewport 等責任。另加入 Folder → Conversation 拖放交接：單檔／多檔拖放只加入待提交附件，明確送出／授權後才交給 AI/service；來源不移動、不刪除，拖放整個資料夾不默認遞迴讀取，並定義鍵盤／觸控／輔助技術等價路徑與來源失效狀態。設計文件升至 v0.4；runtime 仍未實作。概念圖僅供設計討論，不作正式 UI 資產。

## 明確未完成／禁止宣稱完成

- L5 真實 kernel isolation、PID namespace、cgroup 資源硬限制。
- 日用主機上的 guest/KVM/namespace/mount/Landlock/device/GPU/audio/display 實驗。
- Graph Runtime 的通用語言/二進位載入器與 OS process isolation。
- Graph Catalog 跨主機一致性、簽章、完整 schema migration、索引/快取淘汰。
- Presentation 真實像素渲染、實際顯示/音訊後端、完整桌面 shell。
- Unified AI 的完整 SNN、持續學習、記憶系統、模型路由與端到端應用整合。
- 任何原版 Unified AI 資料、權重、checkpoint 或使用者記憶的遷移。

## 最新驗證

- W1.13-B3.6-A3.2 KeyRotation admission/retention/coordinator：**33 selected pure/in-memory tests passed in 0.12s**；selected `py_compile`、`git diff --check` 通過。新增 pre-publication backpressure、active payload/object/history caps、terminal payload reference release、explicit acknowledgement、caller write-back 與 lock-free coordinator；未執行 `tests/test_keyrotation.py`（含 tmp_path）、filesystem/L5/kernel/VM/hardware tests。詳見 `records/B3_6_A3_2_KEYROTATION_ADMISSION_RETENTION_COORDINATOR_2026-12-06.md`。

- W1.13-B2-A3.3 peer identity/socket access：51 selected pure/fake tests passed in 0.37s；`py_compile` 與 `git diff --check` 通過。真實 AF_UNIX/SO_PEERCRED 八項 VM matrix 已建立但未執行，等待獨立授權。

- Import regression: `runtime.cli`、`ui.server` 可匯入 legacy `Supervisor`；Graph Application Supervisor 可獨立匯入。
- W1.13-B0: 15 項真實 Unix socket/reconnect/跨程序 lock/entrypoint tests 在一次性 QEMU/KVM VM 通過；B0 ACCEPTED，證據見 B0 standard/execution records。
- W1.13-B1 F1/F6/F10 contract slice: GraphMetadataProvider/GraphRootLease Protocol、Graph Catalog fail-closed validators、shared canonical codec；依獨立 standard 驗收，27 selected pure-memory/import/contract tests passed。
- W1.13-B1 F3 pure contract slice: BoundedBlobReader、CASStore bounded raw/chunk reader、manifest-v0 validation、GraphRuntime 64 MiB default cap；49 selected pure contract/in-memory tests passed in 0.18s。獲獨立核准的 `tests/test_cas_bounded_read.py` 在一次性 QEMU/KVM VM 中 6 passed in 0.02s；直接 raw/chunk blob symlink 與 non-regular-file 覆蓋仍開放。執行與 VM 證據見 `records/W1_13_B1_F3_FILESYSTEM_VERIFICATION_2026-12-05.md` 及 `records/evidence/W1_13_B1_F3_*`。
- W1.13-B1 public API/plan/catalog/Registry golden fixtures: 4 passed in 0.05s; exact export list, Supervisor distinction, GraphNode IDs, ExecutionPlan hash, graph-catalog /1 shard/root digests and Registry /2 snapshot bytes are frozen. Combined selected regression: 53 passed in 0.21s; no filesystem tests.
- W1.13-B1-F2 static ownership audit and scoped acceptance: publication-to-Registry GC race fixed with two-stage lease handoff; seven pure lease tests plus four golden fixtures passed (11); ten selected real-CAS/flock/GC/process/Registry tests passed in the approved disposable QEMU/KVM guest. Full evidence: records/W1_13_B1_F2_DISPOSABLE_VM_EXECUTION_2026-12-06.md.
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

**目前全域 NEXT：W1.13-B3.5-DECISION-EVENT-EVIDENCE-PORTS。** B3.4-A3 已 scoped ACCEPTED；A3.1 typed identity/design、A3.2 reversible U↔R 與 A3.3 reference-aware fake GC handoff 的記錄分列於本狀態檔後段。No commit/push.

本次已依核准範圍執行一次性 QEMU/KVM B0 VM，15 項測試全數通過並完成關機；未執行 L5、namespace/mount mediation、Mainspace KVM API、硬體 passthrough 或實體硬體操作。未 commit/push。


- W1.11 第一個實作切片：`run_migration()` 逐 tick 釋放 ResMgr parent lock；新增兩項純記憶體測試，`python3 -m pytest -q tests/test_resmgr_concurrency.py` **5 passed in 0.06s**；`py_compile` 與 `git diff --check` 通過。新增 `docs/RESMGR_OWNERSHIP_AND_LOCK_PROTOCOL.md` 與 `records/W1_11_RES_MGR_LOCK_SLICE_2026-12-05.md`。此為局部鎖持有時間改善，不是完整 W1.11、thread-safe child encapsulation 或跨程序安全驗證。未執行 tests/l5、filesystem/kernel integration、VM 或硬體測試。

- W1.11 第二個切片：ResMgr 子管理器改由私有欄位持有，舊公開屬性改回傳 allowlisted read-only detached views；回傳物件為 deep copy，不能經由舊屬性修改 owner state。聚焦 ResMgr/Migration/Update/Scrub/GC 測試 **102 passed in 0.19s**；其中既有測試包含 tmp_path 暫存檔測試，並非核心/硬體驗證。Python underscore privacy 不構成對惡意反射的安全邊界；外部注入 MigrationScheduler 仍有 reference alias，尚待處理。

- W1.11 第三個切片：注入的 MigrationScheduler 現在必須為空，ResMgr 會 clone 設定並重新綁定 decisions path；預載 jobs 直接拒絕，避免外部保留 alias 或繞過 ResMgr 安裝 accounting callbacks。新增 alias 隔離與預載 job 拒絕測試。


### W1.11 latest slice — Scrubber callback two-phase protocol

Scrubber callbacks now run outside the ResMgr parent lock. Per-blob generation tokens and in-flight reservations prevent duplicate/stale state commits; `scrub_all()` advances through bounded ticks. Preferred staged Scrubber repair now validates target and replica generations before applying immutable proposals; legacy bool callback side effects remain non-rollbackable. ResMgr KeyRotation now owns detached KeyedObject copies and mirrors only terminal results to caller objects. In-memory lease/fencing and transaction-journal reference models now test expiry, monotonic epochs, prepare/commit/abort and committed-only replay. The lease model remains standalone; the transaction journal is now available through a read-only ResMgr reconciliation adapter, but neither is cross-process or durable; production storage-side fencing, WAL, checkpoint and crash recovery remain unimplemented. Latest explicit pure-memory W1.11 tests: 35 passed (Scrubber, ResMgr concurrency, KeyRotation ownership, lease and transaction-journal reference models); `run_key_rotation()` now releases the parent lock between ticks. No kernel/hardware integration. Global NEXT remains W1.11.


- W1.11 第七切片：新增純記憶體 `runtime/resmgr_recovery.py`。Checkpoint 綁定 resource/schema/sequence/last committed sequence/journal-prefix digest/projection/checksum；候選與已發布狀態分離；只接受交易終態邊界，恢復時驗證完整 journal、prefix、checksum 與 projection，再套用 checkpoint 後的 committed suffix。新增 CapacityProjection 容量守恆不變式（used/reserved 非負且總和不超 capacity），未發布候選忽略、保留 WAL 重播與重複 recovery 均可驗證。故障矩陣涵蓋 prepare 前/後、commit 後 projection 前、abort、checkpoint 發布中斷、已發布但 journal 未清理、重複 recovery、sequence/checksum/prefix corruption、未終態 checkpoint 與容量違規；純記憶體 lease/transaction/recovery 測試 **23 passed**，py_compile、git diff --check 通過。這不是 durable WAL 或真實 crash recovery：沒有 fsync、torn-write、durable fencing、storage-side fencing、hash-chain 或 on-disk atomic checkpoint；真實 terminal append 中斷與 uncertain commit outcome 尚未驗證。沒有執行 L5、namespace、mount、Landlock、seccomp、KVM、VM 或硬體測試；未 commit/push。

- W1.11 第七切片後的合併聚焦驗收：Scrubber staged repair、ResMgr concurrency、KeyRotation ownership、lease/fencing、transaction journal、checkpoint/recovery 純記憶體測試 **46 passed in 0.10s**；指定 runtime/test `py_compile`、`git diff --check` 通過。這仍只是軟體與參考模型驗證，不代表跨程序、durability、核心隔離或硬體安全。


- W1.11 第八／九切片：交易 Journal 加入程序內 RLock，序號、transaction index 與 append 序列化；舊 Owner Lease 過期後，新 Owner 可用更高 fencing epoch 將孤立 PREPARE 明確 ABORT，但不可替舊 epoch 的 PREPARE COMMIT；replay 對 COMMIT 要求 epoch 相同，對 ABORT 接受不低於 prepare epoch。新增 `CapacityTransactionCoordinator`，在單一程序／單一 coordinator 實例內序列化 capacity projection、守恆檢查與 commit；兩筆各 60 bytes 的競爭交易不能同時提交到 100 bytes 容量，失敗者仍保持 PREPARE 並可明確 ABORT。另驗證 duplicate requests、獨立交易序號連續、reservation→used 轉換。這是純記憶體模型；直接繞過 coordinator 呼叫 journal、不同 coordinator instance、跨程序與持久化仍不受保護。


- W1.11 第八／九切片後合併聚焦驗收：Scrubber staged repair、ResMgr concurrency、Lease/Fencing、Transaction Journal、Checkpoint/Recovery、Capacity Coordinator、KeyRotation ownership **54 passed in 0.12s**；指定 `py_compile` 與 `git diff --check` 通過。W1.11 仍 PARTIAL / NEXT；pause/cancel/finalizer/child-accounting 更完整競態、跨程序權威、durable WAL、storage-side fencing 與真正 crash recovery 仍未完成。


- W1.11 第十切片：修正 SnapshotStore/GCManager 在 parent accounting callback 失敗時仍發布/刪除 child state 的問題；新增純記憶體故障注入 5 項。與 Scrubber、ResMgr concurrency、lease、transaction、recovery 合併聚焦測試 **56 passed in 0.13s**。size-only callback 的 side-effect-then-raise 仍有不確定結果，需 operation token/shared transaction；W1.11 維持 PARTIAL / NEXT。無 L5、filesystem integration、VM 或硬體測試；未 commit/push。

- W1.11 第十一切片：SnapshotStore/GCManager 增加 `accounting_operation_fn(operation_id, signed_delta)`；ResMgr 以 parent RLock 保護 in-process operation ledger，將 operation ID 綁定 domain + delta，重複操作不重複改帳，payload 不同則拒絕。Snapshot create 可由呼叫端提供穩定 operation ID，成功 replay 回傳原 Snapshot，payload mismatch 拒絕；delete terminal replay idempotent。GC register 同 blob ID/size replay idempotent，sweep/release 以 blob ID + transition 建立穩定 operation ID。新增 effect-then-raise 故障注入，模擬父帳本已提交但 callback 回應遺失，驗證 Snapshot create/delete、GC register/sweep retry 不重複扣帳。最新指定純記憶體 W1.11 合併回歸 **63 passed**；py_compile、git diff --check 通過。此 ledger 仍是 volatile、單一 ResMgr instance，沒有持久化、跨程序共享、journal compaction 或 crash recovery；legacy size-only callbacks 仍較弱。W1.11 仍 PARTIAL / NEXT；無 L5、核心整合、VM 或硬體測試，未 commit/push。

- W1.11 第十二切片：UpdateManager 接入穩定帳務 operation IDs（reserve、commit、reservation release、committed compensation），ResMgr 共用 in-process ledger 並綁定 action + amount。effect-then-raise 測試驗證 stage reserve 重試不重複預留；commit 已套用帳務但 callback 回應遺失時，補償操作恢復舊 generation、釋放 reservation，conservation 維持成立。最新指定純記憶體 W1.11 回歸 **65 passed**；selected py_compile、git diff --check 通過。補償失敗仍缺 durable journal/reconciliation；MigrationScheduler callback commit/rollback ownership 是下一個生命週期目標。W1.11 仍 PARTIAL / NEXT，無 L5/核心/VM/硬體測試，未 commit/push。

- W1.11 第十三切片：MigrationScheduler 加入 scheduler-assigned monotonic job generation、operation-aware commit/rollback callback IDs。ResMgr callback 在改變 tier 前驗證目前 tier，防止舊 job 直接覆蓋不同 owner 已變更的狀態。Scheduler 不再於 commit callback 成功前宣告 `committed=True`；commit effect-then-raise 會進入 rollback。rollback callback 失敗不再吞掉，改進入 `ROLLING_BACK`，保留預期終態並在後續 tick 使用相同 operation ID 重試；callback 成功後才清除 staged bytes 並發布 FAILED/CANCELLED。重複 cancel idempotent。故障注入覆蓋 commit effect-then-raise 後 tier 還原、rollback response loss 後 retry、重複 cancel 與 generation 遞增。rollback recovery 在 global migration pause 期間仍可繼續，不會被一般搬移工作暫停餓死。最新指定純記憶體 W1.11 回歸 **69 passed**；selected py_compile、git diff --check 通過。重要剩餘限制：`tick_migrations()` 仍在 parent RLock 內執行 callback，只有 `run_migration()` 在 ticks 之間釋放鎖；需要 prepare/execute/finalize 才能安全移出 callback。跨程序 durable fencing/accounting 仍未完成。W1.11 仍 PARTIAL / NEXT；無 L5、namespace、mount、Landlock、seccomp、KVM、VM、filesystem integration 或硬體測試，未 commit/push。

- W1.11 第十四切片：MigrationScheduler callback 改為 ResMgr Prepare/Execute/Finalize 三階段。Prepare 在 parent lock 內產生綁定 job ID、generation、phase、operation ID 的 action；Execute 在 parent lock 外執行 extension callback，且只傳入 detached deep-copy job snapshot；Finalize 重新取得 parent lock，驗證 generation/token 後才發布狀態。ResMgr tier mutation 與 event recording 移入 finalize hooks。`tick_migrations()`、`run_migration()`、`cancel_migration()` 均走 deferred callback 路徑。commit callback 在 cancel/state supersession 後才回來時，不會發布成功，而會安排 rollback compensation；stale/replaced generation action 拒絕。commit/rollback callback 均有 lock ownership assertion。最新指定純記憶體 W1.11 回歸 **73 passed**；selected py_compile、git diff --check 通過。限制：standalone `MigrationScheduler.tick()` 保留同步相容模式；operation IDs 沒有 durable/shared ledger，外部不可逆副作用仍需 callback 自身冪等/補償；不代表 crash consistency 或跨程序 fencing。W1.11 仍 PARTIAL / NEXT；無 L5、namespace、mount、Landlock、seccomp、KVM、VM、filesystem integration 或硬體測試，未 commit/push。


### W1.11 fifteenth slice — shared operation lifecycle

Implemented `runtime/operation_lifecycle.py` and integrated the shared
in-process lifecycle authority into ResMgr migration finalizers and
Update/Snapshot/GC accounting. Operation identity is payload-bound; exact
replay is idempotent; ambiguous effects remain APPLYING and block blind replay;
compensation relationships and retryable compensation failures are explicit. Final selected pure-memory lifecycle/finalizer validation
passed (26 tests); a separate broader selection passed 40 but included
`tests/test_migration.py` using `tmp_path`, which is recorded as a test-boundary
deviation. No L5/kernel/VM/hardware test was run. This remains volatile and
process-local, not durable or crash-atomic; W1.11 remains PARTIAL / NEXT.


### W1.11 sixteenth slice — cross-subsystem reconciliation

Added immutable child observations and read-only reconciliation findings in
`runtime/operation_reconciliation.py`, plus the ResMgr reconciliation entry
point. It detects ambiguous APPLYING operations, missing/orphan evidence,
payload/state mismatches, compensation-link errors and transaction phase
conflicts. Only all-CONSISTENT reports are safe to continue. Focused pure-memory
selection passed (12 tests); selected `py_compile` and `git diff --check` passed.
Child adapters remain caller-supplied; no automatic recovery, durable journal,
WAL, crash consistency or cross-process fencing is claimed. W1.11 remains
PARTIAL / NEXT. No L5/kernel/VM/hardware tests; no commit/push.


### W1.11 第十七切片 — 自動 Child Evidence Adapters（2026-12-05）

- 新增 `runtime/child_operation_journal.py`：immutable append-only event history、operation ID payload binding、duplicate suppression；明確限定 in-process / volatile。
- SnapshotStore：create/reserve、delete/release 歷史；已刪除 Snapshot 的 create replay fail-closed，避免重建物件卻重複使用舊帳務 operation。
- GCManager：blob reserve/release 與獨立 physical collect event；blob/candidate 刪除後仍保留 collection 歷史。
- UpdateManager：透過 ResMgr accounting callback 記錄 reserve/release/commit/rollback compensation，含 compensation link 與 generation state。
- Migration：ResMgr finalizer 記錄 generation-bound commit/rollback，rollback 連結原 commit。
- 新增 `ResMgr.child_operation_history()` 與自動收集模式 `reconcile_operation_lifecycle()`；明確 observation 注入介面仍保留。Compensated operation 必須同時具備原 effect 與 compensation 的 child evidence，否則不允許 safe-to-continue。
- 純記憶體聚焦測試：**17 passed in 0.05s**；selected `py_compile`、`git diff --check` 通過。
- 限制：child journals / lifecycle ledger 都是 volatile、單 ResMgr instance；transaction phase 尚未自動連接，沒有 durable WAL/fsync、process-shared authority、跨程序 fencing、crash recovery 或跨子系統原子 commit。W1.11 仍 PARTIAL / NEXT。
- 未執行 tmp_path/filesystem 測試、broad suite、L5、namespace、mount、Landlock、seccomp、KVM、VM 或硬體測試；未 commit/push。


### W1.11 第十八切片 — Transaction Journal Reconciliation Adapter（2026-12-05）

- `ResMgr.reconcile_operation_lifecycle()` 新增 optional `transaction_journal` / `transaction_resource_id`；先執行完整 journal replay 驗證，再自動抽取 operation binding 與最新 transaction phase。
- Transaction payload 綁定 operation_id/domain/action/amount；檢查 PREPARE/COMMIT/ABORT、payload digest、sequence、fencing epoch；orphan、payload mismatch、重複 transaction claim、phase conflict fail-closed。
- 純記憶體聚焦測試：**22 passed in 0.06s**；selected `py_compile`、`git diff --check` 通過。
- 限制：目前只是 optional read-only adapter；ResMgr accounting mutation 尚未統一透過 transaction coordinator。journal 仍為 in-memory、非 process-shared、非 durable；無 WAL/fsync、storage-side fencing、uncertain-commit recovery 或跨子系統原子交易。W1.11 仍 PARTIAL / NEXT。
- 未執行 filesystem/tmp_path、broad suite、L5、namespace、mount、Landlock、seccomp、KVM、VM 或硬體測試；未 commit/push。


### W1.11 第十九切片 — Cross-subsystem Reconciliation Failure Matrix（2026-12-05）

- 新增 `tests/test_operation_reconciliation_matrix.py`，對 Snapshot、GC、Update、Migration 四個 child domain 分別驗證 missing evidence 與 payload mismatch；另驗證 compensation 無法掩蓋 original/compensation evidence 缺失，以及 orphan child evidence。
- 合併指定 W1.11 純記憶體驗收：**95 passed in 0.16s**（lifecycle、reconciliation integration/matrix、transaction、recovery、lease/fencing、finalizer failure matrix、Scrubber staged protocol）。
- selected `py_compile`、`git diff --check` 通過。
- 此為軟體契約與 fault matrix，不驗證 durable journal、跨程序 ownership、核心隔離、filesystem integration、VM 或硬體安全。W1.11 仍 PARTIAL / NEXT；未 commit/push。


### W1.11 Durable Operation Authority — D0 contract baseline（2026-12-05）

- 新增 `docs/RESMGR_DURABLE_OPERATION_AUTHORITY_CONTRACT.md`，SPECIFIED D0：定義 operation/transaction record schema、stable operation identity、durable lease epoch、storage-side fencing、WAL terminal commit、deterministic participant projections、compensation、checkpoint/recovery、crash/failure matrix 與 D0–D6 實施順序。
- D1 僅允許純記憶體 conformance/crash injection；D2–D5 需等待 Storage Fabric/FsService backend contract，且必須另行核准 disposable isolated storage target。日用主機禁止實體儲存寫入、kernel/VM/hardware integration。
- 此為規格凍結起點，不是 durable backend 實作；目前 in-memory models 不符合 production gate。W1.11-G2 仍 OPEN / DEFERRED 至 W2.16。W1.11-G1 已於第二十一切片完成 read-only view/lock coverage audit；W1.12 現為唯一全域 NEXT，FS-C2 可於 W1.12 後先接 MockFsBackend。


### W1.11 第二十切片 — Transaction Record Schema / Hash-chain Conformance（2026-12-05）

- `TransactionRecord` 加入 schema_version、owner_id、previous_record_digest、record_digest；`InMemoryTransactionJournal` 對每個 resource 建立 deterministic hash chain，replay 驗證 schema、owner、previous digest、record digest、sequence、payload、phase 與 fencing。
- Duplicate PREPARE 綁定原 owner/fencing epoch；新 owner 不可用同一 transaction ID 偷換 PREPARE，但仍可按規則以較高 epoch ABORT orphan PREPARE。Checkpoint prefix digest 納入擴充後的完整 record。
- 注入 in-memory PREPARE/COMMIT append 後 response loss，驗證以同 transaction ID 重試可恢復同一終態且不重複 capacity projection。另以 white-box memory fault injection 驗證損毀 terminal tail fail-closed。合併指定 W1.11 純記憶體驗收：**100 passed in 0.15s**；selected `py_compile`、`git diff --check` 通過。
- D1 純記憶體 reference-model acceptance 已 ACCEPTED；不代表 durable hash chain、fsync、storage-side fencing、真實 torn-write 或跨程序 replay。D2–D5 durable backend 尚未核准或實作；W1.11 仍 PARTIAL / NEXT；未 commit/push。


### W1.11-G1 acceptance / W1.11-G2 dependency split（2026-12-05）

- 新增 `research/RESMGR_FACADE_OWNERSHIP_AUDIT_2026-12-05.md`：AST inventory 顯示 8 個 public child compatibility properties 都回傳 allowlisted read-only views；所有 public non-property methods 均由 `_resmgr_locked` 或明確 parent-lock path 保護；手動鎖路徑的 callback/multi-tick work 在鎖外執行並重驗狀態。
- 新增 `tests/test_resmgr_child_view_contract.py`，覆蓋 8 個 view 的代表性 mutation deny 與 detached result；合併指定 W1.11 pure-memory suite **109 passed in 0.16s**。
- **W1.11-G1 ACCEPTED（軟體層）**：in-process ownership/lock/finalizer/child evidence/reconciliation contract 足以支援 W1.12 與之後 MockFsBackend integration。Python private reflection 不屬安全隔離。
- **W1.11-G2 OPEN / DEFERRED**：production durable lease、storage-side fencing、WAL/fsync、cross-process authority、participant projection、crash recovery。依賴 W2.3/W2.12/W3 storage contracts，移至 W2.16 durable integration gate；不得宣稱已完成。
- 修正原先 W1.11 ↔ W2 FS backend 的依賴循環：W2.3 不再等待 G2 durable backend，只等待 W1.12 後使用 MockFsBackend；W2.16 必須等待 G2。唯一全域 NEXT 改為 W1.12。


### W1.12 B2 ABI Golden Compatibility K01–K05 ACCEPTED（2026-12-05）

- 新增 tests/contract/test_abi_golden.py，以 literal golden fixtures 鎖定 72-byte GateCall、40-byte GateResult little-endian layout、ABI 2.1 與錯誤長度 fail-closed。
- K02 凍結 FS=1 / OBJECT=2 / MEM=3 及各 service method IDs；K03 凍結 10 個 Rights bits；K04 凍結全部 17 個 MsError numeric values，驗證 code_of/from_code 雙向映射。
- K05 驗證 runtime.contract / runtime.mainspace public exports、舊 Mainspace API、HandleTable、keyword/positional GateCall 與 Gate dispatch 呼叫形式。
- 選定純記憶體 B2 regression：**74 passed in 0.14s**；py_compile、git diff --check 通過。
- 排除會建立/寫入 host temporary directories 的測試、path-based FsService 測試、所有 tests/l5、namespace/mount/Landlock/seccomp、KVM/VM/Guest 與硬體測試。這是 Python software ABI acceptance，不是跨語言編譯客戶端或真實 kernel ABI 驗收。
- W1.12 ACCEPTED；唯一 NEXT 改為 W1.13-B0 preflight audit。沒有修改任何 Gate ID、Method ID、Rights、MsError 或 wire fields；未 commit/push。


### W1.13-B0 ACCEPTED and W1.13-B1 contract slice update（2026-12-05）

- 新增 research/MAINSPACE_ENTRYPOINT_COMPATIBILITY_AUDIT_2026-12-05.md：100 modules / 160 local direct-import edges / 0 SCC / 0 AST parse errors；盤點 installed console script、python -m runtime、OS/Graph Supervisor、WireHost、全部 32 CLI commands 與 7 GET / 4 POST UI routes。
- UI GET 查詢仍會建立 Supervisor；Supervisor 建構會建立 runtime root，還原 READY/DEGRADED 時可能建立 fs-sandbox、重建 in-memory Gate services。UI Handler 未找到 authentication/authorization middleware；雖預設 loopback，非 loopback exposure 前必須補 auth 與 CSRF/origin policy。
- 新增 tests/test_entrypoint_import_contract.py、tests/wire/test_frame_contract.py、tests/wire/test_host_memory.py 與 tests/wire/test_host_path_ownership.py。WireHost.start 現在對既存 socket path fail-closed，bind 後記錄 device/inode，stop 只嘗試移除 identity 相符的 socket；mock 測試覆蓋，但 lstat/unlink 非原子，仍有狹窄 TOCTOU。in-memory socket double 驗證 dispatch/job binding/錯誤關閉；不建立真實 socket。Wire frame decoder 拒絕 trailing bytes、total length mismatch、payload length mismatch；合法 wire encoding 不變。
- 選定 ABI/Mainspace/Policy/Handle/Mem/MockFsBackend/framing/entrypoint regression：**90 passed in 0.18s**；selected py_compile、git diff --check 通過。
- B0 後續已依獨立核准的一次性 QEMU/KVM VM 完成真實 Unix socket/reconnect、跨程序 lock 與 entrypoint 驗收：15 passed，guest/QEMU exit 0；標準、執行紀錄、raw console、VM profile 與 hashes 見 `records/W1_13_B0_DISPOSABLE_VM_ACCEPTANCE_STANDARD_2026-12-05.md`、`records/W1_13_B0_DISPOSABLE_VM_EXECUTION_2026-12-05.md`、`records/evidence/`。lstat/stat→unlink 仍非原子，stale lock recovery 未實作。
- B1 static audit 發現 F1–F10，見 research/MAINSPACE_B1_GRAPH_NATIVE_BOUNDARY_AUDIT_2026-12-05.md。已完成 F1 GraphMetadataProvider/GraphRootLease Protocol、F6 root/shard strict validators、F10 shared canonical codec；F3 bounded-reader pure contract slice 已 ACCEPTED。public API/plan/catalog/Registry golden fixtures 亦已 ACCEPTED（4 focused tests）。F2 publication-to-Registry GC race 已完成靜態 lifecycle audit、acceptance standard、第一版 lease handoff 實作、7 項 fake-store 純契約測試與 4 項純 golden fixtures（合計 11 passed）；靜態/API/呼叫端審查及 disposable integration matrix 已完成，專用整合測試已建立但僅 py_compile、未執行；隔離整合測試仍未獲核准；F3 指定六測試 filesystem batch 已 PASS；F3-C6 raw/chunk blob symlink/FIFO coverage 已於另行核准的 disposable VM 中四項 scoped PASS。
- F3 pure contract slice 已 49 passed；六項真實 CAS filesystem tests 已獲獨立核准並在 disposable VM 通過（6 passed）；raw/chunk blob symlink/FIFO direct coverage 已於另行核准的 disposable VM 中四項 scoped PASS。B0、F3、F2 各自具有獨立核准範圍；F2 已完成並 ACCEPTED，但其授權不延伸至 F3-C6 或 F6 後續 filesystem 測試。Golden compatibility fixtures 已補齊並通過。未 commit/push。


### W1.13-B2-A1 / B2-A2 acceptance update（2026-12-06）

- B2-A1 ACCEPTED：Mainspace 新增 `begin_job_drain()` admission barrier；Supervisor stop 使用單一 bounded deadline 協調 WireHost worker stop 與 boot-job drain；STOPPED 只在 admission/wire/job/persistence/lock 全部成功時回報，否則 STOPPED_UNCLEAN 並保留 runtime lock；restart 拒絕 unclean generation，clean restart 建立新的 Mainspace/Policy/Metrics/Session generation。WireHost 追蹤 connection workers 並於 deadline 內 join。65 exact pure/fake node IDs，66 cases passed in 0.45s。
- B2-A2 ACCEPTED：PER_TENANT/PERSONA_PRIVATE 必須使用 trusted job metadata，不再接受 caller-supplied identity fallback；MemService READ/WRITE 拒絕 negative/bool/non-integer offsets/ranges，invalid write 不改 buffer/accounting。四個 exact pure/in-memory nodes passed in 0.03s。
- 一次早期 focused run 意外包含五個 `tmp_path` ResMgr tests；已完整揭露於 `records/TEST_BOUNDARY_DEVIATION_2026-12-06_B2_A1.md`。該 aggregate 不作 acceptance。最終 A1/A2 acceptance suites 明確排除 filesystem-backed nodes。
- NEXT：B2-A3 Wire ingress frame/byte/worker/connection/identity bounds；真實 socket/process 測試需另行取得 disposable VM 授權。No commit/push。


### W1.13-B2-A3.1 Wire frame bound（2026-12-06）

- Wire GateCall/GateResult frame payload 上限固定為 1 MiB，最大 body 1,048,652 bytes；builders、unframe、recv_frame 與 send_frame 都 fail-closed。`recv_frame()` 在讀取四位元組長度 prefix 後立即拒絕超限，不讀 body。Gate ABI fixed bytes 不變。
- Pure/fake framing + A1 lifecycle regression：**36 passed in 0.35s**；py_compile、git diff --check 通過。未執行 real socket/process/filesystem/VM/L5/hardware tests。
- B2-A3.1 ACCEPTED；A3.2 NEXT：active connection/worker admission、aggregate byte budget、per-connection deadlines/backpressure、peer identity and socket permissions。


### W1.13-B2-A3.2 Wire connection admission（2026-12-06）

- WireHost active connection worker cap 預設 32（可設 1–128），超限連線在建立 worker 前拒絕；每個 frame 使用 15 秒預設 absolute deadline（可設 0–300 秒），涵蓋 prefix 與 body 的所有 partial reads。
- 五項 exact pure/fake tests passed in 0.03s；combined framing/host/A1/ABI regression **42 passed in 0.36s**。無 real socket/filesystem/VM tests。
- B2-A3.2 ACCEPTED；A3.3 NEXT：SO_PEERCRED-derived per-connection job/tenant identity、socket owner/mode 與 parent-directory access policy。


### W1.13-B2-A3.2 connection admission / frame deadline（2026-12-06）

- WireHost active connection worker cap 預設 32（可設 1–128），超限連線在建立 worker 前拒絕；每個 frame 使用 15 秒預設 absolute deadline（可設 0–300 秒），涵蓋 prefix 與 body 的所有 partial reads。
- 五項 exact pure/fake tests passed in 0.03s；combined framing/host/A1/ABI regression **42 passed in 0.36s**。無 real socket/filesystem/VM tests。
- B2-A3.2 ACCEPTED；A3.3 NEXT：SO_PEERCRED-derived per-connection job/tenant/persona identity、connection job cleanup、socket owner/mode 與 parent-directory access policy。

### TEST BOUNDARY DEVIATION — empty pytest selection (2026-12-06)

- A pure-test AST selector used the wrong path for `tests/mainspace/test_job_gate_drain_hardening.py`; its empty node array caused pytest to fall back to full repository discovery. The process reached approximately 93% progress and was terminated with SIGTERM after ~12.16s. One failure marker was visible, but exact test identity/output was not retained.
- Exact executed node IDs are unknown. It cannot be ruled out that `tests/l5/`, filesystem or other restricted tests were reached. No claim that those tests were not run is made. No VM was launched. Follow-up `pgrep` found no pytest process remaining.
- The aggregate is not a valid regression result and is not counted. Full disclosure and corrective controls: `records/TEST_BOUNDARY_DEVIATION_2026-12-06_B2_A3.md`.


### W1.13-B2-A3.3 Peer Identity and Socket Access — ACCEPTED（2026-12-06）

- Pure/fake regression：51 passed in 0.37s。
- Exact disposable-VM matrix：8 passed, 1 warning in 3.38s；Guest exit 0；QEMU exit 0；no residual QEMU process。
- Real Linux AF_UNIX/SO_PEERCRED verified in one-shot RAM-only QEMU/KVM Guest. Guest had no network, disk, host share/mount or physical passthrough. Runtime payload excluded runtime/l5; no L5 tests or kernel isolation tests ran.
- One preflight-only boot failed before Python; one initial test attempt had 7 pass / 1 fail because old reconnect fixture used force stop contrary to B2-A1 clean-generation restart semantics. Fixture now uses clean drain and asserts clean=True; same eight node IDs then passed.
- Evidence: records/B2_A3_3_PEER_IDENTITY_AND_SOCKET_ACCESS_2026-12-06.md and records/evidence/B2_A3_3_*.
- A3 acceptance does not establish multi-user auth, remote auth, full path-race safety, L5/kernel isolation, peak RSS bounds or hardware safety.
- **W1.13-B2-A4.0 ACCEPTED（source/static inventory only）**：新增 `records/B2_A4_0_API_CONSUMER_COMPATIBILITY_AUDIT_2026-12-06.md`，逐項盤點 Mainspace object live alias、HandleTable mutable lookup、StickyCache owner scope/arg_index、public maps、Gate handler context + service closures、`policy_checked=True`、job tombstone/event 與 destroyed-ID reuse；列出 production/test consumers、exports、Gate ABI 2.1 與 staged adapters。此切片未執行 runtime tests，也未更動程式/API。**A4.0 後續工作已由 A4.1 完成**。No commit/push.
- **W1.13-B2-A4.1 ACCEPTED（scoped software API/ownership）**：新增 frozen `ObjectView` / `ObjectTraitsView`；`create_object/get_object/find_object` 不再回傳 live owner object；發布時複製 traits/data/nested containers，拒絕 opaque mutable payload；新增 immutable `read_object_data()` 與 copied `update_object_data()`，FS cursor `pos` 與 Mem metadata 已遷移。新增六項 snapshot/alias/fake-FS cursor tests；選定 `test_object_snapshot_contract + test_mainspace + test_concurrency + test_mem + ABI golden` **44 passed in 0.13s**；py_compile、git diff --check 通過。未執行 host filesystem/L5/kernel/VM/hardware tests。`Mainspace.objects` map 與 trusted finalizer live object 仍待 A4.3 containment。詳見 `records/B2_A4_1_IMMUTABLE_OBJECT_VIEWS_2026-12-06.md`。**A4.2 後續已完成**。No commit/push.

- **W1.13-B2-A4.2 ACCEPTED（scoped HandleTable API containment）**：`HandleTable._lookup_entry()` 現為內部 owner-held entry lookup；public `lookup()` 保留呼叫形狀與 mutable `HandleEntry` 回傳類型，但改為 detached copy；內部 inspect/close/revoke/acquire/release/rights transitions 全部不再經 public lookup。新增兩項 mutation isolation tests；選定 `test_handle + ABI golden + test_mainspace + test_concurrency + object_snapshot_contract` **52 passed in 0.11s**；py_compile、git diff --check 通過。Gate ABI、handle encoding/generation/rights/refcount unchanged；`handle_tables` map 仍待 A4.3。詳見 `records/B2_A4_2_HANDLE_ENTRY_CONTAINMENT_2026-12-06.md`。**A4.3 後續已完成**。No commit/push.

- **W1.13-B2-A4.3 ACCEPTED（scoped trusted in-process service API/observation）**：Gate handler context 不再含完整 `mainspace`，改提供 job-bound `MainspaceServicePort`；Fs/Mem/Object built-ins 已遷移，移除 `ms.handle_tables` 直接讀取與 `policy_checked=True` 布林繞過，改用 Gate policy 通過後建立的 exact job/operation/handle `_CheckedOperation`；port 的 object metadata read/update/discard 有 job ownership 檢查；新增 frozen `MainspaceObservation` 並匯出。新增 8 項 service-port/observation/ownership tests；選定 service-port + object snapshots + Mainspace + policy Gate + concurrency + Mem + HandleTable + ABI golden **73 passed in 0.12s**；py_compile、git diff --check 通過。包含純記憶體 fake FS cursor；未跑 host filesystem/tmp_path、ResMgr filesystem accounting、L5/kernel/VM/hardware tests。`Mainspace` owner maps 與 trusted finalizer live object 仍是 legacy in-process surface，不宣稱 sandbox/process isolation。詳見 `records/B2_A4_3_SCOPED_SERVICE_CONTEXT_2026-12-06.md`。**A4.4 後續已完成**。No commit/push.

- **W1.13-B2-A4.4 ACCEPTED（scoped StickyCache routing/telemetry）**：Sticky key 改為 `(job_id, HandleTable.identity, cookie, handle_generation)`；HandleTable lifetime identity 唯一且 read-only；Gate dispatch 先取 method contract，sticky generation lookup/bind 一律使用 declared `arg_index`，不再硬編碼 `args[0]`；close/job destroy invalidation 限定 job/table/generation；`StickyEntry` frozen、`snapshot_entries()` tuple、`stats` read-only mapping、`snapshot_stats()` copied dict；MetricsCollector 與 benchmark consumer 改用 copied stats。新增跨 job/table collision、非零 arg index、精確 invalidation、不可變快照測試；選定 Sticky + service-port + Metrics + Mainspace/policy/concurrency/Mem + Handle + ABI golden **80 passed in 0.15s**；py_compile、git diff --check 通過。未執行 filesystem-backed sticky integration/bench tests，benchmark 僅更新與編譯，不宣稱實際 benchmark 通過。詳見 `records/B2_A4_4_JOB_SCOPED_STICKY_CACHE_2026-12-06.md`。**NEXT：B2-A4.5 bounded job tombstones and event lifecycle**。No commit/push.

- **W1.13-B2-A4.5 ACCEPTED（scoped job identity/tombstone/event lifecycle）**：job ID 在單一 Mainspace generation 內永久不可重用；為維持精確 no-reuse 與 bounded memory，`max_job_ids` 預設 65,536，容量滿時拒絕新 job；ID 最長 256 UTF-8 bytes。新增 frozen `JobTombstone` 與 `max_job_tombstones` 預設 1,024 的有序 bounded retention；過期後 `job_state()` 回 `None`，但 ID registry 仍拒絕重用。`destroy_job()` 先登記 waiter 再 reap/wait，多 waiter 共用事件；成功且最後 waiter 離開後回收 event/counter；timeout 與 finalizer retry 保留。新增五項容量、循環、過期、stale reuse、multi-waiter 測試；選定 lifecycle + Mainspace + concurrency + policy + service port + Sticky + Metrics + Mem + Handle + ABI golden **89 passed in 0.18s**；py_compile、git diff --check 通過。詳見 `records/B2_A4_5_BOUNDED_JOB_TOMBSTONES_2026-12-06.md`。**NEXT：B2-A4.6 final compatibility review and closure**。No commit/push.

- **W1.13-B2-A4.6 ACCEPTED；B2-A4 CLOSED**：最終整合選定純／記憶體測試 **100 passed in 0.15s**；確認 Mainspace constructor/create_job/drain/destroy/reap/register_service source signatures、既有 `make_handler(ms)` 服務工廠與 public imports、Gate ABI 2.1 golden；內建服務不再直接碰 `ms.handle_tables`/`ms.objects`，Gate context 不再暴露 Mainspace，`policy_checked` boolean bypass 已移除。保留的語意變更均有 A4.1–A4.5 named adapter/record；Python owner maps/finalizers 仍是 trusted in-process surface，未宣稱 sandbox。py_compile、git diff --check 通過；未跑 filesystem-backed/L5/kernel/VM/hardware tests。詳見 `records/B2_A4_6_FINAL_COMPATIBILITY_REVIEW_2026-12-06.md`。**NEXT：W1.13-B3 ResMgr decomposition source audit and dedicated plan**。No commit/push.

- **W1.13-B3.0 ACCEPTED（ResMgr source/static audit only）**：盤點 `runtime/resmgr.py` 1,332 行 composition root、106 class methods、83 public non-property methods（76 decorated by parent RLock、7 manual lock protocols）、capacity U/R/P/X ledger、八個 child managers、callback/accounting edges、production/test consumers、JSONL persistence 與 in-memory unbounded journals。確認 lease/transaction/recovery reference models 未整合進 production ResMgr；W1.11-G2 仍延後 W2.16。新增 `research/RESMGR_DECOMPOSITION_SOURCE_AUDIT_2026-12-06.md` 與 `plans/MAINSPACE_B3_RESMGR_DECOMPOSITION.md`。純靜態盤點，未執行 runtime tests/文件系統操作，未搬模組。**NEXT：B3.1 accounting domain contracts and ownership freeze**。No commit/push.

- **W1.13-B3.1 ACCEPTED（accounting domain contract freeze only）**：新增 `runtime/resmgr_contracts.py`：frozen CapacitySnapshot/ObjectPlacementRecord/PlacementResult/ReclaimResult/AccountingCommand/Receipt/Result/CapacityObservation，CapacityBucket/AccountingDomain/Action/Error enums，AccountingPort/CapacityLedgerPort/HostCapacityProvider protocols。凍結 C/U/R/P/X 與 A 方程、Update/Snapshot/GC/Quarantine/MemService transition mapping；明確記錄 amount-only legacy reservation、operation identity 尚未綁 reservation ID、set_raw_capacity validation 與 ttl 尚無 expiry scheduler 等缺口。新增 8 項 pure contract tests **8 passed in 0.03s**；py_compile、git diff --check 通過。沒有接入 live ResMgr、沒有搬模組、沒有跑 ResMgr filesystem tests。詳見 `records/B3_1_ACCOUNTING_DOMAIN_CONTRACTS_2026-12-06.md`。**NEXT：B3.2 CapacityLedger extraction and legacy facade adapter**。No commit/push.

- **W1.13-B3.2 ACCEPTED（in-process CapacityLedger extraction; no package move）**：新增 `runtime/capacity_ledger.py`，接管 C/U/R/P/X、object placement records、legacy aggregate + identified reservation buckets、freeze/isolation/swap、Update/Snapshot/GC accounting；ResMgr 的 account/capacity/place/reclaim/reserve/release/migration/quarantine/restore 等方法委派至 ledger，保留 `runtime.resmgr.ResMgr` facade 與 dict result shapes。CapacityLedger 不建立第二把 lock，仍由 ResMgr RLock 序列化。`_objects` 舊 private view 改為 detached snapshot；legacy `release_reservation(size)` 只可釋放 legacy bucket，不能誤釋 child identified reservation。`set_raw_capacity` 現拒絕 bool/non-int/negative。新增 ledger + facade parity tests；選定 capacity ledger + ResMgr concurrency/failure + operation lifecycle/reconciliation + child view + scrub two-phase **104 passed in 0.20s**；py_compile、git diff --check 通過。未跑 tmp_path/filesystem-backed ResMgr tests、L5/kernel/VM/hardware tests；未搬 package。詳見 `records/B3_2_CAPACITY_LEDGER_EXTRACTION_2026-12-06.md`。**NEXT：B3.3 typed child AccountingPort and full operation identity binding**。No commit/push.

- **W1.13-B3.3 ACCEPTED（typed Update/Snapshot/GC AccountingPort）**：新增 `runtime/resmgr_accounting.py`，ResMgr composition root 將 typed port 注入 UpdateManager、SnapshotStore、GCManager；operation ID 綁定 action/domain/signed amount/reservation ID/compensation linkage/bucket identity，reservation release 核對精確 ID + amount。修正 compensation ID payload conflict 必須在修改原始 operation lifecycle 前驗證；補上 Snapshot/GC exact compensation 與 NO_SPACE/RESERVED_CAP typed mapping。effect-then-raise 保持 APPLYING 並拒絕盲目 replay。選定 pure/in-memory capacity/accounting/concurrency/finalizer/reconciliation/child-view/scrub regression **118 passed in 0.23s**；selected py_compile、git diff --check 通過。未跑 filesystem/L5/kernel/VM/hardware tests；沒有 package movement。詳見 `records/B3_3_TYPED_ACCOUNTING_PORT_2026-12-06.md`。**NEXT：B3.4 Migration/Quarantine/Scrub/KeyRotation lifecycle ownership/callsite audit**。No commit/push.

- **W1.13-B3.3 ACCEPTED（typed Update/Snapshot/GC AccountingPort）**：新增 `runtime/resmgr_accounting.py` `ResMgrAccountingPort`；ResMgr 對 Update/Snapshot/GC 改傳 typed `AccountingPort`，不再注入舊 callback bundles（child standalone legacy callback parameters 保留）。`OperationLifecycleLedger` 新增 optional `payload_identity`，typed operation ID 綁定 action/domain/signed amount/reservation ID/related op/transfer buckets；compensation ID 重放先驗 payload 再碰原 operation。Typed port 對 APPLYING ambiguous 不允許盲目補償；`UpdateManager.commit` compensation 未解決時保留 P reservation。Child journal 與 operation lifecycle labels 保持 reconciliation 相容；GC sweep 後 unregister 不重複釋放。新增 8 項 AccountingPort tests、operation lifecycle identity tests、ambiguous update commit test；選定純／記憶體 accounting/lifecycle/reconciliation/concurrency/scrub suite **118 passed in 0.20s**；py_compile、git diff --check 通過。未跑 tmp_path/filesystem/L5/kernel/VM/hardware tests；未搬 package。詳見 `records/B3_3_TYPED_ACCOUNTING_PORT_2026-12-06.md`。**NEXT：B3.4 child lifecycle/orchestration boundary**。No commit/push.

- **W1.13-B3.4-A0 ACCEPTED（child lifecycle static audit only）**：盤點 MigrationScheduler、QuarantineZone、Scrubber、KeyRotationManager 的 state ownership、parent lock、callback timing、production/test callsites。發現 ResMgr 內部仍直接讀 Migration `.jobs`、Quarantine `.capacity_bytes`/live `get()`、Scrub `._order`/`.blobs`、KeyRotation `.jobs`/nested objects；測試中的 direct access 分類為 white-box fault injection，不視為 production API。新增 `research/RESMGR_CHILD_LIFECYCLE_SOURCE_AUDIT_2026-12-06.md`。純靜態盤點，未執行 runtime tests，未搬模組。**NEXT：B3.4-A1 detached child observations and facade encapsulation**。No commit/push.

- **W1.13-B3.4-A1 ACCEPTED（detached child observations/facade encapsulation）**：新增 Quarantine `get_snapshot`/`capacity_snapshot`、Scrubber `has_pending_initial_scrub`、KeyRotation frozen `KeyedObjectResult` terminal projection；Migration orchestration 改用 detached `status()`。ResMgr 的 `run_migration`、`scrub_all`、Quarantine restore/status、KeyRotation compatibility write-back/run loop 不再直接讀 child mutable `.jobs`/`.blobs`/`._order`/`capacity_bytes`。維持單一 parent RLock、Migration callback generation token、Scrub lock-release/revalidation 與既有 callback timing。選定 pure/in-memory regression **123 passed in 0.26s**；selected py_compile、git diff --check 通過。未跑 tmp_path/filesystem-backed child suites、L5/kernel/VM/hardware tests，未搬模組。詳見 `records/B3_4_A1_DETACHED_CHILD_OBSERVATIONS_2026-12-06.md`。**NEXT：B3.4-A2 Quarantine U↔R capacity-transfer atomicity/compensation audit**。No commit/push.

- **W1.13-B3.4-A2 ACCEPTED（Quarantine transfer audit only）**：靜態審查 CapacityLedger U、QuarantineZone R、ResMgr parent RLock、restore collision preflight、expiry/early-delete 與 GC roots。確認 lock 不能補償跨兩個 owner 的 partial mutation；TRANSFER contract 缺 object/item identity；expiry/early-delete 目前只標記 deleted 並釋放 R，未做 reference-aware GC handoff，不能宣稱實體資料已刪除。新增 `research/RESMGR_QUARANTINE_TRANSFER_AUDIT_2026-12-06.md`。純靜態 audit，未執行 runtime tests、未改實作。**NEXT：B3.4-A3 typed reversible Quarantine transfer state machine**。No commit/push.


- **W1.13-B3.4-A3.2 ACCEPTED（reversible in-memory Quarantine U↔R transfer）**：Typed `AccountingAction.TRANSFER` 已接入 `ResMgrAccountingPort`，以方向/object/item/amount/full ObjectPlacementRecord/TTL/reason/owner/time/related operation 綁定 payload；USED→RESERVED 不接受補償 link，RESERVED→USED 必須指向原始 U→R operation。CapacityLedger 精確移除/還原 immutable record；Quarantine 保存完整 metadata、stable item ID 與 originating operation ID。ResMgr 在單一 parent RLock 下協調兩個 owner，對 child/ledger effect-then-raise 以 detached observations 判定是否已生效，before-effect failure 在可證明時 rollback；無法證明時保留 APPLYING 並 fail closed。新增 Quarantine child operation evidence 並納入自動 lifecycle reconciliation。Expiry/early-delete 在 A3.3 前 fail-closed，不釋放 R；更新既有 tmp_path tests 但未執行。選定 pure/in-memory transfer contract/capacity/reconciliation/AccountingPort/child observation/concurrency regression **65 passed in 0.20s**；selected py_compile、git diff --check 通過。未跑 filesystem-backed、L5/kernel/VM/hardware tests；沒有 durability/crash-recovery/physical deletion claim。詳見 `records/B3_4_A3_2_REVERSIBLE_QUARANTINE_TRANSFER_2026-12-06.md`。**NEXT：B3.4-A3.3 reference-aware GC expiry/early-delete handoff**。No commit/push.

- **W1.13-B3.4-A3.3 ACCEPTED；B3.4-A3 CLOSED（scoped fake-root GC handoff）**：Quarantine U→R 轉移時建立 GC blob identity 與 `quarantine:<item_id>` root，將 `resmgr-object:<object_id>` root 轉交給 Quarantine；restore 則先建立 object root，再移除 Quarantine root。新 Quarantine GC blob 不重複計入 GC/U，R 仍是其容量 owner；既有 GC blob 保留既有 accounting owner。GC 對 Quarantine-owned blob 設 reclaim authorization，generic sweep 無法繞過。TTL/24h early-delete 只產生 eligibility；只有已確認沒有其他 registered roots、GC candidate 已發布且 candidate accounting release 確認後，才標記 Quarantine deleted 並釋放 R。共享 root、missing root/blob、size mismatch、GC accounting effect-then-raise 均保留 R；accounting-ambiguous candidate 不可 physical collect。restore/GC root removal effect-then-raise 有觀察處理。選定 pure/in-memory transfer/GC/reconciliation/child/concurrency regression **75 passed in 0.21s**；selected py_compile、git diff --check 通過。未執行 `tests/test_gc.py`、`tests/test_quarantine.py`（含 tmp_path/filesystem fixtures），更新其預期但未跑；未跑 L5/kernel/VM/hardware tests。GC fake-root 僅證明已註冊 in-process root model，不證明真實 filesystem/process/kernel reachability；無物理刪除、durability/crash-recovery claim。詳見 `records/B3_4_A3_3_REFERENCE_AWARE_GC_HANDOFF_2026-12-06.md`。**NEXT：B3.5 Decision/Event/evidence ports**。No commit/push.

- **W1.13-B3.5-A1 ACCEPTED（typed Decision/Event ports）**：新增 `runtime/resmgr_evidence.py`：immutable DecisionRecord/EventRecord、DecisionSink/EventStore protocols、AppendReceipt 與 APPENDED/FAILED/NOT_CONFIGURED/REJECTED 狀態，以及保留舊欄位格式的 JsonlDecisionSink/JsonlEventStore。ResMgr `_record()` 和 EventManager 已接入 typed ports；append failure 會回報，不會把已完成的記憶體狀態變更偽裝成 operation failure。EventManager 預設上限 2048，滿載拒絕新事件，不覆寫舊證據；只有明確 prune acknowledged events 才釋放空間。新增拒絕溢出的 BoundedEvidenceBuffer。選定 pure/in-memory tests **36 passed in 0.11s**；selected py_compile、git diff --check 通過。JSONL filesystem adapter 寫入測試未執行；其他 child/policy/supervisor 仍使用 legacy decision_record 或各自吞例外；ChildOperationJournal/OperationLifecycleLedger 仍無界，因為其內容參與冪等/reconciliation，不能直接淘汰。詳見 `records/B3_5_A1_TYPED_DECISION_EVENT_PORTS_2026-12-06.md` 與 `research/RESMGR_DECISION_EVENT_EVIDENCE_PORT_AUDIT_2026-12-06.md`。**NEXT：B3.5-A2 child callsites + evidence retention/export**。No commit/push。

- **W1.13-B3.5-A2.1 ACCEPTED（child DecisionSink migration）**：Quarantine、Update、Snapshot、Scrub、GC、KeyRotation、PolicyModule、Runtime Supervisor 全部改走 typed `append_decision_record()` helper；ResMgr 接受 optional shared sink 並注入其 child managers，Supervisor 共用 sink 給 PolicyModule/ResMgr。`decision_record()` 現僅由 `JsonlDecisionSink` adapter 呼叫；`runtime/diag.py` 舊 read/query API 與 JSONL schema 保留。選定 pure/in-memory tests **45 passed in 0.15s**；selected py_compile、git diff --check 通過。JSONL 寫入/read-back 未執行。ChildOperationJournal/OperationLifecycleLedger retention/export 未改動；不能在沒有 authoritative archive 前淘汰。詳見 `records/B3_5_A2_1_CHILD_DECISION_SINK_MIGRATION_2026-12-06.md`。**NEXT：B3.5-A2.2 operation evidence export/pinning/retention**。No commit/push。

- **W1.13-B3.5-A2.2.1 ACCEPTED（operation evidence export/pinning）**：新增 immutable `OperationEvidenceBundle`，以 canonicalized content 的 SHA-256 產生 export ID，涵蓋 OperationLifecycleLedger、各 child journals/events/observations 與 reconciliation report；`ResMgr.export_operation_evidence()` 在單一 parent RLock 下產生 detached snapshot。新增 EvidenceArchive protocol/typed durable receipt 與 bounded EvidencePinRegistry；只有 pinned export 的 exact digest 收到明確 durable archive receipt，且所有 pin 釋放後，`operation_evidence_can_release()` 才會回 true。這只是 release eligibility gate，不執行 compact/delete；目前無 durable archive backend，所有冪等/reconciliation 證據仍保留。選定 pure/in-memory tests **49 passed in 0.17s**；selected py_compile、git diff --check 通過。沒有 filesystem/WAL/fsync/crash recovery/L5/kernel/VM/hardware tests。詳見 `records/B3_5_A2_2_1_OPERATION_EVIDENCE_EXPORT_PINNING_2026-12-06.md`。**NEXT：B3.5-A2.2.2 pre-effect evidence capacity/backpressure**。No commit/push。

- **W1.13-B3.5-A2.2.2 ACCEPTED；B3.5 CLOSED（scoped）**：`OperationLifecycleLedger` 預設上限 65,536 records，預留 1/16 給 compensation；normal operation 容量用盡時，在 `apply_once()` 呼叫 effect 前回傳 `EvidenceCapacityError`，既有 APPLIED operation ID 仍可 replay。AccountingPort compensation 在變更 original lifecycle state 前先確認 reserved slot；Migration rollback 也使用 compensation reserve。新增 `AccountingErrorCode.EVIDENCE_CAPACITY`、`ResMgr.operation_evidence_capacity()`、bounded operation identity lengths 與 1,024-char error cap。ResMgr composition 下 child journal entries 與 lifecycle operation IDs 對應，GC collect 額外事件由既有 tracked blob 限定；沒有刪除/截斷 child evidence。選定 pure/in-memory suite **79 passed in 0.18s**；selected py_compile、git diff --check 通過。standalone direct child-manager use 不繼承 parent ledger cap；compensation reserve 耗盡仍 fail-closed；沒有 durable archive，故不 compact。未跑 JSONL filesystem、WAL/fsync、L5/kernel/VM/hardware tests。詳見 `records/B3_5_A2_2_2_PRE_EFFECT_EVIDENCE_BACKPRESSURE_2026-12-06.md`。**NEXT：B3.6-A0 extraction boundary/API compatibility audit；未完成前不搬模組**。No commit/push。

- **W1.13-B3.6-A0 ACCEPTED（static extraction boundary/API compatibility audit）**：盤點 `runtime/resmgr.py` 1,673 lines 的 method ownership、imports、production/test consumers、private child owner access、constructor prefix、public `EIGHT_GIB` constant、single-parent-RLock 與 Migration prepare/execute/finalize callback protocol。唯一 production importer 是 `runtime/supervisor.py`，但多個 tests 直接 import ResMgr/child classes 並 inspect private `_ledger`/`_gc`/`_quarantine` 等 owner；child legacy import modules必須保留 shims。Migration/Quarantine transfer 是高耦合區；diagnostics/event facade 為低耦合候選。沒有搬動或刪除模組；A0 static AST/callsite audit、selected py_compile、git diff --check 通過，沒有 runtime tests。詳見 `research/RESMGR_EXTRACTION_BOUNDARY_AND_COMPATIBILITY_AUDIT_2026-12-06.md`。**NEXT：B3.6-A1 compatibility baseline fixtures；A1 接受前不得搬模組**。No commit/push。

- **W1.13-B3.6-A1 ACCEPTED（ResMgr compatibility baseline）**：新增 `tests/test_resmgr_compatibility_contract.py`，凍結 ResMgr public method-name set、constructor positional prefix、新 optional kwargs、關鍵方法 signature、`EIGHT_GIB`、legacy child import paths、代表性 result/reason shapes、read-only views、JSONL decision/event schema。`_resmgr_locked` 改用 `functools.wraps`，保留 introspectable signatures，不改鎖行為。Compatibility + migration concurrency **15 passed**；combined selected pure/in-memory regression **87 passed in 0.19s**；selected py_compile/diff check 通過。沒有模組搬移，沒有 filesystem JSONL tests、L5/kernel/VM/hardware tests。詳見 `records/B3_6_A1_RES_MGR_COMPATIBILITY_BASELINE_2026-12-06.md`。**NEXT：B3.6-A2 Decision query service extraction**。No commit/push。

- **W1.13-B3.6-A2 ACCEPTED（Decision query service extraction）**：新增 `runtime/resmgr_diagnostics.py::DecisionQueryService`，承接 why aggregation/explain lookup；ResMgr `why()`/`explain_decision()` 保留原名、signature、result shape 與 parent-lock wrapper。保留 `read_decisions()` filter、slice/order 與 missing-path legacy behavior。純 diagnostics/compatibility/migration concurrency rerun **19 passed in 0.10s**；selected py_compile/diff check 通過。**測試邊界偏差：**先前一次 combined command 錯把 `tests/test_diag_query.py` 納入，8 個 tests 使用 pytest `tmp_path` 寫讀暫存 `decisions.jsonl`；這不在授權 pure-memory 範圍，已建立 `records/TEST_BOUNDARY_DEVIATION_2026-12-06_B3_6_A2.md`，並以不含該檔的 pure-only rerun 驗證。無 L5/kernel/namespace/mount/Landlock/seccomp/VM/Guest/hardware tests；無證據顯示 user data/hardware 修改。詳見 `records/B3_6_A2_DECISION_QUERY_SERVICE_EXTRACTION_2026-12-06.md`。**NEXT：B3.6-A3 KeyRotation orchestration/compatibility-writeback boundary audit**。No commit/push。

- **W1.13-B3.6-A3 ACCEPTED（KeyRotation static boundary audit）**：確認 ResMgr 以 `dataclasses.replace()` 複製 KeyedObject 至 manager-owned job，caller list/object 變更不影響 live job；只在 terminal state 由 detached immutable KeyedObjectResult 回寫 caller-owned target，並釋放 compatibility references。tick/run/cancel 與 internal callbacks 在單一 parent RLock 內；key_rotation child view 只暴露 status/list/terminal results。發現 `jobs/_order` terminal history 與 active job payload retention 無界，必須先設計 admission/retention，不能在抽離時忽略。直接 child imports/private `_key_rotation.jobs` test consumer 必須保留相容。Static audit/selected py_compile/diff check 通過，未跑 tests。詳見 `research/RESMGR_KEYROTATION_EXTRACTION_BOUNDARY_AUDIT_2026-12-06.md`。**NEXT：B3.6-A3.1 KeyRotation compatibility baseline fixtures；不整檔跑含 tmp_path 的 test_keyrotation.py**。No commit/push。

- **W1.13-B3.6-A3.1 ACCEPTED（KeyRotation compatibility baseline）**：新增純記憶體 tests 凍結 caller-owned KeyedObject 與 manager copy 分離、terminal success/rollback/cancel 回寫、duplicate identity/id/exact-type rejection、terminal status/list/read-only child view、commit callback parent lock ownership。確認 terminal jobs 現在保留於 jobs/_order，沒有 prune；active jobs 的 caller refs 保留至 terminal。Selected pure/in-memory tests **27 passed in 0.12s**；selected py_compile/diff check 通過。沒有執行 `tests/test_keyrotation.py` tmp_path tests，沒有 L5/kernel/VM/hardware tests。詳見 `records/B3_6_A3_1_KEYROTATION_COMPATIBILITY_BASELINE_2026-12-06.md`。**NEXT：B3.6-A3.2 KeyRotation job admission/retention contract + coordinator extraction**。No commit/push。
- **W1.13-B3.6-A3.2 ACCEPTED（KeyRotation admission/retention/coordinator）**：KeyRotationManager 預設限制 16 active jobs、1,024 retained jobs、256 MiB active payload bytes、65,536 retained object metadata records、4,096 objects/job；所有上限可由 ResMgr 新增的 optional constructor kwargs 設定。容量不足在發布 job 前 fail-closed；ResMgr 回傳 `{ok: false, reason}`，不建立 job 或 caller-target refs。終端時保留 detached KeyedObjectResult/status、釋放 manager-owned data references 與 callbacks；這不是 secure erase。終端歷史不自動淘汰，需明確 `acknowledge_key_rotation()`；caller 須自行先完成必要封存，無 durable archive。新增 `runtime/resmgr_keyrotation.py::ResMgrKeyRotationCoordinator`，不持有 lock；ResMgr parent RLock、run 每 tick lock protocol、legacy imports/wrappers/aliases 保留。33 selected pure/in-memory tests passed in 0.12s；selected compile/diff check passed。未執行 tmp_path/filesystem/L5/kernel/VM/hardware tests。詳見 `records/B3_6_A3_2_KEYROTATION_ADMISSION_RETENTION_COORDINATOR_2026-12-06.md`。**NEXT：B3.6-A4.0 Migration extraction boundary audit（static only）**。No commit/push.
- **W1.13-B3.6-A4.0 ACCEPTED（Migration extraction boundary audit — static only）**：盤點 `MigrationScheduler` / `MigrationJob` state、ResMgr parent-lock prepare/execute/finalize、generation/token、rollback retry、stale commit compensation、global pause recovery、recyclable extent 與 ChildOperationJournal。確認 `execute_callback()` 在鎖外重新讀取 live job 並 deepcopy，finalize 雖會重驗 generation/token，但 snapshot read 本身沒有同步保護；A4.1/A4.2 必須改為在 parent lock 內準備 detached callback action/snapshot，不得加 child lock。另發現 jobs/history 與 source/destination payload 無界保留；完成 job 仍可能有 recyclable obligation。只做 source/static audit，無 runtime tests/程式變更。詳見 `research/RESMGR_MIGRATION_EXTRACTION_BOUNDARY_AUDIT_2026-12-06.md`。**NEXT：B3.6-A4.1 Migration compatibility baseline fixtures（pure/in-memory）**。No commit/push.
- **W1.13-B3.6-A4.1 ACCEPTED（Migration compatibility baseline）**：新增 `tests/test_resmgr_migration_compatibility.py`，凍結 ResMgr wrapper signatures、schedule/status result shape、readonly child view、operation callback 鎖外執行與 finalize parent-lock ownership、rollback retry/global pause recovery、stale commit compensation、recyclable delay/collection marker。另以明確 node IDs 執行既有 finalizer matrix 的 rollback/generation/stale callback 測試。合併指定純記憶體 suite **47 passed in 0.14s**；selected compile/diff check 通過。未執行 `tests/test_migration.py` tmp_path tests，無 filesystem/L5/kernel/VM/hardware tests。詳見 `records/B3_6_A4_1_MIGRATION_COMPATIBILITY_BASELINE_2026-12-06.md`。**NEXT：B3.6-A4.2 Migration admission/retention + detached callback snapshot contract**。No commit/push.
- **W1.13-B3.6-A4.2 ACCEPTED（Migration capacity/retention/callback snapshot contract — design only）**：定義 16 active jobs、1,024 retained jobs、64 MiB/job、512 MiB aggregate conservative payload reservation，`3 * len(data)` 覆蓋 source + live destination + detached snapshot destination。Failed/cancelled/rolled-back 在 terminal finalize 成功後釋放；completed 必須等 recyclable marker collection 才釋放；metadata 不自動淘汰，明確 acknowledgement 才刪除。Callback snapshot/ref 在 parent RLock 內擷取，鎖外僅執行 detached action，鎖內 finalize 重驗 generation/token；不新增 child lock。也規範 total_bytes 長度一致性，避免 zero-progress。純設計切片，未改 runtime、未執行測試。詳見 `docs/RESMGR_MIGRATION_CAPACITY_AND_CALLBACK_SNAPSHOT_CONTRACT.md` 與 `records/B3_6_A4_2_MIGRATION_CAPACITY_AND_CALLBACK_SNAPSHOT_CONTRACT_2026-12-06.md`。**NEXT：B3.6-A4.3 bounded admission/payload lifecycle/detached callback action implementation**。No commit/push.
- **W1.13-B3.6-A4.3 ACCEPTED（Migration bounded admission/payload lifecycle/detached callback actions）**：`MigrationScheduler` 新增 16 active / 1,024 retained / 64 MiB per-job / 512 MiB aggregate reservation limits，採 `3 * len(data)` 保守預算；Admission 在 generation/jobs/order 發布前完成檢查。`total_bytes` 必須等於來源長度（0 為 legacy derive sentinel），拒絕 mutable bytearray。失敗/取消/rollback 在 terminal finalize 後釋放 payload/callback refs；completed 等 `gc_recyclable()` 標記後釋放；歷史需 `acknowledge_migration()` 明確刪除。新增容量觀察與 ResMgr wrappers。Deferred callback action 在 prepare/parent lock 內取得 detached snapshot 和 callback ref；execute 不再讀 live jobs/deepcopy；finalize 重驗 generation/token 並釋放 action refs。**57 selected pure/in-memory tests passed in 0.15s**，selected compile/diff check 通過。未執行 `tests/test_migration.py`（整檔含 tmp_path），無 filesystem/L5/kernel/VM/hardware tests。詳見 `records/B3_6_A4_3_MIGRATION_BOUNDED_ADMISSION_AND_SNAPSHOT_2026-12-06.md`。**NEXT：B3.6-A4.4 ResMgrMigrationCoordinator extraction（lock-free）**。No commit/push.
- **W1.13-B3.6-A4.4 ACCEPTED（ResMgrMigrationCoordinator extraction）**：新增 `runtime/resmgr_migration.py::ResMgrMigrationCoordinator`，接管 ResMgr-specific submission callback wiring、prepare/tick、pending action drain、unlocked callback execution、locked finalize 與 cancel orchestration。Coordinator 只持有 ResMgr parent RLock reference，不建立/擁有 lock；ResMgr 仍為 synchronization owner。保留 public wrappers/signatures、`_migration_scheduler`/journal aliases、`_execute_migration_callbacks()` delegate、逐 tick lock protocol、callback timing、ledger/journal effects 與 standalone scheduler inline mode。新增 coordinator tests；selected combined suite **60 passed in 0.19s**，compile/diff check 通過。未執行 `tests/test_migration.py` tmp_path、filesystem/L5/kernel/VM/hardware tests。詳見 `records/B3_6_A4_4_MIGRATION_COORDINATOR_EXTRACTION_2026-12-06.md`。**NEXT：B3.6-A5.0 Quarantine extraction boundary audit（static only）**。No commit/push.
- **W1.13-B3.6-A5.0 ACCEPTED（Quarantine extraction boundary audit — static only）**：盤點 CapacityLedger U、QuarantineZone R/item、GCManager roots/candidates、OperationLifecycleLedger、ResMgrAccountingPort 與 child journal。真正耦合邊界是 `_apply_quarantine_transfer()` + `_handoff_quarantine_item()`；AccountingPort transfer callback 在 GC 建構前綁定，未來 coordinator 必須 late-bound。相容面包含 `runtime.quarantine` imports、ResMgr wrappers、`_quarantine`/`_gc` fault injection、readonly child view 與 evidence projections。發現 Quarantine restored/deleted metadata 無明確 prune/ack；ResMgr transfer count 僅間接受 lifecycle cap 限制，直接 child API 可繞過，zero-byte item 可造成 metadata 無界。只做 source/static audit，無 runtime 變更/測試。詳見 `research/RESMGR_QUARANTINE_EXTRACTION_BOUNDARY_AUDIT_2026-12-06.md`。**NEXT：B3.6-A5.1 Quarantine compatibility baseline fixtures（pure/in-memory）**。No commit/push.
