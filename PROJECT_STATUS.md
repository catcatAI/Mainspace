# Mainspace Project Status

**基準日期：2026-12-09**
**狀態原則：** 只記錄已由程式、測試或可追溯研究支持的狀態。

> **排序權威提醒：** 本文件較早段落包含各工作包完成當時的歷史性「下一步」描述；目前全專案唯一 NEXT 只以 plans/MAINSPACE_MASTER_EXECUTION_PLAN.md 第 4 節為準。
>
> **歷史 NEXT 候選（D6.16/D6.17 之後的狀態見下一段，仍以 master plan 為準）：W7.10 Demo B 比較驗證其餘兩臂 + Demo C 剩餘項（BLOCKED — 缺 IDE/VM 環境；localization/installer 未排程）。** D6.11/D6.12/D6.13/D6.15 已 bounded ACCEPTED（D6.15 依 EXPERIENCE MD 重畫：底部系統列、X/Y 軸景深與中性區、Start Folder 橫槽+附件交接、對話時間軸、SystemTray、ContextDock、焦點還原）（D6.13 補齊 §7.1–7.4 缺口：tags/required、profiles 參數、trust、theme/icons/pointers 入口與 CSS 變數化真實生效）（套件 manifest 完成版：tags/required、依賴結構、trust、profiles、theme 入口齊備）：預設 UI 雙路徑完整可用——Traditional Bootstrap（直接服務 repo ui/index.html）與 Native Resource Package（strict manifest + PackageRef 釘選 + 完整性/相容性驗證 + 原子切換，失敗自動回退 Traditional），預設包已建置於 ui-package/ 並驗證與來源一致；同時消除了所有佔位 UI（notice-only 卡片移除或改為真實 consent 摘要/語言控制，頁面已無「尚未實作」字串）。指定回歸 178 passed、瀏覽器 E2E 28 步通過（subprocess 經 main() 走 packaged 路徑），你的 server 已重啟至 packaged 路徑並驗證位元組一致。證據：records/W7_10_D6_11_DEFAULT_UI_PATHS_ACCEPTANCE_2026-12-09.md。不得宣稱 Demo B/C 完成或比較優勢。

## 2026-12-09 — D6.16 佔位 UI/shell 修正 + D6.17 Demo A 重新驗收（bounded ACCEPTED）

- 修正 D6.15 留下來的實作錯誤：舊面板殘留在 rail 下方被裁切、canvas header 佔位、rail 換行把設定/登出擠出畫面、workspace/checkpoint 膠囊登入即自動展開且用隱藏畫布的 fallback 座標（被裁切）、app 啟動器顯示 raw descriptor key（`app.engineering-calculator.title (1.0.0)`）、20+ 條無語意的裝飾線而非 X 雙軸、CSP 阻擋 SVG gradient 的 inline style 導致軸向幾何失效、composer 繼承 220px textarea 高度、760px 以下 shell 只剩約 450px 高、儲存/啟動訊息藏在未開啟的系統匣裡。詳細與證據：`records/W7_10_D6_16_PLACEHOLDER_UI_AND_SHELL_FIX_2026-12-09.md`。
- 完成 UI 在地化缺口：三個內建應用面板、workspace 面板、同意清單、prompt/confirm、狀態訊息、placeholder 與動態 account label 全部走 translator；無缺 key、無未翻譯字面值，EN↔zh-Hant 雙向可切換。
- 補齊 Demo A 驗收缺口：私有 diagnostics 未登入前 401（RG-15 部分）、跨 app fault matrix（停計算機不影響 Editor/File Manager 與 workspace 資料，RG-10）、設定頁每個可見控制項皆為真實功能或明確不可用（RG-06）。
- 新增固定驗收腳本 `scripts/acceptance-demo-a.sh`（host 檢查 → UI package manifest/位元一致 → node --check → 235 focused tests → 34 步 browser E2E），本次執行 exit 0、`Demo A acceptance: PASS`。
- 修正使用者回報的 `登入失敗：demo_host_startup_failed`：原因是不正常結束的程序留下 `runtime/runtime.lock`（內含已結束的 PID），`O_EXCL` 以檔案存在與否擋住新 runtime 啟動。D6.18 讓 SIGTERM/SIGHUP 走與 Ctrl+C 相同的 drain 路徑（已驗證 exit 0、鎖已釋放、同 root 可重啟登入）。紀錄：`records/W7_10_D6_18_STALE_RUNTIME_LOCK_RECOVERY_2026-12-09.md`。
- D6.19 停電恢復：runtime lock 改為 kernel file lock（flock），程序結束（含 SIGKILL、停電）時由核心釋放，因此崩潰後不需人工刪檔即可恢復；啟動時寫入 `runtime.lock_reclaimed` 事件。journal 的殘缺最後一行會跳過、損壞的 checkpoint 移到 `checkpoint.json.corrupt-*` 並由 journal 重播，不再卡住開機。已用 SIGKILL 模擬停電端到端驗證（文件內容一致、app 可用、無需手動處理），並納入 `scripts/acceptance-demo-a.sh` step 5。未做實體停電與檔案系統層 power-fail 測試（需已核准的拋棄式 VM）。紀錄：`records/W7_10_D6_19_POWER_CUT_RECOVERY_2026-12-09.md`。
- D6.20 UI 可用性修正：設定覆蓋層加上 Tab 焦點限制、`role="dialog"` 與 Esc 關閉；淺色主題 primary/danger/開始/按下狀態改用白字（2.45:1 → 6.7:1）；設定改兩欄並修好長 ID 裁切；760px 以下 rail 換行，設定/登出不再跑出畫面；對話欄加空狀態、文案改指向系統設定、窄畫面預設收起，膠囊拖曳與鍵盤移動不再被 dock 蓋住；登出改中性色；設定不再顯示原始 profile/pair ID 與例外類名；toast 10 秒後自動消失且在窄畫面移到頂端；`scripts/crash-recovery-check.py` 失敗路徑也會終止 server（實測強制失敗後無殘留程序）。驗收重跑：244 passed、E2E_ALL_OK、crash recovery PASS、exit 0。紀錄：`records/W7_10_D6_20_UI_USABILITY_FIXES_2026-12-09.md`。
- D6.21 安裝生命週期與應用錯誤訊息：`scripts/install-demo.sh` 增加 `install/update/rollback/uninstall/status`，以 `share/install.json` 記錄版本，update 保留前一版 launcher 供 rollback，uninstall 預設保留資料根目錄、`--purge-data` 才刪除且拒絕 `/`、`$HOME`、repo 等不安全路徑；新增 `tests/test_install_demo_script.py`（2 passed）並納入固定驗收。實機以真 pip 安裝到 `/tmp/ms-install-trial`，launcher 在 8781 啟動並回 200；文字編輯器與檔案總管不再顯示原始 OSError，缺上層資料夾時顯示「上層資料夾不存在。請先在檔案總管建立資料夾，或改用根目錄檔名。」。另以實際操作試用（新帳號、三應用、設定、登出登入、重啟）修正 4 項：ContextDock 不再擋住面板點擊且固定在最上層、檔案總管路徑欄位真正用於重新命名/刪除並刷新上層、刪除非空資料夾顯示白話訊息。試用 15/15 項通過；重啟後文件與 checkpoint generation 保留。完整驗收重跑：246 passed、E2E_ALL_OK、crash recovery PASS、exit 0。限制：仍非 OS 套件/簽章/自動更新，依賴不隨 rollback 回退，未測 Windows/macOS。紀錄：`records/W7_10_D6_21_INSTALLER_LIFECYCLE_AND_APP_ERRORS_2026-12-09.md`。
- Demo A 因此在新的來源上重新 bounded ACCEPTED；Demo B/C 仍未驗收、不得宣稱。Demo B 比較驗證缺 IDE/VM 環境；Demo C 缺 screen reader/Firefox、installer update/rollback 與 release audit。證據：`records/W7_10_D6_17_DEMO_A_REACCEPTANCE_AND_LOCALIZATION_2026-12-09.md`。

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

- W4.10 Theme / Design System：A0–A5 已 ACCEPTED。A2 新增 `runtime/theme.py`，31 pure/in-memory tests；A3 新增 `runtime/theme_adapters.py`，明確接上 ColorTransformService、TextRun/TextShapeService 與 logical Rect，並以 fake shaper + SceneGraph 驗證；A3 選定整合集 117 passed。Legacy SceneNode/TextRun API 不變。A3 本身無 CAS/file/native font/GPU/display/theme install integration；A5 已透過既有 in-memory PresentationSupervisor 驗證 frame promotion/stale/backpressure/LKG。A4 新增 `state-v1` 九種語意狀態與 `ThemeStateAdapter`，每個狀態有 label key、非顏色 cue、severity/announce policy；`ThemeMotionAdapter` 將 Reduced Motion 明確解析為 instant/static/bounded fade，純資料不執行動畫。七檔明確回歸矩陣 144 passed。驗收 `records/W4_10_A4_MOTION_AND_STATE_SEMANTICS_ACCEPTANCE_2026-12-06.md`。無 animation/input/focus/accessibility/WindowManager runtime。A5 新增 `runtime/theme_preview.py`，以 SceneGraph + SoftwareRasterizer 完成 deterministic light/dark/high-contrast CPU previews；Reduced Motion 不改變幾何／像素；fake font provider/shaper 測 exact identity 與 long-text advance overflow metrics；PresentationSupervisor 驗證 immutable version promotion、stale/backpressure 與 LKG。十檔明確純記憶體矩陣 210 passed in 0.61s。限制不含 glyph rasterization/wrapping/native asset/theme installation/WCAG 全 UI/WindowManager/GPU/display/hardware。驗收 `records/W4_10_A5_CPU_THEME_PREVIEW_ACCEPTANCE_2026-12-06.md`。W4.10b 分層體驗與文件入口仍為 PROPOSAL；W4.10a-I 已將對話自然語言檢索說明書登錄為需求種子。三層不代表權限層級；完整契約仍待 W4.10a full gate review 後排程。

- Mainspace 工程路線、依賴圖與成熟度狀態的統一治理。
- G0/W1.11：已完成 ResMgr child-manager lock/callback 靜態盤點，建立 `docs/RESMGR_OWNERSHIP_AND_LOCK_PROTOCOL.md`；`ResMgr.run_migration()` 改為每個 scheduler tick 各自持有/釋放 parent RLock，避免整段 migration 長時間佔用全域鎖。純記憶體聚焦測試 5 passed。child manager 公開屬性已改為唯讀 detached views；注入 scheduler 已改為空實例 clone 並拒絕預載 jobs；Scrubber callback 已完成 staged repair 第一版；legacy bool callback 外部副作用仍不可回滾；跨程序 lease/fencing 仍未完成；Snapshot/GC parent-accounting callback failure 已改為 fail-closed（純記憶體 pre-effect fault injection 5 項）；Snapshot/GC 已加入 in-process operation ID 帳務 ledger，並以 effect-then-raise 故障注入驗證 retry 不重複扣帳；ledger 尚不 durable/process-shared。W1.11 維持 PARTIAL / NEXT，FS-C2 仍阻擋。既有 B2.1–B2.10 成果與缺口詳見主計畫及對應 records。
- Unified AI 原版來源的 U0 逐模組靜態盤點；目前只完成部分元件觀察。
- Presentation CPU rasterizer P6a 已完成軟體模型；Theme、Window Manager、Accessibility 與正式 Art/Asset Pipeline 尚待實作。W4.17 專項計畫 `plans/MAINSPACE_PRESENTATION_ART_PIPELINE_PLAN.md` 已建立，狀態 SPECIFIED / NOT STARTED。
- Graph Text 已建立第一版架構提案與專項計畫：`docs/GRAPH_TEXT_ARCHITECTURE.md`、`plans/MAINSPACE_GRAPH_TEXT_PLAN.md`。核心分工為 AI 讀寫、人類閱讀與修改同一份圖資料；定義 TextNode/Route/Relation/Source/Revision/ChangeSet 概念、bounded read/write、來源追溯與五種人類視圖（Reading/Outline/Graph/Compare/Provenance）。W3.12/W4.18/W5.11 已登錄唯一主計畫，均為 SPECIFIED / PROPOSAL，尚未實作，不改變目前唯一 NEXT。真實資料集驗收目標已指定為 `遊戲BOX/卡片堆與遊戲整理`（唯讀盤點 360 檔、359 Markdown + 1 JSON、1,584,497 bytes）；`.gtf` 因與 Gene Transfer Format 衝突改採暫定 `.mgtf`，未來產物為來源目錄外的 `Graph Text 測試輸出/卡片堆.mgtf`。僅完成盤點與規劃，未轉換資料。
- W4.10a A1/B/C/D/E/F/G/H/I 個別語意／設計／測試規格 ACCEPTED；原始 full gate BLOCKED；GR-01/02/03 契約修補與 focused static re-review 已 ACCEPTED（SPECIFIED maturity），W4.11-A/B 已完成；歷史狀態：當時唯一 NEXT 為 W4.12-A7.2；現行排序以本文件頂端與主計畫第 4 節為準；D3G0 App lifecycle adapter scope review 已 ACCEPTED；D3F1 Shell Composition Coordinator 已 ACCEPTED（30 focused tests；229 expanded owner regression），D3F0B shared contract extension 已 ACCEPTED（51 spatial tests）。規格涵蓋 L0–L5、X 雙軸、Start Folder、pending-attachment handoff、OS/App trust、SystemRail/SystemTray、NotificationService canonical ownership、logical coordinate/responsive semantics 與 component owner matrix。Numeric geometry 與 IME details OPEN；FocusPolicy 第一個純軟體 owner 已實作，D3H1 bounded in-memory cross-owner integration 已 ACCEPTED；W4.11-E0 integrated acceptance readiness review 已 ACCEPTED；W4.12-A5.0 已 ACCEPTED（static only）；W4.12-A7.2 曾為當時唯一 NEXT；現行唯一 NEXT 為 W4.13。A1 acceptance `records/W4_10A_A1_COORDINATE_SYSTEM_SURFACE_OWNERSHIP_2026-12-06.md`；contract `docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md`。

- WindowManager 專項計畫：`plans/MAINSPACE_WINDOW_MANAGER_PLAN.md`。W4.11-A canonical contract 已 ACCEPTED；W4.11-B G1 pure model 57 tests passed；W4.11-C G2 fake-owner replay 27 tests ACCEPTED；W4.11-D0 runtime scope/schema gate ACCEPTED；W4.11-D1 request/capability schema ACCEPTED；W4.11-D2A exact scope ACCEPTED；W4.11-D2B bounded in-process façade 29 tests ACCEPTED；W4.11-D2C owner readiness audit ACCEPTED；W4.11-D3A0 scope ACCEPTED；W4.11-D3A1 shared spatial contracts 12 tests ACCEPTED；W4.11-D3B0 Workspace owner scope ACCEPTED；W4.11-D3B1 Workspace owner ACCEPTED；W4.11-D3C0 DisplayMapping scope ACCEPTED；D3C1 DisplayMapping provider 53 tests ACCEPTED；D3D0 Capability Policy scope ACCEPTED；D3D1 Policy adapter/rules 30 tests ACCEPTED；D3E0 FocusPolicy scope review ACCEPTED；D3E0A FocusTarget/FocusScope shared contract scope review ACCEPTED；D3E0B shared focus contracts ACCEPTED（29 spatial tests；278 combined regression）；D3E1 FocusPolicy pure software owner 已 ACCEPTED（29 focused tests）；W4.11-D3G0 App lifecycle adapter scope review、D3G1 App lifecycle owner export/adapter 已 ACCEPTED（381 selected owner regression tests）；歷史狀態：當時唯一 NEXT W4.12-A7.2；現行唯一 NEXT W4.13。
- 空間式桌面體驗規格與專項計畫：`docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md`、`plans/MAINSPACE_SPATIAL_DESKTOP_PLAN.md`。W4.10a-A1/B/C/D/E/F/G/H/I 個別 ACCEPTED（語意／owner／policy／test-spec maturity only），涵蓋 WorkspaceCanvas、SystemRail/SystemTray、Conversation Timeline/Composer、Spatial Start X 雙軸、Start Folder、pending-attachment handoff、focus/accessibility/privacy/resource continuity。2026-12-06 full gate review 原始結果 BLOCKED；本輪已修補 GR-01 D/F degradation precedence、GR-02 modal/capture/hit-owner/local-scroll routing precedence、GR-03 H/I invariant traceability，focused re-review 已 PASS，整合 gate ACCEPTED at SPECIFIED maturity；詳見 `docs/SPATIAL_DESKTOP_CROSS_CONTRACT_GATE_REVIEW.md`。歷史狀態：當時唯一 NEXT 為 W4.12-A7.2；現行排序以本文件頂端與主計畫第 4 節為準；D3G0 App lifecycle adapter scope review 已 ACCEPTED；D3F1 Shell Composition Coordinator 已 ACCEPTED（30 focused tests；229 expanded owner regression）；D3F0A transaction contract scope 已 ACCEPTED，D3F0B shared contract extension 已 ACCEPTED（51 spatial tests）；D3E1 FocusPolicy pure software owner 已 ACCEPTED（29 focused tests）；W4.11-A contract、D0 gate、D1 schema hardening、D2A exact scope、D2B in-process runtime、D2C owner readiness audit、D3A1 shared spatial contracts、D3B1 Workspace、D3C1 DisplayMapping、D3D1 Capability Policy、D3E0B shared FocusTarget/FocusScope contracts 已依序 ACCEPTED；FocusPolicy pure software owner 已實作；Shell Composition 與 D3H1 bounded software-owner integration 已實作；W4.13 Input、完整 Spatial Shell/Timeline/Composer/IME runtime、跨程序/硬體整合仍未實作。尚無完整 Spatial Shell/Timeline/Composer/IME runtime；WindowManager 目前是 bounded in-process reference service，FocusPolicy 為獨立純軟體 owner；概念圖僅供設計討論，不作正式 UI 資產。

## 明確未完成／禁止宣稱完成

- L5 真實 kernel isolation、PID namespace、cgroup 資源硬限制。
- 日用主機上的 guest/KVM/namespace/mount/Landlock/device/GPU/audio/display 實驗。
- Graph Runtime 的通用語言/二進位載入器與 OS process isolation。
- Graph Catalog 跨主機一致性、簽章、完整 schema migration、索引/快取淘汰。
- Presentation 真實像素渲染、實際顯示/音訊後端、完整桌面 shell。
- Unified AI 的完整 SNN、持續學習、記憶系統、模型路由與端到端應用整合。
- 任何原版 Unified AI 資料、權重、checkpoint 或使用者記憶的遷移。

## 最新驗證

- W4.13-A3.2.2.1 SeatInputStateOwner：26 focused tests、123 combined input/router/contracts regression、121 cross-owner regression passed；targeted py_compile、git diff --check 通過。Full-suite deviation is separately recorded; it is not acceptance evidence. 詳見 records/W4_13_A3_2_2_1_SEAT_INPUT_STATE_ACCEPTANCE_2026-12-07.md 與 records/TEST_BOUNDARY_DEVIATION_2026-12-07_A3_2_2_1.md。
- W4.13-A3.2.3.2 InteractionSceneOwner transaction scope：static/API ACCEPTED；定義 pointer/touch read-only preview、精確候選 commit、post-Router admission publication 與失敗不變更；allowlist 僅 runtime/interaction_scene.py、tests/test_interaction_scene.py。詳見 docs/INTERACTION_SCENE_ADAPTER_TRANSACTION_SCOPE.md 與 records/W4_13_A3_2_3_2_INTERACTION_SCENE_TRANSACTION_SCOPE_ACCEPTANCE_2026-12-07.md。
- W4.13-A3.2.3.3 InteractionSceneOwner transaction seam：45 focused tests、270 selected input/adapter/contracts/router/seat-state/Shell/display/accessibility/integration regression passed；frozen prepare candidates, rollback-protected previews and exact post-admission commits; legacy atomic APIs preserved. Internal preview currently reuses existing validation under owner lock and restores prior binding state before unlock. 詳見 docs/INTERACTION_SCENE_ADAPTER_TRANSACTION_SCOPE.md 與 records/W4_13_A3_2_3_3_INTERACTION_SCENE_TRANSACTION_IMPLEMENTATION_ACCEPTANCE_2026-12-07.md。
- W4.13-A3.2.4.0 first-wave adapter readiness review：static ACCEPTED；凍結 KEY/POINTER/WHEEL/basic TOUCH 流程，識別 InteractionSceneOwner preview/commit/rollback 缺口；無 runtime/test changes。詳見 docs/INPUT_ADAPTER_IMPLEMENTATION_SCOPE.md 與 records/W4_13_A3_2_4_0_INPUT_ADAPTER_READINESS_REVIEW_2026-12-07.md。
- W4.13-A3.2.4.1 synthetic Input adapter coordinator：8 focused adapter tests、45 InteractionScene tests、335 selected input/adapter/contracts/router/seat-state/Shell/display/accessibility/integration regression passed；KEY/POINTER/WHEEL/basic TOUCH validated projection admission, Router-first capture/touch commits, exact retained state receipts, and pending Input/2 cancellation until downstream reconciliation. It consumes caller-resolved projections; not a complete decision/hit-test engine. 詳見 docs/INPUT_ADAPTER_IMPLEMENTATION_SCOPE.md 與 records/W4_13_A3_2_4_1_SYNTHETIC_INPUT_ADAPTER_ACCEPTANCE_2026-12-07.md。
- W4.13-A3.3.0 Input pipeline integration scope：static ACCEPTED；runtime 禁改，A3.3.1 allowlist 僅 tests/test_input_pipeline_integration.py；定義 14 項成功路徑、重播、背壓、取消/fence、generation race 與 capacity scenarios。初始五項真實 SeatInputStateOwner + InteractionSceneOwner + projection + adapter + Router 整合測試通過，仍非完整 A3.3 acceptance。詳見 docs/INPUT_PIPELINE_INTEGRATION_SCOPE.md 與 records/W4_13_A3_3_0_INPUT_PIPELINE_INTEGRATION_SCOPE_ACCEPTANCE_2026-12-07.md。
- W4.13-A3.3.1 interim real-owner integration：61 integration tests passed; real SeatInputStateOwner + InteractionSceneOwner + projection + SyntheticInputAdapter + InputRouter; KEY, POINTER lifecycle/cancel, WHEEL, TOUCH lifecycle/cancel, disconnect/fence/Router cancellation ack order, Router backpressure, scene revision races, mapping invalidation, UNKNOWN baseline, exact receipt-eviction fail-closed, cancellation-control BACKPRESSURE/retry/exact-fact retention, touch binding commit race, Device/Seat and Provider generation replacement stale replay. Stream-generation old replay is currently compensated after Router admission (CANCEL_PENDING); final queue/capture/scene state remains unchanged, but early stale rejection is not yet established. Source inspection confirms SeatInputStateOwner retains private (DeviceRef, stream_id) generation high-water but exposes no public read-only query for Adapter; exact receipt retention cannot reveal supersession. This is dispositioned for a later scoped interface review; see records/W4_13_A3_3_1_STREAM_GENERATION_REPLAY_DISPOSITION_2026-12-07.md. Full-owner pending-cancellation capacity (ledger limit 1) rejects a second stream before Router/Scene mutation; injected TOUCH commit failure is compensated by exact cancellation without partial binding; a real-owner NEUTRAL projection is not admitted to Router and does not mutate SceneOwner. Full-owner no-capture routing is accepted without capture publication; OS_MODAL target routing is accepted without pointer capture. SeatInputStateOwner stream-identity capacity exhaustion returns BACKPRESSURE without owner revision, Router queue/capture or SceneOwner revision mutation. Exact SeatStateFence, InputStreamCancellationV2, Router cancellation acknowledgement and SeatInputStateOwner fence-prefix acknowledgement replays are idempotent and return DUPLICATE after first application, including after all three owners reclaim their payload records. Multi-stream device disconnect emits ordered fences; bounded reads cannot acknowledge an unread later fence, and each exact downstream reconciliation/Router cancellation is completed before reclaiming its corresponding upstream prefix. Real SceneOwner shutdown with insufficient fence-ledger capacity for multiple live pointer/touch bindings returns BACKPRESSURE without retiring the owner, clearing either binding, advancing revision or mutating Router state. Real SeatInputStateOwner device disconnect with two active streams and one available fence slot returns BACKPRESSURE without revoking the device, changing the complete seat snapshot/revision/fence cursors, or mutating SceneOwner/Router state. Router cancellation-acknowledgement BACKPRESSURE after downstream reconciliation retains the exact cancellation fact in both Adapter and Router; a retry performs acknowledgement only and reclaims both ledgers. Upstream SeatInputStateOwner fence-prefix acknowledgement BACKPRESSURE after SceneOwner/Router completion retains the exact fence; retry replays downstream as DUPLICATE before successful upstream prefix reclamation. Router cancellation submission BACKPRESSURE after SceneOwner fence cleanup also leaves the upstream fence retained; retry sees SceneOwner DUPLICATE, then Router accepts/acknowledges before upstream reclamation. A second valid APPLIED receipt from the same owner/device/stream cannot substitute for the exact projection-bound receipt; STALE is returned before Router admission with no SceneOwner mutation. Latest combined integration + adapter + router + SeatInputStateOwner focused suite 141 passed; latest explicit selected input/adapter/contracts/router/seat-state/scene/Shell/display/accessibility/integration suite 477 passed. A malformed-but-contract-valid upstream SeatStateFence is rejected without partial SceneOwner/Router mutation or upstream acknowledgement; the exact fence then completes in order. Fence batch reads are verified at-least-once and cursor-bounded: exact earlier batches can be replayed after later batches are read, reads do not acknowledge or mutate owner revision, and undelivered cursor skips are rejected. Provider generation replacement is exercised with two active devices and two routed streams: both old device contributions are fenced, and each downstream SceneOwner/Router obligation is reconciled before its upstream prefix is reclaimed. A provider-wide replacement that needs two stream fences but has only one upstream fence slot returns BACKPRESSURE atomically, preserving both exact receipts, complete seat snapshot, fence cursors and all downstream SceneOwner/Router state. A3.3 remains IN PROGRESS; remaining additional failure/fence permutations and the separately dispositioned Stream-generation early stale-rejection interface gap are listed in records/W4_13_A3_3_1_INTERIM_INTEGRATION_PROGRESS_2026-12-07.md。 Seat generation replacement is exercised across two active devices: both old streams receive ordered fences and are reconciled through SceneOwner/Router before upstream prefix reclamation; a fresh Adapter replaying either old projection/receipt receives STALE before Router/Scene mutation; a two-stream replacement with only one fence slot returns BACKPRESSURE atomically without changing either device, receipt, snapshot, cursor or downstream capture. A controlled follow-up experiment found a separate OPEN Adapter boundary defect: SeatInputStateOwner accepts a valid event on a replacement SeatRef generation, but SyntheticInputAdapter rejects it because it conflates SeatRef generation with SeatInputStateOwner instance generation; see records/W4_13_A3_3_1_SEAT_GENERATION_ADAPTER_BOUNDARY_DISPOSITION_2026-12-07.md. Device generation replacement is also verified with simultaneous POINTER capture and TOUCH binding on one device: both modality streams receive DEVICE_REPLACED fences, old receipts are rejected by a fresh Adapter before Router/Scene mutation, and both downstream obligations are reconciled before upstream prefix reclamation. Its two-fence capacity failure is BACKPRESSURE-atomic: both old receipts, snapshot/revision/cursors, SceneOwner bindings and Router state remain unchanged.
- W4.13-A2.1.1 InputRouter Input/2 cancellation fence：30 focused tests、311 selected input/router/spatial/cross-owner regression tests passed；exact V2 cancellation retained separately from Input/1, exact stream queue/capture invalidation, stale-generation/ingress fencing and bounded fail-closed history. 詳見 docs/INPUT_ROUTER_OWNER_ARCHITECTURE.md 與 records/W4_13_A2_1_1_INPUT_ROUTER_V2_CANCELLATION_ACCEPTANCE_2026-12-07.md。
- W4.13-A3.2.2.3 DeviceRef/InputStreamRef generation high-water：41 focused tests、301 selected input/router/spatial/cross-owner regression tests passed；retired device/stream identities remain non-evictable and stale generations fail closed. 詳見 docs/SEAT_INPUT_STATE_GENERATION_HIGHWATER.md 與 records/W4_13_A3_2_2_3_DEVICE_STREAM_GENERATION_HIGHWATER_ACCEPTANCE_2026-12-07.md。
- W4.13-A3.2.2.2 SeatInputStateOwner fence delivery/acknowledgement：31 focused tests、291 selected input/router/spatial/cross-owner regression tests passed；monotonic delivered high-water、exact emitted-fence prefix ack、reclamation and post-shutdown drain. Read/ack does not increment state revision. 詳見 docs/SEAT_INPUT_STATE_FENCE_DELIVERY.md 與 records/W4_13_A3_2_2_2_SEAT_INPUT_STATE_FENCE_DELIVERY_ACCEPTANCE_2026-12-07.md。
- W4.13-A3.2.1.1 target owner/object generation projection correction：13 focused tests、286 selected input/router/spatial/cross-owner regression tests passed；legacy A2.1 owner_generation/source_revision now derive from exact target-owner OwnerRevisionStamp; spatial target-object generation/kind remain in v2 sidecar. Shared runtime contracts and InputRouter unchanged. 詳見 docs/TARGET_OWNER_GENERATION_PROJECTION.md 與 records/W4_13_A3_2_1_1_TARGET_OWNER_GENERATION_PROJECTION_ACCEPTANCE_2026-12-07.md。
- W4.13-A3.2.3.1 InteractionSceneOwner bounded synthetic reference：41 focused tests、285 selected input/router/spatial/cross-owner regression tests passed；py_compile、git diff --check passed。只新增 runtime/interaction_scene.py 與 tests/test_interaction_scene.py；未改 shared contracts、InputRouter、SeatInputStateOwner、FocusPolicy、Shell、WindowManager、DisplayMapping 或硬體。具體邊界與後續 prerequisite 見 docs/INTERACTION_SCENE_OWNER_ARCHITECTURE.md、records/W4_13_A3_2_3_1_INTERACTION_SCENE_OWNER_ACCEPTANCE_2026-12-07.md。
- W4.13-A3.2.3.0 InteractionSceneOwner scope review：static/API decision ACCEPTED；未改 runtime/tests、未執行測試。發現 normalized coordinate transform 缺口、trusted Shell interaction catalog 缺口、FocusScope 與 spatial modal scope 必須分離，以及 A3.2.1 target object/owner generation conflation；後續修正工作已排入 A3.2.4 前。 另確認 SeatInputStateOwner fence 需 cursor/ack 回收（A3.2.2.2），且 InputRouter 缺少 lossless InputStreamCancellationV2 upstream-state-loss 入口（A2.1.1）；兩者均列為 adapters 前置工作。 再發現 SeatInputStateOwner 缺少 DeviceRef 與 InputStreamRef generation high-water 跨退休保留（A3.2.2.3），以免舊 stream identity 在 seat replacement/disconnect 後重生。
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
- 不應執行的 namespace 測試呼叫（2026-12-05 兩次、2026-12-09 一次）已如實記錄於 `records/TEST_BOUNDARY_DEVIATION_2026-12-05.md`；後續不再於日用主機執行任何 `tests/l5/` 測試。該檔在 commit `37ae573` 被誤覆寫成 `runtime/operation_lifecycle.py` 的副本，2026-12-09 已從 `93bd79f` 還原並補記第三次。該次子程序成功建立 user/mount namespace，但在 uid/gid map 階段失敗，未到 mount 操作；偏差已完整記錄。
- 未執行 VM 或硬體測試；L5 真實 kernel integration 仍未驗證。
- 原 Unified-AI-Project 觀察 commit：`400b515b80480f5c1f44507a1d8311dd9f737b05`，觀察時工作樹乾淨。

## 2026-12-08 外部架構評析 disposition

歷史紀錄：已完成外部評析的本機核對與誤報排除。核心方向為「可追溯的狀態權威」與人類／Agent 共用同一份 canonical state；產品採用上另保留「設計共用、實際入口可能由 AI 主導」的待驗證假設；跨域 state-contract inventory、miss／wrong-hit／保守退化率、Guest 資源治理矩陣、觀測契約及安全 CI 均列為後續研究候選，尚未排程或授權實作。當時 W4.13 bounded synthetic Input/Scene/Router 與 W4.14-A1 已接受；W4.15-A0 靜態審查已完成。此段 NEXT 為歷史快照，現行唯一 NEXT 以本文件頂端與主計畫第 4 節為準。詳見 records/EXTERNAL_MAINSPACE_ARCHITECTURE_REVIEW_DISPOSITION_2026-12-08.md。

## 產品競爭策略與 W4.15 狀態

- 已新增 `docs/PRODUCT_COMPETITIVENESS_AND_ECOSYSTEM_SURVIVAL_MODEL.md`：以「外部 AI + 虛擬電腦操作」作為直接競爭基準，比較應用內 AI Agent（IDE／Office／創意工具）、外部 AI + VM 與 Mainspace 原生路徑，整理領域語意保真、跨應用增量價值、遷移／相容成本、生存與生態正回饋及可證偽指標。這是待驗證策略模型，不宣稱已具備完整 Graph Text runtime 或獨立 OS。
- W4.15-A0 Compositor／Display Backend 靜態審查已完成；確認 ShellComposition、SceneGraph、PresentationSupervisor、CPU Rasterizer 與 DisplayMapping 仍缺少 canonical compositor owner、raster output/LKG handoff、output buffer completion 與 backend recovery 等整合契約。無 Runtime/test 修改、無顯示裝置或硬體操作。詳見 `records/W4_15_A0_COMPOSITOR_DISPLAY_BACKEND_STATIC_SCOPE_REVIEW_2026-12-08.md`。
- W4.15-A2.1 契約修訂、A2.2 實作就緒靜態審查、A2.3 單視窗範圍修正、A2.4 freshness protocol design、A2.5 implementation readiness 與 A2.6 implementation 均已完成。A2.6 僅接受 bounded in-process CPU single-window SoftwareCompositor：四 Owner shared Gate、Presentation reservation/callback/lease lifecycle、AssetAsync serialization、explicit scene/display transform、safe/window/command clipping 與 Software Output LKG；190 selected tests 跨八個明確檔案通過。AppInstanceRef/frame exact binding、多視窗 visual order、system surfaces、asset/text、Accessibility/InteractionScene same-revision 與 physical backend 均 deferred。完整證據見 records/W4_15_A2_6_COMPOSITION_FRESHNESS_AND_SOFTWARE_COMPOSITOR_ACCEPTANCE_2026-12-08.md；此段為 A2.6 完成時的歷史快照，A3.0 已完成；現行唯一 NEXT 以文件頂端及主計畫第 4 節為準。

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


- 應用程式相容性驗證已建立跨 W3/W4/W6/W7/W8 分層計畫：docs/APP_COMPATIBILITY_VALIDATION_PLAN.md，並登錄 W7.9。明確區分 NATIVE、ADAPTED、TRANSLATED、VM-GUEST、DEFERRED、UNSUPPORTED、UNKNOWN；廣泛應用安裝/執行/功能/故障/更新/解除安裝測試，須待 W3.5–W3.7 與相應 W4/W6 閘門，不可把目前 Graph 計算器 in-process 範例當成 OS 安裝或通用二進位相容性。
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
- **W1.13-B3.6-A5.1 ACCEPTED（Quarantine compatibility baseline）**：新增 `tests/test_resmgr_quarantine_compatibility.py` 凍結 `runtime.quarantine` imports、QuarantineZone detached projections、ResMgr wrapper signatures、readonly child view、receipt/status/history shapes。合併既有純記憶體 transfer/contract/capacity/ledger tests：**68 passed in 0.19s**。未執行 `tests/test_quarantine.py`（含 tmp_path），無 filesystem/L5/kernel/VM/hardware tests。詳見 `records/B3_6_A5_1_QUARANTINE_COMPATIBILITY_BASELINE_2026-12-06.md`。**NEXT：A5.2 capacity/retention contract**。No commit/push.
- **W1.13-B3.6-A5.2 ACCEPTED（Quarantine capacity/retention contract — design only）**：定義 4,096 active items、65,536 retained item metadata、65,536 child transfer journal records、bounded identity/reason/owner/TTL；byte/count/metadata/journal admission 必須在 GC root publication 前 preflight；無 silent eviction，restored item 或 GC candidate_ready item 才能明確 acknowledgement；`expire_quarantine()` 每次最多 64 筆，未處理項目仍可下次續跑。純設計切片，未改 runtime、未執行測試。詳見 `docs/QUARANTINE_CAPACITY_AND_RETENTION_CONTRACT.md` 與 `records/B3_6_A5_2_QUARANTINE_CAPACITY_RETENTION_CONTRACT_2026-12-06.md`。**NEXT：B3.6-A5.3 bounded Quarantine admission/metadata retention/acknowledgement implementation**。No commit/push.
- **W1.13-B3.6-A5.3 ACCEPTED（Quarantine bounded admission/metadata retention/acknowledgement）**：`QuarantineZone` 新增 4,096 active、65,536 retained item、65,536 transfer journal caps；驗證 item/object/operation/root IDs、owner/reason/tier、size、TTL、time，零 byte entries 也受 count cap 限制。ResMgr 在 AccountingPort apply 前預檢 item/journal capacity，`_apply_quarantine_transfer()` 再於 GC blob/root 註冊前確認；restore journal 亦 preflight。新增 `quarantine_capacity()` / readonly `retention_snapshot()`，保留舊 status/capacity shapes。新增 `acknowledge_quarantine_item()`，需確認 restored object root，或 deleted item 的 GC candidate_ready / immutable collect journal proof。`expire_quarantine()` 每次最多 64 筆並用 rotating cursor 避免 unresolved item starvation。**81 selected pure/in-memory tests passed**；selected compile/diff check 通過。未執行 `tests/test_quarantine.py`（含 tmp_path），無 filesystem/L5/kernel/VM/hardware tests。詳見 `records/B3_6_A5_3_QUARANTINE_BOUNDED_ADMISSION_RETENTION_2026-12-06.md`。**NEXT：B3.6-A5.5 Quarantine extraction final compatibility review and closure**。No commit/push.
- **W1.13-B3.6-A5.4 ACCEPTED（ResMgrQuarantineCoordinator extraction）**：新增 `runtime/resmgr_quarantine.py::ResMgrQuarantineCoordinator`，接管 U↔R typed transfer effect、effect-then-raise reconciliation/rollback ordering、expiry/early-delete GC handoff proof。`ResMgrAccountingPort` transfer callback late-bound 經 `_apply_quarantine_transfer()` compatibility delegate；Coordinator 在 GC 建構後建立，只持有 parent RLock reference、不建立 lock。ResMgrAccountingPort 繼續擁有 `OperationLifecycleLedger.apply_once()` 和 typed result mapping。保留 `_apply_quarantine_transfer()` / `_handoff_quarantine_item()` private delegates、public wrappers、`_quarantine`/`_gc` fault injection、U↔R/GC semantics。新增 coordinator tests；combined selected suite **132 passed in 0.33s**，compile/diff check 通過。未執行 `tests/test_quarantine.py` tmp_path、filesystem/L5/kernel/VM/hardware tests。詳見 `records/B3_6_A5_4_QUARANTINE_COORDINATOR_EXTRACTION_2026-12-06.md`。**NEXT：B3.6-A5.5 Quarantine final compatibility review and closure**。No commit/push.
- **W1.13-B3.6-A5.5 ACCEPTED — B3.6 CLOSED（scoped）**：最終 source review 確認 `ResMgr._apply_quarantine_transfer()` / `_handoff_quarantine_item()` 僅為 compatibility delegates，實際 U↔R transfer/GC handoff implementation 由 `ResMgrQuarantineCoordinator` 持有；AccountingPort callback late-bound、coordinator 在 GC 建構後建立、ResMgr parent RLock 唯一 owner。KeyRotation/Migration/Quarantine coordinators 均未新增 child lock。保留 `runtime.quarantine` imports、ResMgr wrapper signatures、readonly view、fault injection、child journals/evidence projections。Original final combined pure/in-memory matrix **134 passed in 0.32s**；final facade-wrapper delegation 後的 expanded cross-domain matrix **230 passed in 0.46s**；selected compile/diff checks passed。`tests/test_quarantine.py` / `tests/test_migration.py` tmp_path tests 未執行；無 filesystem/L5/kernel/VM/hardware tests。詳見 `records/B3_6_A5_5_QUARANTINE_FINAL_REVIEW_AND_B3_6_CLOSURE_2026-12-06.md`。**NEXT：W4.9 P6b clipping/decoder/async asset/fallback/font shaping/color**，fake decoder + deterministic fixtures，不接實體裝置。No commit/push.
- **W4.9-P6b.0 ACCEPTED（Presentation P6b boundary audit — static only）**：確認 SceneGraph 僅傳遞 absolute position/visibility/opacity，無 inherited clip；RasterCommand 有低階 clip，但 scene compiler/render_scene 未傳遞。AssetLoader 僅同步 raw CAS/license/hash/encoded-byte check，無 decoder/async/fallback；text 只有 SemanticNode label，無 shaping；manifest color_space 未被 renderer transform。建立 `plans/MAINSPACE_PRESENTATION_P6B_PLAN.md`，依序 P6b.1 clipping、P6b.2 decoder、P6b.3 async/fallback、P6b.4 text shaping、P6b.5 color management、P6b.6 integration。只做 static audit，無 runtime/test changes。詳見 `research/PRESENTATION_P6B_BOUNDARY_AUDIT_2026-12-06.md`。P6b.1/P6b.2 已 ACCEPTED；P6b.1–P6b.5 已依序 ACCEPTED；後續 P6b.6.2/P6b.6.3/P6b.6.4 已依主計畫完成；目前唯一 NEXT 以檔首 master-plan 狀態為準。
- **W4.9-P6b.1 ACCEPTED（Inherited scene clipping）**：`SceneNode.clip_children=False` opt-in，`SceneGraph.compile()` DFS 累積 ancestor clip intersections，empty intersection prune descendants；自身 command 只受 ancestor clip，不受自己的 clip_children；`DrawCommand.clip` 傳至 `RasterCommand.clip`。保持 legacy overflow default、positional constructor prefix；無 transform propagation。新增 nested/sibling/empty/default overflow tests；selected presentation suite **79 passed in 0.13s**，compile/diff check 通過。（2026-12-09 補正：本段引用的 records 檔案先前從未 commit，已於同日以現行樹補建 `records/PRESENTATION_P6B_1_INHERITED_SCENE_CLIPPING_2026-12-06.md`；當時 79 項的檔案清單未留存，今日重跑 test_scene/test_scene_clipping/test_rasterizer/test_glyph_masks 為 **53 passed**，外加 assets/color 兩檔為 **94 passed**。79 這個數字目前無法重現。）CPU-only，無 display/GPU/driver/hardware。詳見 `records/PRESENTATION_P6B_1_INHERITED_SCENE_CLIPPING_2026-12-06.md`。P6b.2 decoder contract 實作與驗收詳見 `records/PRESENTATION_P6B_2_BOUNDED_ASSET_DECODER_CONTRACT_2026-12-06.md`。P6b.2–P6b.5 已依序 ACCEPTED；後續 P6b.6.2/P6b.6.3/P6b.6.4 已依主計畫完成；目前唯一 NEXT 以檔首 master-plan 狀態為準。
- **W4.9-P6b.2 ACCEPTED（Bounded asset decoder contract）**：新增 `runtime/asset_decode.py` 的 `DecodeLimits`、`DecodeRequest`、`DecodedImage`、`AssetDecoder` protocol 與 `AssetDecodeService`。預設限制 encoded 16 MiB、4096×4096、4,194,304 pixels、16 MiB RGBA、1 frame、64 KiB metadata。decode 前重驗 license/media allowlist/length/SHA-256；decode 後驗 output type/dimensions/pixel/byte/frame/metadata/pixel format 與 manifest dimension/color claims。初期只允許 PNG/JPEG/WebP identifiers，SVG 排除；無 native codec，僅 fake decoders。Output unpremultiplied RGBA8，color transform 延後 P6b.5。原 focused suite **27 passed in 0.06s**；expanded asset/decode rerun **47 passed in 0.07s**；compile/diff check 通過。無 filesystem/native codec/display/GPU/hardware tests。詳見 `records/PRESENTATION_P6B_2_BOUNDED_ASSET_DECODER_CONTRACT_2026-12-06.md`。P6b.3 async asset lifecycle 已 ACCEPTED，後續 P6b.4/P6b.5 亦已接受；後續 P6b.6.2/P6b.6.3/P6b.6.4 已依主計畫完成；目前唯一 NEXT 以檔首 master-plan 狀態為準。

- **W4.9-P6b.3.0 ACCEPTED（Async asset lifecycle/fallback contract — design only）**：定義 AssetKey coalescing、request lease/refcount、scene generation fencing、stale completion rejection、bounded pending/inflight jobs、encoded/decoded byte reservation、per-tick worker budget、zero-budget no-op、explicit PENDING/READY/FAILED/CANCELLED/STALE outcomes 與保留 bounds/semantics/alt text 的 fallback；失敗不取代 PresentationSupervisor last-known-good frame。worker 為 injected nonblocking `start/step/cancel` protocol，deterministic coordinator 無 thread。要求 AssetDecodeService 提供 pure manifest/output validators，保留 sync APIs。未改 runtime/未執行測試。詳見 `docs/ASYNC_ASSET_LIFECYCLE_CONTRACT.md`。**NEXT：W4.9-P6b.3.1 deterministic async asset coordinator**。

- **W4.9-P6b.3.1 ACCEPTED（Deterministic asynchronous asset coordinator）**：新增 `runtime/asset_async.py::AssetAsyncCoordinator`，支援 bounded queued/inflight/retained jobs、encoded/decoded reservations、coalesced AssetKey、per-consumer lease/refcount、final-lease cancellation、scene generation fencing/stale rejection、bounded scene registry、round-robin worker steps、`ResourceBudget.asset_decode_budget_kib_per_tick`、zero-budget no-op、explicit pending/ready/failed/cancelled/stale outcomes 與保留 alt text/bounds/semantics 的 fallback。`AssetDecodeService` 增加純 `validate_manifest()` / `validate_decoded()`，async pump 不呼叫同步 decoder。**27 focused async tests passed in 0.06s；185 expanded Presentation/resource-budget tests passed in 0.26s**。無 tmp_path/filesystem/thread/native codec/display/GPU/VM/hardware tests。詳見 `docs/ASYNC_ASSET_LIFECYCLE_CONTRACT.md` 與 `records/PRESENTATION_P6B_3_1_ASYNC_ASSET_COORDINATOR_2026-12-06.md`。P6b.4 text shaping 與 P6b.5 color management 已 ACCEPTED；後續 P6b.6.2/P6b.6.3/P6b.6.4 已依主計畫完成；目前唯一 NEXT 以檔首 master-plan 狀態為準。No commit/push.

- **W4.9-P6b.4 ACCEPTED（Bounded text shaping contract）**：新增 `runtime/text_shaping.py` 與 `docs/TEXT_SHAPING_CONTRACT.md`。`FontFaceRef` 綁定 TTF/OTF/WOFF2 `AssetManifest`，檢查 approved license、version/hash、font bytes；`TextRun` 保留原始 logical text/hash、script/language/direction/features；injected `TextShaper` 回傳 `ShapedText`，可由多個 font-selected `GlyphRun` 分段覆蓋同一來源文字。Source segments 必須依 logical order 完整分割原文；glyph cluster 是 Unicode scalar 半開區間，run 內 glyph order 可為 RTL visual order；支援 ligature/multi-scalar cluster。`TextShapeService` 驗證 fallback chain、source/context、cluster mapping、glyph/run/output/work budgets。預設 input 16 KiB/4,096 scalars/8,192 glyphs/32 runs/8 fallback fonts/512 KiB output/32,768 reported work units/16 MiB font bytes。**31 focused text-shaping tests passed in 0.05s；216 expanded P6b/Presentation/resource-budget tests passed in 0.29s**；selected compile/diff check passed。無 native font parser/shaper、bidi paragraph engine、grapheme segmenter、rasterizer/filesystem/display/GPU/kernel/VM/hardware tests。Work units 為 provider-reported accounting，不是 CPU sandbox。詳見 `docs/TEXT_SHAPING_CONTRACT.md`、`records/PRESENTATION_P6B_4_TEXT_SHAPING_CONTRACT_2026-12-06.md`。P6b.5 color management interface 已 ACCEPTED；**NEXT：W4.9-P6b.6 bounded Presentation integration**。No commit/push。

- **W4.9-P6b.5 ACCEPTED（Color management interface and CPU reference）**：新增 `runtime/color_management.py`、`docs/COLOR_MANAGEMENT_CONTRACT.md` 與 static audit `research/PRESENTATION_COLOR_PIPELINE_BOUNDARY_AUDIT_2026-12-06.md`。支援 sRGB/linear-sRGB/Display-P3/linear-Display-P3；immutable RGBA8 `ColorBuffer`；straight/linear-premultiplied alpha；injected `ColorTransformer` 與 bounded `ColorTransformService`；D65 CPU reference 使用 sRGB transfer、XYZ primaries matrix、linear-light unpremultiply/convert/clip/premultiply/encode、round-half-up。預設 4096×4096、4,194,304 pixels、16 MiB、24 work units/pixel。**22 focused color tests passed in 0.04s；238 expanded P6b/Presentation/resource-budget tests passed in 0.34s**；selected compile/diff check passed。無 ICC/HDR/monitor/GPU/display/kernel/VM/hardware integration。既有 `SoftwareRasterizer` 未修改，其 `_premultiply()`/`_blend()` 仍為 byte-domain，不能宣稱 linear-light blending；P6b.6 必須連同 PixelSurface 色彩空間與 alpha metadata 一起遷移。詳見 `docs/COLOR_MANAGEMENT_CONTRACT.md`、`research/PRESENTATION_COLOR_PIPELINE_BOUNDARY_AUDIT_2026-12-06.md`、`records/PRESENTATION_P6B_5_COLOR_MANAGEMENT_INTERFACE_2026-12-06.md`。**NEXT：W4.9-P6b.6 bounded Presentation integration**。No commit/push。

- **W4.9-P6b.6.0 ACCEPTED（Presentation integration boundary audit）**：盤點 AssetRef 缺 version、AssetCatalog 缺 exact AssetRef resolver、AssetAsyncCoordinator 未接 SceneFrame、SceneGraph 未把 semantics/text 傳至 DrawCommand、SoftwareRasterizer 不支援 asset image/glyph、PixelSurface 缺 color-space/alpha metadata、PresentationSupervisor 未管理 frame resource leases。整合拆成 P6b.6.1 exact asset resolver + async asset/color preparation、6.2 linear-sRGB PixelSurface/image blit/blend、6.3 text/semantics + fake glyph masks、6.4 last-known-good/resource lease handoff、6.5 final bounded acceptance。詳見 `research/PRESENTATION_P6B6_INTEGRATION_BOUNDARY_AUDIT_2026-12-06.md` 與 `plans/MAINSPACE_PRESENTATION_P6B_PLAN.md`。P6b.6.1 已 ACCEPTED；後續 P6b.6.2–P6b.6.4 已依主計畫完成；目前唯一 NEXT 以本檔檔首 master-plan 狀態為準。No hardware access; no commit/push。

- **W4.9-P6b.6.1 ACCEPTED（Exact asset resolution and async color preparation）**：`AssetRef` 新增 optional `version`（放在舊 positional prefix 後），`AssetLoader.to_ref()` 填入 manifest version；`AssetCatalog.resolve_ref()` 有 version 時 exact resolve，無 version 時只接受唯一 `(asset_id, content_hash)`，並檢查 core/optional metadata claims。新增 `runtime/presentation_asset_pipeline.py::PresentationAssetPreparer`，frame-scoped per-node async leases、scene generation fencing、cooperative pump/poll、READY unpremultiplied decoded RGBA8 轉為 linear-sRGB/linear-premultiplied working `ColorBuffer`、unknown color-space/failure fallback、explicit `release_frame()` / `forget_scene()`。新增 128 assets/frame 與 16 MiB prepared RGBA/frame 上限。若整幀請求都遭 coordinator capacity backpressure，回報 `BACKPRESSURED` 且不推進 generation；部分 admission 時成功 lease 建立新 generation，未准入節點保留 capacity fallback。同資產跨 generation 時先掛新 lease 再清理舊 lease。Duplicate node IDs 在 lease publication 前拒絕。Fallback 保留 bounds/clip/opacity/z/alt text；STALE/BACKPRESSURED 不可發布。**25 focused pipeline tests passed in 0.08s；267 expanded P6b/Presentation/resource-budget tests passed in 0.36s**；selected compile/diff check passed。尚未接 SoftwareRasterizer/PixelSurface 或 PresentationSupervisor；pending frame 不得提交。無 native codec/font engine/display/GPU/kernel/VM/hardware tests。詳見 `docs/PRESENTATION_PIPELINE_INTEGRATION_CONTRACT.md`、`records/PRESENTATION_P6B_6_1_ASSET_COLOR_PREPARATION_2026-12-06.md`。後續 P6b.6.2–P6b.6.4 已依主計畫完成；目前唯一 NEXT 以本檔檔首 master-plan 狀態為準。No commit/push。

- W4.9 P6b.6.2 Linear-sRGB PixelSurface / image blit / blend 已 ACCEPTED：`runtime/rasterizer.py` 加入色彩空間與 alpha metadata、sRGB→linear fill/background、linear-premultiplied source-over、prepared ColorBuffer image blit（bounds/clip/opacity/z-order/source rect/nearest-neighbor）；216 selected pure/in-memory Presentation/P6b tests passed，py_compile/git diff --check passed。輸出是 8-bit linear working surface，不是 display-ready sRGB/HDR；未執行 filesystem/native codec/font/thread/GPU/display/kernel/VM/hardware tests。詳見 `records/PRESENTATION_P6B_6_2_LINEAR_SRGB_RASTERIZER_2026-12-06.md`。

- W4.9 P6b.6.3 Text/Semantics/Glyph Mask 已 ACCEPTED：`runtime/glyph_masks.py` 注入式 provider/service、glyph/dimension/aggregate pixel+byte limits、font identity/glyph ID/cluster/advance preservation；SceneNode→DrawCommand 保留 semantics/ShapedText/style metadata；Rasterizer 接受 prepared glyph masks 並以 linear-sRGB compositing，遵守 clip/opacity/z-order。224 selected pure/in-memory tests passed，py_compile/git diff check passed。Provider 非 sandbox；不含 native font/OS service。詳見 `records/PRESENTATION_P6B_6_3_TEXT_GLYPH_MASKS_2026-12-06.md`。

- W4.9 P6b.6.4 PresentationSupervisor frame/resource lease handoff 已 ACCEPTED：新增 prepared frame submit/poll、active/pending immutable resource views；候選以 application/scene/generation 隔離 lease scope，避免替換畫面時 generation fencing 釋放舊畫面資產；PENDING/STALE/BACKPRESSURED 不提交；只有完全 READY 可提交；READY_WITH_FALLBACK 視為準備失敗，保留 last-known-good、記錄 fallback diagnostics 並釋放 candidate leases；partial admission backpressure 整體拒絕；新畫面提交後才釋放舊 active leases；coalescing/static/stall/failure/close 清理明確；asset fallback diagnostics 保留。234 selected pure/in-memory Presentation/P6b tests passed，py_compile/git diff check passed。無 compositor/display/GPU/driver/kernel/VM/hardware。詳見 `records/PRESENTATION_P6B_6_4_FRAME_RESOURCE_LEASE_HANDOFF_2026-12-06.md`。

- W4.9 P6b.6.5 bounded integration acceptance 已 ACCEPTED：1,200 sequential frame replacements（超過預設 1,024 scene-slot registry）、1,000 candidate coalesces、running-candidate cancellation、cross-app shared AssetKey ownership、partial-admission atomic rollback、active prepared assets → SoftwareRasterizer handoff。Steady state 每次 commit 後為 1 active lease/job/scene slot、0 queued/inflight、0 encoded reservation、fixture 8 decoded bytes；handoff peak ≤2 leases/jobs/scopes；close 後 coordinator counters 全零。**239 selected pure/in-memory Presentation/P6b tests passed in 0.44s**，py_compile/git diff check passed。邏輯 counters 不等同 RSS/native allocator；無 thread/concurrency/native codec/font/GPU/display/driver/kernel/VM/hardware。W4.9 P6b CPU/in-memory reference closed。詳見 `records/PRESENTATION_P6B_6_5_BOUNDED_INTEGRATION_ACCEPTANCE_2026-12-06.md`。
- W4.10 Theme/Design System 專項計畫：`plans/MAINSPACE_THEME_DESIGN_SYSTEM_PLAN.md`；A0/A1/A2/A3/A4/A5 ACCEPTED（A1 schema SPECIFIED；A2 resolver 31 tests；A3 adapters 117-test integration matrix；A4 motion/state 144-test matrix；A5 CPU preview 210-test matrix）；Theme schema 見 `docs/THEME_DESIGN_TOKEN_CONTRACT.md`；W4.10a-A1/B/C/D/E/F/G/H/I 已完成語意／責任／驗收契約凍結（非 runtime）；I Spatial Start 契約新增 12 invariants、20 deterministic scenarios；H 對話式系統說明入口已列為 W4.10b requirement seed；歷史狀態：當時唯一 NEXT 為 W4.12-A7.2；現行排序以本文件頂端與主計畫第 4 節為準；D3G0 App lifecycle adapter scope review 已 ACCEPTED；D3F1 Shell Composition Coordinator 已 ACCEPTED（30 focused tests；229 expanded owner regression）；D3F0A transaction contract scope ACCEPTED，D3F0B shared contract extension ACCEPTED（51 spatial tests）；W4.10a integrated semantic gate ACCEPTED；W4.11 pure-software owners and bounded D3H1 in-memory cross-owner harness are accepted; full platform-facing end-to-end integration remains gated.


## 2026-12-06 — W4.10a-D Visibility & Motion Policy

W4.10a-D **ACCEPTED（documentation/semantic policy only）**。新增 `docs/SPATIAL_VISIBILITY_AND_MOTION_POLICY.md` 與 `records/W4_10A_D_VISIBILITY_AND_MOTION_POLICY_2026-12-06.md`。凍結 visibility state dimensions、opacity/fade、contrast targets、attention classes、Spatial Start axis depth、Conversation viewport fade、bounded/interruption-safe motion、Reduced Motion/Transparency、pinning，以及 OS critical > Presentation continuity > Apps 下的品質降級／恢復次序。`git diff --check` 與 Markdown link audit 結果記錄於驗收紀錄。沒有 runtime、測試、VM/Guest、kernel/namespace/mount、GPU/display/audio/input hardware/device 操作；沒有 commit/push。W4.10a 仍 IN PROGRESS，唯一 NEXT：W4.10a-E Accessibility & Privacy；W4.11 未放行。


## 2026-12-06 — W4.10a-E Accessibility & Privacy

W4.10a-E **ACCEPTED（documentation/semantic contract only）**。新增 `docs/SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md` 與 `records/W4_10A_E_ACCESSIBILITY_AND_PRIVACY_ACCEPTANCE_2026-12-06.md`。凍結 semantic node envelope、immutable/versioned semantic projections、非空間導航、focus/cursor/selection/hover 分離、assistive action owner validation、content classification（unknown defaults sensitive）、reference→metadata→read→AI-context→submit 分階段授權、consent scope/revocation、History/notification/attachment redaction 與 fail-closed degraded behavior。沒有 runtime、測試、VM/Guest、kernel/namespace/mount、GPU/display/audio/input hardware/device 操作或 external AI submission；沒有 commit/push。W4.10a 仍 IN PROGRESS，唯一 NEXT：W4.10a-F Resource & Continuity；W4.11 未放行。


## 2026-12-06 — W4.10a-F Resource & Continuity

W4.10a-F **ACCEPTED（documentation/cross-component semantic contract only）**。新增 `docs/SPATIAL_RESOURCE_AND_CONTINUITY_CONTRACT.md` 與 `records/W4_10A_F_RESOURCE_AND_CONTINUITY_ACCEPTANCE_2026-12-06.md`。F 不重複實作資源仲裁器、Frame Scheduler、PresentationSupervisor/LKG、AssetAsyncCoordinator、SoftwareRasterizer 或 P6b lease pipeline；改為凍結 Spatial Desktop 對既有 P1–P6b/Theme A0–A5 的跨組件整合規則。明確定義 OS critical > Presentation continuity > ordinary Apps、protected logical floors（不虛構數值保留量）、bounded admission/cancellation/backpressure、frame/theme/asset/semantic/display/privacy/consent freshness、privacy/authorization freshness 高於 visual LKG、App/provider/resource/asset/assistive/consent/input/audio/OS failure matrix、ordered degradation、generation-aware atomic recovery、audio/visual/semantic alternatives。數值 platform budgets、runtime enforcement、IPC schema 與 replay/fault matrix 留待後續工作。`git diff --check` 與 Markdown link audit 結果記錄於驗收紀錄。Documentation-only；沒有 runtime、測試、VM/Guest、kernel/namespace/mount/L5、host metrics、GPU/display/audio/input hardware/device 操作或 external AI submission；沒有 commit/push。W4.10a 仍 IN PROGRESS，唯一 NEXT：W4.10a-G Test & Acceptance Model；W4.11 未放行。


## 2026-12-06 — W4.10a-G Test & Acceptance Model

W4.10a-G **ACCEPTED（test architecture / acceptance oracle specification only）**。新增 docs/SPATIAL_DESKTOP_TEST_AND_ACCEPTANCE_MODEL.md 與 records/W4_10A_G_TEST_AND_ACCEPTANCE_MODEL_2026-12-06.md。把 A–F 契約映射為 G0–G4 驗證層級、18 項 cross-contract invariants、26 個 fault-injection scenarios、A–F traceability（原始 G acceptance scope）、純記憶體 fixture/event replay 模型、上游測試證據邊界及日用主機禁止測試類別。靜態 AST 稽核 10 個明確候選測試檔，共 171 個 top-level test functions；未發現 tmp_path/tmpdir fixtures 或直接 filesystem/process calls。這些僅是 Presentation/Theme upstream owner evidence，不代表 Spatial integration 測試。沒有執行 pytest、py_compile 或 runtime。W4.10a 仍 IN PROGRESS；該筆為 G 驗收當時的歷史排序快照（當時 NEXT：W4.10a-H Conversation Timeline），目前唯一 NEXT 以檔首及 Master Plan 第 4 節為準：W4.11-D3A0；W4.10a integrated semantic gate 已 ACCEPTED，W4.11 runtime 仍 gated。git diff --check 與 Markdown link audit 結果見驗收紀錄。無 VM/Guest、kernel/namespace/mount/L5、host metrics、GPU/display/audio/input hardware/device 操作、filesystem-backed tests 或 external AI submission；沒有 commit/push。

## 2026-12-07 — W4.11-D3E1 FocusPolicy pure software owner

W4.11-D3E1 **ACCEPTED**。新增 runtime/focus_policy.py 與 tests/test_focus_policy.py；29 focused pure/in-memory tests passed。FocusPolicy 消費 immutable WindowManagerState 與 trusted Shell FocusScopeSnapshot，擁有唯一 keyboard-focus target，執行 explicit/automatic/OS-preempt/restore arbitration、owner/scope/source generation fencing、bounded idempotency receipts、restoration token 與 safe-anchor fallback。沒有修改 InputRouter、DisplayBroker、WindowManager reducer 或 Shell lifecycle；無 IPC/persistence/process/kernel/VM/hardware。詳見 docs/FOCUS_POLICY_ARCHITECTURE.md 與 records/W4_11_D3E1_FOCUS_POLICY_ACCEPTANCE_2026-12-07.md。下一步唯一 NEXT：W4.11-D3F0A ShellComposition transaction contract scope review。

## 2026-12-07 — W4.11-D3F0 Shell Composition Coordinator scope review

W4.11-D3F0 **ACCEPTED（documentation/static-source review only）**。確認 WindowProjection 僅為 per-window immutable projection，既有 WindowProjectionAck 缺 Shell owner generation、composition revision、transaction identity 與 DisplayMapping binding；SceneGraph 是 draw-list planner，PresentationSupervisor 是 per-App frame/LKG owner，兩者都不是 Shell composition owner。凍結 Shell Composition Coordinator 的唯一 ownership、single-display transaction boundary、z-order/modal/clip/semantic/privacy 邊界及 D3F0A/D3F0B/D3F1 依賴。無 runtime/test、InputRouter/DisplayBroker/PresentationSupervisor 修改、IPC/filesystem/process/kernel/VM/hardware。詳見 docs/SHELL_COMPOSITION_COORDINATOR_SCOPE.md 與 records/W4_11_D3F0_SHELL_COMPOSITION_SCOPE_ACCEPTANCE_2026-12-07.md。唯一 NEXT：W4.11-D3F0A ShellComposition transaction contract scope review。

## 2026-12-07 — W4.11-D3F0A ShellComposition transaction contract scope review

W4.11-D3F0A **ACCEPTED（documentation/static-source review only）**。凍結 shell-composition/1 中立交易契約：ShellCompositionOutcome、ShellCompositionTransactionRef、ShellCompositionAck；交易綁定 Shell owner generation/catalog/policy revisions、WindowManager owner generation/source revision/active Workspace，以及 DisplayMappingRef/provider owner generation/revision。D3F1 不接受任意 partial WindowProjection tuple，而從單一 immutable WindowManagerState 與 exact available DisplayMappingSnapshot 推導完整單顯示器投影集合；SHA-256 fingerprint、Shell owner sequence、bounded replay、獨立 composition_revision 與不宣稱跨 Owner atomicity 均已明確。既有 WindowProjection/WindowProjectionAck 與 spatial/1 不變。D3F0B 僅獲准新增四項 neutral shared values 及純記憶體測試。詳見 docs/SHELL_COMPOSITION_TRANSACTION_CONTRACT_SCOPE.md 與 records/W4_11_D3F0A_SHELL_COMPOSITION_TRANSACTION_SCOPE_ACCEPTANCE_2026-12-07.md。唯一 NEXT：W4.11-D3F0B ShellComposition shared contract extension。


## 2026-12-07 — W4.11-D3F0B ShellComposition shared contract extension

W4.11-D3F0B **ACCEPTED（additive neutral data contracts + pure in-memory tests）**。`runtime/spatial_contracts.py` 新增 `SHELL_COMPOSITION_CONTRACT_VERSION`、`ShellCompositionOutcome`、`ShellCompositionTransactionRef`、`ShellCompositionAck`，保持 `SPATIAL_CONTRACT_VERSION`、既有 WindowProjection／WindowProjectionAck positional constructors 與 import 相容。TransactionRef 驗證版本、256-byte identity、positive sequence/generation/provider/catalog/policy revisions、non-negative WindowManager source revision、exact typed mapping/workspace refs 與 lowercase SHA-256 hex digest；Ack 驗證 exact transaction ref、typed outcome、non-negative composition revision，COMMITTED/DUPLICATE 要求 positive revision。`tests/test_spatial_contracts.py` **51 passed**；spatial + FocusPolicy + WorkspaceService + DisplayMapping + CapabilityPolicy expanded regression **199 passed**；py_compile、git diff --check passed。無 ShellComposition runtime/fingerprint/replay/consumer adapter、IPC/persistence/process/network、compositor/GPU/display/kernel/VM/hardware。詳見 `docs/SPATIAL_OWNER_CONTRACTS.md` 與 `records/W4_11_D3F0B_SHELL_COMPOSITION_SHARED_CONTRACT_ACCEPTANCE_2026-12-07.md`。唯一 NEXT：**W4.11-D3F1 Shell Composition Coordinator pure software owner**。


## 2026-12-07 — W4.11-D3F1 Shell Composition Coordinator

W4.11-D3F1 **ACCEPTED（bounded pure-software in-process owner）**。新增 `runtime/shell_composition.py` 與 `tests/test_shell_composition.py`。Coordinator 以不可變 `WindowManagerState` + exact `DisplayMappingSnapshot` 推導完整單顯示器 WindowProjection（不是採用可能只有 changed windows 的 `RuntimeUpdateResult.projections`）；包括 hidden/ineligible windows，依 WindowRef 排序並重算 eligibility，空集合合法，超過 64 不截斷而回 BACKPRESSURE。驗證 Shell/WM/Workspace/App/DisplayMapping 身分、owner generation、來源與 provider revisions、active Workspace、policy/catalog revisions、mapping availability；計算 canonical UTF-8 JSON/SHA-256，實作 retained duplicate/conflict detection、256 receipt bound、owner-wide sequence high-water、WM/Mapping freshness fencing；以單一 in-process lock 原子提升 per-display immutable snapshot 與 global composition_revision。接受的 Shell `FocusScopeSnapshot` 隨 snapshot 發布，FocusPolicy 仍是唯一鍵盤焦點仲裁者。**30 focused tests passed；spatial + FocusPolicy + Workspace + DisplayMapping + CapabilityPolicy + ShellComposition expanded regression 229 passed**；py_compile、git diff --check passed。限制：未定義/實作 SystemRail/SystemTray/SystemRecovery 幾何、numeric z-order、render/hit/semantic/privacy、Presentation handoff 或 cross-owner atomicity；無其他 owner source changes、persistence/IPC/process/network/hardware。詳見 `docs/SHELL_COMPOSITION_ARCHITECTURE.md` 與 `records/W4_11_D3F1_SHELL_COMPOSITION_ACCEPTANCE_2026-12-07.md`。唯一 NEXT：**W4.11-D3G0 App lifecycle adapter scope review（static only）**。


## 2026-12-07 — W4.11-D3G0 App lifecycle adapter scope review

W4.11-D3G0 **ACCEPTED（static source/contract review only）**。審查 GraphApplicationSupervisor、ApplicationRegistry、shared spatial contracts 與 WindowManager lifecycle reducer/tests。確認現有 snapshot() 是廣泛診斷介面：會讀取 runtime active/loaded node 資料並讀取 process-global RSS；Supervisor 尚無 immutable lifecycle-only snapshot、event cursor、source revision 或 owner generation，且 terminal instance retention 未由 max_instances 限制。D3G1 因此必須先增加 bounded lifecycle-only public export，再由獨立純軟體 adapter 消費；採用既有 AppInstanceRef 精確身份，owner-generation/source-revision fencing、bounded event journal、GAP/RESET/BACKPRESSURE 與完整快照恢復。WindowManager 僅接收 caller-driven lifecycle facts，不得 start/stop/invoke Apps。docs/APP_LIFECYCLE_WINDOW_ADAPTER_SCOPE.md 凍結映射、失效、資源、安全與 D3G1 exact allowlist。僅新增 scope/acceptance 文件並更新計畫/索引；無 runtime/tests 修改，未執行 tests；git diff --check 與 scope audit 通過。無 process telemetry/IPC/filesystem/hardware 操作，無 commit/push。唯一 NEXT：**W4.11-D3G1 App lifecycle owner export and WindowManager adapter**。

## 2026-12-07 — W4.11-D3G1 App lifecycle owner export and WindowManager adapter

W4.11-D3G1 **ACCEPTED（bounded pure-software in-process implementation）**。GraphApplicationSupervisor 新增 lifecycle-only immutable record/snapshot/event/cursor/batch export；owner ID/generation 與單調 source revision；256-event journal、256-record hard bound、GAP/STALE/backpressure；STARTING/RUNNING/STOPPING/FAILED/STOPPED 狀態事實與 close-completion 順序。新增獨立 AppLifecycleAdapter，映射既有 AppInstanceRef/AppRuntimeState，驗證完整快照、owner generation、連續 revision、replay、malformed/foreign input 與 reset-required。WindowManager 仍由 caller 明確呼叫既有 update_app_runtime，不由 adapter 直接修改；無 App start/stop 權限、runtime inspection、process telemetry、persistence、IPC 或硬體。新增 tests/test_supervisor_lifecycle_export.py、tests/test_app_lifecycle_adapter.py、docs/APP_LIFECYCLE_WINDOW_ADAPTER_ARCHITECTURE.md 與 acceptance record。明確 12 檔 owner regression **381 passed**；py_compile、git diff --check 通過。當時唯一 NEXT：**W4.11-D3H0 Cross-owner integration scope/readiness review（static only）**。



## 2026-12-07 — W4.11-D3H0 Cross-owner integration scope/readiness review

W4.11-D3H0 **ACCEPTED（static source/contract review only）**。逐一審查 WorkspaceService、DisplayMappingProvider、PolicyModule/PolicyCapabilityAdapter、WindowManager、FocusPolicy、ShellCompositionCoordinator、GraphApplicationSupervisor/AppLifecycleAdapter 與 PresentationSupervisor 的實際 API、immutable snapshot、owner/generation/revision、request/ack、replay/reset/backpressure 與鎖邊界。確認不存在 global transaction coordinator、共用 lock order 或跨 owner atomic commit；每個 owner 的 revision/generation 獨立，呼叫端必須逐 owner 取得快照、執行 mutation、驗證 ack，再明確傳播；下游失敗不得假稱上游已 rollback。確認 WM update projections 可能僅含 changed windows，Shell composition 必須使用完整 WindowManagerState + exact DisplayMappingSnapshot；FocusPolicy 是唯一 keyboard focus owner；Shell COMMITTED 不代表 Presentation READY/實際顯示；AppLifecycle GAP/STALE 必須 full snapshot reset；Policy revocation generation 必須同步推送至 WM/Workspace。Privacy/consent 與 semantic accessibility 目前只有上游規格，無此切片可用的端到端 runtime owner，不宣稱已實施。新增 `docs/CROSS_OWNER_INTEGRATION_SCOPE.md` 與本 acceptance record，凍結 D3H1 exact allowlist、12 項驗收矩陣及禁止範圍。D3H0 無 runtime/tests 修改、無 pytest/py_compile（static-only）、`git diff --check` 通過；無 IPC/filesystem/device/kernel/VM/hardware，未 commit/push。唯一 NEXT：**W4.11-E1 Bounded software integrated acceptance（explicit 22-file test set only）**。

## 2026-12-07 — W4.11-D3H1 Cross-owner integration replay

W4.11-D3H1 **ACCEPTED（bounded synchronous in-memory integration harness）**。新增 `runtime/spatial_integration_harness.py`，以單一 caller thread 協調 WorkspaceService、DisplayMappingProvider、PolicyModule/PolicyCapabilityAdapter、WindowManagerService、FocusPolicy、ShellCompositionCoordinator、GraphApplicationSupervisor/AppLifecycleAdapter 與 PresentationSupervisor；不新增 canonical owner/global transaction coordinator，未修改既有 owner implementation/shared contracts/owner test modules。實作 Policy generation 分別傳播至 Workspace/WM、部分成功可安全續傳；Workspace create/select/reorder 的 typed decision 與 snapshot propagation；DisplayMapping publish/invalidate/ref catalog propagation；Lifecycle snapshot/events、GAP/STALE reset 與明確 WM runtime update；完整 WindowManagerState + exact mapping Shell composition/replay；Shell scope → FocusPolicy modal preemption；驗證 Shell ack、mapping、source revision 與 app eligible projection 後才 handoff 至 Presentation。下游失敗不假稱全域 rollback；Mapping 更新不暗改既有 geometry；Presentation submit 不等於已呈現。新增 `docs/SPATIAL_CROSS_OWNER_INTEGRATION_ARCHITECTURE.md`、`tests/test_spatial_integration_harness.py` 與 acceptance record。**20 focused integration tests passed；425 selected owner/integration regression tests passed**；py_compile、git diff --check 通過。D3H1 仍不宣稱 cross-owner atomicity、privacy/consent runtime、semantic accessibility、InputRouter、持久化或實際顯示。唯一 NEXT：**W4.11-E1 Bounded software integrated acceptance（explicit 22-file test set only）**。

## 2026-12-07 — W4.11-E0 Integrated acceptance readiness and residual-gap review

W4.11-E0 **ACCEPTED（static source/test inventory only）**。逐項核對 W4.11-A 至 D3H1 的 WindowManager model/runtime/replay、Workspace、DisplayMapping、Capability Policy、FocusPolicy、Shell Composition、App Lifecycle、Presentation，以及 ResourcePriority/ResourceBudget/ResourceDecision/Theme CPU preview 測試證據。確認軟體模型具有明確 owner/generation/revision、replay/reset/backpressure、資源上限、LKG 與 owner-local rollback；D3H1 另有實際 Owner 協調與跨 Owner 失敗恢復測試。確認 `SemanticNode`／`ThemeStateSemantics` 僅為局部資料描述；runtime 無 canonical semantic tree/navigation/assistive bridge、Consent Broker、content classification、redaction fan-out 或 AI-session enforcement。Capability Policy generation 不等於內容 consent。這些功能維持 SPECIFIED/NOT IMPLEMENTED，不由 E1 測試冒充接受。新增 `docs/WINDOW_MANAGER_INTEGRATED_ACCEPTANCE_READINESS.md` 與本 acceptance record，凍結 E1 22 個明確測試檔；AST 共 517 個 top-level test functions（387 個 D3H1 set + 130 個 resource/presentation/theme additions；pytest parametrization 會令實際 collection 數不同）。E0 無 runtime/test source 修改、無 pytest/py_compile；`git diff --check` 與 Markdown link audit 通過。唯一 NEXT：**W4.11-E1 Bounded software integrated acceptance（explicit 22-file test set only）**。

## 2026-12-07 — W4.11-E1 Bounded software integrated acceptance

## 2026-12-07 — W4.12-A0 Accessibility semantic owner and privacy-runtime boundary scope review

W4.12-A0 **ACCEPTED（static owner-boundary review only）**。確認 W4.12 唯一擁有 global semantic tree projection 與獨立 accessibility navigation cursor；component/source owner 保留 business/content state；FocusPolicy 仍是唯一 keyboard focus owner；InputRouter/device/IME 為 W4.13；target owner 必須重新驗證 semantic action；Audio speech/device output 為 W4.14。現有 `SemanticNode`、Scene semantic annotations、`ThemeStateSemantics` 都只是局部資料描述，並非完整 semantic tree/navigation/assistive runtime。確認 runtime 尚無 Consent Broker、content classification、revocation/expiry、redaction-before-fan-out 或 AI-session enforcement；Capability Policy grants 不等於內容 consent。Semantic tree 必須只接收 privacy-filtered values；privacy decision unknown/unavailable 時 fail closed。新增 `plans/MAINSPACE_ACCESSIBILITY_PLAN.md`、`docs/ACCESSIBILITY_RUNTIME_SCOPE.md` 與 acceptance record，凍結 W4.12-A1 exact documentation allowlist。A0 無 runtime/test source 修改、無 pytest/py_compile；`git diff --check` 與 Markdown link audit 通過。唯一 NEXT：**W4.12-A1 Semantic tree contract and snapshot schema review（documentation only）**。


W4.11-E1 **ACCEPTED（bounded in-process software reference owner path）**。依 E0 凍結的 22 個明確測試檔執行完整 pytest 命令，**579 passed in 1.40s**；無目錄級 discovery、無 `-k` 過濾、無清單外測試。涵蓋 WindowManager model/runtime/replay、Workspace、DisplayMapping、Capability Policy、FocusPolicy、Shell Composition、App lifecycle、D3H1 real-owner harness、ResourcePriority/ResourceBudget/ResourceDecision、PresentationSupervisor/AssetPipeline、Theme adapters/CPU preview。未修改 runtime 或既有 test source。這只接受 bounded software evidence；不代表 Consent/Classification/Redaction/AI-session privacy enforcement、semantic tree/navigation/assistive bridge、InputRouter、持久化、cross-owner atomicity、compositor/GPU 或實際顯示已完成。新增 acceptance record `records/W4_11_E1_INTEGRATED_SOFTWARE_ACCEPTANCE_2026-12-07.md`。`git diff --check` 與 Markdown link audit 通過；無 filesystem/device/process/IPC/network/VM/kernel/hardware 操作，未 commit/push。W4.11 完成於 bounded in-process software reference maturity。唯一 NEXT：**W4.12-A0 Accessibility semantic owner and privacy-runtime boundary scope review（static only）**。

## 2026-12-07 — W4.12-A1 Semantic tree contract and snapshot schema

W4.12-A1 **ACCEPTED（schema/design only）**。新增 `docs/ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md`，凍結 `semantic-tree/1`：SemanticTreeRef／SemanticNodeRef／SemanticSourceRef／opaque PrivacyDecisionRef；typed roles/states/actions/relations/live policy；immutable SemanticNodeSnapshot／SemanticTreeSnapshot 與 source revision/generation；獨立 AccessibilityCursorSnapshot；target-owner revalidated SemanticActionRequest/Ack；SemanticTreeEventBatch 的 OK/GAP/STALE/UNAVAILABLE/BACKPRESSURE 與 snapshot reset；bounded AnnouncementIntent（Audio/W4.14 負責輸出）；以及 node/depth/source/relation/action/text/event/announcement quotas。隱私決策缺失或 stale 時只允許安全 generic/redacted projection；Accessibility 不建立或解讀 consent。新增 A1 acceptance record，凍結 A2 exact allowlist：純 in-memory semantic tree model 與 tests、architecture/acceptance docs、plan/status indexes；synthetic privacy receipts only，不讀真實內容、不接 target owners、不做 cursor/navigation runtime。無 runtime/tests 修改、無 pytest/py_compile；`git diff --check` 通過。唯一 NEXT：**W4.12-A2 Pure in-memory semantic tree model**。

## 2026-12-07 — W4.12-A2 Pure in-memory semantic tree model

W4.12-A2 **ACCEPTED（pure immutable in-memory model）**。新增 `runtime/accessibility_semantic_tree.py` 與 `tests/test_accessibility_semantic_tree.py`。實作 semantic-tree/1 typed identity/provenance、role/state/action/relation/disclosure、immutable node/tree snapshots、source/generation fencing、logical order、privacy envelope shape、tree reachability/child/containment cycle checks、node/source/depth/action/relation/child/text quotas、atomic snapshot promotion、contiguous event upsert/remove reducer、exact replay/conflict/GAP/STALE、bounded event journal/receipts 與 high-water eviction fencing。**30 focused tests passed；23-file selected compatibility regression 609 passed in 1.42s**；py_compile 通過。未實作 live semantic tree owner、source adapters、navigation cursor、target action bridge、announcement/Audio 或 Privacy/Consent authority；privacy receipt 只作 opaque structural reference，無 authenticity/freshness 驗證。A1 contract 的 `SemanticDisclosureKind` 是一項 additive docs-only clarification，已記錄於 A1 acceptance amendment。新增 `docs/ACCESSIBILITY_SEMANTIC_TREE_MODEL.md` 與 A2 acceptance record。無 real content/filesystem/IPC/network/device/kernel/VM/hardware 操作；未 commit/push。唯一 NEXT：**W4.12-A3.1 Semantic Tree owner/source projection adapter scope review（static only）**。

## 2026-12-07 — W4.12-A3.0 Semantic Tree owner/source projection scope review

W4.12-A3.0 **ACCEPTED（static source/API review only）**。檢查 WindowManager、Workspace、DisplayMapping、FocusPolicy、ShellComposition、App lifecycle、Theme、Presentation 與 A2 semantic model 的實際 API。確認目前 owner 僅提供 domain snapshots，沒有通用、已完成隱私過濾的 semantic-fragment provider；Theme/Scene hints 也不是 global tree；A2 `PrivacyDecisionRef` 不驗證 authenticity/scope/freshness/revocation。凍結 A3.1 為單一 in-process SemanticTreeOwner、trusted typed source provider registry/protocol、窄化 projection adapter、完整 candidate 驗證與 owner-local atomic promotion。Provider reads 必須在 tree lock 外；跨 Owner revisions 不構成 global atomic snapshot。只允許可信 static-public 或 safe redacted generic projection；dynamic/user-derived values 必須等獨立 Privacy/Consent owner 才能發布。新增 `docs/ACCESSIBILITY_TREE_OWNER_SCOPE.md` 與本 acceptance record；A3.0 無 runtime/tests 修改、無 pytest/py_compile；`git diff --check` 通過。唯一 NEXT：**W4.12-A3.1 bounded in-process Semantic Tree owner and typed provider adapter**。


## 2026-12-07 — W4.12-A3.1 Semantic Tree owner/provider adapter
## 2026-12-07 — W4.12-A4.1 Accessibility Navigation cursor owner

W4.12-A4.1 **ACCEPTED（bounded pure in-process cursor owner）**。新增 `runtime/accessibility_navigation.py` 與 `tests/test_accessibility_navigation.py`。實作獨立 AccessibilityCursorRef/Snapshot/Revision、explicit full SemanticTreeSnapshot update/rebase、required exact OS SystemRail/SystemTray/recovery landmark refs、trusted safe anchor、deterministic logical depth-first traversal、non-wrapping NEXT/PREVIOUS、PARENT/FIRST_CHILD/LANDMARK/FIRST/LAST/HOME/END/MOVE_TO_NODE、hidden subtree/separator skip、disabled discoverability、exact node preservation、removed/hidden node fallback、tree-generation reset、cursor/tree revision fencing、request idempotency/conflict/stale/high-water 與 bounded receipts。沒有 FocusPolicy/InputRouter/target action/Audio side effects。**32 focused tests passed；explicit 7-file navigation/tree/focus/theme/spatial regression 194 passed in 0.33s**；py_compile 通過。新增 architecture/acceptance docs。未實作 A5 target action bridge、A6 announcement/audio、Privacy/Consent、screen reader/native API 或 platform conformance。`git diff --check` 與 Markdown link audit 通過；未 commit/push。當時唯一 NEXT：**W4.12-A5.0 Semantic action request and target-owner revalidation scope review（static only）**。

## 2026-12-07 — W4.12-A4.0 Accessibility Navigation cursor scope review

W4.12-A4.0 **ACCEPTED（static owner/API scope review only）**。審查 A2 SemanticTreeSnapshot/A3.1 `SemanticTreeOwner.snapshot()`、W4.11 FocusPolicy 與 W4.13 InputRouter 邊界，確認 A4.1 應只擁有獨立 accessibility cursor 與 deterministic semantic traversal；不能隱式移動鍵盤焦點、視覺 selection、pointer capture、Workspace selection 或執行 target action。凍結 non-wrapping NEXT/PREVIOUS、PARENT/FIRST_CHILD、landmark traversal、hidden/separator skip、disabled node remains discoverable、stable SemanticNodeRef preservation、node disappearance fallback、tree-generation reset、explicit full-snapshot rebase、bounded replay receipts，以及 trusted OS SystemRail/SystemTray/recovery landmark refs。A4.1 必須透過明確 snapshot input，不讀 A3.1 private event journal、不修改 A2/A3.1/FocusPolicy/InputRouter。新增 `docs/ACCESSIBILITY_NAVIGATION_CURSOR_SCOPE.md` 與本 acceptance record，凍結 `runtime/accessibility_navigation.py`、`tests/test_accessibility_navigation.py`、architecture/acceptance docs 與 indexes 的 exact A4.1 allowlist。A4.0 無 runtime/tests 修改、無 pytest/py_compile；`git diff --check` 通過。唯一 NEXT：**W4.12-A4.1 bounded in-process Accessibility Navigation cursor owner**。


W4.12-A3.1 **ACCEPTED（bounded in-process reference owner）**。新增 `runtime/accessibility_tree_owner.py` 與 `tests/test_accessibility_tree_owner.py`：immutable typed `SemanticSourceFragment`、immutable sorted trusted `SemanticSourceRegistry`、`SemanticSourceBinding` generation/trust boundary、`SemanticProjectionAdapter`、STATIC_PUBLIC trust gate、binding-approved REDACTED generic labels、PRIVACY_FILTERED fail-closed、OS_CRITICAL trusted registration、source generation/revision freshness checks、deterministic multi-provider composition、A2 full candidate validation、initial snapshot + contiguous event promotion、unchanged DUPLICATE、provider failure/invalid/stale/quota failure preserve previous snapshot。Provider reads outside owner state lock; refresh calls serialized; no cross-owner atomicity. Tests: **25 focused owner tests passed**；expanded 24-file selected suite (W4.11-E1 + A2 semantic model + A3.1 owner) **634 passed in 1.45s**；`py_compile`、`git diff --check` 通過。No existing A2 model, shared contract, canonical owner or existing test file modified. A3.2 live component adapters remain blocked until real typed semantic source APIs and independent Privacy/Consent authority exist. 唯一 NEXT：**W4.12-A4.0 independent Accessibility Navigation cursor scope review（static only）**；cursor remains separate from FocusPolicy and all target actions. Acceptance: `records/W4_12_A3_1_SEMANTIC_TREE_OWNER_ACCEPTANCE_2026-12-07.md`.


## 2026-12-07 — W4.12-A5.0 Semantic action / target-owner revalidation scope

W4.12-A5.0 **ACCEPTED（static owner/API review only）**。檢查 A2 SemanticActionKind/Ref、WindowManager model/runtime/replay、PolicyCapabilityAdapter/PolicyModule、WorkspaceService 與 FocusPolicy 的實際 API。確認 WindowManager 與 WorkspaceService 已有 exact requester/target owner generation、request fingerprint/idempotency、policy generation、capability subject binding、sequence high-water 與 bounded receipts；但 A2 尚無可執行的 SemanticActionRequest/Ack，也沒有 canonical action registry 或 trusted typed target-ref resolver。只有 ACTIVATE 有可能映射至 WindowManager.activate_window，且必須先證明 exact WindowRef binding 並對該請求重新查詢 canonical PolicyModule；Workspace prerequisite 與 FocusPolicy transfer 是獨立 request/ack。SET_VALUE、EXPAND、COLLAPSE、SCROLL_FORWARD/BACKWARD、DISMISS 缺少通用 typed target-owner API，全部保持 unavailable。凍結 A5.1 request/ack envelope、失效／重播／授權規則、unsupported-action 行為與 exact allowlist；見 docs/ACCESSIBILITY_ASSISTIVE_ACTION_SCOPE.md、records/W4_12_A5_0_ACCESSIBILITY_ACTION_SCOPE_ACCEPTANCE_2026-12-07.md。A5.0 無 runtime/tests 修改、無 pytest/py_compile；git diff --check 通過。未 commit/push。唯一 NEXT：**W4.12-A5.2 Trusted WindowRef resolver and WindowManager activation adapter scope review（static/API review first）**。


## 2026-12-07 — W4.12-A5.1 Typed assistive action bridge

W4.12-A5.1 **ACCEPTED（bounded protocol/reference bridge only）**。新增 runtime/accessibility_action_bridge.py 與 tests/test_accessibility_action_bridge.py。橋接器綁定 canonical A3.1 SemanticTreeOwner 並自行讀取/重查 current snapshot；驗證 exact tree/node/action membership、固定 session requester/generation、request identity/fingerprint/idempotency/sequence、bounded in-flight/receipts、exact typed WindowRef identity、PO_WINDOW_ACTIVATE policy decision binding 與 target acknowledgement pass-through。Policy/target/resolver ports 在 bridge lock 外執行；缺少 ports、DENY/DEFER、stale tree/target、unsupported action、錯誤 ack 均 fail-closed。**13 focused tests passed**；py_compile 與 git diff --check 通過。重要限制：目前沒有 production trusted WindowRef resolver 或 WindowManager activation adapter，故 live ACTIVATE 尚未實作；測試 ports 只是 protocol doubles，不代表 PolicyModule/WindowManager 已整合。SET_VALUE/EXPAND/COLLAPSE/SCROLL/DISMISS 仍 UNAVAILABLE；Workspace prerequisite、FocusPolicy transfer 仍分離。新增 docs/ACCESSIBILITY_ASSISTIVE_ACTION_ARCHITECTURE.md 與本 acceptance record；只修改 A5.1 allowlist，未改既有 owner/shared contracts；未 commit/push。唯一 NEXT：**W4.12-A5.2 Trusted WindowRef resolver and WindowManager activation adapter scope review（static/API review first）**。


## 2026-12-07 — W4.12-A5.2 Trusted WindowRef resolver and WindowManager activation adapter scope review

W4.12-A5.2 **ACCEPTED（static/API review only）**。已確認可信解析來源存在：注入的 canonical WindowManagerService.snapshot() 回傳 immutable WindowManagerState，可從現有 WindowRecord.ref 精確比對 owner/object/per-window generation，且不必由語意描述字串自行建構 WindowRef。正式 ACTIVATE 路徑可沿用 PolicyCapabilityAdapter.decide_window() 與 WindowManagerService.activate_window()；WindowManager reducer 仍會獨立驗證 owner generation、policy generation、request/fingerprint/requester、capability、subject generation、replay/sequence 與當前視窗/Workspace/Display/App 前置條件。特別凍結 WindowRef.generation（視窗 subject generation）與 WindowManagerState.window_owner_generation（wm-model/2 RequestRef target generation）不可混用。A5.1 bridge policy metadata 尚缺 WindowManager owner generation/reason code；target ack 尚缺 typed WorkspaceSelectionRequest/FocusRequest passthrough；A5.3 必須補足。Requester identity 只能由 trusted in-process composition 注入；目前沒有獨立 authenticated AssistiveSession owner，亦無 durable replay。新增 docs/ACCESSIBILITY_WINDOW_ACTIVATION_ADAPTER_SCOPE.md 與本 acceptance record；本切片 static only，未改 runtime/tests，未執行測試，未 commit/push。唯一 NEXT：**W4.12-A5.3 Bounded WindowManager ACTIVATE adapter implementation**。


## 2026-12-07 — W4.12-A5.3 Bounded WindowManager ACTIVATE adapter

W4.12-A5.3 **ACCEPTED（bounded in-process software integration）**。新增 runtime/accessibility_window_activation.py 與 tests/test_accessibility_window_activation.py。正式 resolver 僅從 canonical WindowManagerService.snapshot() 取得現存 WindowRecord.ref，精確比對 owner/object/per-window generation；不從語意字串建構 WindowRef。Policy port 使用 PolicyCapabilityAdapter.decide_window()，每個新請求重新查詢 PolicyModule，並把 WindowManager owner generation 與原始 reason_code 綁定在 assistive-action/2 ActionPolicyDecision。Target port 重建相同 wm-model/2 RequestRef/CapabilityDecision，呼叫 WindowManagerService.activate_window()；WindowManager reducer 最後重驗 policy/owner/subject generation、request/fingerprint/replay/sequence 與視窗/Workspace/Display/App 狀態。ActionTargetAck 新增 typed WorkspaceSelectionRequest、FocusRequest 與 target revision；DEFERRED 明確保留 Workspace prerequisite，ACCEPTED 保留獨立 FocusRequest，沒有自動選 Workspace、移交焦點或重試。ACTIVATE 參數目前不支援，非空參數 fail closed。**10 A5.3 專項測試通過；A5.1+A5.3 共 26 focused tests 通過**；py_compile、git diff --check 通過。Requester identity 僅由 trusted in-process composition 注入；沒有 OS-level AssistiveSession authentication、durable replay、platform screen reader、Privacy/Consent、InputRouter、Audio 或 hardware claim。未修改既有 WindowManager/Policy/Workspace/Focus/spatial owner/shared contracts；未 commit/push。唯一 NEXT：**W4.12-A6.0 Assistive output intent scope review（static/API review first）**。


## 2026-12-07 — W4.12-A6.0 Assistive output intent scope review

W4.12-A6.0 **ACCEPTED（static/API review only）**。確認 AnnouncementIntent 僅存在於 A1 design contract，尚無 runtime type/queue/receipt ledger/consumer adapter。SemanticLivePolicy 提供 NONE/POLITE_STATUS/PROGRESS/ACTION_REQUIRED/OS_CRITICAL；TreeOwner 只允許明確 STATIC_PUBLIC source，REDACTED 不可公告，PRIVACY_FILTERED 仍被阻擋，OS_CRITICAL 必須 trusted OS source。Theme announce/severity 是 presentation metadata，不能授權公告；AudioCue 是 asset-backed，AudioMixer 目前只接 MockAudioSink，沒有 TTS 或實體輸出。A6.1 凍結為 exact current STATIC_PUBLIC node.name only、fixed live-policy severity、128/256 pending quota、256/512 receipt quota、exact-node progress/status coalescing、critical/action-required 不可 silent replace、bounded pull/read/ack；不接 Audio、不實作 TTS/screen reader、不繞過 Privacy/Consent。新增 docs/ACCESSIBILITY_ASSISTIVE_OUTPUT_SCOPE.md 與本 acceptance record；static only，未改 runtime/tests、未執行測試、未 commit/push。唯一 NEXT：**W4.12-A6.1 Bounded AnnouncementIntent queue and publication adapter**。


## 2026-12-07 — W4.12-A6.1 Bounded AnnouncementIntent queue

W4.12-A6.1 **ACCEPTED（bounded in-process intent publication only）**。新增 runtime/accessibility_announcements.py 與 tests/test_accessibility_announcements.py。Queue 僅接受 canonical SemanticTreeOwner 當前快照中 exact STATIC_PUBLIC node、非 NONE SemanticLivePolicy，並於 admission 前重查 tree/node/revision；文字只取 node.name（最多 256 字），不讀 description/value/呼叫端文字。Intent 綁定 tree/node/source owner/generation/revision、STATIC_PUBLIC provenance、live policy、固定 severity、locale、event ID/dedup key。OS_CRITICAL 需要 exact trusted_os_source。精確 replay 去重；PROGRESS/POLITE_STATUS 只在相同 node/policy/locale 且新 revision 時 coalesce；ACTION_REQUIRED/OS_CRITICAL 不可 silent replace。Pending 128 default/256 hard、receipt 256/512、tracked key 4096/8192；bounded immutable read batch 於讀取時重驗 source eligibility；stale POLITE_STATUS/PROGRESS 不回傳，ACTION_REQUIRED/OS_CRITICAL 僅在 exact source 仍 public 時保留；exact ack、容量滿 BACKPRESSURE、不 silent eviction。**20 focused tests passed**。沒有 AudioMixer/AudioCue/TTS/screen reader/captions/device/physical output；Privacy/Consent 未實作，故 dynamic/user-derived/PRIVACY_FILTERED/REDACTED 不公告；無 durable/cross-process queue。新增 docs/ACCESSIBILITY_ANNOUNCEMENT_ARCHITECTURE.md 與 acceptance record；未修改既有 SemanticTree/TreeOwner/Audio/Presentation/Theme/Privacy owner/shared contracts；未 commit/push。唯一 NEXT：**W4.12-A7.0 Bounded accessibility integration acceptance scope review（static/API review first）**。


## 2026-12-07 — W4.12-A7.0 Bounded accessibility integration acceptance scope

W4.12-A7.0 **ACCEPTED（static/API review only）**。已確認 A0–A6.1 可透過 test-only composition 使用現有 in-process owners 進行整合驗收，不需新增 production orchestrator 或修改 shared contract。凍結 13 scenarios：SemanticTreeOwner/model、NavigationOwner、ActionBridge/Policy/WindowManager ACTIVATE、Workspace/Focus follow-up 分離、AnnouncementQueue freshness/dedup、privacy fail-closed 與 resource bounds。明確發現 WorkspaceSelectionRequest 尚非 WorkspaceRequestRef/WorkspaceDecision、FocusRequest 尚非 FocusTransitionRequest，均無 production translation adapter；A7.1 驗收要求保留它們為 typed output，不得自動執行（已由 A7.1 驗證）。A3.2 仍受 Privacy/Consent 與 typed component source APIs 阻擋；Audio、InputRouter、platform AT/WCAG、hardware 不納入。新增 docs/ACCESSIBILITY_INTEGRATION_ACCEPTANCE_SCOPE.md 與本 acceptance record；static only，未改 runtime/tests，未執行測試，未 commit/push。唯一 NEXT：**W4.12-A7.1 Deterministic in-process accessibility integration acceptance tests**。

## 2026-12-07 — W4.12-A7.1 Deterministic in-process integration acceptance

W4.12-A7.1 **ACCEPTED（bounded in-process software integration only）**。新增 `tests/test_accessibility_integration_acceptance.py`，使用既有真實 in-process owners 與 synthetic static-public fixtures，驗證 SemanticTreeOwner/model snapshot provenance、獨立 NavigationOwner、source revision promotion、exact ACTIVATE 經 WindowRef resolver/PolicyCapabilityAdapter/WindowManager、exact replay、Workspace DEFERRED typed output 不自動執行、FocusRequest 保留為獨立輸出、AnnouncementIntent name-only/dedup/freshness、REDACTED invalidation 與 PRIVACY_FILTERED fail-closed。**5 focused integration tests passed；12-file selected cross-owner/accessibility regression 321 passed in 0.40s**。未修改 runtime、既有 owner/test modules 或 shared contracts；無 production orchestrator、cross-owner atomicity、Workspace/Focus translator、Privacy/Consent、Audio、InputRouter、platform AT/WCAG、IPC、persistence、kernel/VM/hardware。新增 `docs/ACCESSIBILITY_INTEGRATION_ACCEPTANCE_ARCHITECTURE.md` 與 acceptance record；`py_compile` 與 `git diff --check` 均通過。當時唯一 NEXT：**W4.12-A7.2 Final accessibility readiness and residual-gap review（static only）**；此包現已接受，現行唯一 NEXT 為 W4.13。


## 2026-12-07 — W4.12-A7.2 Final accessibility readiness review

W4.12-A7.2 **ACCEPTED（static review）**。**歷史快照：本段當時列出的 W4.13-A0 為唯一 NEXT，已由後續 A1/A2/A3.0/A3.1 進度取代；目前唯一 NEXT 以本檔最上方為準。** W4.12 現接受於 **bounded in-process accessibility software reference pipeline** 成熟度：semantic-tree/1 model、typed source provider seam/tree owner、independent navigation cursor、typed action bridge、exact parameter-free WindowManager ACTIVATE adapter、bounded STATIC_PUBLIC AnnouncementIntent queue 與 test-only integration acceptance 已完成。歷史證據：A2 30/609；A3.1 25/634；A4.1 32/194；A5.1 13；A5.3 10（A5.1+A5.3 23）/296；A6.1 20/316；A7.1 5/321。測試集合重疊，不可相加；321 是明確 selected regression，不是全 repo suite。A7.2 static-only，未執行測試，未修改 runtime/tests/shared contracts。Residual gates G1–G10：Privacy/Consent authority、A3.2 live component semantic adapters、Workspace/Focus typed translators、authenticated AssistiveSession/durable replay、W4.13 InputRouter、W4.14 Audio consumer/output、native platform accessibility/WCAG、其他 action kinds、cross-owner snapshot/deadline semantics、wire/process compatibility。A7.1 navigation integration test未直接建立 FocusPolicy/WindowManager 做 before/after snapshot 比對，故不過度宣稱直接整合 side-effect assertion；owner/API 分離與各自 suites 支持邊界。修正 A6.1 architecture test count 19→20。詳見 `docs/ACCESSIBILITY_READINESS_AND_GAPS.md` 與 acceptance record。**W4.12 ACCEPTED at bounded in-process software reference maturity; not production/platform/WCAG ready. 唯一 NEXT：W4.13 InputRouter scope/contract review（static first）。**


## 2026-12-07 — W4.13-A0 InputRouter static scope review

W4.13-A0 **ACCEPTED（static source/contract review only）**。確認 runtime/inputrouting.py 是 legacy prototype：持有第二套 mutable focus/grab，set_focus() 直接呼叫 DisplayBroker.set_focus()；單一 grab 無條件攔截所有事件；事件沒有可信 provider/device identity、generation、monotonic sequence/clock domain、mapping generation、cancel/replay；mutable payload 無 typed limits；deque(maxlen) 靜默淘汰舊事件；timestamp 使用 wall clock。凍結 InputRouter 僅擁有 normalized event ingress、device/stream lifecycle、per-pointer capture lease、bounded queues、replay receipts/cancellation；FocusPolicy 是唯一 keyboard-focus owner，Shell/DisplayMapping/WindowManager/Workspace/Accessibility 各自保有 canonical authority。W4.10a §5.1 precedence 不可重排：OS scope/preemption → exact mapping generation → valid pointer-stream capture → exact hit owner → owner-local handling → neutral/no-fallthrough；keyboard/text 走 FocusPolicy exact target，wheel 不繼承 capture。IME/text 預設敏感，Privacy/Consent 缺席時禁止輸出至一般 log/announcement/AI context。新增 docs/INPUT_ROUTER_SCOPE.md 與 acceptance record。A0 static only，未改 runtime/tests/shared contracts，未執行 pytest/py_compile，未接觸硬體/裝置。唯一 NEXT：**W4.13-A1 canonical input/1 schema/contract design review**；A2 pure in-memory owner、A3 typed adapters、A4 synthetic integration 各自另設 scope gate。未 commit/push。


## 2026-12-07 — Hardware/driver research separated from hardware bring-up

**歷史快照：本段記錄研究線剛建立時的狀態；唯一 NEXT 已由後續 W4.13-A2.1 與 W6.1-R1 acceptance 更新，現況以本檔最上方為準。**

使用者明確要求把「硬體／驅動資料研究」與「硬體底層實作／Bring-up」分成兩步。已新增 `plans/MAINSPACE_HARDWARE_DRIVER_RESEARCH_PLAN.md`，並登錄為 W6.1-R 跨波次 research-only 背景研究線。原 W6.1 只是 repo 內部 T0 靜態程式碼／支援矩陣盤點，不能冒充外部硬體標準、上游 driver、firmware、套件與 build/runtime dependency 研究。W6.1-R 將按近期消費順序先研究 R1 Input（W4.13-A1 定稿後、A3 adapter scope 前），再研究 GPU/Display、Audio、Storage、Platform/Boot、Network、Sensors/Power 與 virtual devices；交付版本化來源、tag/commit、SHA-256、license、依賴圖、生命週期與 Mainspace owner mapping。允許搜尋、下載、解包與靜態查閱；不允許安裝、載入、執行 driver/build scripts、device node/ioctl、firmware flashing 或任何硬體狀態操作。W8 專用設備與真實 driver bring-up 仍是遠期、逐項核准的另一階段。**當時唯一 NEXT 為 W4.13-A1**；此為歷史記錄，研究線不插隊、不授權硬體操作。


- W4.19 Ratio-Native Drawing & Geometry Workbench：設計提案 v0.7，仍 NOT IMPLEMENTED。除比例原生幾何/按需像素投影、StrokeObject、非破壞性 modifier 與 AI 結構＋渲染雙重驗證外，納入 Object-Centric Composition：物件唯一 ownership、Group 組織、跨群組獨立 Display Order、Visibility/Isolation、Effect Association、非排他 Collections 分離；Layer 退為可選 Composition Scope/熟悉的 UI 視圖，不再是唯一物件容器或排序權威。普通群組可跨群組交錯排序，isolated compositing 才形成外層合成單位。分期至 W4.19.10，新增 W4.19.9a 系統 UI 比例視覺資產閉環：程式 bootstrap／fallback、原生資產引用、UI 語意與外觀分離、revision pinning、編輯回流與核准驗證；另新增 Native Resource Package／PackageRef：整套 UI／Theme／圖示／字體／variants 可作為單一邏輯資源入口直接調用，傳統路徑保留為開機 bootstrap／救援／舊資源相容／fallback，明確 PackageRef 不得靜默退回同名路徑資產；包內資產仍保有獨立 identity/revision/hash/provenance，檔案副檔名與實體容器布局待 W4.19.0／.7 盤點既有 Graph/CAS/Registry、W4.17 Theme Packs 後決定；資源包版本代表整套設計方案與相容性，不因顏色／圓角等微調升版，微調由有型別參數／使用者覆寫承擔，單資產重繪獨立記錄 revision/ChangeSet；一包可整合 Desktop Shell、Application Controls、Window Decoration、Icons、Pointer、Typography、Backgrounds、states 與多組 Profiles，亦可獨立選用入口。詳見 plans/MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md 與 records/W4_19_NATIVE_RESOURCE_PACKAGE_DESIGN_DECISION_2026-12-07.md。不改變目前唯一 NEXT W4.13-A3.3.1。

- W4.19 design clarification (proposal only): System UI resource loading is explicitly Hardware/Firmware/Bootloader → Traditional Bootstrap UI → Core Software Services → Package Resolver/validation → candidate Native Resource Package → atomic post-boot switch → package-backed normal UI. Traditional resources remain available for bootstrap, recovery and rollback; package activation changes only the visual resource provider, not code-owned interaction/accessibility/focus/input semantics. See plans/MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md §7.3 and records/W4_19_NATIVE_RESOURCE_PACKAGE_DESIGN_DECISION_2026-12-07.md. This does not alter global NEXT.

- W4.13-A3.3.1 interim matrix update: 53 real-owner integration tests; 132 focused composition tests; 468 selected regression tests. A deterministic SeatRef replacement injected after Adapter receipt validation but before Router admission proves old-event admission/capture can occur before the exact upstream fence later cleans it; this is an OPEN non-atomic check/admission race. Cross-owner isolation tests now cover Device, Provider and Seat generation replacement while preserving unrelated sibling DeviceRef, Provider or SeatRef streams. Cross-owner isolation cases verify Provider replacement preserves another Provider's live stream on the same SeatRef, and Seat replacement preserves a different SeatRef's live stream under the same owner. New shared-SeatRef cross-provider isolation test proves Provider A generation replacement fences only Provider A's active stream while Provider B's device contribution, exact receipt, SceneOwner capture and Router delivery/capture/live stream remain intact. Repeated disconnect on an already revoked DeviceRef returns STALE without duplicating/replacing outstanding SeatStateFence facts or changing any owner/cursor; exact outstanding fence remains replayable. Seat generation replacement now also covers simultaneous POINTER capture and TOUCH binding on one device: both old stream fences preserve the old SeatRef, stale receipt replay is rejected before Router/Scene mutation, and downstream obligations are reconciled in fence order before upstream prefix reclamation. Device, Provider and Seat generation replacement BACKPRESSURE recovery are verified: after ending one modality stream, retrying the exact same candidate generation succeeds, proving failed preflight did not consume any of these generation high-waters. A3.3.1 remains IN PROGRESS with the two previously documented interface gaps.

- W4.13-A3.3.1 race-matrix extension: added deterministic DeviceRef and ProviderRef replacement injections after Adapter validates the exact APPLIED receipt but before Router admission. In both cases, the owner revokes the receipt and emits the exact fence, yet current Adapter still admits the old event and briefly publishes capture; exact SceneOwner fence cleanup plus Router cancellation/ack then removes it before upstream fence-prefix acknowledgement. This generalizes the previously observed SeatRef race: all three owner-generation replacement boundaries currently lack atomic receipt-validation/Router-admission semantics. These are OPEN runtime/interface races, not accepted behavior. A3.3.1 remains test-only and no Runtime/shared-contract code changed. Latest counts: 54 integration, 133 focused composition, 469 selected regression tests.

- W4.13-A3.3.1 stream-generation admission race: injected a valid old-stream END and next-generation BEGIN after Adapter receipt validation but before Router admission. SeatInputStateOwner accepts both state transitions while retaining the old BEGIN receipt; current Adapter nevertheless admits that superseded old BEGIN and publishes capture. This proves the same TOCTOU gap also affects ordinary stream-generation high-water changes, not only Provider/Device/Seat replacement. The test intentionally does not fabricate a cleanup fence for a generation-only transition; cleanup/serialization semantics require the separately authorized stream-generation interface design. Latest counts: 54 integration, 133 focused composition, 469 selected regression tests.

- W4.13-A3.3.1 generation-replacement fence-prefix extension: added a real-owner DeviceRef replacement test with simultaneous POINTER capture and TOUCH stream. The first exact DEVICE_REPLACED fence is fully reconciled and acknowledged; SceneOwner then reconciles the second fence, but injected Router cancellation BACKPRESSURE prevents its acceptance and therefore prevents upstream acknowledgement from advancing past the first fence. Retry reuses the exact same immutable cancellation, observes SceneOwner DUPLICATE, accepts/acknowledges Router cancellation, and only then reclaims the second upstream prefix. Final SceneOwner bindings, Router queue/capture/live streams and SeatInputStateOwner fence ledger are empty. Latest counts: 55 integration, 134 focused composition, 470 selected regression tests. A3.3.1 remains IN PROGRESS; no Runtime/shared-contract changes.

- W4.13-A3.3.1 ProviderRef replacement / downstream acknowledgement interaction: added test 56 with active POINTER capture and TOUCH binding, a two-fence provider-generation replacement, SceneOwner local fence capacity fixed at one, and Router cancellation acknowledgement BACKPRESSURE on the second fence. apply_upstream_state_fence clears the exact live bindings directly without allocating SceneOwner-local retirement fences; the test confirms that the two capacity domains are distinct. The first upstream prefix is reclaimed only after its Router acknowledgement; the second exact fence remains upstream while Router retains its accepted cancellation after acknowledgement BACKPRESSURE. Ack-only retry then permits second-prefix reclamation. Latest counts: 56 integration, 135 focused composition, 471 selected regression tests. A3.3.1 remains IN PROGRESS; no Runtime/shared-contract changes.

- W4.13-A3.3.1 SeatRef replacement / Router cancellation-acknowledgement BACKPRESSURE: two old DeviceRef streams produce ordered SeatStateFence facts. The first downstream prefix is reconciled and reclaimed; the second cancellation is accepted by Router but its acknowledgement is forced to BACKPRESSURE. Re-reading from the first acknowledged fence returns the exact same second fact, without advancing the upstream acknowledgement high-water. An ack-only retry then succeeds and permits reclamation. Important state distinction: after Router accepts cancellation, the stream queue/live-stream state is already removed; the retained object is the exact pending cancellation acknowledgement, not a still-live stream. Latest counts: 57 integration, 136 focused composition, 472 selected regression. A3.3.1 remains IN PROGRESS; no runtime/shared-contract changes.

- W4.13-A3.3.1 SeatRef replacement / upstream prefix-acknowledgement BACKPRESSURE: after the first of two ordered SeatStateFence prefixes is reconciled and reclaimed, the second fence is fully reconciled in SceneOwner and its Router cancellation is accepted and acknowledged. The upstream prefix acknowledgement is then forced to BACKPRESSURE. The exact second fence remains readable and the upstream high-water remains at the first fence. Replaying SceneOwner/Router reconciliation yields DUPLICATE without state changes; retrying only the upstream prefix acknowledgement reclaims the second fence. Latest counts: 59 integration, 138 focused composition, 474 selected regression. A3.3.1 remains IN PROGRESS; no runtime/shared-contract changes.


- W4.13-A3.3.1 three-fence middle-prefix Router cancellation-submission BACKPRESSURE: three active POINTER streams are fenced by SeatRef replacement. After the first prefix is reconciled/reclaimed, the middle fence is applied to SceneOwner but Router cancellation submission is forced to BACKPRESSURE. Unlike acknowledgement BACKPRESSURE, Router retains no cancellation fact and its two remaining streams/deliveries/captures stay live. The third fence remains unread and cannot be acknowledged or skipped. Re-reading returns the exact middle fence; retrying the exact cancellation succeeds, then Router acknowledgement and upstream prefix reclamation proceed before the third fence is read/reconciled/reclaimed. Latest counts: 60 integration, 139 focused composition, 475 selected regression. No Runtime/shared-contract changes; A3.3.1 remains IN PROGRESS.


- W4.13-A3.3.1 three-fence middle-prefix upstream acknowledgement BACKPRESSURE: three active POINTER streams are fenced by SeatRef replacement. After the first prefix is reconciled/reclaimed, the middle fence is fully reconciled in SceneOwner and Router cancellation is accepted and acknowledged; only SeatInputStateOwner prefix acknowledgement is forced to BACKPRESSURE. Router has no pending cancellation and its middle stream is already removed, while the exact middle and unread third upstream fences remain. Direct acknowledgement of the unread third fence is rejected; repeated read returns the exact middle fence. Downstream SceneOwner/Router replays are DUPLICATE with unchanged state, and an upstream-only retry reclaims the middle prefix before the third fence is read and reconciled. Latest counts: 61 integration, 140 focused composition, 476 selected regression. No Runtime/shared-contract changes; A3.3.1 remains IN PROGRESS.


- W4.13-A3.3.1 latest continuation: added test 62, a real multi-DeviceRef SeatRef-generation replacement with distinct DeviceRef generations and an upstream fence ledger capacity shortage. The first replacement attempt returns BACKPRESSURE atomically; ending one live stream through the full state→adapter→Router→SceneOwner path releases the exact obligation, and retrying the unchanged SeatRef candidate succeeds. Router cancellation-submission BACKPRESSURE on the remaining fence then preserves the exact upstream fact until idempotent SceneOwner replay, Router acceptance/acknowledgement and upstream prefix reclamation complete. Latest counts: 62 integration, 141 focused composition, 477 selected regression. A3.3.1 remains IN PROGRESS; no Runtime/shared-contract changes.


- W4.13-A3.3.1 latest continuation: added test 63, combining a POINTER stream on one DeviceRef and a TOUCH stream on a sibling DeviceRef under one SeatRef. With one upstream fence slot, SeatRef replacement requiring two stream fences returns BACKPRESSURE atomically across SeatInputStateOwner, SceneOwner and Router. A real TOUCH END on the second device is routed through the full owner/adapter/router path; retrying the identical SeatRef generation then succeeds and emits only the still-active POINTER fence. Both device receipts are revoked, replacement Seat snapshot has no inherited device contributions, and exact downstream cancellation/acknowledgement precedes upstream prefix reclamation. Latest counts: 63 integration, 142 focused composition, 478 selected regression. A3.3.1 remains IN PROGRESS; no Runtime/shared-contract changes.

## 2026-12-07 — W4.13-A3.3.1 continuation (test 64)

A3.3.1 remains **IN PROGRESS** and test-only. Added test 64: one SeatRef replacement spans three routed streams across three DeviceRefs, with POINTER streams on two devices and a TOUCH stream on the third. The emitted SeatStateFence facts preserve exact stream/device order; each is reconciled through SceneOwner, Router cancellation submission/acknowledgement and upstream prefix reclamation. Final SceneOwner capture/touch bindings, Router queued deliveries/captures/live streams, and upstream fence ledger are empty. Latest checks: **64 integration tests passed; 143 combined integration/adapter/router/SeatInputStateOwner tests passed; 479 selected input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression tests passed**. `py_compile` and `git diff --check` passed. No runtime/shared-contract changes, no commit/push. Stage-closure issue consolidation rule has been added to the master plan and A3.3.1 scope/progress documents. Current A3.3.1 test-only allowlist remains `tests/test_input_pipeline_integration.py`.

## 2026-12-07 — W4.13-A3.3.1 continuation (test 65)

Tests 65–67 extend three-DeviceRef mixed-modality SeatRef replacement (POINTER, POINTER, TOUCH) across all three middle-prefix failure points: Router cancellation acknowledgement BACKPRESSURE (65), Router cancellation submission BACKPRESSURE (66), and upstream SeatInputStateOwner prefix acknowledgement BACKPRESSURE after downstream reconciliation (67). Each case leaves the final POINTER fence unread, verifies the exact middle fence remains replayable, rejects unread-tail acknowledgement/cursor skipping, retries only the failed operation, and then reclaims the final prefix in order. Test 67 additionally verifies downstream replay is DUPLICATE without changing SceneOwner revision or Router stats. Test 68 adds head-fence Router cancellation-submission BACKPRESSURE before any prefix is reclaimed. Tests 69–70 add head-fence Router cancellation-acknowledgement and upstream prefix-acknowledgement BACKPRESSURE, each with two later facts pending. Tests 71–73 add the corresponding three failure points at the tail after the first two prefixes have been reclaimed. The complete three-device mixed-modality matrix now exercises head, middle and tail positions. The owner-level delivered-prefix versus orchestration-order boundary is explicitly documented: later delivered fences are technically acknowledgeable by the owner, so orchestration must prevent premature acknowledgement. Latest checks: **73 integration / 152 focused composition / 488 selected regression tests passed**; py_compile and git diff --check passed. No runtime/shared-contract changes, no commit/push. A3.3.1 remains IN PROGRESS.


- W4.13-A3.3.1 test-only real-owner matrix: **73 integration / 152 focused composition / 488 selected regression tests passed**; matrix covers three DeviceRefs and POINTER/POINTER/TOUCH Seat replacement with Router submission, Router acknowledgement and upstream prefix-acknowledgement BACKPRESSURE at head/middle/tail positions. Phase-closure audit completed: matrix complete, but interface acceptance remains blocked by F-01 SeatRef/owner-generation conflation, F-02 superseded stream-generation receipt early-stale gap, F-03 generation-revocation/Router-admission TOCTOU, and F-04 orchestration-owned downstream-before-upstream acknowledgement ordering. Consolidated findings and proposed A3.3.2 scope are in records/W4_13_A3_3_1_PHASE_CLOSURE_AUDIT_2026-12-07.md. A3.3.1 is not accepted as end-to-end correctness. No runtime/shared-contract changes; no commit/push.


- W4.13-A3.3.2 interface-boundary review/design：**DESIGN COMPLETE；implementation NOT AUTHORIZED**。核對 `InputDecisionProvenance.seat` 同時被當作 SeatRef generation 與 SeatInputStateOwner instance generation 使用，確認 F-01 身分域碰撞；設計獨立 owner identity/receipt binding。F-02 定義 exact `(DeviceRef, stream_id)` typed read-only generation inspection；F-03 選定 bounded owner-issued admission reservation，與 provider/device/seat/stream revocation 建立明確先後順序；F-04 定義 Scene reconciliation → Router cancellation submission → Router acknowledgement → upstream prefix reclamation 的 head-of-line coordinator。完整契約、失敗重試、容量與驗收矩陣見 `records/W4_13_A3_3_2_INTERFACE_BOUNDARY_DESIGN_2026-12-07.md`。本階段未修改 Runtime、Shared Contract 或 tests；A3.3.1 的 73/152/488 測試矩陣仍完成，但端到端介面驗收仍 BLOCKED。下一候選為 A3.3.3.0 F-01 static implementation scope review，尚未開始，需另行授權。


- W4.13-A3.3.3.0 F-01 static scope review：**COMPLETE；implementation NOT AUTHORIZED**。確定 SeatRef 與 SeatInputStateOwner 必須是獨立身分域；Owner identity 使用 owner_id + lifecycle generation + unique per-instance ID；Input/2 provenance、Owner-issued receipt、SpatialPointEvidence 以 additive optional binding 關聯，Adapter 對缺失或不一致的 binding fail closed。提議白名單為四個 Runtime 檔及六個測試檔；完整符號範圍、相容性、排除項與驗收矩陣見 `records/W4_13_A3_3_3_0_F01_IDENTITY_SCOPE_REVIEW_2026-12-07.md`。本階段僅靜態審查，未修改 Runtime／Shared Contract／tests。下一候選 A3.3.3.1 F-01 implementation，需明確整批授權。


## 2026-12-07 — W4.13-A3.3.3.1 / A3.3.3.2

- F-01 identity-domain correction 已 ACCEPTED（限定 bounded in-process synthetic Adapter）：SeatRef 與 SeatInputStateOwner instance identity 分離，Owner-issued receipts 與 spatial evidence 綁定 exact instance；190 authorized-file tests、155 focused composition tests、505 selected regression tests passed；py_compile、git diff --check 通過。無 commit/push。
- F-02 static scope review 已完成，僅文件審查：確定需同時保留 stream high-water 與目前 generation 的 terminal/fence retirement fact，才能安全區分 exact END/CANCEL 與 resync-fenced old receipt。提議實作白名單為 runtime/seat_input_state.py、runtime/input_adapters.py、tests/test_seat_input_state.py、tests/test_input_adapters.py、tests/test_input_pipeline_integration.py。完整範圍與驗收見 records/W4_13_A3_3_3_2_F02_STREAM_INSPECTION_SCOPE_REVIEW_2026-12-07.md。尚未授權實作。

- W4.13-A3.3.3.3 F-02 stream-generation inspection：**ACCEPTED（bounded in-process synthetic Adapter boundary）**。新增精確 `(DeviceRef, stream_id)` typed read-only inspection、non-evictable high-water 綁定的 terminal/fenced retirement evidence；Adapter 在 Scene preparation/Router admission 前 fail-closed 舊世代／fenced／unknown receipt。驗證 132 direct / 197 six-file / 162 composition tests passed；十個 F-01/F-02 授權檔案 py_compile、git diff --check passed。F-03 TOCTOU 未解。詳見 `records/W4_13_A3_3_3_3_F02_STREAM_INSPECTION_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md`。
- W4.13-A3.3.3.4 F-03 atomic admission static scope review：**COMPLETE**。四個 deterministic race 證明 Seat/Device/Provider/Stream generation revoke 可發生於 Adapter receipt validation 與 Router admission 之間；雙 owner reservation 為必要。詳見 `records/W4_13_A3_3_3_4_F03_ATOMIC_ADMISSION_STATIC_SCOPE_REVIEW_2026-12-08.md`。
- W4.13-A3.3.3.5 F-03 atomic admission implementation：**ACCEPTED（bounded in-process synthetic Adapter boundary）**。依授權 3 Runtime + 4 test 白名單完成 Seat/Router paired reservation、exact event/decision binding、conflicting lifecycle mutation guards、Adapter serialized token ownership through Scene commit/cancellation retry/ack、WHEEL prior-pointer sample reservation。166 explicit tests passed；七檔 py_compile、git diff --check passed。完整協定、驗收與限制見 `records/W4_13_A3_3_3_5_F03_ATOMIC_ADMISSION_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md`。
- W4.13-A3.3.3.6 F-04 fence coordinator static scope review：**COMPLETE**。確認 Owner prefix acknowledgement 不驗證 Scene/Router downstream completion，並新增同 DeviceRef fence pending 時的 sequence-overtake 風險；提出 one-head-at-a-time coordinator、Seat pending-fence barrier、Router fence reservation。詳見 `records/W4_13_A3_3_3_6_F04_FENCE_COORDINATOR_STATIC_SCOPE_REVIEW_2026-12-08.md`。
- W4.13-A3.3.3.7 F-04 fence coordinator implementation：**ACCEPTED（bounded in-process synthetic Input/Scene/Router boundary）**。依授權 3 Runtime + 4 test 白名單完成 one-head coordinator、typed Router fence reservation result、exact Router-instance token、same-DeviceRef pending-fence barrier、Scene → Router submit → Router ack → Seat prefix ack → token release。168 F-04 tests + 76 explicit F-01/F-02/F-03 adapter/contract/scene regressions = **244 selected tests passed**；七檔 py_compile、git diff --check passed。完整紀錄 `records/W4_13_A3_3_3_7_F04_FENCE_COORDINATOR_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md`。W4.13 A3.3 synthetic interface matrix accepted; production OS/device/driver/kernel/hardware remains gated.
- W4.14-A0 Audio engine static scope review：**COMPLETE（static only；A1 implementation NOT AUTHORIZED）**。盤點 `AudioCue`/`AudioPolicy`、`AudioMixer`/`MockAudioSink`、Presentation/Accessibility/Continuity 與硬體研究邊界；確認缺少 typed stream/device generations、format negotiation、deterministic clock、bounded buffer/latency、device-loss/recovery。提出 2 Runtime + 2 test 白名單；W6.1-R3 Audio research remains PLANNED。詳見 `records/W4_14_A0_AUDIO_ENGINE_STATIC_SCOPE_REVIEW_2026-12-08.md`。
- Test-boundary deviation 2026-12-08：F-02 驗證期間誤執行 repository-wide `pytest -q`，觸及禁止的 `tests/l5`；2377 passed / 1 failed（namespace uid/gid map setup）。非 F-02 acceptance evidence；已記錄與 containment action，未再執行 L5。詳見 `records/TEST_BOUNDARY_DEVIATION_2026-12-08_F02_FULL_PYTEST.md`。


## W4.15-A2.6 — bounded SoftwareCompositor acceptance

- A2.6 已接受：CompositionFreshnessGate、四 Owner exact Gate injection、Presentation callback/lease reservation lifecycle、AssetAsyncCoordinator serialization、CompositorDomain 與單視窗 CPU SoftwareCompositor。
- 明確驗證：190 tests / 8 explicit test files；py_compile exact 8 Runtime + 8 tests；git diff --check。
- 範圍僅為 in-process CPU reference；不代表多視窗、system surfaces、asset/text、cross-process recovery、physical display 或 backend completion。
- 完整記錄：records/W4_15_A2_6_COMPOSITION_FRESHNESS_AND_SOFTWARE_COMPOSITOR_ACCEPTANCE_2026-12-08.md。
- 歷史下一候選 A3.0 已於 2026-12-08 完成；A3.1 文件契約設計亦已完成，現行唯一 NEXT 以本檔頂端為準。


## W4.15-A3.0 — multi-window / system-surface static review

- A3.0 已接受，僅為靜態來源與契約審查；未修改 Runtime/tests，未執行測試或 py_compile。
- 確認五類跨域缺口：AppInstanceRef/frame 身分、可信視覺堆疊順序、system/recovery surface render contract、asset/glyph frame resource lifetime、Accessibility/InteractionScene 同版綁定。
- 不發布 Runtime/test allowlist；多視窗、system surface、asset/text 合成仍 NOT READY。
- 完整紀錄：records/W4_15_A3_0_MULTI_WINDOW_SYSTEM_SURFACE_STATIC_SCOPE_REVIEW_2026-12-08.md。
- 當時下一候選 A3.1 已完成；此段為 A3.0 階段歷史紀錄，現行唯一 NEXT 以檔案頂端為準。


## W4.15-A3.1 — cross-domain source-binding contract design

- A3.1 已接受，純文件設計；沒有 Runtime/test 修改，沒有執行 tests 或 py_compile。
- 凍結 AppInstanceRef + per-instance frame revision，WindowRef optional association，Shell-owned visual catalog/total order，system/recovery/security surface model，prepared image/glyph resource bundle 與獨立資源／輸出 lease lifecycle。
- 定義 CompositionBundle revision vector；InteractionScene 和 SemanticTree 以同一 bundle/catalog 作投影，不共享或混用各自 revision 數字；Privacy/Consent 仍獨立。
- 不發布 Runtime/test allowlist；A2.6 bounded single-window CPU reference 保持原狀。
- 契約：docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md；驗收：records/W4_15_A3_1_CROSS_DOMAIN_BINDING_CONTRACT_DESIGN_2026-12-08.md。
- 當時下一候選 A3.2 已完成；此段為 A3.1 階段歷史紀錄，現行唯一 NEXT 以檔案頂端為準。


## W4.15-A3.4 — AppInstance / Frame identity static scope review

- A3.4 已 ACCEPTED，純靜態來源／範圍審查；未修改 Runtime/tests，未執行 tests 或 py_compile。
- GraphApplicationSupervisor 已提供可信 AppInstanceRef 與 revisioned lifecycle events；AppLifecycleAdapter 保留精確 AppInstanceRef，並驗證 owner/generation/revision continuity。
- 身分鏈尚未抵達 Frame/Presentation：SceneFrame 只有 scene_id/generation/commands；SceneGraph generation 是 mutation counter，不是 per-AppInstance frame_source_revision。
- PresentationSupervisor 的 pending/LKG/reservation/polling/close 仍以 application_id 為 key；SpatialIntegrationHarness handoff 以 application_id 匹配 any eligible projection 並按 application_id 提交，無法辨識同 application_id 的多個實例。
- PreparedFrameAssets/AssetAsync scene namespace 缺少 AppInstanceRef/frame_source_revision；相同 application_id、scene_id、SceneGraph generation 可形成相同 scene key。Lifecycle terminal state 目前只傳播至 WindowManager，未觸發 exact-instance Presentation revocation。
- 判定：lifecycle identity source PARTIALLY READY；frame publication authority NOT PRESENT；Presentation/asset identity integration NOT READY。無 Runtime/test allowlist。
- 完整證據：records/W4_15_A3_4_APP_INSTANCE_FRAME_IDENTITY_STATIC_SCOPE_REVIEW_2026-12-08.md。
- 下一候選 A3.5：Shell Visual Catalog & System Visual Authority Static Scope Review，待獨立授權；A3.4 findings 保留為後續整合前置條件。


## W4.15-A3.5 — Shell Visual Catalog / System Visual Authority static review

- A3.5 已 ACCEPTED，純靜態審查；未修改 Runtime/tests，未執行 tests 或 py_compile。
- ShellCompositionSnapshot 只有 WindowProjection tuple/focus scope；surface_catalog_revision 是 scalar policy binding，不代表已存在 VisualSurfaceCatalogSnapshot。
- InteractionSurfaceCatalogSnapshot 是 input/hit-test projection，目前 repository 只有 tests/test_interaction_scene.py 建立；stack_order 是 caller-supplied 31-bit integer，並非 Shell-issued unique/non-reused stack_sequence。SurfaceBand 也不是 A3.3 visual-bands-v1。
- SystemRail/SystemTray/SystemRecovery/security 只有語意契約，沒有 Runtime visual model、producer 或 required critical-surface manifest。
- Presentation SystemShellSurface 是狀態 metadata；SystemFallbackSurface 以 application_id 綁定，bounds 由 App command bounds union 推導，違反 Shell-owned fallback geometry/provenance 要求。A2.6 仍拒絕 visible fallback，保持單視窗 CPU reference 範圍。
- 判定：canonical Shell visual catalog/order NOT PRESENT；system visual models NOT PRESENT；existing app fallback NOT COMPLIANT。無 Runtime/test allowlist。
- 完整證據：records/W4_15_A3_5_SHELL_VISUAL_CATALOG_SYSTEM_VISUAL_AUTHORITY_STATIC_SCOPE_REVIEW_2026-12-08.md。
- 下一候選 A3.6：Frame-Bound Asset/Glyph Resource Readiness Static Review，待獨立授權；A3.4 frame identity remains unresolved prerequisite。

## W4.15-A3.6 — Frame-Bound Asset/Glyph Resource Readiness static review

- A3.6 已 ACCEPTED，純靜態審查；未修改 Runtime/tests，未執行 tests、py_compile 或硬件操作。
- 圖片資源路徑具備 AssetManifest hash/license 驗證、AssetAsync exact request-handle lease、不可變 DecodedImage/ColorBuffer，以及 per-frame byte/count caps；但 scene namespace 以 application_id、scene_id、generation 組成，不能區分同一 App 的不同 AppInstanceRef。
- PreparedFrameAssets 雖保留 SceneFrame 與 immutable mapping，仍缺少 exact AppInstanceRef/frame_source_revision、frame fingerprint/extent、catalog revision 與 PreparedPresentationResources bundle identity。
- GlyphMaskService 是獨立同步 provider；PreparedGlyphMasks 未保留完整 font version/hash、shaper identity、shaped-run fingerprint、font-size/frame/node identity，Rasterizer 僅按 node_id 檢查型別。沒有 provider reservation/cancel/retirement。
- Asset decode、prepared image、glyph、raster 各有局部上限，但沒有涵蓋 source pins、prepared copies、glyphs、candidate、prior LKG、pending retirement 的 aggregate peak admission。
- F-01–F-07 與 dependency-aware disposition 見 records/W4_15_A3_6_FRAME_BOUND_ASSET_GLYPH_RESOURCE_READINESS_STATIC_REVIEW_2026-12-08.md。下一候選 A3.7 為 AppInstance-bound Frame Publication Authority Design；A3.5 Shell visual authority 仍是獨立前置條件。

## W4.15-A3.7 — AppInstance-bound Frame Publication Authority design

- A3.7 已 ACCEPTED，純文件／設計；未修改 Runtime/tests，未執行 tests、py_compile 或硬件操作。
- 根因不是缺少幾個 AppInstanceRef 欄位，而是沒有可信權威把 lifecycle-issued AppInstanceRef 綁定到不可變 SceneFrame 發布與 per-instance frame_source_revision。application_id/scene_id/SceneGraph generation 不能替代此權威。
- 最小構造：GraphApplicationSupervisor 唯一 mint/activate/revoke AppInstanceFrameSource capability；FramePublicationAuthority 唯一分配 frame_source_revision 並產生 immutable FramePublicationEnvelope；Presentation、asset/glyph、Shell、compositor 僅單向消費。CompositionFreshnessGate 只作共同序列化基礎設施，不是第三個領域 Owner。
- FramePublicationAuthority 不回呼 Supervisor 或 Shell；Shell 後續供應 neutral immutable FrameCoordinateSpaceSnapshot。A3.5 Shell visual catalog 是獨立工作線，可在穩定中立契約上前進，不是 standalone frame identity authority 的實作前置條件。
- A3.3 §12.1 已規定 frame_content_revision 不需另立第二計數器；維持單一 frame_source_revision + content fingerprint。
- 新增通用依賴循環根因最小切割規則：docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md；Frame authority 契約：docs/FRAME_PUBLICATION_AUTHORITY_CONTRACT.md；階段紀錄：records/W4_15_A3_7_APP_INSTANCE_FRAME_PUBLICATION_AUTHORITY_DESIGN_2026-12-08.md。
- 下一候選 A3.8 只做靜態實作就緒審查，確認六維依賴方向、Gate／鎖序、能力與 high-water bounded retention；尚無 Runtime/test 白名單。

## W4.15-A3.8 — Frame Publication Authority implementation readiness static review

- A3.8 靜態審查 ACCEPTED；A3.7 Runtime 實作就緒度 NOT READY；沒有 Runtime/test 白名單。
- GraphApplicationSupervisor 真正實作位於 runtime/graph/application_supervisor.py，runtime/graph_supervisor.py 是相容 facade。AppInstanceRef 存在，但 Supervisor 無 Gate 注入或 frame-source capability。
- lifecycle 轉換分散於 start/ factory failure / invoke failure / stop / close failure / close_all。Gate 必須涵蓋每條權威轉換，但不得跨 factory/dispatcher/close callback 或 condition wait。
- 現有 CompositionFreshnessGate 位於 compositor 專屬模組，有限 FIFO、非重入、timeout/waiter cap 可回 BUSY；mandatory STOPPING/FAILED/close_all 撤銷遇 BUSY 時的保證未定義。直接讓 Graph import compositor Gate 會形成反向依賴。
- 下一步 A3.9 文件設計收斂 neutral Gate 與不可丟棄撤銷協定，再 A3.10 靜態 readiness；不得先加第二計數器、callback 或每個 consumer 的補丁。
- 證據：records/W4_15_A3_8_FRAME_PUBLICATION_AUTHORITY_IMPLEMENTATION_READINESS_STATIC_REVIEW_2026-12-08.md。

## W5.0 — Personal AI Pairing & Context Continuity

- 新增 docs/AI_PERSONAL_PAIRING_AND_CONTEXT_CONTINUITY_CONTRACT.md，並更新 plans/UNIFIED_AI_MAINSPACE_MIGRATION.md。
- 基礎關係是一個 UserProfile ↔ 一個穩定 PersonalAI 身分；ConversationRef 不是 canonical memory root，ModelExecutionRef 不等於 PersonalAIRef，AgentExecutionRef 是受限委派工作者。
- Context 需由 canonical pair/context state 重建，包含來源、revision、權限、freshness、omission report；不能只依賴當前對話視窗/token context 或模型 hidden state。
- 多用戶各自隔離 pair；共享協作另有 CollaborationContext；模型/provider 切換保留 pair identity；替換 PersonalAI 身分需明確 handover。
- W5.1 U0 source audit 可獨立前進；W5.2 U1 State Container、U2 lifecycle、W5.6 model adapters 與後續代理／多用戶整合必須遵循 W5.0。僅 SPECIFIED，沒有 Runtime/test 授權。

## W4.15-A3.9 — Neutral OwnerMutationGate protocol closure

- A3.9 文件設計 ACCEPTED；沒有 Runtime/test allowlist。
- Canonical neutral module 設計為 runtime/owner_mutation.py，避免 GraphApplicationSupervisor 反向依賴 compositor。
- 同一 Gate 具有 bounded ordinary lane 與 mandatory lifecycle lane。普通工作 timeout/capacity 可 BUSY，但必須在 mutation 前；mandatory lifecycle activation/terminalization/revocation 不得被 ordinary BUSY/timeout 丟棄，保留 bounded ticket capacity，超額 caller 等待而不分配額外 ticket。
- Gate 狀態 OPEN→DRAINING→CLOSED；DRAINING 阻擋普通工作但仍接受撤銷；CLOSED 只由 composition root 在所有 owner quiescent、所有 capability revoked 後執行。
- Lifecycle 狀態與 capability 在 Gate→Supervisor condition 下原子更新；factory/dispatcher/close callback、in-flight wait、hash/copy/asset/compose/rasterize 均在 Gate 外。
- close_all 必須在單一 mandatory critical section 關閉 admission 並撤銷全部 ACTIVE capability，再於 Gate 外逐一 drain。
- A2.6 SoftwareCompositor 的既有長 Gate hold 不變；未來正式共享前需在獨立授權實作切片把 rasterization 移出 Gate，只保留 capture/reservation 與 final validation/LKG publish。
- 契約：docs/OWNER_MUTATION_GATE_PROTOCOL.md；收尾：records/W4_15_A3_9_NEUTRAL_OWNER_MUTATION_GATE_PROTOCOL_CLOSURE_2026-12-08.md。

## W5.0 — Unified-AI-Project 初步來源審查

- 新增 records/W5_0_UNIFIED_AI_PROJECT_REFERENCE_REVIEW_2026-12-08.md，來源包括 identity-and-workshop-persona、stateful_runtime、core_state、MemoryContextManager、limitations 與 chat route。
- 可取模式：ContextVar request identity、狀態物件脫離 prompt、schema/weights hash/checksum/size cap、corrupt state fail-closed、per-session writer locks + optimistic version checks、明確 maturity/status evidence。
- 不可照搬：參考專案明示 multi-user isolation unsupported，且部分 state/memory/session 為 global singleton；stateful_runtime path 只 hash session_id，不同 user 同 ID 會碰撞，且載入/attach 後才檢查 owner；MemoryContextManager 雖有 save_session/load_session JSON，但每個 session dump 整個 manager 字典、直接使用 session_id 作檔名、缺 owner binding/atomicity/lock/checksum/size cap，不能當 canonical durable personal context。
- W5.0 契約新增 external reference policy；所有候選均需獨立 source audit、failure/leakage probes 與 accept/adapt/reject 決策，不直接複製程式碼。

## Mainspace 統一參考目錄

- 新增唯一參考導航入口：[docs/MAINSPACE_REFERENCE_CATALOG.md](docs/MAINSPACE_REFERENCE_CATALOG.md)。
- 集中列出 R-AI-001 Unified-AI-Project（本機 /home/cxuo/文件/GitHub/Unified-AI-Project）、應用內 AI/IDE、Office/Creative Agent，以及 Mainspace 內部交互／應用設計基線：Graph Text、Spatial Desktop、Conversation Timeline、Spatial Start/Folder Handoff、InteractionScene/Input、Presentation/Accessibility、Ratio-native Drawing。
- 每個來源集中列出原始位置、可研究項、Mainspace 對應、採納／改造／拒絕狀態、詳細證據連結與未完成研究佇列。新增來源先登錄 catalog，不再分散維護多份參考清單。
- docs/MAINSPACE_REFERENCE_CATALOG.md 是研究發現入口；plans/MAINSPACE_MASTER_EXECUTION_PLAN.md 仍是唯一工作排序權威；PROJECT_STATUS.md 是狀態快照；records/ 保存詳細證據。

## 階段參考標記規則

- Master Plan W0–W8 所有工作包表格新增「參考入口（必讀／條件式）」欄；每個工作包開始前依 Catalog ID 查閱，不相關來源明確標無，不為填表而硬套。
- docs/MAINSPACE_REFERENCE_CATALOG.md 新增 R-GOV-001、R-HW-001 與全域階段參考對照；AI、IDE/Office/Creative、Graph Text、Spatial Desktop、Conversation、InteractionScene、Accessibility、Ratio Drawing 依各工作包標記。
- 主要專項計畫已加入內部分期的參考 ID 與階段對應；收尾 record 必須記錄已查閱／未查閱／採納／改造／拒絕／待驗證。
- 參考來源只提供待檢驗模式；Mainspace 契約、source evidence、測試與實驗仍是採納依據。Catalog 是來源詳情唯一入口；Master Plan 是唯一排序權威。已完成歷史階段新增的標記只供後續重查／整合，不追溯宣稱當時已參考。


## W4.15-A3.12.1 — Short-Gate compositor transaction contract

- **ACCEPTED（docs-only）**：新增 docs/COMPOSITOR_SHORT_GATE_TRANSACTION_CONTRACT.md 與 records/W4_15_A3_12_1_SHORT_GATE_COMPOSITOR_TRANSACTION_CONTRACT_DESIGN_2026-12-08.md。
- 定義 capture/reserve → Gate 外計算 → final revalidate/publish；單一候選、完整 owner vector、Shell policy token、Presentation generation、exact-once cleanup、aggregate pre-allocation admission。
- 無 Runtime/test 變更、無 tests/py_compile；A2.6 實作維持原狀。唯一 NEXT 為 A3.12.2 靜態 readiness review，實作需另行授權。


## W4.15-A3.12.2 — Short-Gate compositor implementation readiness static review

- **ACCEPTED static review；implementation NOT READY。** 沒有 Runtime/test allowlist、沒有程式碼修改、沒有 tests/py_compile 或硬體操作。
- 已確認四個 Owner 的一般 mutation 路徑使用共同 Gate，但 A3.12.1 Phase 1 存在 compositor lock 與 owner snapshot 讀取重疊的矛盾。
- Shell policy freshness snapshot 缺失；Presentation set_policy/set_system_message 未推進 generation；輸出 PixelSurface 缺 bounded lease/retirement；沒有 aggregate compositor budget profile；critical security/recovery authority/failsafe 不存在。
- 詳見 records/W4_15_A3_12_2_SHORT_GATE_COMPOSITOR_IMPLEMENTATION_READINESS_STATIC_REVIEW_2026-12-08.md。唯一 NEXT：A3.12.3 docs-only 契約修正。A2.6 保持原接受狀態。


## W4.15-A3.12.3 — Short-Gate compositor contract correction

- **ACCEPTED（docs-only）**：修正 docs/COMPOSITOR_SHORT_GATE_TRANSACTION_CONTRACT.md，新增 records/W4_15_A3_12_3_SHORT_GATE_COMPOSITOR_CONTRACT_CORRECTION_2026-12-08.md。
- Phase 1 改為 Gate 下先以短暫 compositor lock 建立空 reservation／捕獲 LKG identity，釋放 compositor lock 後逐一讀取 Owner snapshot，再短暫 reacquire 附加 revision vector；禁止 compositor lock 包住 Owner read。
- Shell freshness 使用完整 immutable current policy value 與既有 catalog/composition-policy/FocusScope revisions，不新增重複 policy counter。Presentation 的 set_policy/set_system_message 對 output-relevant 變更各推進既有 generation 一次。
- 新增明確 OutputLease／exact-once release／bounded outstanding count+bytes／retired output 持續計帳規範；Python GC 或 LKG pointer replacement 不算釋放。
- A3.5 尚未具備 typed Shell critical-surface authority/failsafe，因此 short-Gate publication 在該權威可供驗證前 fail-closed unavailable。另要求有版本、測量證據、明確 allocator/lifetime/concurrency 的 aggregate resource profile；未提供前不得分配或發布。未猜測任何 cap。
- 沒有 Runtime/test allowlist、程式碼修改、tests/py_compile 或硬體操作。A2.6 維持原接受狀態；A3.12.2 NOT READY 不因文件修正而解除。
- 唯一 NEXT：A3.12.4 corrected implementation readiness static review；仍需獨立授權。參考 R-GOV-001 已查閱並套用；R-UX-002/R-UX-005/R-UX-006 繼承；R-APP-001 不觸發。


## 2026-12-08 — Whole-plan Demo readiness and periodic checkpoint requirements

- 新增 docs/DEMO_READINESS_AND_PROJECT_PLAN_AUDIT_2026-12-08.md：目前沒有證據支持常見傳統應用端到端執行；主要 blockers 是 W3.5–W3.8、W3.9、完整 W4、選定 W6 路線、W1.11-G2/W2.16 durable storage 與 W7.3 E0 / approved app execution environment。新增 W7.10 Runnable Common-Application Demo Gate proposal，不改唯一 NEXT。
- 新增 docs/SYSTEM_AUTOSAVE_AND_CHECKPOINT_POLICY.md 並整合 W2.21：一般模式預設 30 分鐘、可調 10–60 分鐘；專家模式只可在已驗證平台 profile 內自訂。週期 checkpoint 不取代重要資料 immediate durable commit，也不是 raw RAM dump。W1.11-G2/W2.16 未完成前不得宣稱 durable autosave/power-loss recovery 已實作。
- PROJECT_STATUS 頂端唯一 NEXT 與 Master Plan 同步為 W4.15-A3.12.5；其他較早段落是歷史記錄，不構成平行排程。


## 2026-12-08 — W4.15-A3.12.5 Shell critical-surface authority contract

- ACCEPTED（docs-only）：新增 docs/SHELL_CRITICAL_SURFACE_AUTHORITY_CONTRACT.md，定義單一 Shell-owned VisualSurfaceCatalogSnapshot 中的 critical manifest、完整 immutable current policy、required surfaces、criticality/failure actions、failsafe、LKG invalidation 與 exact freshness protocol。沒有建立第二套 Shell catalog/owner/revision counter。
- A3.5 的來源結論不變：Shell visual catalog/system surface Runtime producers 不存在；A3.12.5 只定義未來契約，不宣稱實作或物理 blanking。
- 唯一 NEXT 更新為 W4.15-A3.12.6 Aggregate Compositor Resource Profile Source Inventory & Measurement Plan。


## 2026-12-08 — Pre-Demo standing authorization and A3.12.6

- 使用者授予 W7.10 Runnable Common-Application Demo 前，所有已登錄前置常規工作持續授權；文件、只讀研究、一般 Runtime、純軟體/mock/synthetic、明確範圍測試與 E0 可按唯一 NEXT 自動繼續，不必每個小階段重新詢問。
- tests/l5、未篩選全測試、日用主機真實 Guest/kernel/driver/device、實體儲存寫入、VM kernel/Guest、破壞性操作、commit/push 等仍明確排除；原本獨立核准不變。政策：docs/PRE_DEMO_STANDING_AUTHORIZATION_POLICY.md。
- W6.1-R 只讀硬體／driver／firmware 研究可提前；W6.14 實體硬體 bring-up 延至 W7.10 後 W8，W6.15 Early OS 延至 W8 後。
- W4.15-A3.12.6 ACCEPTED（docs-only）：新增 aggregate allocation/lifetime inventory 與量測計畫；確認無 aggregate ledger/profile、OutputLease 與 SceneFrame early command bound。沒有 host measurement 或 Runtime/test 修改。
- 唯一 NEXT 更新為 W4.15-A3.12.7 corrected end-to-end readiness static review。


## 2026-12-09 — Demo-first priority change

- 使用者指示「先把 Demo 搞定」；全域優先順序已由 E0 provider preflight 改為 W7.10 Local Runnable Software Demo。
- D0 rebaseline ACCEPTED：本機、離線核心、bundled trusted NATIVE apps；localhost UI 暫作 presentation adapter；首批計算器、文字文件編輯器、Demo workspace 檔案／資源管理器。
- AWS/雲端/外部 disposable E0 VM 不再阻塞 Demo；A3.12.44 保留為未來選配。W7.3 synthetic E0 與 external E0 VM 不可混為一談。
- 未完成 W1.11-G2/W2.16 前，只能聲稱本機 checkpoint serialization/publication，不宣稱 power-loss durable/cross-process recovery。Autosave 預設 30 分鐘、一般模式 10–60 分鐘可調，重要 user commit 即時保存。
- 沒有 Runtime/tests/host/cloud/VM/Guest/kernel/device/hardware 操作。
- 唯一 NEXT：W7.10-D1 Local Demo Application and Workspace Contract / Exact Source Readiness Review。詳細 rebaseline：docs/LOCAL_RUNNABLE_DEMO_SCOPE_AND_EXECUTION_REBASELINE.md。


## 2026-12-09 — W7.10-D1 source/API review

- D1 ACCEPTED（source/API review + contract design；Runtime implementation NOT STARTED）。Graph/CAS/Registry 有可用基礎，但缺 bundled app static factory allowlist、typed descriptor 與完整 capability binding。
- 已記錄 GraphApplicationSupervisor concurrency races；首版單執行緒 adapter 序列化生命周期，不以 UI workaround 宣稱 Graph lifecycle 已修復。
- 已記錄 FsService path-based TOCTOU 缺口、UI ThreadingHTTPServer/POST/CSRF 缺口、journal/checkpoint 缺 durability/serialization/hash/unique generation。
- 唯一 NEXT D1.2：neutral bundled app descriptor/capability contract，exact allowlist 兩檔。詳見 docs/LOCAL_DEMO_APPLICATION_AND_WORKSPACE_CONTRACT.md。


## 2026-12-09 — W7.10-D1.2 acceptance

- 新增 runtime/demo_contracts.py / tests/test_demo_contracts.py；neutral immutable descriptor/factory key/capability/workspace reference/checkpoint envelope contracts.
- 20 focused tests passed; exact py_compile, standard-library-only AST import audit and git diff --check passed.
- 唯一 NEXT D1.3：dedicated dirfd/no-follow DemoWorkspace owner, exact two-file allowlist.


## 2026-12-09 — W7.10-D1.3 acceptance

- 新增 runtime/demo_workspace.py / tests/test_demo_workspace.py；retained dirfd/no-follow bounded workspace owner。
- 36 exact contract/workspace tests passed; py_compile, AST import boundary and git diff --check passed.
- 唯一 NEXT D2.0：local composition root / localhost presentation adapter source readiness review.


## 2026-12-09 — W7.10-D2.0 source readiness

- D2.0 ACCEPTED（documentation-only/static）。確認 per-request Supervisor reconstruction、Graph app shutdown ordering、CAS/Registry pin handoff、Graph lifecycle serialization requirement、HTTP request security gaps、W4 owner integration gap。
- 唯一 NEXT D2.1：新增 runtime/demo_host.py / tests/test_demo_host.py；不改 UI 或 Graph owners。詳見 docs/LOCAL_DEMO_COMPOSITION_ROOT_AND_HTTP_ADAPTER_DESIGN.md。


## 2026-12-09 — W7.10-D2.1 acceptance

- 新增 runtime/demo_host.py / tests/test_demo_host.py；single process-lifetime composition root、thread-affinity、startup unwind、shutdown ordering、registry binding.
- 52 focused tests passed; exact py_compile and git diff --check passed.
- 唯一 NEXT D2.2：single-thread loopback HTTP adapter with bounded request/CSRF/Host/Origin and fixed routes.


## 2026-12-09 — W7.10-D2.2 acceptance

- Single-threaded 127.0.0.1 HTTP adapter, one process-lifetime MainspaceDemoHost, strict Host/Origin/CSRF/body/JSON schemas, fixed routes and temporary browser workspace UI.
- 77 selected Demo + compatibility tests passed; py_compile, HTML audit, Node syntax, git diff --check passed.
- Historical status at initial D0/D1 planning time: app catalog was empty; later D3/D4/D5 records supersede this snapshot.
- 唯一 NEXT D3.0 first-party bundled application registration / Graph adapter source readiness review.


## 2026-12-09 — W7.10-D3.0 source readiness

- D3.0 ACCEPTED（documentation-only/static）。Engineering Calculator needs persistent CAS builder; Registry/GraphRuntime lease chain defined; app factory requires context injection and dispatcher start operation; trust helper is not sandbox; descriptor schema v2 requires entry_node_id.
- 唯一 NEXT D3.1：static bundle bootstrap + persistent Graph calculator registration; Editor/File Manager deferred to D3.2.


## 2026-12-09 — W7.10-D3.1 acceptance

- 第一個 first-party Graph app Engineering Calculator 已註冊並可從本機 UI launch/calculate/stop。
- Descriptor v2、persistent CAS/Registry、artifact manifest identity、GraphRuntime lease、capability view accepted.
- Historical D3.1 acceptance-time note: 94 selected tests passed; D3.2 and D4 were then pending. Later D3.2/D4/D5 acceptance records supersede this note.


## 2026-12-09 — W7.10-D3.2 acceptance

- Text Editor/File Manager 已正式註冊為 Graph apps，與 Calculator 共三個內建應用；共用 user workspace、能力分離。100 combined selected tests passed。D4 checkpoint/autosave 是唯一 NEXT；D5 整合驗收尚未完成。


## 2026-12-09 — W7.10-D5 Local Demo complete

- Mainspace Local Demo D0–D5 **ACCEPTED** as a software-launched local pilot. Real Runtime/Host started; three apps exercised; Workspace and checkpoint survived clean restart.
- Final combined selected suite: 119 passed. Real loopback first-run/restart smoke passed; a third run verified changed-workspace detection/no-rollback/manual reconciliation; all shutdowns exit 0.
- Not a hardware-booted OS, not general app compatibility, not hostile-code OS sandbox, and not power-loss durable/cross-process checkpoint.
- No cloud/AWS/VM/Guest/kernel/driver/device/hardware resources were used.


## 2026-12-09 — D5.1 帳戶與設定缺口稽核

- D0–D5 保留為已驗收 local runtime pilot；不得宣稱已具完整登入、註冊或 API Key 管理。
- D6.0–D6.5 已納入主計畫，涵蓋 local account/session、所有 API 路由驗證、UserProfile/PersonalPair/Workspace/settings owner binding、Provider SecretStore、Settings/onboarding、recovery/security/browser E2E。
- 不可把 CSRF token 當登入，不可把 SessionManager 或 Wire peer UID 當網頁帳戶；API Key 不得明文進 Workspace/Checkpoint/log/browser。


## 2026-12-09 — D6.0 帳戶與認證架構審查

- D6.0 架構文件完成，未改動 runtime；唯一 NEXT 改為 D6.1。
- D6.1–D6.5 的 owner/route/credential/UI/security 分段與明確排除項已寫入主計畫。


## 2026-12-09 — W7.10-D6.1 local account/profile/auth session owners

- D6.1 **ACCEPTED — owner layer only**. Added local account/profile/PersonalAI/PersonalPair identity, atomic first-run record, versioned scrypt verifier and bounded revocable in-memory sessions. Existing resource SessionManager unchanged.
- Exact selected tests: tests/test_local_identity.py + tests/test_session.py — 29 passed; py_compile passed. No HTTP routes/UI/provider vault yet.
- Wider gap audit recorded route/owner binding, legacy workspace migration, SecretStore/consent, recovery, account deletion/export, backup/restore, installer/update, app sandbox, undo/trash, accessibility and resource/bandwidth gaps with phase owners.
- Sole NEXT: W7.10-D6.2. Evidence in records/W7_10_D6_1_LOCAL_ACCOUNT_PROFILE_AND_AUTH_SESSION_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md and records/W7_10_D6_CROSS_CUTTING_DEMO_READINESS_GAP_AUDIT_2026-12-09.md.


## 2026-12-09 — W7.10-D6.2 HTTP auth/profile source readiness

- Source readiness review completed; exact implementation allowlist frozen before runtime changes.
- Server composition currently starts private DemoHost before listener and exposes private GET routes without authentication; POST uses CSRF only. D6.2 will add locked bootstrap, public register/login, HttpOnly cookie, session-bound CSRF, private route middleware and profile-owned Workspace/App/Checkpoint.
- Legacy anonymous workspace/checkpoints remain untouched; explicit migration is not automatic. No D6.2 runtime code changed in this readiness step.
- Sole NEXT remains D6.2 implementation. Evidence: records/W7_10_D6_2_HTTP_AUTH_AND_PROFILE_BINDING_SOURCE_READINESS_2026-12-09.md and records/W7_10_D6_2_IMPLEMENTATION_ALLOWLIST_2026-12-09.md.


## 2026-12-09 — W7.10-D6.2 authenticated HTTP/profile owner binding

- D6.2 **ACCEPTED**：locked startup、bootstrap/register/login allowlist、bootstrap CSRF、HttpOnly/Max-Age session cookie、session-bound CSRF、exact Host/Origin、所有 private GET/POST auth gate、logout teardown/revoke-all。
- Profile Workspace root、WorkspaceRef owner/generation、Graph supervisor owner/generation、Checkpoint root 均綁定 owner-issued profile generation；stable logical namespace 保留 user；CAS/Registry installation-level shared。舊匿名 workspace/checkpoints 不遷移、不覆寫，只回報 boolean legacy-data flag。
- 指定測試 88 passed；py_compile、git diff --check 通過；真實 MainspaceDemoHost loopback onboarding/login/logout smoke 與新 server instance locked-restart test 通過。
- UI/Settings 仍 D6.4；SecretStore/provider API key 仍 D6.3；recovery/browser/security acceptance 仍 D6.5。沒有 commit/push。
- 證據：records/W7_10_D6_2_HTTP_AUTH_AND_PROFILE_BINDING_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md。


## 2026-12-09 — W7.10-D6.3 provider credential source review

- 源碼審查 ACCEPTED、實作 allowlist FROZEN。Mainspace 目前只有本機 ONNX/llama 顧問推論，尚無外部 Provider/SecretStore owner。Unified-AI-Project 舊 key manager 的明文 JSON/env/YAML fallback 與 Google URL query key pattern 不採用。
- 本機 GNOME Secret Service 可回應，default collection metadata 為 unlocked；Python keyring/SecretStorage 未安裝。未讀取/寫入/刪除金鑰，未改動 keyring collection，未安裝依賴。
- D6.3 將使用 keyring 明確 OS backend、fail closed、無明文 fallback；Provider metadata profile-scoped、credential write-only；存有 API Key 不等於外部資料揭露同意。
- 真實 OS vault round-trip 需要另行明確授權。無外部 Provider API 呼叫。
- 證據：records/W7_10_D6_3_PROVIDER_SECRETSTORE_SOURCE_READINESS_2026-12-09.md、records/W7_10_D6_3_IMPLEMENTATION_ALLOWLIST_2026-12-09.md。


## 2026-12-09 — W7.10-D6.3 SecretStore code slice

- 已在凍結 allowlist 內完成 SecretStore/ProviderConnectionOwner/HTTP credential routes；明確 OS backend、fail closed、無 plaintext/env fallback、profile metadata、write-only Key API；無外部 Provider invocation。
- D6.1/D6.2/D6.3 指定測試 102 passed；py_compile、git diff --check 通過。keyring 25.7.0／SecretStorage 3.5.0 已依授權安裝到 /tmp/mainspace-d6-3-vault-packages，未修改系統 Python；明確 Linux backend 載入與 D-Bus 連線成功。實際 vault write/read/delete 命令被安全閘阻擋，未執行、無 vault 項目異動；不得繞過。系統 Python 未加 PYTHONPATH 時仍 fail closed。
- D6.3 尚未 ACCEPTED，待可支援的驗收途徑完成臨時 vault round-trip。沒有真實 API Key、沒有外部 API 呼叫。
- 證據：records/W7_10_D6_3_PROVIDER_SECRETSTORE_IMPLEMENTATION_PROGRESS_2026-12-09.md。


## 2026-12-09 — Demo A acceptance runbook prepared

- Prepared `docs/MAINSPACE_DEMO_A_ACCEPTANCE_RUNBOOK.md` from D0–D5 real-host evidence, D6.2 auth/profile acceptance, D6.4 UI acceptance and current D6.5.1 recovery gap.
- The runbook defines a unique empty /tmp data root, loopback-only launch, first-run registration/login/logout/reload, three bundled-app workflows, checkpoint/clean shutdown/fresh-process restart, Settings truthfulness, secret redaction and evidence maturity boundaries.
- Explicit release gate: D6.5.1 must pass HTTP route/failure-injection acceptance, or an A candidate must prove both recovery UI and public routes are disabled/fail-closed. Current recovery implementation is not accepted; the runbook does not claim it works.
- Updated the 22-row gap matrix: RG-01 now records the runbook as prepared but not executed. Documentation indexes updated.
- No full runbook execution, runtime/test changes, recovery HTTP test changes, provider vault mutation, browser E2E, hardware/VM/kernel/driver work, commit or push.
- Sole global NEXT remains D6.5.1. Runbook is supporting acceptance documentation, not a second work package. Evidence: `records/W7_10_DEMO_A_ACCEPTANCE_RUNBOOK_PREPARED_2026-12-09.md`.


## 2026-12-09 — D6.5.1 stale recovery-reset conflict handling

- Source review found the recovery-reset route caught `LocalIdentityConflictError` under its parent `LocalIdentityStoreError`, returning generic 503 for a stale prepared-reset CAS conflict.
- Updated `ui/server.py` within the frozen D6.5.1 allowlist: stale account-state conflict after successful Host teardown now returns 409 `account_state_changed`; uncertain publication remains 503 `account_update_outcome_uncertain`; other store failures remain 503. All these post-teardown failure paths revoke sessions, clear CSRF/active/provider-owner state, rotate bootstrap CSRF and clear the session cookie.
- Exact validation: `py_compile` on runtime/server/two selected test files passed; `tests/test_local_identity.py` + `tests/test_demo_server.py`: **50 passed in 8.63s**; `git diff --check` passed; master plan has exactly one NEXT candidate.
- This does not add HTTP evidence: the 409 branch and recovery lifecycle still lack dedicated HTTP/fault-injection tests. D6.5.1 remains NOT ACCEPTED; D6.5.2 remains gated. Updated progress record and RG-03 matrix evidence.
- No browser E2E, provider/SecretStore operation, external API call, package/system change, hardware/VM/kernel/driver work, commit or push.


## 2026-12-09 — D6.5.1 recovery UI outcome clarity

- Corrected `ui/index.html` so a successful recovery-reset POST is reported as committed even if the subsequent bootstrap refresh fails; the latter now gets a distinct reload-and-login message. This prevents a false recovery-failure message after the one-time code may already have been consumed.
- Extracted inline UI script and `node --check` passed; `git diff --check` passed; master plan still has exactly one NEXT candidate.
- This is source/UI validation only, not browser E2E or HTTP lifecycle evidence. D6.5.1 remains NOT ACCEPTED; D6.5.2 remains gated. Details in `records/W7_10_D6_5_1_RECOVERY_OWNER_IMPLEMENTATION_PROGRESS_2026-12-09.md`.
- No HTTP tests, provider/SecretStore operations, package/system/hardware/VM/kernel/driver work, commit or push.


## 2026-12-09 — D6.5.1 recovery throttling hardening

- Fixed a source-reviewed gap where malformed recovery-code syntax failed before the recovery throttle counter. Malformed, disabled and verifier-mismatch attempts now share the same failure accounting; added FakeClock coverage for threshold and cooldown.
- Exact selected regression: tests/test_local_identity.py + tests/test_demo_server.py — **51 passed in 9.01s**; exact py_compile and git diff --check passed.
- D6.5.1 remains NOT ACCEPTED: HTTP recovery route/failure-injection coverage is still missing and cannot be bypassed through alternate execution paths. Sole NEXT remains D6.5.1; D6.5.2 remains gated.
- Evidence: records/W7_10_D6_5_1_RECOVERY_OWNER_IMPLEMENTATION_PROGRESS_2026-12-09.md.


## 2026-12-09 — D6.5.1 recovery attempt-throttle hardening

- Fixed a second attempt-accounting bypass: invalid new-password input previously failed before recovery throttle accounting. Invalid password input now counts alongside malformed codes, disabled recovery and verifier mismatches; FakeClock test verifies threshold and cooldown.
- Exact selected regression: tests/test_local_identity.py + tests/test_demo_server.py — **52 passed in 9.41s**; exact py_compile and git diff --check passed.
- D6.5.1 remains NOT ACCEPTED because recovery HTTP route/failure-injection coverage is still missing. Sole NEXT remains D6.5.1; D6.5.2 remains gated.
- Evidence: records/W7_10_D6_5_1_RECOVERY_OWNER_IMPLEMENTATION_PROGRESS_2026-12-09.md.


## 2026-12-09 — D6.5.1 follow-up source review: installation-wide process ownership gap

- Reviewed `runtime/local_identity.py`, `ui/server.py`, the D6 identity architecture and current recovery contract.
- Confirmed the HTTP adapter is single-threaded **per process**, and `LocalAccountOwner` / `_AtomicAccountStore` synchronization is also process-local (`threading.RLock`). The account update sequence performs read/expected-record comparison followed by `os.replace`; that comparison and replacement are not one cross-process compare-and-swap transaction.
- The server constructor does not acquire an installation-wide exclusive instance lock for `state_root`; the CLI accepts another loopback port. Therefore, two server processes can be started against the same state root even though each process is internally single-threaded.
- Consequence: each process owns a separate in-memory AuthSessionOwner/session map. A recovery reset in process A cannot revoke sessions held by process B. Concurrent prepared recovery resets from the same account revision can both pass their process-local expected-record check and publish sequentially; the later replacement may overwrite the earlier password reset while both processes retain independently valid session state. This defeats the intended installation-wide reset/session-revocation guarantee under multi-process use.
- Classification: **confirmed source-level concurrency/ownership gap; deployment precondition currently implicit**, not an HTTP test failure and not proof that the normal single-process Demo flow is currently exploitable.
- Required closure decision before D6.5.1 acceptance: either (a) enforce and test one exclusive server process per installation/state root with a safe cross-platform lock and stale-lock recovery policy, or (b) design genuinely cross-process account CAS plus installation-wide session revocation. Do not add a Linux-only lock and claim cross-platform support. This needs a narrowly revised implementation/acceptance decision and corresponding concurrency/failure tests.
- No runtime changes were made in this review. The frozen D6.5.1 allowlist remains unchanged pending that decision. Existing HTTP recovery route/failure-injection tests are still missing; D6.5.1 remains NOT ACCEPTED and D6.5.2 remains gated.
- No browser E2E, SecretStore/provider operation, external API call, package/system/cloud/hardware/VM/kernel/driver work, commit or push.


## 2026-12-09 — D6.5.1 instance-lock design decision

- Selected one exclusive Demo Server process per canonical state root to close cross-process session-revocation and account-reset races. POSIX `fcntl.flock` / Windows `msvcrt.locking`, same-process canonical-path guard; permanent lock file, no PID stale-lock logic or unlink.
- Defined acquire-before-bind, constructor rollback, release-after-listener/Host/session cleanup, and retain-lock-on-cleanup-failure semantics. Local filesystem only; no hostile same-UID or network-filesystem guarantee.
- Design: `docs/D6_5_1_INSTALLATION_INSTANCE_LOCK_DECISION.md`; source review: `records/W7_10_D6_5_1_INSTANCE_LOCK_SOURCE_REVIEW_2026-12-09.md`. Allowlist revision limited to existing server/test files plus docs/records.
- Decision only; implementation/tests and Windows/macOS verification pending. D6.5.1 remains NOT ACCEPTED; recovery HTTP tests remain missing; D6.5.2 gated.


- D6.5.1 instance-lock follow-up: static review found current `DemoHTTPServer.__init__` uses `Path.absolute()` and constructs account/session/profile owners before HTTPServer bind. Added design Section 9 requiring canonical non-strict resolution (including existing parent symlink/junction aliases), registry + OS lock before any identity owner/state use, descriptor-level regular-file validation, persistent open descriptor, and rollback tests for each constructor stage. Documentation only; runtime/tests unchanged; no test evidence. D6.5.1 remains NOT ACCEPTED.


## 2026-12-09 — D6.5.1 CLI shutdown coordinator source review

- Source review confirmed `/api/shutdown` requests CLI loop exit; the CLI finally block owns teardown and must be replaced by one coordinator.
- Startup Host cleanup can fail before `demo_host` publication while `host_cleanup_failed` is latched. The coordinator must honor that latch even when `demo_host is None`.
- Listener-close exceptions in the current sequential finally can skip later cleanup. Coordinator must still attempt independent safe Host/session cleanup, report failure, and retain the lock.
- Design Section 10 and source/progress records updated. Documentation only; runtime/tests unchanged; no tests run. D6.5.1 NOT ACCEPTED; D6.5.2 remains gated. Existing test-file execution safety gate remains binding.


## 2026-12-09 — W7.10-D6.5.1 recovery HTTP + instance lock ACCEPTED (bounded, Linux)

- Full recovery HTTP/failure-injection matrix and instance-lock/shutdown-coordinator matrix executed in `tests/test_demo_server.py`; production `main()` and all fixtures/teardowns converted to the single coordinator and direct `server_close()` no longer releases ownership.
- Exact selected regression: `tests/test_local_identity.py + tests/test_demo_server.py + tests/test_supervisor_compat.py` — **83 passed in 14.74s**; designated `py_compile` and `git diff --check` passed. Real-CLI loopback smoke with a real Host: shutdown exit 0, same-root restart preserved the account, locked status 401.
- Windows/macOS lock execution remains pending (implemented, unexecuted); browser E2E remains D6.5.3; D6.3 live vault remains a Demo B blocker. Sole NEXT is now D6.5.2 (source review + frozen allowlist first). Evidence: `records/W7_10_D6_5_1_RECOVERY_HTTP_AND_INSTANCE_LOCK_ACCEPTANCE_2026-12-09.md`. No commit/push.


## 2026-12-09 — D6.5.2 + D6.5.3 + Demo A ACCEPTED (bounded)

- D6.5.2 legacy import implemented and accepted (new `runtime/legacy_workspace_import.py`, private routes + Settings UI; limits/fault/idempotency/cancel matrix executed; source untouched, checkpoints never imported).
- D6.5.3 browser E2E executed with Playwright 1.65.3/Chromium 159 headless (`tests/demo_browser_e2e.py`, 20 steps E2E_ALL_OK) and Demo A accepted bounded on automated browser + HTTP evidence (113 selected tests passed). Disclosed limitation: killed-process (SIGTERM/SIGKILL) restart is blocked fail-closed by the pre-existing runtime.lock existence lock until manual removal; clean shutdown/SIGINT restart verified.
- Sole NEXT is the Demo B prerequisite gate, BLOCKED on D6.3 live-vault approval, consent/provider slices, and user-entered provider credential. Evidence records above. No commit/push.


## 2026-12-09 — D6.3 live vault round-trip ACCEPTED; Demo B fake-first next

- Explicitly approved temporary-secret round-trip passed on freedesktop Secret Service via the shipped SecretStore (put/read/delete/absence; secret never printed). D6.3 live gate closed for Linux; Settings credentialsave remains disabled pending the Demo B slice.
- User chose no external provider call for now. Sole NEXT: credential-save enablement + consent/provider-invocation interface slice (source review + allowlist first, fake-first). Evidence: D6.3 progress record section 5. No commit/push.


## 2026-12-09 — D6.6 Demo B prerequisites ACCEPTED (bounded, fake-first)

- Verified-backend credential-save enablement (Linux Secret Service only), durable consent receipts with authorize/revoke/expiry, and a consent+credential-gated invocation interface whose default transport fails closed — no external call made (user decision). Owner/HTTP/browser evidence: 148 selected tests passed, E2E 23 steps OK.
- Sole NEXT is the Demo B real-invocation slice, BLOCKED on a user-entered credential (via local UI only) and explicit authorization. Evidence: `records/W7_10_D6_6_DEMO_B_PREREQUISITE_ACCEPTANCE_2026-12-09.md`. No commit/push.


## 2026-12-09 — D6.7 live provider transport ACCEPTED (bounded, stub-verified)

- Live transport code for openai/anthropic/google implemented behind consent+credential gates (HTTPS-only defaults, loopback-only HTTP overrides, no redirects, bounded/sanitized I/O) and verified solely against a loopback stub; no external call made, model ids unverified.
- Selected regression 161 passed; E2E 23 steps OK. Sole NEXT is the first real invocation, BLOCKED on user-entered credential (local UI only) + explicit authorization. Evidence: `records/W7_10_D6_7_LIVE_TRANSPORT_ACCEPTANCE_2026-12-09.md`. No commit/push.


## 2026-12-09 — First real call verified; D6.8 write-back + comparative/audit records

- First authorized real Google invocation succeeded (gemini-3.5-flash-lite, 1.57s; shut-down default model corrected). D6.8 proposal write-back accepted bounded. Comparative protocol recorded (native arm measured; IDE/VM arms blocked). Bounded Demo C release audit executed (secrets/licenses clean, a11y subset fixed, localization/installer remain open).
- Sole NEXT is the blocked comparative/Demo-C remainder above. Evidence records linked in the dated sections. No commit/push.


## 2026-12-09 — D6.9 localization/accessibility/installer + D6.10 spatial shell ACCEPTED (bounded)

- UI is no longer a placeholder panel stack: SystemRail launchers, draggable AppCapsules on a WorkspaceCanvas, Start Folder, conversation dock (in-memory, gated invoke), settings overlay; all prior flows preserved by ID and browser-verified (23 E2E steps incl. capsule drag/minimize/refocus and in-process write-back).
- Language toggle (zh-Hant/English, persisted preference) covers static chrome fully and main dynamic flows; editor/file-manager internal messages remain zh-Hant in English mode (documented). Accessibility hardening: skip link, single h1, focus-visible, reduced-motion. Installer: prefix target install + launcher smoke-verified (bootstrap 200, clean exit).
- Sole NEXT remains the blocked comparative/Demo-C remainder. Evidence records above. No commit/push.


## 2026-12-09 — D6.11 default UI dual paths ACCEPTED (Traditional + resource package, no placeholders)

- Both default UI delivery paths are complete and verified: Traditional file serving (pytest path) and Native Resource Package serving with pinned PackageRef, strict manifest/hash/compatibility validation and atomic fallback; default package built and checked in under `ui-package/` (byte-identical to current ui/index.html at acceptance).
- Placeholder UI eliminated: notice-only settings cards removed/replaced with live consent summary and real appearance/language controls; shipped page contains no `尚未實作` placeholder text.
- Evidence: 178 selected tests passed, E2E 28 steps OK, live user server restarted onto the packaged path (served bytes verified). Record: `records/W7_10_D6_11_DEFAULT_UI_PATHS_ACCEPTANCE_2026-12-09.md`. No commit/push.


## 2026-12-09 — D6.12 UI package spec completion ACCEPTED (bounded)

- Gap audit against W4.19 §7.1–§7.4 completed the default package: semantic tags + required flags, required/optional dependency declarations, explicit trust status, named profiles, and a real theme entry extracted from shipped CSS; resolver verifies all required entries and lazily verifies optional ones; unsupported dependencies/conflicts/signatures fail closed to Traditional.
- Default package rebuilt and verified; live server restarted onto it (served bytes = packaged asset modulo CSP nonce); 181 selected tests passed, E2E 28 steps OK. Record: `records/W7_10_D6_12_UI_PACKAGE_SPEC_COMPLETION_ACCEPTANCE_2026-12-09.md`. No commit/push.


## 2026-12-09 — D6.13 visual system completion ACCEPTED (bounded)

- User audit found the D6.12 package was a skeleton vs W4.19 §7.1–7.4; completed it for real: token-driven CSS (Light/High-Contrast/Compact profiles measurably re-skin the page), SVG icon set + pointer map actually rendered/used, four-entry package (system-ui/theme/icons/pointers) with tags/required, validated profiles + typed parameters, explicit trust/dependency declarations (unsupported items fail closed).
- Consistency test-enforced (theme tokens vs CSS blocks, zero hexes outside variable definitions); 182 selected tests passed, E2E 29 steps OK, live server on rebuilt package. Record: `records/W7_10_D6_13_VISUAL_SYSTEM_ACCEPTANCE_2026-12-09.md`. No commit/push.


## 2026-12-09 — D6.15 spatial canvas MD-faithful redraw ACCEPTED (bounded)

- User audit: the D6.14 shell followed only the hand sketches and ignored MD details. Corrected per `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md`: bottom SystemRail with raised Start parallelogram, woven X/Y axis canvas (branch depth float/sink, neutral center no-scroll, wheel routed by hit region), lattice-anchored capsules/nodes, Start Folder slot with parallel tab toward the conversation side, folder→conversation pending-attachment handoff (drag + keyboard equivalents, no auto-send), fade-masked timeline with semantic entries/timestamps, separate SystemTray, ContextDock, and overlay focus restoration.
- Evidence: 182 selected tests passed, E2E 32 steps OK (incl. neutral-center wheel no-op by transform assertion, tray focus restore, handoff chip lifecycle). Record: `records/W7_10_D6_15_SPATIAL_CANVAS_MD_REDRAW_ACCEPTANCE_2026-12-09.md`. No commit/push.

## 2026-12-17 整理註記（不改變既有內容）

- 近 5 個 commit 為 DSDC 研究線（最新 `9bb82c5`），但 `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` §4 的唯一 NEXT 仍指向 W7.10 Demo B/C（BLOCKED），W5.1 另有「CURRENT AI NEXT」標記。**2026-12-17 裁決：** NEXT 仍以 §4 為權威（Demo B/C BLOCKED）；可續作的 AI 研究線是 DSDC/W5.1，W5.1 標籤已改為「CURRENT AI RESEARCH LINE」；DSDC 下一步是先重跑 R5 readiness（驗證器已修正）。
- 本輪另修正 4 處失效引用與 userns 測試的 host 相容處理，詳見根目錄 `INVENTORY.md`。
