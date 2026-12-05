# Mainspace 實作依賴地圖

> **治理：** 本文件只記錄依賴證據；全專案排序與唯一 NEXT 以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。


> **計畫治理：** 本文件是專項技術計畫；全專案排序、依賴裁決與唯一 NEXT 以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。本文件不得自行改變跨子系統執行順序。

本表記錄「誰依賴誰」，不以目錄相鄰或名稱相似推斷依賴。實際依賴分成 Python import、runtime call、資料/schema、生命週期、資源、安全六類。

## 1. 已確認的主要依賴鏈

| 子系統/元件 | 上游依賴 | 下游消費者 | 邊界/注意事項 |
|---|---|---|---|
| Mainspace Object/Handle | contract、policy、storage | services、runtime clients | Handle 權限不可由 Graph ID 取代 |
| CAS | blob/chunk、filesystem semantics | Graph Catalog、Registry、app artifacts | GC、pin、lease、fsync 必須一致 |
| Graph Model/Resolver | node identity、typed relations | ExecutionPlan、GraphRuntime | descriptive edges 不可進入 executable closure |
| Graph Catalog | CAS、Graph descriptors | Registry、Resolver | artifact bytes 與 metadata 分離 |
| ApplicationRegistry | CAS pinned snapshot、Graph Catalog | Supervisor | active version 切換需原子；所有保留版本都要 GC root |
| GraphRuntime | ExecutionPlan、CAS lease、factory | Supervisor / app | in-process policy demo，不是 sandbox |
| Supervisor | Registry、factory、dispatcher、Runtime | application lifecycle | STARTING/STOPPING/inflight race 必須受測 |
| Presentation contracts | graph vocabulary、asset/window/audio schema | Scene/Window/Theme/Audio/Input | 只定義資料，不直接呼叫硬體 |
| SceneGraph | Presentation contracts、asset refs | CPU renderer、compositor | 目前只輸出 DrawCommands |
| AudioMixer | AudioCue/Policy、AudioSink interface | presentation audio service | 目前只連 MockAudioSink |
| Unified AI State | state datum/delta/snapshot contracts | neural/lifecycle/learning | 初版不含 persistence、model、runtime |
| Unified AI Neural Core | State、time-step、numeric kernel | learning、inference orchestration | 尚未實作；不得直接接原版 global state |
| Learning | neural output、LearningEvent、target identity | parameter store | Memory write ≠ parameter update |
| Memory | record identity、provenance、retrieval | AI context assembly | 不匯入原版 user memory |
| Unified AI App | graph catalog、registry、supervisor、presentation | user-facing AI app | 未完成，不得標成已遷移 |

## 2. 已確認的模組邊界修正

- `runtime.supervisor.Supervisor` 是既有 OS Runtime lifecycle API；不得用 Graph Application Supervisor 取代。
- `runtime.graph_supervisor.GraphApplicationSupervisor` 管理 graph-native app instance，兩者不得合併狀態機。
- `runtime.cli` 與 `ui.server` 依賴 legacy Supervisor；compatibility regression tests 保護此路徑。
- 完整觀察與根因紀錄：`research/MAINSPACE_STATIC_IMPORT_MAP_2026-12-05.md`、`records/G0_SUPERVISOR_BOUNDARY_CORRECTION_2026-12-05.md`。

## 3. 跨模組必查的六種邊

- **Import edge**：A import B；循環 import、私有 API、optional dependency。
- **Call edge**：A 在執行時呼叫 B；包含 callback、plugin、factory。
- **Data edge**：A 讀寫 B 的 schema、檔案、CAS key、資料庫表。
- **Lifecycle edge**：誰建立、持有、取消、關閉、回收誰。
- **Resource edge**：CPU/RAM/IO/thread/GPU/device budget 由誰持有與計量。
- **Security edge**：capability、trust、sandbox、host boundary 如何傳遞。

每個工作包變更時都必須列出新增/移除的六類邊，沒有證據的邊標記 UNKNOWN，不得假設不存在。

## 4. 已確認的資料與資源邊界

- Legacy runtime root: journal/checkpoint/decisions/events/status/runtime.lock/fs-sandbox。
- Graph/CAS root: CAS blobs/manifests/roots, application registry snapshot/pointer/lock。兩套持久化協定不可混為一談。
- Mainspace FS service 使用 path-string object data 與後續 reopen；L5 Hardware-Safe Translator 使用 pinned directory FD/openat2，安全模型不同。
- ResMgr 將 reserve/release/commit/snapshot/GC/scrub callbacks 注入子管理器；回調仍修改 ResMgr 自身帳本，移動模組前需凍結 callback contract。
- WireHost 持有 Unix socket listener、connection threads；Legacy Supervisor 負責啟停。
- 詳細資料格式、owner、call/lifecycle/resource/security 觀察見 `research/MAINSPACE_STATIC_IMPORT_MAP_2026-12-05.md`。

## 5. ResMgr 拆分前置條件（G0-B）

- ResMgr 是 composition root + mutable accounting ledger，不是純 facade。
- UpdateManager 對 P/U 有不同生命週期：stage reserve(P)、commit transfer(P→U)、committed rollback remove(U)。不可用單一 release callback 混用。
- Reservation release 必須 per-version idempotent；aggregate P underflow 必須 fail closed。
- SnapshotStore/GCManager 的 accounting callbacks 現在會吞例外；未定義錯誤傳播前不可拆開。
- Migration callbacks 會修改 ResMgr object tier ledger；Job state owner 與 object ledger owner 必須分開。
- ResMgr 尚無明確 thread-safety contract；capacity check + mutation 需要鎖或序列化 owner。
- TTL 目前只記錄，不會自動到期；預約沒有獨立 ID/lease。
- 詳細證據與修正：`research/MAINSPACE_STATIC_IMPORT_MAP_2026-12-05.md`、`records/G0_RESMGR_ACCOUNTING_CORRECTION_2026-12-05.md`。

## 6. 整合前檢查表

- [ ] 上游契約已凍結或有明確版本。
- [ ] 所有呼叫方與資料消費者已列出。
- [ ] 所有背景任務與資源 owner 已列出。
- [ ] 失敗、取消、超時、關閉、重試行為已定義。
- [ ] 權限不會因 adapter/bridge/serialization 被放大。
- [ ] GC / snapshot / lease / rollback 關係已測試。
- [ ] 舊版相容層與新版契約不會形成循環依賴。
- [ ] 測試使用 fixture/mock，不會碰日用主機硬體。
- [ ] 文件、程式、測試、ledger 狀態一致。


### ResMgr lock/callback audit update (2026-12-05)

See `research/RESMGR_LOCK_ORDER_AUDIT_2026-12-05.md`. ResMgr's RLock currently serializes facade calls; reviewed child managers do not have internal locks. Reentrant internal callbacks are same-thread and compatible with RLock, but user-provided migration copier/update verifier execute under the global lock and can create cross-thread wait deadlocks. Direct public child attributes bypass serialization. Freeze this callback/encapsulation contract before extracting B3 packages.
