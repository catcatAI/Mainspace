# Mainspace 實作依賴地圖

> **治理：** 本文件只記錄依賴證據；全專案排序與唯一 NEXT 以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。


> **計畫治理：** 本文件是專項技術計畫；全專案排序、依賴裁決與唯一 NEXT 以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。本文件不得自行改變跨子系統執行順序。

本表記錄「誰依賴誰」，不以目錄相鄰或名稱相似推斷依賴。實際依賴分成 Python import、runtime call、資料/schema、生命週期、資源、安全六類。


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-GOV-001；R-APP-001（Graph/CAS）；R-UX-005（Input）；R-AI-001（Memory/Context）**。
- **階段對應：** 所有依賴更新與 owner boundary review；特定 domain 參考只在對應 owner 觸發時使用。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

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
| Spatial Desktop Shell | W4.9 bounded scene/asset + W4.10 Theme tokens + PresentationSupervisor + Window/Input/Accessibility contracts | WindowManager、Shell、Workspace Navigator、Unified AI presentation adapter | W4.10a 先凍結組件 owner/state/lifecycle；納入 Conversation Timeline 的縱向序列／fade boundary／獨立 composer，以及 Spatial Start 的 X 字符雙斜筆劃導覽軸／指標命中任一軸分支時整軸前景浮起與另一軸景深下沉，交叉中心同深度中性／軸向滾輪／獨立 System Tray，並納入 Start Folder（X 中心入口、朝對話方向的主容器 + 朝左上分支側對齊的平行資料夾頁籤；不是第三軸）；OS-owned rail/overlay 不可被 App 覆蓋；focus/opacity 不改權限或程序優先權 |
| SceneGraph | Presentation contracts、asset refs | CPU renderer、compositor | 目前只輸出 DrawCommands |
| AudioMixer | AudioCue/Policy、AudioSink interface | presentation audio service | 目前只連 MockAudioSink |
| Presentation Art Pipeline | W4.9 asset/font/color contracts + W4.10 tokens + W4.10a shell semantics + W4.11–W4.14 UI/input/audio contracts | Theme packs、正式 UI assets、motion/sound library、localization | W4.17 只處理離線設計與資產工作流；概念圖不直接入正式資產，真實 device backend 不屬必要依賴 |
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


### W1.11 implementation progress (2026-12-05)

`docs/RESMGR_OWNERSHIP_AND_LOCK_PROTOCOL.md` now records the current owner and
lock protocol, including the explicit absence of cross-process fencing.
`ResMgr.run_migration()` now releases the parent RLock between scheduler ticks;
focused in-memory tests cover completion/accounting and a zero-tick budget. This
now also exposes allowlisted detached read-only child views instead of live
child objects. This does not defend against deliberate access to Python private
attributes. Injected schedulers are cloned and must be empty; pre-populated
instances are rejected to preserve ResMgr accounting ownership.
`scrub_all()` now drives bounded ticks and releases the parent lock around staged extension callbacks. W1.11 stays PARTIAL / NEXT; FS-C2 remains blocked.


W1.11 update: Scrubber callback boundaries now use detached snapshots, per-blob generation tokens, in-flight exclusion, lock-free callback execution and stale-result discard. Preferred immutable staged repair proposals validate both target and source replica generations before applying bytes; legacy bool repair callbacks can still have irreversible external side effects. ResMgr KeyRotation now owns detached object copies and mirrors only terminal results to compatibility targets. In-memory `LeaseBackend` and `TransactionJournal` reference models exercise fencing, transaction phases and committed-only replay; the lease model remains standalone, while the transaction journal is now available through a read-only ResMgr reconciliation adapter, with no mutation routing or cross-process/durable guarantee; pure-memory checkpoint/recovery now validates terminal-boundary snapshots, journal-prefix digest, published visibility and committed suffix replay; orphan PREPARE can be successor-aborted under a higher epoch; a single-process capacity coordinator serializes check-and-commit to prevent competing overcommit; production storage-side fencing, durable WAL/checkpoint, torn-write and uncertain-append recovery remain absent; later Snapshot/GC operation-token coverage brings the latest selected pure-memory W1.11 regression set to 63 passed. See `docs/RESMGR_OWNERSHIP_AND_LOCK_PROTOCOL.md`.


W1.11 follow-up: SnapshotStore/GCManager parent-accounting callbacks now fail
closed before child-state publication/removal. Pure-memory pre-effect failure
injection covers create/delete/register/unregister/sweep. Callback
side-effect-then-raise remains ambiguous under the size-only callback API;
operation tokens or a shared transaction are still required for production
retry safety. See `records/W1_11_RES_MGR_LOCK_SLICE_2026-12-05.md`.


W1.11 fifteenth slice: `runtime/operation_lifecycle.py` formalizes the shared
in-process operation identity/state/compensation contract. ResMgr now routes
Migration finalization and Update/Snapshot/GC accounting through one volatile
ledger. This does not provide durable commit, process-shared coordination, or
crash recovery; W1.11 remains open. See
`records/W1_11_RES_MGR_LOCK_SLICE_2026-12-05.md`.

W1.11 sixteenth slice: `runtime/operation_reconciliation.py` adds a pure-memory
read-only reconciliation contract for lifecycle authority, child observations,
compensation links and optional transaction phases. ResMgr exposes
`reconcile_operation_lifecycle()`; complete child adapters and durable journal
integration remain open. See
`records/W1_11_RES_MGR_LOCK_SLICE_2026-12-05.md`.


### W1.11 seventeenth–nineteenth slices (2026-12-05)

SnapshotStore, GCManager, UpdateManager and ResMgr Migration finalizers now
publish immutable in-process child-operation histories. `ResMgr` automatically
collects their observations and reconciles them against the shared operation
lifecycle authority. GC physical collection remains visible after the Blob is
removed; compensation requires evidence for both the original effect and the
compensating effect. A deleted Snapshot's old create operation cannot resurrect
it without a new operation identity.

An optional read-only adapter now accepts an `InMemoryTransactionJournal`,
validates full replay/fencing/payload history, and maps operation-bound
PREPARE/COMMIT/ABORT phases into reconciliation. This does not route accounting
mutations through the journal or make it durable. The integrated selected
W1.11 pure-memory regression set passed **95 tests** (lifecycle, reconciliation
integration/failure matrix, transaction, recovery, lease/fencing, finalizer
failure matrix and staged Scrubber). No filesystem/tmp_path, L5, VM or hardware
tests were run. W1.11 remains PARTIAL / NEXT; durable storage authority, WAL,
storage-side fencing, uncertain-commit recovery and cross-process coordination
remain mandatory gates. See `records/W1_11_RES_MGR_LOCK_SLICE_2026-12-05.md`.


### W1.11 durable authority contract baseline (D0)

Added `docs/RESMGR_DURABLE_OPERATION_AUTHORITY_CONTRACT.md` as the normative
SPECIFIED contract for durable operation identity, fenced lease authority,
WAL/terminal commit, deterministic participant projections, compensation,
checkpoint/recovery and the crash matrix. D0 is specified only; D1 remains
pure-memory conformance work. D2–D5 require Storage Fabric/FsService backend
contracts and separate approval for a disposable isolated storage target. No
durable backend is implemented, and the daily host remains excluded from
filesystem/kernel/storage/hardware experiments.


### W1.11 durable authority D1 — in-memory record schema baseline

The reference `TransactionRecord` now includes schema version, owner identity,
previous-record digest and record digest; per-resource replay validates the
hash chain and rejects cross-epoch duplicate PREPARE. Checkpoint prefix digests
bind the expanded record schema. This is still volatile in-memory conformance,
not durable WAL or storage-side fencing. Injected response loss after in-memory PREPARE/COMMIT append and verified
same-transaction-ID retry without duplicate sequence/projection. Latest selected
W1.11 pure-memory regression set: **100 passed**. Corrupted terminal-tail
memory injection is rejected rather than skipped; it is not a real torn-write test. D1 is ACCEPTED for the pure-memory reference model only; D2+ stay blocked on
Storage Fabric/FsService backend contracts and separate disposable-target
approval.


### W1.11 dependency-gate split (2026-12-05)

To remove a dependency cycle, W1.11 is split into two explicit gates:

- **W1.11-G1 — in-process ownership/lock/finalizer contract: ACCEPTED.**
  Eight read-only child views, callback/lock boundaries, lifecycle authority,
  child history adapters, transaction reconciliation adapter and pure-memory
  conformance are covered by the facade audit and 109 selected tests. W1.12
  may proceed; W2.3 may proceed after W1.12 using MockFsBackend.
- **W1.11-G2 — production durable cross-process authority: OPEN / DEFERRED.**
  Durable lease/fencing, WAL, storage-side epoch enforcement, participant
  projections and crash recovery are completed with W2.16 after W2.3/W2.12/W3
  storage contracts exist and separate disposable-target approval is granted.

This is a dependency correction, not a relaxation of durability requirements:
W2.16 and any production cross-process claims remain blocked until G2 passes.


### W1.12 ABI compatibility acceptance / W1.13 preflight handoff (2026-12-05)

W1.12 K01–K05 are ACCEPTED by literal byte fixtures and frozen numeric
assignments. The selected pure-memory B2 regression passed 74 tests. This
freezes the existing Python-level Gate ABI and legacy caller surface; it does
not establish a compiled foreign-language ABI or a kernel boundary.

The next work is W1.13-B0: inventory public entrypoints, importers, dynamic
imports, CLI commands, UI endpoints, service ownership and lifecycle/lock
edges. No package extraction is permitted until the affected batch has its
own compatibility tests. W1.11-G2 durable cross-process authority remains a
separate W2.16 gate and must not be claimed as satisfied by W1.12.


### W1.13-B0 acceptance evidence and B1 handoff

Static entrypoint/CLI/UI preflight is complete: 100 local modules, 160 direct
import edges, no AST SCCs; 32 CLI handlers and 11 UI routes are inventoried.
Pure-memory framing now rejects malformed total/payload lengths, and the
combined selected ABI/Mainspace/Policy/Handle/Mem/MockFsBackend/framing/
dispatch/entrypoint/socket-path ownership suite passed 90 tests.

B0 is ACCEPTED: 15 real socket/reconnect/lock/entrypoint tests passed in one disposable QEMU/KVM VM run. The normative basis, invariant-by-invariant pass criteria, containment profile, prohibited scope, raw console evidence and hashes are in `records/W1_13_B0_DISPOSABLE_VM_ACCEPTANCE_STANDARD_2026-12-05.md`, `records/W1_13_B0_DISPOSABLE_VM_EXECUTION_2026-12-05.md` and `records/evidence/`. The lstat/stat-to-unlink interval remains non-atomic and is not accepted as race-free; stale lock recovery and W1.11-G2 remain open.

W1.13-B1 static audit is recorded in research/MAINSPACE_B1_GRAPH_NATIVE_BOUNDARY_AUDIT_2026-12-05.md: follow-up AST inventory covered 229 source files; direct importers/public exports, graph-catalog/CAS-root/application-registry/chunk-manifest formats, lease/GC and lock ownership were mapped. F1/F6/F10 contract slice is ACCEPTED with 27 selected pure tests; F3 bounded-reader pure contract slice is ACCEPTED with 49 tests, the six-test filesystem batch passed, and the separately authorized F3-C6 raw/chunk blob symlink/FIFO batch passed four exact cases in a disposable VM. F2 publication-to-Registry lease handoff is ACCEPTED within its scoped 10-test disposable-VM matrix plus 11 pure/golden tests. Current B1 NEXT is F6 persisted malformed/valid catalog `/1` fixtures; package extraction remains blocked until F6 and the importer/public compatibility gates pass.
The UI query endpoints also construct Supervisor instances and can create
runtime-root/fs-sandbox paths; UI Handler has no authentication layer and must
not be exposed beyond loopback before auth and CSRF/origin controls exist.


### W6.1-R hardware/driver research evidence dependency (2026-12-07)

`plans/MAINSPACE_HARDWARE_DRIVER_RESEARCH_PLAN.md` defines an early, research-only evidence stream. W4/W6 contracts and adapters consume versioned upstream specifications, driver source, firmware/package metadata and six-class dependency dossiers; W8 consumes the same evidence before separately approved bring-up. This is an **evidence dependency**, not authorization to build/load drivers or access devices. Research findings must preserve UNKNOWN and distinguish upstream support from Mainspace implementation/verification. R1 Input is the first consumer batch after W4.13-A1 and before W4.13-A3 adapter scope.
