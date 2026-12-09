# Records — 實作與驗收紀錄

此目錄保存可追溯的工程事實：變更範圍、檔案、測試命令、測試結果、已知限制、未完成風險與對應 commit。

- `W7_10_D6_21_INSTALLER_LIFECYCLE_AND_APP_ERRORS_2026-12-09.md` — installer install/update/rollback/uninstall with lifecycle tests, localized app error messages with a missing-folder hint, rebuilt UI package, and a real installed-launcher trial of all three apps。
- `W7_10_D6_20_UI_USABILITY_FIXES_2026-12-09.md` — UI review fixes: overlay focus trap and Escape, light-theme button contrast, Settings 2-column layout and long-ID clipping, narrow-rail wrapping, conversation empty state and dock clamp, plain vault text, toast auto-clear, and crash-check process cleanup。
- `W7_10_D6_19_POWER_CUT_RECOVERY_2026-12-09.md` — 停電/崩潰恢復：runtime lock 改 kernel file lock（自動釋放）、journal 殘行跳過、損壞 checkpoint 隔離、SIGKILL 端到端驗證。
- `W7_10_D6_18_STALE_RUNTIME_LOCK_RECOVERY_2026-12-09.md` — `demo_host_startup_failed` 的根因（不乾淨結束留下的 runtime lock）、SIGTERM 改走乾淨 drain、登入錯誤帶入 `runtime_lock_held` 與路徑。
- `W7_10_D6_17_DEMO_A_REACCEPTANCE_AND_LOCALIZATION_2026-12-09.md` — Demo A re-acceptance after the shell corrections; full UI localization, cross-app fault matrix, private-diagnostics denial and the fixed `scripts/acceptance-demo-a.sh` (235 tests + 34-step E2E, exit 0)。
- `W7_10_D6_16_PLACEHOLDER_UI_AND_SHELL_FIX_2026-12-09.md` — 佔位 UI 移除與空間 shell 實作錯誤修正：殘留面板、header、rail 換行、自開啟膠囊、CSP 破掉的軸線、composer 尺寸、窄畫面版面。
- `W4_10A_E_ACCESSIBILITY_AND_PRIVACY_ACCEPTANCE_2026-12-06.md` — W4.10a-E Accessibility & Privacy acceptance record。
- `PRESENTATION_P6B_1_INHERITED_SCENE_CLIPPING_2026-12-06.md` — W4.9-P6b.1 inherited scene clipping；引用它的 PROJECT_STATUS 段落先前指向一個從未 commit 的檔案，本檔於 2026-12-09 以現行樹補建（53/94 passed），不冒充 2026-12-06 原始證據。
- `W4_10A_D_VISIBILITY_AND_MOTION_POLICY_2026-12-06.md` — W4.10a-D Visibility & Motion Policy acceptance record。

## W4 Spatial Desktop

- `W4_10A_A_SPATIAL_COMPOSITION_CONTRACT_AUDIT_2026-12-06.md`：W4.10a-A 靜態組成稽核；凍結 L0–L5、X 雙軸、Start Folder、附件交接與 OS/App 語意基線。
- `W4_10A_A1_COORDINATE_SYSTEM_SURFACE_OWNERSHIP_2026-12-06.md`：W4.10a-A1 接受 SystemRail/SystemTray、通知 canonical owner/projections、logical coordinate/responsive semantics 與 component owner matrix；numeric geometry/runtime 仍 OPEN。
- `W4_10A_B_STATE_AND_FOCUS_CONTRACT_2026-12-06.md`：W4.10a-B 接受正交狀態模型、focus arbitration/restoration、OS overlay/modal 與失效回退語意；IME/key bindings/runtime 仍 OPEN。
- `W4_10A_C_COMPONENT_CONTRACTS_ACCEPTANCE_2026-12-06.md`：W4.10a-C 接受邏輯組件 owner、lifecycle、error/fallback、capability 與依賴方向；API/wire schema、quota、runtime 仍 OPEN。

## 記錄規則

- `W4_10_A5_CPU_THEME_PREVIEW_ACCEPTANCE_2026-12-06.md`：Theme CPU preview、對比 fixture、fake font metrics、版本切換與 PresentationSupervisor LKG/stale/backpressure 驗收。

- `W4_10_A4_MOTION_AND_STATE_SEMANTICS_ACCEPTANCE_2026-12-06.md`：Reduced Motion 決策、九種非顏色狀態語意與純資料邊界驗收。

- `W4_10_A3_THEME_TOKEN_ADAPTERS_ACCEPTANCE_2026-12-06.md`：Color/Typography/Geometry adapter 與 SceneGraph 純記憶體整合驗收。

- `W4_10_A2_THEME_RESOLVER_ACCEPTANCE_2026-12-06.md`：Theme bounded JSON parser、semantic token validator、fallback graph 與 immutable snapshot 的 31 項純記憶體驗收及限制。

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
- `TEST_BOUNDARY_DEVIATION_2026-12-05.md`：記錄不應執行的真實 namespace/C Guest 測試呼叫（2026-12-05 兩次、2026-12-09 一次）、觀察到的結果與後續測試隔離措施。此檔於 commit `37ae573` 曾被誤覆寫成 `runtime/operation_lifecycle.py` 的副本，2026-12-09 已從 `93bd79f` 還原。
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

- `W1_13_B1_F6_DISPOSABLE_VM_EXECUTION_2026-12-06.md`：F6 graph-catalog `/1` 有效 golden 與 malformed root/shard 十項測試的隔離 VM 執行、準備偏差、證據與限定驗收。

- `W1_13_B1_IMPORTER_PUBLIC_COMPATIBILITY_REVIEW_2026-12-06.md`：B1 最終 importer/public export/private consumer/entrypoint 靜態相容性盤點與 23 項 pure acceptance。

- `W1_13_B1_EXTRACT_01A_GRAPH_PACKAGE_FACADE_2026-12-06.md`：Graph package facade 機械式 bootstrap 的來源 byte identity、相容性與 23 項 pure acceptance。

- `W1_13_B1_EXTRACT_01B_GRAPH_MODEL_TYPES_2026-12-06.md`：Graph identity/value/protocol declarations 抽離至 model.py 的 23 項 pure compatibility/golden acceptance。

- `W1_13_B1_EXTRACT_01C_EXECUTION_PLAN_2026-12-06.md`：ExecutionPlan/deferred expansion 抽離至 plan.py 的 44 項 pure/in-memory acceptance。

- `W1_13_B1_EXTRACT_01D_GRAPH_RUNTIME_2026-12-06.md`：NodeHandle/GraphRuntime 抽離至 runtime.py 的 44 項 pure/in-memory acceptance。

- `W1_13_B1_EXTRACT_01E_APPLICATION_GRAPH_2026-12-06.md`：ApplicationGraph 抽離至 application_graph.py 的 44 項 pure/in-memory acceptance。

- `W1_13_B1_EXTRACT_01F_RESOLVER_2026-12-06.md`：resolver algorithm 抽離至 resolver.py、保留 staticmethod wrapper 的 44 項 pure/in-memory acceptance。

- `W1_13_B1_EXTRACT_01G_REMOVE_LEGACY_AGGREGATOR_2026-12-06.md`：移除 legacy aggregator、直接組裝 Graph package facade 的 44 項 pure/in-memory acceptance。
- `W1_13_B1_EXTRACT_02_CATALOG_2026-12-06.md`：CASGraphCatalog 移入 `runtime/graph/catalog.py`、保留 `runtime.graph_store` 舊入口與私有 helpers 的 51 項純／記憶體驗收紀錄；filesystem integration 未重跑。

- `W1_13_B1_EXTRACT_03_REGISTRY_2026-12-06.md`：ApplicationRegistry 抽離至 graph/registry.py、保留舊 facade 與 private serializer 的 44 項 pure/in-memory acceptance。

- `W1_13_B1_EXTRACT_04_APPLICATION_SUPERVISOR_2026-12-06.md`：GraphApplicationSupervisor 移入 application_supervisor.py、保留舊 facade 的 acceptance。
- `W1_13_B1_GRAPH_PACKAGE_ACCEPTANCE_2026-12-06.md`：W1.13-B1 Graph package 最終 layout、相容性、61 項 pure/in-memory acceptance 與 deferred risk disposition。

- `B2_A0_MAINSPACE_GATE_OWNERSHIP_AUDIT_2026-12-06.md`：B1 後 Mainspace/Gate importer、ownership、lifecycle、resource/security 全面重審；100 項 pure tests 與四項記憶體重現，沒有 filesystem/L5/VM。

- `B2_A1_SUPERVISOR_MAINSPACE_DRAIN_RESTART_2026-12-06.md`：Supervisor/Mainspace admission barrier、bounded drain、WireHost worker join、clean/unclean stop 與 fresh-generation restart 的 64 項 pure/fake acceptance。
- `B2_A2_TRUSTED_SCOPE_MEMORY_BOUNDS_2026-12-06.md`：trusted tenant/persona owner binding 與 MemService READ/WRITE range validation 的四項 exact pure acceptance。
- `TEST_BOUNDARY_DEVIATION_2026-12-06_B2_A1.md`：B2-A1 focused run 意外包含五項 tmp_path ResMgr tests 的透明偏差紀錄。

- `B2_A3_1_WIRE_FRAME_SIZE_BOUND_2026-12-06.md`：Wire 1 MiB payload / 1,048,652-byte frame cap 與 oversized-prefix-before-body-read 的 36 項 pure/fake acceptance。

- `B2_A1_SUPERVISOR_MAINSPACE_DRAIN_RESTART_2026-12-06.md`：Supervisor/Mainspace bounded drain、restart generation、WireHost worker join，以及後續 no-handle Gate/finalizer completion hardening 的 pure/fake acceptance。

- `B2_A2_TRUSTED_SCOPE_MEMORY_BOUNDS_2026-12-06.md`：trusted tenant/persona namespace ownership 與 MemService READ/WRITE 範圍驗證的四項 pure/in-memory acceptance。

- `B2_A3_2_WIRE_CONNECTION_ADMISSION_2026-12-06.md`：WireHost active-worker cap、absolute frame-read deadline 與五項 pure/fake acceptance。
- `B2_A3_3_PEER_IDENTITY_AND_SOCKET_ACCESS_2026-12-06.md`：SO_PEERCRED per-connection job、same-UID policy、socket parent/0600 access contract 與 51 項 pure/fake acceptance；real AF_UNIX VM gate 尚未執行。

- `TEST_BOUNDARY_DEVIATION_2026-12-06_B2_A3.md`：錯誤 AST 路徑導致空 node array、pytest 回退全專案 discovery 的重大偏差紀錄；實際測試 ID 不明，L5/filesystem 是否觸及不能排除。

- `B2_A4_0_API_CONSUMER_COMPATIBILITY_AUDIT_2026-12-06.md`：Mainspace/Object/Handle/Sticky/job-lifecycle source/static consumer inventory、method/export compatibility baseline、service context/bypass callsites 與 A4.1–A4.5 遷移分類；未執行 runtime tests。

- `B2_A4_1_IMMUTABLE_OBJECT_VIEWS_2026-12-06.md`：ObjectView/ObjectTraitsView、輸入資料防別名、FS/Mem explicit data API、fake FS cursor 與 44 項 pure/in-memory compatibility acceptance。

- `B2_A4_2_HANDLE_ENTRY_CONTAINMENT_2026-12-06.md`：HandleTable owner-held `_lookup_entry`、detached legacy `lookup()` copy、mutation-isolation 與 52 項 pure/in-memory compatibility acceptance。

- `B2_A4_3_SCOPED_SERVICE_CONTEXT_2026-12-06.md`：job-bound MainspaceServicePort、移除 Gate handler Mainspace escape/boolean policy bypass、immutable MainspaceObservation 與 73 項 pure/in-memory acceptance。

- `B2_A4_4_JOB_SCOPED_STICKY_CACHE_2026-12-06.md`：job/HandleTable-scoped sticky keys, declared argument indexing, immutable cache/stats snapshots, scoped invalidation 與 80 項 pure/in-memory acceptance。

- `B2_A4_5_BOUNDED_JOB_TOMBSTONES_2026-12-06.md`：per-generation permanent job-ID non-reuse、bounded ID/tombstone registries、drain-event waiter cleanup 與 89 項 pure/in-memory lifecycle acceptance。

- `B2_A4_6_FINAL_COMPATIBILITY_REVIEW_2026-12-06.md`：A4.0–A4.5 final source/API/import/Gate ABI compatibility review; 100 selected pure/in-memory tests; B2-A4 closure.

- `B3_1_ACCOUNTING_DOMAIN_CONTRACTS_2026-12-06.md`：C/U/R/P/X accounting domain freeze、typed AccountingPort/CapacityLedgerPort/HostCapacityProvider contracts、legacy gaps 與 8 項 pure contract tests。

- `B3_2_CAPACITY_LEDGER_EXTRACTION_2026-12-06.md`：C/U/R/P/X CapacityLedger extraction、legacy/identified reservation separation、ResMgr facade parity 與 104 項 pure/in-memory regression。

- `B3_3_TYPED_ACCOUNTING_PORT_2026-12-06.md`：Update/Snapshot/GC typed AccountingPort、operation payload identity、精確補償與 118 項 pure/in-memory regression。

- `B3_4_A1_DETACHED_CHILD_OBSERVATIONS_2026-12-06.md`：Migration/Quarantine/Scrub/KeyRotation detached child observations、ResMgr facade encapsulation 與 123 項 pure/in-memory regression。

- `W4_10A_F_RESOURCE_AND_CONTINUITY_ACCEPTANCE_2026-12-06.md`：Spatial Desktop 與既有 Presentation P1–P6b/Theme 資源、LKG freshness、privacy/consent precedence、故障降級與 generation-aware recovery 的 documentation-only acceptance。

- W4_10A_G_TEST_AND_ACCEPTANCE_MODEL_2026-12-06.md：A–F 測試／驗收模型、invariants、fault-injection scenarios、upstream test AST audit 與 A 級安全界線。
- `W4_10A_H_CONVERSATION_TIMELINE_ACCEPTANCE_2026-12-06.md`：Timeline/Composer semantic contract acceptance、12 invariants、18 deterministic scenarios 與 documentation-only 邊界。
- `W4_10A_I_SPATIAL_START_ACCEPTANCE_2026-12-06.md`：Spatial Start two-axis navigator acceptance、12 invariants、20 deterministic scenarios 與 conversational-help W4.10b requirement seed。

- `W4_10A_FULL_GATE_REVIEW_2026-12-06.md`：W4.10a A1–I 整合 gate review；GR-01/02/03 blockers、W4.11 NOT RELEASED 與 remediation NEXT。

- `W4_10A_GATE_REMEDIATION_ACCEPTANCE_2026-12-06.md`：W4.10a GR-01/02/03 remediation、focused static re-review PASS、SPECIFIED gate acceptance 與 W4.11-A release boundary。

- `W4_11_A_WINDOW_MANAGER_CONTRACT_ACCEPTANCE_2026-12-06.md`：W4.11-A WindowManager canonical contract acceptance、legacy conflict ledger、15 invariants/20 scenarios 與 A 級安全界線。

- `W4_11_B_WINDOW_MANAGER_G1_MODEL_ACCEPTANCE_2026-12-06.md`：W4.11-B WindowManager pure in-memory reducer，G1 explicit suite 57 passed，無 filesystem/device/hardware tests。

- `W4_11_C_WINDOW_MANAGER_G2_REPLAY_ACCEPTANCE_2026-12-06.md`：W4.11-C fake-owner deterministic replay，G2 27 passed、G1+G2 合併 84 passed、owner ordering/rollback/false-success boundary 與安全界線。

- `W4_11_D0_WINDOW_MANAGER_RUNTIME_RELEASE_GATE_2026-12-06.md`：W4.11-D0 runtime source boundary、owner topology、Policy/Graph capability audit、D1 schema requirements 與 D runtime blocked decision。

- `W4_11_D1_WINDOW_MANAGER_REQUEST_CAPABILITY_SCHEMA_ACCEPTANCE_2026-12-06.md`：W4.11-D1 wm-model/2 request/capability binding、owner-generation fencing、bounded replay cursor、71 model tests 與安全界線。

- `W4_11_D2A_WINDOW_MANAGER_RUNTIME_SCOPE_ACCEPTANCE_2026-12-06.md`：W4.11-D2A exact software-only runtime allowlist、RLock serialization、owner boundary 與 D2B release decision。

- `W4_11_D2B_WINDOW_MANAGER_RUNTIME_ACCEPTANCE_2026-12-06.md`：W4.11-D2B bounded in-process runtime façade、29 runtime tests、127 combined regression、AST boundary audit 與安全界線。

- `W4_11_D2C_WINDOW_MANAGER_OWNER_READINESS_ACCEPTANCE_2026-12-06.md`：W4.11-D2C owner service readiness/static audit、missing canonical owners、D3 dependency sequence 與 integration safety gate。

- `W4_11_D3A0_SPATIAL_OWNER_CONTRACT_SCOPE_ACCEPTANCE_2026-12-06.md`：W4.11-D3A0 neutral spatial contract extraction scope、type set、import direction、compatibility 與 D3A1 source/test allowlist。

- `W4_11_D3A1_SPATIAL_OWNER_CONTRACTS_ACCEPTANCE_2026-12-06.md`：W4.11-D3A1 `spatial/1` shared contract extraction、compatibility import identity、12 tests、139 combined regression 與安全界線。

- `W4_11_D3B0_WORKSPACE_SERVICE_SCOPE_ACCEPTANCE_2026-12-06.md`：W4.11-D3B0 Workspace owner scope、WindowManager membership separation、close/delete membership-drain prerequisite 與 D3B1 allowlist。

- W4_11_D3B1_WORKSPACE_SERVICE_ACCEPTANCE_2026-12-06.md：W4.11-D3B1 Workspace service、36 tests、175 combined regression 與明確非目標。

- W4_11_D3C0_DISPLAY_MAPPING_PROVIDER_SCOPE_ACCEPTANCE_2026-12-06.md：W4.11-D3C0 DisplayMapping provider static review、logical-only boundary 與 D3C1 allowlist。

- W4_11_D3C1_DISPLAY_MAPPING_PROVIDER_ACCEPTANCE_2026-12-06.md：W4.11-D3C1 DisplayMapping provider、53 tests、192 combined regression 與純軟體證據邊界。

- W4_11_D3D0_CAPABILITY_POLICY_SCOPE_ACCEPTANCE_2026-12-06.md：W4.11-D3D0 PolicyModule 靜態審查、typed adapter 範圍與 fail-closed grant 語義。

- W4_11_D3D1_CAPABILITY_POLICY_ACCEPTANCE_2026-12-06.md：W4.11-D3D1 PolicyModule grants/adapter、30 tests、261 combined regression 與純軟體證據邊界。

- W4_11_D3E0_FOCUS_POLICY_SCOPE_REVIEW_2026-12-06.md：W4.11-D3E0 FocusPolicy 靜態審查、Shell focus target 缺口與 D3E0A 前置條件。

- W4_11_D3E0A_FOCUS_TARGET_CONTRACT_SCOPE_ACCEPTANCE_2026-12-06.md：W4.11-D3E0A FocusTarget/FocusScope shared contract scope review、additive neutral types 與 D3E0B allowlist。

- W4_11_D3E0B_FOCUS_TARGET_CONTRACT_ACCEPTANCE_2026-12-06.md：W4.11-D3E0B shared focus contracts、29 spatial tests、278 combined regression 與相容性邊界。

- W4_11_D3E1_FOCUS_POLICY_ACCEPTANCE_2026-12-07.md：W4.11-D3E1 pure software FocusPolicy owner、explicit/modal/restore arbitration、29 focused tests、combined regression 與安全界線。

- W4_11_D3F0_SHELL_COMPOSITION_SCOPE_ACCEPTANCE_2026-12-07.md：W4.11-D3F0 Shell Composition Coordinator static scope review、WindowProjection transaction gap、owner boundary 與 D3F0A prerequisite。
- W4_11_D3F0A_SHELL_COMPOSITION_TRANSACTION_SCOPE_ACCEPTANCE_2026-12-07.md：W4.11-D3F0A ShellComposition transaction/ack contract、單顯示器完整快照、版本綁定、回放與 D3F0B allowlist。

- W4_11_D3F0B_SHELL_COMPOSITION_SHARED_CONTRACT_ACCEPTANCE_2026-12-07.md：W4.11-D3F0B ShellComposition shared transaction/ack values、51 spatial tests、legacy compatibility 與 D3F1 邊界。

- W4_11_D3F1_SHELL_COMPOSITION_ACCEPTANCE_2026-12-07.md：Shell Composition Coordinator、30 focused tests、229 expanded owner regression、完整快照推導與 replay/atomic promotion 邊界。

- W4_11_D3G0_APP_LIFECYCLE_ADAPTER_SCOPE_ACCEPTANCE_2026-12-07.md：D3G0 App lifecycle adapter 靜態審查、Supervisor broad snapshot/process telemetry 缺口、generation/revision/event contract 與 D3G1 exact allowlist。

- W4_11_D3G1_APP_LIFECYCLE_ADAPTER_ACCEPTANCE_2026-12-07.md：D3G1 Supervisor lifecycle-only export、AppLifecycleAdapter、bounded replay/reset/backpressure 與 381-test owner regression acceptance。

- `W4_11_D3H0_CROSS_OWNER_INTEGRATION_SCOPE_ACCEPTANCE_2026-12-07.md` — W4.11-D3H0 cross-owner static review, owner boundary findings, D3H1 exact allowlist and acceptance decision.

- `W4_11_D3H1_CROSS_OWNER_INTEGRATION_ACCEPTANCE_2026-12-07.md` — D3H1 bounded real-owner integration harness, 14 focused tests, 423 selected regression tests and scope boundaries.
- `W4_11_E0_INTEGRATED_ACCEPTANCE_READINESS_2026-12-07.md` — W4.11-E0 static integrated acceptance review, residual privacy/accessibility gaps and exact E1 test allowlist.
- `W4_11_E1_INTEGRATED_SOFTWARE_ACCEPTANCE_2026-12-07.md` — W4.11-E1 exact 22-file software acceptance, 579 passed and explicit privacy/accessibility/platform exclusions.
- `W4_12_A0_ACCESSIBILITY_RUNTIME_SCOPE_ACCEPTANCE_2026-12-07.md` — W4.12-A0 accessibility semantic owner, privacy boundary and A1 scope acceptance.
- `W4_12_A1_SEMANTIC_TREE_CONTRACT_ACCEPTANCE_2026-12-07.md` — W4.12-A1 semantic tree schema acceptance and exact A2 pure-model allowlist.

- `W4_12_A2_SEMANTIC_TREE_MODEL_ACCEPTANCE_2026-12-07.md` — W4.12-A2 pure in-memory semantic tree model acceptance; 136 selected semantic/theme/focus/real-owner regression tests passed; privacy/navigation/action execution remain out of scope.
- `W4_12_A2_SEMANTIC_TREE_MODEL_ACCEPTANCE_2026-12-07.md` — W4.12-A2 30 focused tests, 609 selected compatibility tests and pure-model limits.

- `W4_12_A3_0_SEMANTIC_TREE_OWNER_SCOPE_ACCEPTANCE_2026-12-07.md` — W4.12-A3.0 static source/API review, missing privacy-filtered source providers, and frozen A3.1 implementation scope.

- `W4_12_A3_1_SEMANTIC_TREE_OWNER_ACCEPTANCE_2026-12-07.md` — W4.12-A3.1 owner/provider acceptance; 23 focused and 160 selected regression tests passed; live component adapters remain privacy-gated.
- `W4_12_A3_1_SEMANTIC_TREE_OWNER_ACCEPTANCE_2026-12-07.md` — W4.12-A3.1 bounded in-process owner, 25 focused tests and 634 selected regression tests.
- `W4_12_A4_0_ACCESSIBILITY_NAVIGATION_CURSOR_SCOPE_ACCEPTANCE_2026-12-07.md` — W4.12-A4.0 static navigation cursor owner scope and A4.1 implementation allowlist.
- `W4_12_A4_1_ACCESSIBILITY_NAVIGATION_ACCEPTANCE_2026-12-07.md` — W4.12-A4.1 bounded in-process accessibility cursor owner; 32 focused tests and 194 selected regression tests passed.
- `W4_12_A5_0_ACCESSIBILITY_ACTION_SCOPE_ACCEPTANCE_2026-12-07.md` — W4.12-A5.0 static target-owner/action API inventory and A5.1 implementation allowlist.
- `W4_12_A5_1_ACCESSIBILITY_ACTION_BRIDGE_ACCEPTANCE_2026-12-07.md` — W4.12-A5.1 bounded bridge protocol/reference acceptance; 13 focused tests; live activation remains gated.
- `W4_12_A5_2_WINDOW_ACTIVATION_ADAPTER_SCOPE_ACCEPTANCE_2026-12-07.md` — W4.12-A5.2 static WindowRef resolver/WindowManager activation adapter API review.
- `W4_12_A5_3_WINDOW_ACTIVATION_ADAPTER_ACCEPTANCE_2026-12-07.md` — W4.12-A5.3 real in-process WindowRef/PolicyCapabilityAdapter/WindowManager activation adapter acceptance; 10 focused and 296 selected regression tests.
- `W4_12_A6_0_ASSISTIVE_OUTPUT_SCOPE_ACCEPTANCE_2026-12-07.md` — W4.12-A6.0 static AnnouncementIntent/Audio/Theme/Privacy scope review.
- `W4_12_A6_1_ANNOUNCEMENT_INTENT_ACCEPTANCE_2026-12-07.md` — W4.12-A6.1 bounded in-process AnnouncementIntent queue; 20 focused and 316 selected regression tests.
- `W4_12_A7_0_ACCESSIBILITY_INTEGRATION_SCOPE_ACCEPTANCE_2026-12-07.md` — W4.12-A7.0 static accessibility multi-owner integration scope review.
- `W4_12_A7_1_ACCESSIBILITY_INTEGRATION_ACCEPTANCE_2026-12-07.md` — W4.12-A7.1 5 focused integration tests and 321 selected cross-owner/accessibility regression tests; bounded in-process software evidence only.
- `W4_12_A7_2_ACCESSIBILITY_READINESS_ACCEPTANCE_2026-12-07.md` — static final readiness review; W4.12 accepted at bounded in-process software reference maturity, with A3.2 and platform residual gates.
- `W4_13_A0_INPUT_ROUTER_SCOPE_ACCEPTANCE_2026-12-07.md` — static InputRouter owner/contract review, legacy focus/grab conflicts, frozen precedence, A1–A4 gates and hardware/privacy boundaries.
- `W4_13_A1_INPUT_CONTRACT_ACCEPTANCE_2026-12-07.md` — immutable input/1 typed contract and 8 focused validation tests.
- `W4_13_A2_INPUT_ROUTER_OWNER_SCOPE_ACCEPTANCE_2026-12-07.md` — W4.13-A2 static owner scope, existing owner API evidence and A2.1 allowlist.
- `W4_13_A2_1_INPUT_ROUTER_IMPLEMENTATION_ACCEPTANCE_2026-12-07.md` — bounded pure in-memory InputRouter implementation; 28 focused router/input-contract tests and explicit owner/hardware exclusions.
- `W6_1_R1_INPUT_SOURCE_RESEARCH_ACCEPTANCE_2026-12-07.md` — accepted generic upstream Input source/document/dependency evidence baseline; explicitly not hardware compatibility certification.
- `W4_13_A3_0_INPUT_ADAPTER_SCOPE_ACCEPTANCE_2026-12-07.md` — accepted static adapter boundary review; A3.1.1 shared-contract extension is the current next slice.
- `W4_13_A3_1_INPUT_SHARED_CONTRACT_SCOPE_ACCEPTANCE_2026-12-07.md` — accepted shared-contract gap decisions and A3.1.1 allowlist.
- `W4_13_A3_1_1_INPUT_SPATIAL_SHARED_CONTRACT_ACCEPTANCE_2026-12-07.md` — additive input/2 and neutral spatial contracts; input/1 compatibility; 95 focused contract/snapshot tests and 121 cross-owner regression tests; no adapters or hardware.
- `W4_13_A3_2_0_INPUT_ADAPTER_SCOPE_ACCEPTANCE_2026-12-07.md` — static/API review; preserves A2.1 Input/1 Router, selects explicit v2 evidence sidecar projection, and stages seat/scene owners before synthetic adapters.
- `W4_13_A3_2_1_INPUT_ROUTER_PROJECTION_ACCEPTANCE_2026-12-07.md` — accepted Input/2-to-A2.1 compatibility projection contract; A2.1 Router unchanged; 248 selected regression tests.
- `W4_13_A3_2_1_1_TARGET_OWNER_GENERATION_PROJECTION_ACCEPTANCE_2026-12-07.md` — accepted target-object/target-owner generation separation; 13 focused projection tests and 286 selected regression tests; legacy A2.1 owner_generation/source_revision now come from the exact target-owner stamp.
- `W4_13_A3_2_2_0_SEAT_INPUT_STATE_SCOPE_ACCEPTANCE_2026-12-07.md` — accepted static/API scope review and exact A3.2.2.1 allowlist.
- `W4_13_A3_2_2_1_SEAT_INPUT_STATE_ACCEPTANCE_2026-12-07.md` — bounded in-process SeatInputStateOwner reference; 26 focused, 123 combined input/router/contracts and 121 cross-owner regression tests passed; explicit touch-baseline and platform exclusions.
- `W4_13_A3_2_2_2_SEAT_INPUT_STATE_FENCE_DELIVERY_ACCEPTANCE_2026-12-07.md` — accepted monotonic fence delivery cursor and contiguous acknowledgement/reclamation; 31 focused SeatInputStateOwner tests and 291 selected cross-owner/input/router regression tests passed.
- `W4_13_A3_2_2_3_DEVICE_STREAM_GENERATION_HIGHWATER_ACCEPTANCE_2026-12-07.md` — accepted non-evictable device/stream generation high-water; 39 focused SeatInputStateOwner tests and 301 selected cross-owner/input/router regression tests passed.
- `W4_13_A2_1_1_INPUT_ROUTER_V2_CANCELLATION_ACCEPTANCE_2026-12-07.md` — accepted additive Input/2 stream cancellation fence, separate from Input/1 cancellation; 30 focused InputRouter tests and 311 selected input/router/spatial/cross-owner regression tests passed.
- `TEST_BOUNDARY_DEVIATION_2026-12-07_A3_2_2_1.md` — accidental unfiltered pytest invocation included prohibited L5 tests; records observed namespace failure, operation trace and containment.
- `W4_13_A3_2_3_0_INTERACTION_SCENE_SCOPE_ACCEPTANCE_2026-12-07.md` — accepted static/API/safety scope for InteractionSceneOwner; no runtime/tests changed; exact A3.2.3.1 allowlist and A3.2.1.1 projection correction prerequisite.
- `W4_13_A3_2_3_1_INTERACTION_SCENE_OWNER_ACCEPTANCE_2026-12-07.md` — bounded in-process InteractionSceneOwner reference; 41 focused tests and 285 selected input/router/spatial/cross-owner regression tests; no shared contracts, InputRouter, Shell/WM/DisplayMapping or hardware changes.
- `W4_13_A3_2_3_2_INTERACTION_SCENE_TRANSACTION_SCOPE_ACCEPTANCE_2026-12-07.md` — accepted static/API scope for read-only pointer/touch previews and exact post-Router commits; implementation allowlist is interaction_scene.py and its tests.
- `W4_13_A3_2_3_3_INTERACTION_SCENE_TRANSACTION_IMPLEMENTATION_ACCEPTANCE_2026-12-07.md` — implemented bounded SceneOwner prepare/preview/commit seam; 45 focused and 270 selected regression tests passed.
- `W4_13_A3_2_4_0_INPUT_ADAPTER_READINESS_REVIEW_2026-12-07.md` — accepted static first-wave adapter readiness review; identified InteractionSceneOwner preview/commit/rollback as prerequisite; no tests/runtime changes.
- `W4_13_A3_2_4_1_SYNTHETIC_INPUT_ADAPTER_ACCEPTANCE_2026-12-07.md` — bounded first-wave KEY/POINTER/WHEEL/basic TOUCH admission/commit coordinator; 7 focused adapter tests and 322 selected cross-owner regressions; full integration remains A3.3.
- `W4_13_A3_3_0_INPUT_PIPELINE_INTEGRATION_SCOPE_ACCEPTANCE_2026-12-07.md` — accepted static test-only integration scope; A3.3.1 single-file test allowlist, 14 acceptance scenarios; five interim real-owner integration tests pass.
- `W4_13_A3_3_1_PHASE_CLOSURE_AUDIT_2026-12-07.md` — A3.3.1 test matrix complete (73/152/488); consolidated F-01–F-04 classifications, evidence, residual maturity and proposed A3.3.2 interface-boundary review/design. End-to-end interface acceptance remains blocked.
- `W4_13_A3_3_1_INTERIM_INTEGRATION_PROGRESS_2026-12-07.md` — 34 passing real-owner integration tests; 113 focused composition tests and 449 selected regression tests; includes staged fence retry under Router submission/acknowledgement and upstream prefix-ack BACKPRESSURE; A3.3.1 remains IN PROGRESS.
- `W4_13_A3_3_1_STREAM_GENERATION_REPLAY_DISPOSITION_2026-12-07.md` — source-inspected disposition: private stream-generation high-water has no public read-only adapter query; early stale rejection remains a later interface-review gap, while current compensation preserves final state.
- `W4_19_RATIO_NATIVE_STROKE_AND_AI_DESIGN_DECISION_2026-12-07.md` — W4.19 design decision toward plan v0.4: editable StrokeObject, object-centric composition, non-destructive per-stroke/per-layer modifiers, AI semantic + revision-bound raster inspection; proposal only.
- `W4_13_A3_3_1_SEAT_GENERATION_ADAPTER_BOUNDARY_DISPOSITION_2026-12-07.md` — controlled evidence of a SeatRef-generation versus SeatInputStateOwner-instance-generation conflation in SyntheticInputAdapter; replacement/fencing works, but valid new events on a replacement SeatRef are rejected; separate runtime interface review required.
- `W4_13_A3_3_2_INTERFACE_BOUNDARY_DESIGN_2026-12-07.md` — A3.3.2 F-01–F-04 source/API design: separates SeatRef and state-owner identity, specifies typed stream-generation inspection, bounded admission reservations, and head-of-line fence orchestration; design only, implementation not authorized.
- `W4_13_A3_3_3_0_F01_IDENTITY_SCOPE_REVIEW_2026-12-07.md` — F-01 static implementation scope: exact four-runtime/six-test-file allowlist, independent SeatRef/owner-instance identity, additive bindings, compatibility and acceptance matrix; implementation not authorized.
- `W4_13_A3_3_3_1_F01_IDENTITY_IMPLEMENTATION_ACCEPTANCE_2026-12-07.md` — F-01 identity-domain implementation accepted within bounded in-process synthetic Adapter scope; exact 4-runtime/6-test allowlist; 190/155/505 passing tests; residual F-02/F-03/F-04 boundaries.
- `W4_13_A3_3_3_2_F02_STREAM_INSPECTION_SCOPE_REVIEW_2026-12-07.md` — F-02 typed read-only stream-generation inspection static scope; exact 2-runtime/3-test proposed allowlist; terminal END/CANCEL versus resync-fenced retirement distinction; implementation not authorized.
- `W4_13_A3_3_3_3_F02_STREAM_INSPECTION_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md` — F-02 accepted typed read-only stream-generation inspection and exact terminal/fenced retirement evidence; 132 direct / 197 six-file / 162 composition tests passed; F-03 race remains open.
- `W4_13_A3_3_3_4_F03_ATOMIC_ADMISSION_STATIC_SCOPE_REVIEW_2026-12-08.md` — F-03 static review of Seat/Device/Provider/Stream revocation TOCTOU; proposes paired bounded SeatInputStateOwner + InputRouter reservations coordinated through Adapter/Scene commit; exact 3-runtime/4-test allowlist; implementation not authorized.
- `W4_13_A3_3_3_5_F03_ATOMIC_ADMISSION_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md` — F-03 accepted paired SeatInputStateOwner/InputRouter bounded admission reservations and Adapter token lifecycle; exact three-Runtime/four-test allowlist; 166 explicit tests passed.
- `W4_13_A3_3_3_6_F04_FENCE_COORDINATOR_STATIC_SCOPE_REVIEW_2026-12-08.md` — F-04 static review; identifies downstream-before-upstream prefix reclamation and same-DeviceRef sequence-overtake risks; proposes exact 3-runtime/4-test coordinator scope.
- `W4_13_A3_3_3_7_F04_FENCE_COORDINATOR_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md` — F-04 accepted one-head coordinator, Seat pending-fence barrier and Router exact fence reservation; exact 3-runtime/4-test allowlist; 168 direct F-04 + 76 cross-regression = 244 selected tests passed; W4.13 synthetic A3.3 interface matrix accepted.
- `TEST_BOUNDARY_DEVIATION_2026-12-08_F02_FULL_PYTEST.md` — records accidental repository-wide pytest invocation entering prohibited tests/l5; 2377 passed/1 failed; not acceptance evidence; corrective command-boundary actions.
- `W4_19_NATIVE_RESOURCE_PACKAGE_DESIGN_DECISION_2026-12-07.md` — W4.19 v0.6 decision: package design/compatibility versioning separated from per-asset revisions and typed visual parameters; complete desktop/System UI profiles with independently selectable entries; first-class Native Resource Package, direct PackageRef consumption, traditional bootstrap/legacy fallback path, deterministic resolution and atomic version publication; design only.
- `W4_14_A0_AUDIO_ENGINE_STATIC_SCOPE_REVIEW_2026-12-08.md` — W4.14 Audio static review; identifies missing typed streams/formats/clock/buffers/latency/device-loss lifecycle; proposes exact 2-runtime/2-test fake-only implementation allowlist; implementation not authorized.
- `W4_14_A1_AUDIO_ENGINE_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md` — bounded in-process deterministic mock Audio engine/format/clock/buffer/device-loss implementation and selected test acceptance; excludes real devices/drivers.
- `W4_15_A0_COMPOSITOR_DISPLAY_BACKEND_STATIC_SCOPE_REVIEW_2026-12-08.md` — W4.15-A0 靜態盤點 Scene／ShellComposition／DisplayMapping／PresentationSupervisor／CPU Rasterizer／legacy DisplayBroker；確認 compositor owner、frame/buffer lifecycle、backend submission/completion 等整合缺口；提出 A1 靜態契約設計，無 Runtime/test 修改或硬體操作。
- `W4_15_A1_COMPOSITOR_INTEGRATION_CONTRACT_DESIGN_2026-12-08.md` — W4.15-A1 靜態契約設計驗收：owner snapshot binding、transaction/frame/output-buffer lifecycle、LKG、mapping/color、backend completion/recovery；另擴充 AI IDE／Office／創意應用競爭基準；無 Runtime/test 修改。
- `W4_15_A2_COMPOSITOR_IMPLEMENTATION_READINESS_STATIC_REVIEW_2026-12-08.md` — A1 契約對照現有 Scene／Shell／PresentationSupervisor／DisplayMapping／Rasterizer／Color／legacy DisplayBroker owner 的靜態實作可行性審查；確認 integration gaps，判定尚不適合宣稱 A1 compositor integration 已可實作，不提出 Runtime/test allowlist，並建議 A2.1 文件契約修訂。
- `W4_15_A2_1_COMPOSITOR_CONTRACT_RECONCILIATION_2026-12-08.md` — 依 A2 靜態審查修訂 compositor 契約，將第一階段限制為單顯示器同步 CPU 軟體輸出，明確定義 projection join 限制、系統層與資產排除、mapping transform、working color 與 Software Output LKG；提出 A2.2 新一輪實作可行性審查。
- `W4_15_A2_2_COMPOSITOR_IMPLEMENTATION_READINESS_STATIC_REVIEW_2026-12-08.md` — 核對 A2.1 第一階段契約，確認 Shell WindowProjection 順序是 identity sort 而非 z-order、SceneFrame→window→display 座標鏈不完整、owner snapshot recheck 無法保證跨 Owner freshness；不提出 Runtime/test 白名單，建議 A2.3 收斂為單視窗切片或先補齊 Owner 契約。
- `W4_15_A2_3_COMPOSITOR_FIRST_SLICE_SCOPE_CORRECTION_2026-12-08.md` — 將 compositor 第一切片修正為每筆交易恰一個 eligible app window，明確定義 scene extent、scene→window→display→raster 座標／裁切／尺寸政策；確認跨 Owner freshness gate 仍不存在，故不提出 Runtime/test 白名單，A2.4 protocol design 與 A2.5 readiness review 均已另立紀錄，下一步為 A2.6 implementation（待授權）。
- `W4_15_A2_4_CROSS_OWNER_FRESHNESS_PROTOCOL_DESIGN_2026-12-08.md` — 盤點四個 compositor input Owner 的公開 mutation paths，提出共同 gate、鎖順序、Presentation asset callback 兩階段協定與實作驗收矩陣；僅設計，未授權程式實作。
- `W4_15_A2_5_COMPOSITOR_FRESHNESS_IMPLEMENTATION_READINESS_REVIEW_2026-12-08.md` — 重新核對四個 Owner 公開方法，收斂 FIFO Gate API、Presentation reservation/callback、AssetAsyncCoordinator serialization、CompositorDomain/SoftwareCompositor 與精確 Runtime/test 白名單；READY FOR SEPARATELY AUTHORIZED IMPLEMENTATION，未授權修改程式。
- `EXTERNAL_MAINSPACE_ARCHITECTURE_REVIEW_DISPOSITION_2026-12-08.md` — 外部 Mainspace 架構評析的本機核對、誤報排除、可追溯狀態權威方向、文件處置與未排程候選；不改全域 NEXT。
- `W4_15_A2_6_COMPOSITION_FRESHNESS_AND_SOFTWARE_COMPOSITOR_ACCEPTANCE_2026-12-08.md` — W4.15-A2.6 bounded in-process CPU compositor acceptance; exact allowlist, 190 selected tests, Gate/Presentation/AssetAsync lifecycle evidence, limitations and follow-up classification.
- `W4_15_A3_0_MULTI_WINDOW_SYSTEM_SURFACE_STATIC_SCOPE_REVIEW_2026-12-08.md` — W4.15-A3.0 static review of AppInstanceRef/frame identity, visual stack authority, system surface renderability, asset/glyph lifetime and Accessibility/InteractionScene revision binding; no Runtime/test allowlist.
- `W4_15_A3_1_CROSS_DOMAIN_BINDING_CONTRACT_DESIGN_2026-12-08.md` — W4.15-A3.1 accepted documentation-only contract design for exact AppInstance/frame identity, canonical Shell visual catalog, system surfaces, prepared resources and cross-domain CompositionBundle.
- `W4_15_A3_2_CROSS_DOMAIN_COMPOSITION_IMPLEMENTATION_READINESS_REVIEW_2026-12-08.md` — W4.15-A3.2 static implementation-readiness review; confirms AppInstance/frame, Shell visual catalog/order, system surface, asset/glyph lease, CompositionBundle freshness, privacy and aggregate-budget blockers; no Runtime/test allowlist; proposes docs-only A3.3 contract closure.
- `W4_15_A3_3_CROSS_DOMAIN_AUTHORITY_CONTRACT_CLOSURE_2026-12-08.md` — A3.3 accepted documentation-only normative closure for AppInstance/frame identity, visual band/order, system fail-safe, prepared resource lifecycle, CompositionBundle freshness/locks, semantic/privacy binding and aggregate budget; no Runtime/test allowlist.
- `W4_15_A3_4_APP_INSTANCE_FRAME_IDENTITY_STATIC_SCOPE_REVIEW_2026-12-08.md` — A3.4 static review of lifecycle AppInstanceRef production, SceneFrame publication identity, application_id-keyed Presentation/handoff, prepared asset namespace and exact-instance revocation; no Runtime/test allowlist.
- `W4_15_A3_5_SHELL_VISUAL_CATALOG_SYSTEM_VISUAL_AUTHORITY_STATIC_SCOPE_REVIEW_2026-12-08.md` — A3.5 static review of Shell visual catalog/order authority, InteractionScene projection, SystemRail/Tray/recovery/security models and app fallback geometry; no Runtime/test allowlist.
- `W4_15_A3_6_FRAME_BOUND_ASSET_GLYPH_RESOURCE_READINESS_STATIC_REVIEW_2026-12-08.md` — A3.6 static review of raster asset namespace/leases, immutable copies, glyph/shaper binding, provider lifecycle and aggregate resource admission; confirms A3.4 frame identity prerequisite; no Runtime/test allowlist; proposes A3.7 frame publication authority design.
- `W4_15_A3_7_APP_INSTANCE_FRAME_PUBLICATION_AUTHORITY_DESIGN_2026-12-08.md` — A3.7 accepted documentation-only root-cause/minimal-cycle design for lifecycle-issued frame capability, canonical per-instance publication authority, coordinate-space snapshot and acyclic consumer direction; no Runtime/test allowlist; proposes A3.8 static readiness review.
- `W4_15_A3_8_FRAME_PUBLICATION_AUTHORITY_IMPLEMENTATION_READINESS_STATIC_REVIEW_2026-12-08.md` — A3.8 static readiness review; A3.7 lifecycle/Gate implementation NOT READY due to missing GraphApplicationSupervisor Gate/capability integration and undefined mandatory revocation behavior under finite Gate BUSY; no Runtime/test allowlist; proposes A3.9 docs-only protocol closure.
- `W4_15_A3_9_NEUTRAL_OWNER_MUTATION_GATE_PROTOCOL_CLOSURE_2026-12-08.md` — A3.9 docs-only closure: neutral OwnerMutationGate, bounded ordinary/mandatory admission lanes, lifecycle revocation table, shutdown and reference-retirement rules; no Runtime/test allowlist.
`W4_15_A3_10_FRAME_PUBLICATION_AUTHORITY_IMPLEMENTATION_READINESS_REVIEW_2026-12-08.md` — A3.10 source-based static readiness review; confirms neutral Gate/lifecycle capability/close_all/compositor critical-section blockers; no Runtime/test allowlist.
`W4_15_A3_11_NEUTRAL_OWNER_MUTATION_GATE_STANDALONE_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md` — A3.11 standalone neutral Gate implementation; ordinary/mandatory lanes, duplicate-intent coalescing, draining/closed lifecycle and compatibility re-export; 26 selected tests.
`W4_15_A3_12_SOFTWARE_COMPOSITOR_GATE_CRITICAL_SECTION_READINESS_REVIEW_2026-12-08.md` — A3.12 static review; identifies Shell policy revision visibility, one-candidate reservation, final owner-vector revalidation and aggregate LKG/candidate memory blockers; NOT READY, no Runtime/test allowlist.
- `W4_15_A3_12_1_SHORT_GATE_COMPOSITOR_TRANSACTION_CONTRACT_DESIGN_2026-12-08.md` — A3.12.1 docs-only short-gate compositor transaction contract design; capture/reserve, work outside Gate and final revalidate/publish; no Runtime/test change.
- `W4_15_A3_12_2_SHORT_GATE_COMPOSITOR_IMPLEMENTATION_READINESS_STATIC_REVIEW_2026-12-08.md` — A3.12.2 static readiness review; implementation NOT READY pending docs-only A3.12.3 contract correction; no Runtime/test allowlist.
- `W5_0_UNIFIED_AI_PROJECT_REFERENCE_REVIEW_2026-12-08.md` — R-AI-001 詳細來源審查；所有參考來源的統一發現入口由 docs/MAINSPACE_REFERENCE_CATALOG.md 維護。
- `W4_15_A3_12_3_SHORT_GATE_COMPOSITOR_CONTRACT_CORRECTION_2026-12-08.md` — Short-Gate lock-order、Shell/Presentation freshness、OutputLease、aggregate profile 與 trusted failsafe 契約修正。
- `W4_15_A3_12_4_SHORT_GATE_COMPOSITOR_READINESS_STATIC_REVIEW_2026-12-08.md` — Corrected short-Gate contract source/readiness review；implementation NOT READY。
- `W4_15_A3_12_5_SHELL_CRITICAL_SURFACE_AUTHORITY_CONTRACT_DESIGN_2026-12-08.md` — Shell critical manifest、trusted failsafe、LKG invalidation 的 docs-only authority design。
- `W4_15_A3_12_6_AGGREGATE_COMPOSITOR_RESOURCE_PROFILE_INVENTORY_2026-12-08.md` — Aggregate allocation/lifetime inventory 與平台量測計畫。
- `W4_15_A3_12_7_SHORT_GATE_END_TO_END_READINESS_STATIC_REVIEW_2026-12-08.md` — Short-Gate end-to-end readiness static review；依賴阻礙與最小 cut。
- `W4_15_A3_12_8_SHORT_GATE_DEPENDENCY_CUT_AND_E0_PROBE_DESIGN_2026-12-08.md` — Acyclic prerequisite order、E0 measurement-only Probe 與 Demo boundary。
- `W4_15_A3_12_9_PREREQUISITE_API_SOURCE_SCOPE_REVIEW_2026-12-08.md` — Shell/Presentation/frame/snapshot source seam review 與精確分階段 allowlist。
- `W4_15_A3_12_10_SHELL_VISUAL_CATALOG_CRITICAL_MANIFEST_API_CONTRACT_2026-12-08.md` — Shell-owned canonical visual catalog、critical manifest/failsafe projection 與 InteractionScene input-only authority。
- `W4_15_A3_12_11_SHELL_VISUAL_CATALOG_SOURCE_READINESS_REVIEW_2026-12-08.md` — Source review；缺少 neutral visual types、production assembly root、Gate injection 與 atomic Shell publication。
- `W4_15_A3_12_12_NEUTRAL_VISUAL_CONTRACT_ASSEMBLY_LIFECYCLE_DESIGN_2026-12-08.md` — Neutral visual contracts、assembly lifecycle、exact Gate injection 與 atomic Shell publication design。
- `W4_15_A3_12_13_VISUAL_SURFACE_RUNTIME_SCHEMA_READINESS_REVIEW_2026-12-08.md` — Neutral visual schema readiness；精確一模組／一測試檔 allowlist。
- `W4_15_A3_12_14_VISUAL_SURFACE_RUNTIME_CONTRACT_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md` — Neutral visual contract module implementation；27 focused tests passed。
- `W4_15_A3_12_15_VISUAL_SURFACE_RUNTIME_CONTRACT_FOCUSED_REVIEW_2026-12-08.md` — Accepted source/API review of neutral visual contract module at bounded data-contract maturity。
- `W4_15_A3_12_16_ASSEMBLY_OWNER_GATE_INJECTION_READINESS_REVIEW_2026-12-08.md` — accepted static review; Graph/InteractionScene Gate integration not ready due callback/wait phases and nested non-reentrant mutations.
- `W4_15_A3_12_17_GRAPH_APPLICATION_LIFECYCLE_GATE_PHASE_CONTRACT_2026-12-08.md` — accepted docs-only Graph lifecycle phase contract; Gate protects transitions, never app callbacks/waits.
- `W4_15_A3_12_18_GRAPH_FRAME_PUBLICATION_GATE_READINESS_REVIEW_2026-12-08.md` — accepted static review; FramePublicationAuthority/capability API absent, so Graph Gate implementation is not ready.
- `W4_15_A3_12_19_NEUTRAL_APP_INSTANCE_FRAME_SOURCE_CAPABILITY_GATE_PROTOCOL_SCHEMA_2026-12-08.md` — 中立 AppInstance frame-source capability identity/state/revision、Gate mandatory protocol v2、Graph lifecycle phases 與 FramePublicationAuthority consumer oracle 的文件規格及跨契約調和。
- `W4_15_A3_12_20_GRAPH_CAPABILITY_GATE_SCHEMA_SOURCE_READINESS_REVIEW_2026-12-08.md` — Graph/Gate schema 對照實際 source；確認 AppInstanceRef 重建、Gate injection、operation token、close_all barrier 與 INVOKE completion coalescing 缺口，implementation NOT READY，未核發 allowlist。
- `W4_15_A3_12_21_BOUNDED_INVOKE_COMPLETION_RECEIPT_MANDATORY_DRAIN_PROTOCOL_2026-12-08.md` — 每次 INVOKE 的 admission/completion receipt、有界單一 per-instance inbox、mandatory coalesced drain、execute=False retry、exact-once inflight accounting 與 STOP/close_all 競態規格。
- `W4_15_A3_12_22_GRAPH_LIFECYCLE_DRAIN_STOP_CLOSE_ALL_STATE_MACHINE_RECONCILIATION_2026-12-08.md` — ACCEPTED documentation-only; Runtime NOT READY.
- `W4_15_A3_12_23_GRAPH_RECEIPT_OPERATION_TOKEN_AGGREGATE_PROFILE_SOURCE_READINESS_REVIEW_2026-12-08.md` — ACCEPTED source-readiness review; Runtime NOT READY.
- `W4_15_A3_12_24_NEUTRAL_GRAPH_LIFECYCLE_RECEIPT_OPERATION_TOKEN_RESOURCE_CANCELLATION_SCHEMA_2026-12-08.md` — schema acceptance; documentation-only, Runtime NOT READY.
- `W4_15_A3_12_25_GRAPH_LIFECYCLE_RESOURCE_PROFILE_CALLBACK_TERMINATION_MEASUREMENT_PLAN_2026-12-08.md` — documentation-only evidence plan; no measurements; Graph Runtime NOT READY.
- `W4_15_A3_12_26_GRAPH_LIFECYCLE_MEASUREMENT_PROBE_CALLBACK_OBSERVATION_SOURCE_READINESS_REVIEW_2026-12-08.md` — ACCEPTED source review; probe NOT READY; no safe generic close-observation seam or isolated target.
- `W4_15_A3_12_27_GRAPH_LIFECYCLE_CALLBACK_OBSERVATION_GATE_MEASUREMENT_ADAPTER_CONTRACT_DESIGN_2026-12-08.md` — ACCEPTED documentation/design only; no Runtime/probe implementation; Graph measurement probe remains NOT READY.
- `W4_15_A3_12_28_CALLBACK_OBSERVATION_CONTRACT_GRAPH_CALLSITE_SOURCE_READINESS_REVIEW_2026-12-08.md` — ACCEPTED source review; call sites are outside Condition, but arbitrary observer injection rejected; no implementation allowlist.
- `W4_15_A3_12_29_GRAPH_CALLBACK_OBSERVATION_BOUNDED_BUFFER_LOSS_ACCOUNTING_DESIGN_2026-12-08.md` — ACCEPTED design only; atomic loss-accounting provider and implementation remain NOT READY.
- `W4_15_A3_12_30_CALLBACK_OBSERVATION_ATOMIC_LOSS_PRIMITIVE_TARGET_COMPATIBILITY_REVIEW_2026-12-08.md` — ACCEPTED target/source review; optional native extension direction identified; no implementation allowlist.
- `W4_15_A3_12_31_OPTIONAL_NATIVE_PROBE_EXTENSION_BUILD_ABI_BOUNDARY_DESIGN_2026-12-08.md` — W4.15-A3.12.31 optional native probe extension build/ABI boundary design acceptance.
- `W4_15_A3_12_32_OPTIONAL_NATIVE_PROBE_API_BUILD_SURFACE_SOURCE_READINESS_REVIEW_2026-12-08.md` — W4.15-A3.12.32 source/build-surface readiness review acceptance.
- `W4_15_A3_12_33_PURE_PYTHON_OPTIONAL_NATIVE_PROBE_ADAPTER_AVAILABILITY_QUIESCENCE_CONTRACT_2026-12-08.md` — W4.15-A3.12.33 adapter availability/quiescence design acceptance.
- `W4_15_A3_12_34_PROBE_PRODUCER_ADMISSION_GRAPH_SHUTDOWN_SOURCE_READINESS_REVIEW_2026-12-08.md` — W4.15-A3.12.34 source-readiness review acceptance.
- `W4_15_A3_12_35_GRAPH_CALLBACK_TERMINAL_PROBE_QUIESCENCE_PROOF_SCHEMA_RECONCILIATION_2026-12-08.md` — A3.12.35 統一 Graph callback-terminal / Probe quiescence proof；接受 Graph receipts 作 callback 終止權威，Probe 只保留狹義 observer-call lifetime guard；docs-only。
- `W4_15_A3_12_36_GRAPH_CALLBACK_TERMINAL_PROOF_SOURCE_API_CONSISTENCY_REVIEW_2026-12-08.md` — A3.12.36 Graph/Gate/Probe source/API readiness review；確認兩個 close join race、缺失 lifecycle receipts、canonical AppInstanceRef 與 Gate Protocol mismatch；static review only。
- `W4_15_A3_12_37_NEUTRAL_GRAPH_LIFECYCLE_SCHEMA_SOURCE_CONTRACT_RECONCILIATION_2026-12-09.md` — A3.12.37 neutral Graph lifecycle schema/source contract reconciliation; freezes sequence scopes, canonical identity, terminal receipts, factory-validation cleanup and profile binding; documentation-only.
- `W4_15_A3_12_38_GRAPH_RESOURCE_PROFILE_CALLBACK_TERMINATION_PREREQUISITES_2026-12-09.md` — A3.12.38 isolated measurement target, callback termination, factory rollback and resource handoff prerequisites; documentation-only.
- `W4_15_A3_12_39_OWNER_MUTATION_GATE_PROTOCOL_V2_SOURCE_API_READINESS_REVIEW_2026-12-09.md` — A3.12.39 Gate Protocol v2 source/API review; confirms missing Protocol declaration and mandatory-waiter close-quiescence race.
- `W4_15_A3_12_40_OWNER_MUTATION_GATE_MANDATORY_WAITER_CLOSE_QUIESCENCE_CONTRACT_2026-12-09.md` — A3.12.40 Gate mandatory waiter/context lifetime, close linearization, Graph receipt separation and deterministic test contract.
- `W4_15_A3_12_41_OWNER_MUTATION_GATE_V2_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md` — A3.12.41 neutral Gate Protocol v2 implementation acceptance; 26 focused tests passed; Graph/Frame integration excluded.
- `W4_15_A3_12_42_OWNER_MUTATION_GATE_V2_GRAPH_INTEGRATION_READINESS_REVIEW_2026-12-09.md` — A3.12.42 Gate v2 independent source/API review and Graph lifecycle integration boundary; 43 focused tests passed; Graph remains NOT READY.
- `W4_15_A3_12_43_DISPOSABLE_E0_TARGET_AVAILABILITY_REVIEW_2026-12-09.md` — A3.12.43 disposable E0 target availability/no-op control-plane static review; target NOT READY; no provisioning or workload.
- `W4_15_A3_12_44_DISPOSABLE_E0_TARGET_PROVISIONING_PROPOSAL_2026-12-09.md` — A3.12.44 E0 provider comparison and explicit authorization boundary; conditional EC2 Taipei proposal; no provisioning.
- `W7_10_D0_LOCAL_DEMO_FIRST_EXECUTION_REBASELINE_2026-12-09.md` — W7.10 Demo-first scope/dependency rebaseline; local-only trusted bundled apps, no cloud prerequisite.
- `W7_10_D1_LOCAL_DEMO_APP_WORKSPACE_SOURCE_READINESS_2026-12-09.md` — W7.10-D1 source/API review; confirms Graph lifecycle, FsService, UI and checkpoint gaps; exact D1.2/D1.3 allowlists.
- `W7_10_D1_2_DEMO_APP_DESCRIPTOR_CONTRACT_IMPLEMENTATION_2026-12-09.md` — D1.2 neutral bundled-app descriptor/capability/workspace-ref/checkpoint-envelope implementation; 20 focused tests.
- `W7_10_D1_3_DEMO_WORKSPACE_OWNER_IMPLEMENTATION_2026-12-09.md` — D1.3 bounded dirfd/no-follow DemoWorkspace owner; 36 combined contract/workspace tests passed.
- `W7_10_D2_0_LOCAL_DEMO_COMPOSITION_HTTP_SOURCE_READINESS_2026-12-09.md` — D2 source/API review; identifies per-request Supervisor reconstruction and missing host/UI integration; exact D2.1/D2.2 allowlists.
- `W7_10_D2_1_MAINSPACE_DEMO_HOST_COMPOSITION_IMPLEMENTATION_2026-12-09.md` — D2.1 long-lived host, owner thread affinity, startup unwind/shutdown ordering; 52 combined focused tests passed.
- `W7_10_D2_2_0_GRAPH_PRODUCTION_IMPORTER_INVENTORY_RECONCILIATION_2026-12-09.md` — D2.2.0 explicit W1.13-B1 production Graph importer inventory update for MainspaceDemoHost.
- `W7_10_D2_2_LOCALHOST_HTTP_ADAPTER_IMPLEMENTATION_2026-12-09.md` — D2.2 loopback-only, single-threaded HTTP adapter, CSRF/Host/Origin/body bounds and workspace UI; 77 selected tests.
- `W7_10_D3_0_BUNDLED_APP_REGISTRATION_SOURCE_READINESS_2026-12-09.md` — D3 source review of Engineering Calculator, CAS/Registry/Graph factory and capability gaps; exact D3.1/D3.2 split.
- `W7_10_D3_1_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen exact D3.1 source/test allowlist for descriptor v2 and persistent Graph Calculator registration.
- `W7_10_D3_1_PERSISTENT_GRAPH_CALCULATOR_BUNDLE_ACCEPTANCE_2026-12-09.md` — D3.1 schema v2, persistent Graph Calculator bundle, CAS/Registry identity, app context/capability view and UI; 94 selected tests.
- `W7_10_D3_2_TEXT_EDITOR_FILE_MANAGER_ACCEPTANCE_2026-12-09.md` — D3.2 Text Editor/File Manager, capability separation and shared user workspace; 100 combined selected tests.
- `W7_10_D4_CHECKPOINT_AUTOSAVE_ACCEPTANCE_2026-12-09.md` — bounded local checkpoint publication, workspace content manifest, 30-minute autosave and recovery status; 120 combined selected tests.
- `W7_10_D5_LOCAL_DEMO_INTEGRATION_ACCEPTANCE_2026-12-09.md` — real local launch, three Graph apps, checkpoint, clean shutdown/restart and Workspace persistence; D0–D5 Demo accepted.
- `W7_10_D5_1_IDENTITY_ACCOUNT_CREDENTIAL_AND_SETTINGS_GAP_AUDIT_2026-12-09.md` — source-backed account/login/API-key/settings gap audit; D6 required before end-user Demo completion.
- `W7_10_D6_0_LOCAL_ACCOUNT_AUTHENTICATION_AND_SECRETSTORE_ARCHITECTURE_REVIEW_2026-12-09.md` — D6 architecture/source-readiness review; D6.1 is the sole next implementation candidate.
- `W7_10_D6_1_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen exact D6.1 implementation scope before runtime changes.
- `W7_10_D6_1_LOCAL_ACCOUNT_PROFILE_AND_AUTH_SESSION_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md` — D6.1 local account/profile/pair and revocable session owner acceptance; 29 selected tests.
- `W7_10_D6_CROSS_CUTTING_DEMO_READINESS_GAP_AUDIT_2026-12-09.md` — cross-cutting end-user Demo gap register, phase ownership and post-Demo limitations.
- `W7_10_D6_2_HTTP_AUTH_AND_PROFILE_BINDING_SOURCE_READINESS_2026-12-09.md` — D6.2 route inventory, cookie/CSRF boundary, profile owner mapping and legacy-data handling review.
- `W7_10_D6_2_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen exact D6.2 source/test allowlist before runtime changes.
- `W7_10_D6_2_HTTP_AUTH_AND_PROFILE_BINDING_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md` — D6.2 locked HTTP auth, route/CSRF enforcement, profile-owned Workspace/Graph/checkpoint binding; 88 selected tests and real loopback smoke.
- `W7_10_D6_3_PROVIDER_SECRETSTORE_SOURCE_READINESS_2026-12-09.md` — D6.3 Mainspace/Unified-AI provider source audit, Linux Secret Service availability and OS-backend decision.
- `W7_10_D6_3_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.3 file/route/test allowlist and live-keyring mutation boundary.
- `W7_10_D6_3_PROVIDER_SECRETSTORE_IMPLEMENTATION_PROGRESS_2026-12-09.md` — D6.3 explicit OS-backend SecretStore, profile-scoped provider metadata and write-only HTTP credential routes; 102 selected tests, live vault round-trip pending authorization.
- `W7_10_D6_4_ONBOARDING_SETTINGS_UI_SOURCE_READINESS_2026-12-09.md` — D6.4 source review and exact UI-only implementation scope.
- `W7_10_D6_4_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.4 file/behavior allowlist.
- `W7_10_D6_4_ONBOARDING_SETTINGS_UI_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md` — D6.4 onboarding/login/logout and Settings UI bounded slice acceptance; 104 selected tests; browser E2E remains D6.5.
- `W7_10_D6_5_RECOVERY_LEGACY_BROWSER_SOURCE_READINESS_2026-12-09.md` — D6.5 source audit and split into recovery, copy-only legacy import and browser E2E slices.
- `W7_10_D6_5_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — D6.5.0 docs-only allowlist; future runtime slices require separate allowlists.
- `W7_10_D6_5_0_RECOVERY_LEGACY_CONTRACT_REVIEW_2026-12-09.md` — D6.5.0 accepted docs-only recovery and legacy import contract review, including owner/atomicity/limits and future slice gates.
- `W7_10_D6_5_1_RECOVERY_OWNER_SOURCE_READINESS_2026-12-09.md` — D6.5.1 exact account-store/session/HTTP/UI source review and recovery implementation scope.
- `W7_10_D6_5_1_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.5.1 recovery owner/routes/UI/test allowlist.
- `W7_10_D6_5_1_RECOVERY_OWNER_IMPLEMENTATION_PROGRESS_2026-12-09.md` — D6.5.1 recovery implementation and exact remaining acceptance gaps.
- `W7_10_DEMO_RELEASE_BASELINE_DEFINITION_2026-12-09.md` — W7.10 Demo A/B/C release baseline decision; documentation-only, no release acceptance.
- `W7_10_DEMO_CROSS_CUTTING_RELEASE_GAP_MATRIX_2026-12-09.md` — 22 source-backed cross-cutting Demo release gaps, track classification, evidence maturity and closure conditions.
- `W7_10_DEMO_A_ACCEPTANCE_RUNBOOK_PREPARED_2026-12-09.md` — Demo A clean-state manual acceptance runbook prepared from D0–D6 evidence; not executed, no release accepted.
- `W7_10_D6_5_1_INSTANCE_LOCK_SOURCE_REVIEW_2026-12-09.md` — D6.5.1 confirmed multi-process ownership gap and selected installation-wide exclusive instance-lock design; no runtime acceptance.
- `W7_10_D6_5_1_RECOVERY_HTTP_AND_INSTANCE_LOCK_ACCEPTANCE_2026-12-09.md` — D6.5.1 bounded acceptance: recovery HTTP/failure-injection matrix executed, instance lock + shutdown coordinator implemented and Linux-verified (83 selected tests, real-CLI smoke); Windows/macOS execution and browser E2E remain open.
- `W7_10_D6_5_2_LEGACY_IMPORT_SOURCE_READINESS_2026-12-09.md` — D6.5.2 exact bootstrap/DemoWorkspace source review and design decisions for copy-only legacy import.
- `W7_10_D6_5_2_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.5.2 legacy import implementation allowlist.
- `W7_10_D6_5_2_LEGACY_IMPORT_ACCEPTANCE_2026-12-09.md` — D6.5.2 bounded acceptance: legacy import owner/routes/UI with limit, fault, idempotency and cancel matrix executed.
- `W7_10_D6_5_3_BROWSER_E2E_ACCEPTANCE_2026-12-09.md` — D6.5.3 bounded acceptance: automated headless-Chromium browser E2E (20 steps) executed; harness findings and limitations recorded.
- `W7_10_DEMO_A_ACCEPTANCE_2026-12-09.md` — Demo A bounded acceptance (A1-A8 gate mapping, automated evidence maturity, killed-process runtime.lock limitation disclosed).
- `W7_10_D6_6_DEMO_B_PREREQUISITE_SOURCE_READINESS_2026-12-09.md` — D6.6 exact provider/consent source review and fake-first design decisions.
- `W7_10_D6_6_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.6 credential-enablement/consent/invocation allowlist (no external calls).
- `W7_10_D6_6_DEMO_B_PREREQUISITE_ACCEPTANCE_2026-12-09.md` — D6.6 bounded acceptance: verified-backend credential enablement, durable consent receipts, consent-gated fake-first invocation (148 tests, E2E 23 steps).
- `W7_10_D6_7_LIVE_TRANSPORT_SOURCE_READINESS_2026-12-09.md` — D6.7 live transport source review and safety-rail design (stub-verified, no external contact).
- `W7_10_D6_7_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.7 live-transport allowlist (loopback stub tests only, no real calls).
- `W7_10_D6_7_LIVE_TRANSPORT_ACCEPTANCE_2026-12-09.md` — D6.7 bounded acceptance: live transport code stub-verified behind consent+credential gates (161 tests, E2E 23 steps); first real call remains gated on user credential/authorization.
- `W7_10_D6_7_FIRST_REAL_CALL_2026-12-09.md` — first authorized real Google invocation verified (model default corrected from shut-down gemini-1.5-flash to gemini-3.5-flash-lite).
- `W7_10_D6_8_WRITE_BACK_SOURCE_READINESS_2026-12-09.md` — D6.8 proposal write-back source review and single-use proposal design.
- `W7_10_D6_8_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.8 write-back allowlist.
- `W7_10_D6_8_WRITE_BACK_ACCEPTANCE_2026-12-09.md` — D6.8 bounded acceptance: consent-re-authorized single-use proposal write-back via DemoWorkspace.
- `W7_10_DEMO_B_COMPARATIVE_VALIDATION_2026-12-09.md` — comparative protocol + measured native arm; IDE/VM arms blocked (gate not passed).
- `W7_10_DEMO_C_RELEASE_AUDIT_2026-12-09.md` — bounded release audit: licenses/secrets/history clean, a11y subset, localization/installer remain open.
- `W7_10_D6_9_UI_COMPLETION_SOURCE_READINESS_2026-12-09.md` — D6.9 localization/accessibility/installer source review.
- `W7_10_D6_9_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.9 UI-completion allowlist.
- `W7_10_D6_9_UI_COMPLETION_ACCEPTANCE_2026-12-09.md` — D6.9 bounded acceptance: zh/en toggle, accessibility hardening, prefix installer smoke-verified.
- `W7_10_D6_10_SPATIAL_SHELL_SOURCE_READINESS_2026-12-09.md` — D6.10 spatial shell source review (rail/canvas/capsules/conversation/start folder).
- `W7_10_D6_10_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.10 spatial-shell allowlist.
- `W7_10_D6_10_SPATIAL_SHELL_ACCEPTANCE_2026-12-09.md` — D6.10 bounded acceptance: spatial shell browser-verified (drag/minimize/refocus, start folder, conversation dock, write-back flow).
- `W7_10_D6_11_DEFAULT_UI_PATHS_SOURCE_READINESS_2026-12-09.md` — D6.11 dual-path (Traditional Bootstrap + Native Resource Package) source review.
- `W7_10_D6_11_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.11 dual-path allowlist.
- `W7_10_D6_11_DEFAULT_UI_PATHS_ACCEPTANCE_2026-12-09.md` — D6.11 bounded acceptance: both default UI paths verified complete, placeholder UI eliminated, default package shipped in ui-package/.
- `W7_10_D6_12_UI_PACKAGE_SPEC_COMPLETION_SOURCE_READINESS_2026-12-09.md` — D6.12 gap audit against W4.19 sections 7.1-7.4 minimum package structure.
- `W7_10_D6_12_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.12 package-completion allowlist.
- `W7_10_D6_12_UI_PACKAGE_SPEC_COMPLETION_ACCEPTANCE_2026-12-09.md` — D6.12 bounded acceptance: completed manifest/index/profiles/trust, required-entry verification, lazy optional entries (181 tests, E2E 28 steps).
- `W7_10_D6_13_VISUAL_SYSTEM_SOURCE_READINESS_2026-12-09.md` — D6.13 gap audit against W4.19 sections 7.1-7.4 and visual-system design decisions.
- `W7_10_D6_13_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.13 visual-system allowlist.
- `W7_10_D6_13_VISUAL_SYSTEM_ACCEPTANCE_2026-12-09.md` — D6.13 bounded acceptance: token-driven CSS, working profiles, icon/pointer entries, completed package schema (182 tests, E2E 29 steps).
- `W7_10_D6_14_SPATIAL_CANVAS_REDRAW_SOURCE_READINESS_2026-12-09.md` — D6.14 sketch-based redraw readiness (superseded by D6.15 MD-faithful correction).
- `W7_10_D6_14_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.14 allowlist (superseded scope; see D6.15).
- `W7_10_D6_15_SPATIAL_CANVAS_MD_REDRAW_SOURCE_READINESS_2026-12-09.md` — D6.15 MD-faithful redraw gap audit against the spatial desktop contract.
- `W7_10_D6_15_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D6.15 redraw allowlist.
- `W7_10_D6_15_SPATIAL_CANVAS_MD_REDRAW_ACCEPTANCE_2026-12-09.md` — D6.15 bounded acceptance: bottom rail, woven axes with depth semantics, start folder slot + handoff, timeline, tray, context dock (182 tests, E2E 32 steps).
- `W7_10_D3_2_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D3.2 Text Editor and File Manager exact runtime/example/test allowlist.
- `W7_10_D4_IMPLEMENTATION_ALLOWLIST_2026-12-09.md` — frozen D4 checkpoint schema v2, workspace manifest and serialized autosave allowlist.

## 索引補登（2026-12-09）

以下 71 筆紀錄先前未列在本索引；標題直接取自各檔案的第一個標題行，未新增任何未經核對的結論。

- `B2_A0_PURE_REGRESSION_2026-12-06.md` — B2-A0 Pure / In-Memory Regression — 2026-12-06
- `B3_4_A3_2_REVERSIBLE_QUARANTINE_TRANSFER_2026-12-06.md` — B3.4-A3.2 — Reversible In-Memory Quarantine Transfer
- `B3_4_A3_3_REFERENCE_AWARE_GC_HANDOFF_2026-12-06.md` — B3.4-A3.3 — Reference-Aware Quarantine GC Handoff
- `B3_5_A1_TYPED_DECISION_EVENT_PORTS_2026-12-06.md` — B3.5-A1 — Typed Decision/Event Ports and Append Semantics
- `B3_5_A2_1_CHILD_DECISION_SINK_MIGRATION_2026-12-06.md` — B3.5-A2.1 — Child DecisionSink Migration
- `B3_5_A2_2_1_OPERATION_EVIDENCE_EXPORT_PINNING_2026-12-06.md` — B3.5-A2.2.1 — Operation Evidence Export and Pinning Contract
- `B3_5_A2_2_2_PRE_EFFECT_EVIDENCE_BACKPRESSURE_2026-12-06.md` — B3.5-A2.2.2 — Pre-Effect Evidence Capacity and Backpressure
- `B3_6_A1_RES_MGR_COMPATIBILITY_BASELINE_2026-12-06.md` — B3.6-A1 — ResMgr Compatibility Baseline Fixtures
- `B3_6_A2_DECISION_QUERY_SERVICE_EXTRACTION_2026-12-06.md` — B3.6-A2 — Decision Query Service Extraction
- `B3_6_A3_1_KEYROTATION_COMPATIBILITY_BASELINE_2026-12-06.md` — B3.6-A3.1 — KeyRotation Compatibility Baseline
- `B3_6_A3_2_KEYROTATION_ADMISSION_RETENTION_COORDINATOR_2026-12-06.md` — W1.13-B3.6-A3.2 — KeyRotation admission, retention and coordinator
- `B3_6_A4_1_MIGRATION_COMPATIBILITY_BASELINE_2026-12-06.md` — W1.13-B3.6-A4.1 — Migration compatibility baseline
- `B3_6_A4_2_MIGRATION_CAPACITY_AND_CALLBACK_SNAPSHOT_CONTRACT_2026-12-06.md` — W1.13-B3.6-A4.2 — Migration capacity and callback snapshot contract
- `B3_6_A4_3_MIGRATION_BOUNDED_ADMISSION_AND_SNAPSHOT_2026-12-06.md` — W1.13-B3.6-A4.3 — Migration bounded admission, payload lifecycle and detached callback actions
- `B3_6_A4_4_MIGRATION_COORDINATOR_EXTRACTION_2026-12-06.md` — W1.13-B3.6-A4.4 — ResMgrMigrationCoordinator extraction
- `B3_6_A5_1_QUARANTINE_COMPATIBILITY_BASELINE_2026-12-06.md` — W1.13-B3.6-A5.1 — Quarantine compatibility baseline
- `B3_6_A5_2_QUARANTINE_CAPACITY_RETENTION_CONTRACT_2026-12-06.md` — W1.13-B3.6-A5.2 — Quarantine capacity and retention contract
- `B3_6_A5_3_QUARANTINE_BOUNDED_ADMISSION_RETENTION_2026-12-06.md` — W1.13-B3.6-A5.3 — Bounded Quarantine admission and retention
- `B3_6_A5_4_QUARANTINE_COORDINATOR_EXTRACTION_2026-12-06.md` — W1.13-B3.6-A5.4 — ResMgrQuarantineCoordinator extraction
- `B3_6_A5_5_QUARANTINE_FINAL_REVIEW_AND_B3_6_CLOSURE_2026-12-06.md` — W1.13-B3.6-A5.5 — Quarantine final compatibility review and B3.6 closure
- `ENGINEERING_REORGANIZATION_2026-12-05.md` — Engineering Reorganization Record — 2026-12-05
- `PRESENTATION_P6B_2_BOUNDED_ASSET_DECODER_CONTRACT_2026-12-06.md` — W4.9-P6b.2 — Bounded asset decoder contract
- `PRESENTATION_P6B_3_1_ASYNC_ASSET_COORDINATOR_2026-12-06.md` — W4.9-P6b.3.1 — Deterministic asynchronous asset coordinator
- `PRESENTATION_P6B_4_TEXT_SHAPING_CONTRACT_2026-12-06.md` — W4.9-P6b.4 — Bounded text/font shaping contract
- `PRESENTATION_P6B_5_COLOR_MANAGEMENT_INTERFACE_2026-12-06.md` — W4.9-P6b.5 — Color management interface and CPU reference
- `PRESENTATION_P6B_6_1_ASSET_COLOR_PREPARATION_2026-12-06.md` — W4.9-P6b.6.1 — Exact asset resolution and async color preparation
- `PRESENTATION_P6B_6_2_LINEAR_SRGB_RASTERIZER_2026-12-06.md` — Presentation P6b.6.2 — Linear-sRGB PixelSurface / Image Blit / Blend
- `PRESENTATION_P6B_6_3_TEXT_GLYPH_MASKS_2026-12-06.md` — Presentation P6b.6.3 — Text, semantics and bounded glyph masks
- `PRESENTATION_P6B_6_4_FRAME_RESOURCE_LEASE_HANDOFF_2026-12-06.md` — Presentation P6b.6.4 — Frame/resource lease handoff
- `PRESENTATION_P6B_6_5_BOUNDED_INTEGRATION_ACCEPTANCE_2026-12-06.md` — Presentation P6b.6.5 — Bounded integration acceptance
- `PRESENTATION_SUPERVISOR_P2_2026-12-05.md` — Presentation Supervisor P2 — Frame Continuity Model
- `RESOURCE_PRIORITY_ARBITER_P1_2026-12-05.md` — Resource Priority Arbiter — P1 Software Reference
- `TEST_BOUNDARY_DEVIATION_2026-12-06_B3_6_A2.md` — Test Boundary Deviation — B3.6-A2 Decision Query Extraction
- `W1_11_RES_MGR_LOCK_SLICE_2026-12-05.md` — W1.11 Progress Record — ResMgr Migration Lock Slicing
- `W1_12_ABI_GOLDEN_COMPATIBILITY_2026-12-05.md` — W1.12 — B2 ABI Golden Compatibility K01–K05
- `W1_13_B0_DISPOSABLE_VM_ACCEPTANCE_STANDARD_2026-12-05.md` — W1.13-B0 — Disposable VM Acceptance Standard
- `W1_13_B0_DISPOSABLE_VM_EXECUTION_2026-12-05.md` — W1.13-B0 — Disposable VM Execution and Acceptance
- `W1_13_B0_ENTRYPOINT_PREFLIGHT_2026-12-05.md` — W1.13-B0 — Entrypoint / CLI / UI Preflight
- `W1_13_B1_CONTRACT_SLICE_ACCEPTANCE_STANDARD_2026-12-05.md` — W1.13-B1 Graph Contract Slice — Acceptance Standard
- `W1_13_B1_F2_CATALOG_LEASE_ACCEPTANCE_STANDARD_2026-12-05.md` — W1.13-B1 F2 — Catalog Publication Lease Handoff Acceptance Standard
- `W1_13_B1_F2_DISPOSABLE_INTEGRATION_MATRIX_2026-12-06.md` — W1.13-B1-F2 — Disposable-Target Integration Execution Matrix
- `W1_13_B1_F2_DISPOSABLE_VM_EXECUTION_2026-12-06.md` — W1.13-B1-F2 — Disposable VM Integration Execution
- `W1_13_B1_F2_PURE_CONTRACT_SLICE_2026-12-05.md` — W1.13-B1 F2 — Pure Lease Handoff Contract Slice
- `W1_13_B1_F2_STATIC_API_CALLSITE_REVIEW_2026-12-06.md` — W1.13-B1-F2 — Static API and Publication-Handle Call-Site Review
- `W1_13_B1_F3_BOUNDED_ARTIFACT_ACCEPTANCE_STANDARD_2026-12-05.md` — W1.13-B1 F3 — Bounded Artifact Contract Acceptance Standard
- `W1_13_B1_F3_BOUNDED_ARTIFACT_CONTRACT_SLICE_2026-12-05.md` — W1.13-B1 F3 — Bounded Artifact Contract Slice
- `W1_13_B1_F3_C6_DISPOSABLE_INTEGRATION_MATRIX_2026-12-06.md` — W1.13-B1-F3-C6 — Raw/Chunk Blob Path Handling Follow-up Matrix
- `W1_13_B1_F3_FILESYSTEM_VERIFICATION_2026-12-05.md` — W1.13-B1 F3 — Bounded CAS Filesystem Verification
- `W1_13_B1_GOLDEN_COMPATIBILITY_2026-12-05.md` — W1.13-B1 — Public API and Serialized Golden Compatibility
- `W1_13_B1_GOLDEN_COMPATIBILITY_ACCEPTANCE_STANDARD_2026-12-05.md` — W1.13-B1 — Public API and Serialized Golden Acceptance Standard
- `W1_13_B1_GRAPH_CONTRACT_SLICE_2026-12-05.md` — W1.13-B1 Graph Contract Slice — Execution Record
- `W1_13_B1_RISK_DISPOSITION_2026-12-05.md` — W1.13-B1 — Graph-native Risk Disposition
- `W4_10A_G_TEST_AND_ACCEPTANCE_MODEL_2026-12-06.md` — W4.10a-G — Test & Acceptance Model
- `W4_11_D3B1_WORKSPACE_SERVICE_ACCEPTANCE_2026-12-06.md` — W4.11-D3B1 — Workspace Service Pure Software Owner Acceptance
- `W4_11_D3C0_DISPLAY_MAPPING_PROVIDER_SCOPE_ACCEPTANCE_2026-12-06.md` — W4.11-D3C0 — DisplayMapping Provider Scope Acceptance
- `W4_11_D3C1_DISPLAY_MAPPING_PROVIDER_ACCEPTANCE_2026-12-06.md` — W4.11-D3C1 — DisplayMapping Provider Pure Software Owner Acceptance
- `W4_11_D3D0_CAPABILITY_POLICY_SCOPE_ACCEPTANCE_2026-12-06.md` — W4.11-D3D0 — Capability Policy Owner Scope Acceptance
- `W4_11_D3D1_CAPABILITY_POLICY_ACCEPTANCE_2026-12-06.md` — W4.11-D3D1 — Capability Policy Adapter and Rules Acceptance
- `W4_11_D3E0_FOCUS_POLICY_SCOPE_REVIEW_2026-12-06.md` — W4.11-D3E0 — FocusPolicy Owner Scope Review
- `W4_11_D3E0A_FOCUS_TARGET_CONTRACT_SCOPE_ACCEPTANCE_2026-12-06.md` — W4.11-D3E0A — FocusTarget / FocusScope Shared Contract Scope Acceptance
- `W4_11_D3E0B_FOCUS_TARGET_CONTRACT_ACCEPTANCE_2026-12-06.md` — W4.11-D3E0B — FocusTarget / FocusScope Shared Contract Extension Acceptance
- `W4_11_D3E1_FOCUS_POLICY_ACCEPTANCE_2026-12-07.md` — W4.11-D3E1 — FocusPolicy Pure Software Owner Acceptance
- `W4_11_D3F0_SHELL_COMPOSITION_SCOPE_ACCEPTANCE_2026-12-07.md` — W4.11-D3F0 — Shell Composition Coordinator Scope Review Acceptance
- `W4_11_D3F0A_SHELL_COMPOSITION_TRANSACTION_SCOPE_ACCEPTANCE_2026-12-07.md` — W4.11-D3F0A — ShellComposition Transaction Contract Scope Acceptance
- `W4_11_D3F0B_SHELL_COMPOSITION_SHARED_CONTRACT_ACCEPTANCE_2026-12-07.md` — W4.11-D3F0B — ShellComposition shared contract extension acceptance
- `W4_11_D3F1_SHELL_COMPOSITION_ACCEPTANCE_2026-12-07.md` — W4.11-D3F1 — Shell Composition Coordinator acceptance
- `W4_11_D3G0_APP_LIFECYCLE_ADAPTER_SCOPE_ACCEPTANCE_2026-12-07.md` — W4.11-D3G0 — App Lifecycle Adapter Scope Review Acceptance
- `W4_11_D3G1_APP_LIFECYCLE_ADAPTER_ACCEPTANCE_2026-12-07.md` — W4.11-D3G1 — App Lifecycle Owner Export and WindowManager Adapter Acceptance
- `W4_15_A3_10_FRAME_PUBLICATION_AUTHORITY_IMPLEMENTATION_READINESS_REVIEW_2026-12-08.md` — W4.15-A3.10 — Frame Publication Authority Implementation Readiness Static Review
- `W4_15_A3_11_NEUTRAL_OWNER_MUTATION_GATE_STANDALONE_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md` — W4.15-A3.11 — Neutral OwnerMutationGate Standalone Implementation
- `W4_15_A3_12_SOFTWARE_COMPOSITOR_GATE_CRITICAL_SECTION_READINESS_REVIEW_2026-12-08.md` — W4.15-A3.12 — SoftwareCompositor Gate Critical-Section Migration Readiness Static Review
