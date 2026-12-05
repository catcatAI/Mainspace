# Mainspace 主計畫：工程路線與階段閘門

**文件角色：** 唯一的跨子系統執行路線入口。  
**基線日期：** 2026-12-05  
**狀態：** 整理中；已完成項目以程式、測試與研究紀錄為準。

## 1. 專案分區與權威來源

| 區域 | 內容 | 能否被執行系統依賴 |
|---|---|---|
| `design/`, `DESIGN.md` | 原始 Mainspace 核心架構與不變式 | 是，經確認的架構基線 |
| `docs/` | 子系統架構規格 | 是，經核准的規格 |
| `plans/` | 主計畫、子計畫、遷移計畫 | 否；只指導工作 |
| `research/` | 原始碼觀察、實驗、缺口、外部比較 | 否；研究結果不是 runtime contract |
| `records/` | 實作、測試、決策、版本與驗收紀錄 | 否；作為追溯證據 |
| `runtime/` | Mainspace 執行程式 | 是，但須符合成熟度標籤與公開契約 |
| `applications/` | graph-native 應用與適配層 | 由 Supervisor/Registry 管理 |
| `examples/` | 驗證用應用與參考實作 | 否；除非明確升級為正式元件 |
| `tests/` | 單元、契約、整合測試 | 不作為 runtime dependency |

**不可混淆：** 研究、計畫、紀錄不是成品；範例不是正式應用；通過 mock 測試不是 kernel isolation 驗證。

## 2. 版本與相容策略

- Mainspace 現有 runtime 是歷史基線；Graph-native、Presentation、Unified AI 是分階段加入的新架構能力。
- 新舊 API 不得以相同名稱暗中改變語意。每個公開契約需有 schema/API version。
- 目前不做大規模檔案搬移：先建立 import/dependency map，再按工作包搬遷，保留相容 facade 與測試。
- 新版實作不得直接依賴舊版私有模組；如需重用，建立明確 Adapter，並記錄來源與退場條件。
- 原 Unified-AI-Project 是獨立參考倉庫，不是 Mainspace 的子目錄或 runtime dependency。

## 3. 路線編號規則

- `design/13-roadmap.md` 的 Phase 0–7 是原始 Mainspace OS 落地路線。
- `docs/GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md` 的 Phase 6.x 是 Graph-native 應用子計畫。
- Unified AI 使用 U0–U8；Presentation 使用 P0/P1/P2… 子計畫編號。
- 不同路線的編號不可互相覆蓋；跨路線依賴只由本主計畫與依賴地圖表達。

## 4. 系統級工作流

`RESEARCH → SPECIFICATION → CONTRACT → IMPLEMENTATION → UNIT/CONTRACT TEST → INTEGRATION → ACCEPTANCE → RELEASE`

任何階段失敗都回到該工作包修正；不允許把研究程式直接搬到 runtime，也不允許以文件宣稱取代測試。

## 5. 依賴總覽

| 順序 | 工作流 | 依賴 | 目前狀態 |
|---|---|---|---|
| G0 | 主機安全與工程治理 | 無 | A 級邊界已決定；仍有資源限制與 kernel 驗證缺口 |
| G1 | 原有 Mainspace 核心與契約 | G0 | 有大量既有實作；需持續做設計/實作差距盤點 |
| G2 | Graph Runtime / CAS Catalog | G1 的 identity、storage、trust 概念 | 軟體原型與測試已建立 |
| G3 | Registry / Version / Supervisor | G2 | Phase 6.11/6.12 軟體實作與聚焦測試已完成 |
| G4 | Presentation contracts / Scene / Audio policy | G2 的 graph vocabulary；獨立 OS 子系統 | P0/P1 軟體參考已完成；無像素渲染與實際裝置後端 |
| G5 | Unified AI State Container | G2/G3 的資料與應用生命週期契約 | M1 初版已實作；尚未整合成完整 AI 應用 |
| G6 | Unified AI lifecycle / neural / learning / memory | G5 | 未開始或僅研究；必須逐工作包遷移 |
| G7 | Presentation CPU Renderer / Asset Pipeline / Window Manager | G4 | 未完成；只做記憶體內參考渲染 |
| G8 | 應用整合與受控 VM 驗證 | G0–G7 | 未開始；VM 需另行安全審查與資源上限 |

## 6. 子系統路線

### A. Mainspace 核心與硬體安全

- 保持 A 級硬體保護：日用主機不承擔實驗風險。
- 允許靜態審查、純函式、mock syscall boundary、文件與編譯。
- 不允許真實 guest、KVM、namespace/mount/Landlock kernel integration、裝置節點、ioctl、GPU/DRM、實體音訊/顯示、DMA、VFIO、磁碟破壞性操作。
- 未來 VM 必須 disposable image、CPU/RAM/IO/process/time 硬限制、無硬體 passthrough。
- L5 的 PID namespace、cgroup 資源限制、kernel integration 仍是缺口；不得把目前 mock 測試說成隔離已驗證。

### B. Graph-native Application

已完成軟體階段：
- Graph node / typed relation / immutable ExecutionPlan。
- CAS sharded catalog、lazy metadata resolution、lazy artifact activation。
- CAS root pinning、GC、runtime lease、crash-durable metadata。
- Application Registry、版本固定、active pointer、rollback。
- Graph Application Supervisor、in-process lifecycle。

仍未完成：
- 正式通用二進位/語言載入器。
- OS process isolation、資源控制與 VM 驗證。
- catalog 多層索引、快取淘汰、跨主機一致性、簽章與 schema migration。

### C. Presentation System

已完成軟體參考：
- Presentation contracts。
- Graph vocabulary。
- 新增 OS critical > Presentation continuity > ordinary applications 的服務級資源優先權規格；顯示需保留最低自持資源與 last-known-good 狀態。
- bounded SceneGraph → DrawCommands。
- MockAudioSink、voice budget、priority、ducking。

待辦依賴順序：
1. P1 純軟體 Resource Priority Arbiter 已完成（合成壓力輸入、分級預算、遲滯與恢復；不呼叫 OS scheduler）。
2. P2 Presentation Supervisor 軟體模型已完成：last-known-good SceneFrame、system fallback surface、bounded/coalescing frame queue、App stall/recovery。
3. P3 軟體 frame lifecycle/deadline 與 priority-inversion 模擬已完成：有界工作佇列、deadline miss/expired/deferred 分類、每 App 最新 frame coalescing、合成 priority inheritance；P1/P2/P3 聚焦回歸 42 passed。見 records/PRESENTATION_P3_FRAME_DEADLINE_2026-12-05.md。
4. P4a 多資源預算模型已完成：CPU time、memory capacity/bandwidth、storage bandwidth/IOPS/queue slots、network bandwidth；依 contention domain 保留 OS/Presentation minimum，剩餘依優先級與同級公平分配；儲存/記憶體/網路壓力進入 P1 壓力狀態機。聚焦回歸 57 passed。見 records/PRESENTATION_P4A_MULTI_RESOURCE_BUDGET_2026-12-05.md。
5. P4b synthetic/replay metrics provider 與 versioned dry-run decision stream 已完成：同一 snapshot 串接 P1/P4a/P2/P3；domain pressure、resource allocation、CPU class budget、presentation continuity 與 scheduler 結果均可追溯；bounded trace 有 overflow/drop accounting。聚焦回歸 71 passed。見 records/PRESENTATION_P4B_REPLAYABLE_DECISION_PIPELINE_2026-12-05.md。
6. Asset schema / CAS asset loader / license provenance。
7. CPU-only in-memory rasterizer（先定 pixel format、clipping、z-order、transform、font/text boundary）。
8. Theme / design token / typography / motion system。
9. Window & workspace state manager。
10. Semantic tree navigation / accessibility contract。
11. Input routing integration。
12. Mock timing/streaming tests。
13. 真實 display/audio backend 僅在未來 VM/設備策略通過獨立安全閘門後評估。

### D. Unified AI Mainspace

依 `plans/UNIFIED_AI_MAINSPACE_MIGRATION.md` 的 U0–U8 執行。原專案只作來源研究；不得整庫複製。先把狀態、生命週期、神經核心、學習、記憶、模型適配拆成不同工作包，逐個完成依賴與契約審查。

### E. Mainspace Storage Fabric

依 `docs/MAINSPACE_STORAGE_FABRIC_ARCHITECTURE.md` 與 `plans/MAINSPACE_STORAGE_FABRIC_PLAN.md` 執行 SF0–SF8。目標是使用者面對統一虛擬儲存空間、OS 主動做可解釋的資料配置；底層仍保留實體裝置與故障域邊界。第一階段只做靜態審查、純記憶體 inventory/planner/migration simulation。不得自動接管、格式化、分割、RAID、條帶化或搬移日用主機上的實體磁碟資料。

### F. Translation & Hardware Bring-up

- 長期路線依 `plans/MAINSPACE_TRANSLATION_AND_HARDWARE_BRINGUP_PLAN.md` 的 T0–T7 執行。
- T0–T5 先以靜態盤點、純軟體契約、fake/synthetic 與虛擬裝置推進；現有 `runtime/l5/translator.py` 不得在日用主機執行。
- T6 專用實驗設備 Bring-up 尚未核准；T7 Early OS Lifecycle 是遠期驗收，不是當前狀態。
- Translator 不持有任意硬體權限；裝置操作經 Device Broker/Backend、capability 與資源政策。

## 7. 工作包完成定義（DoD）

每個工作包必須交付：
1. 唯一 ID、負責範圍、非目標。
2. 上游依賴與下游使用者。
3. 公開資料契約/API/schema 與版本。
4. 正常、失敗、取消、重試、關閉路徑。
5. 資源上限與安全能力需求。
6. 單元測試、負向測試、契約測試；需要時加整合測試。
7. 驗收命令與實際結果。
8. 未完成項、風險、回退方式。
9. 研究來源、決策、實作 commit/檔案追溯。
10. 明確標記：RESEARCH / SPECIFIED / IMPLEMENTED / TESTED / INTEGRATED / VERIFIED。

沒有上述資訊，不得標成完成。

## 8. 變更控制

- 每次只推進一個可驗收工作包；跨模組變更需先更新依賴圖。
- 契約變更必須同步更新消費者清單、遷移策略與回歸測試。
- 不允許用一個「整合」工作包包住多個尚未驗證的子系統。
- 不允許未盤點依賴就重命名、搬移、刪除模組。
- 不自動 commit/push。
- 研究證據與實作紀錄分開保存。

## 9. 近期執行順序

1. 完成目錄與文件分類、連結修正、成熟度標記。
2. G0 依賴盤點：已發現並修正 legacy/Graph Supervisor 模組路徑衝突；繼續完成 ResMgr、Mainspace Gate、持久化、UI/CLI 邊界。
3. 按 `plans/MAINSPACE_MODULE_BOUNDARY_SPLIT_PLAN.md` 執行 B0–B7；每批先相容測試再拆分。
4. 對 Graph/CAS/Registry/Supervisor 做完整回歸與 API 邊界檢查。
5. 對 Presentation 建立 Asset Pipeline 工作包，再做 CPU renderer。
6. 對 Unified AI 先完成 U0 來源盤點，凍結來源 commit，逐模組補 ledger。
7. 只有上述依賴明確後才進行跨子系統整合。
