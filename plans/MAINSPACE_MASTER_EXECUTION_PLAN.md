# Mainspace 唯一主執行計畫

**文件角色：** 全專案唯一的排序、依賴、狀態與階段閘門權威來源。
**基準日期：** 2026-12-05
**版本：** 1.0 — Consolidated Execution Baseline
**原則：** 子計畫不得自行改變全域執行順序；所有工作包必須在本文件登錄後才可排入執行。

---

## 0. 本文件如何統一所有計畫

本文件是唯一的「做什麼、先做什麼、依賴什麼、何時算完成」來源。

其他文件的權限固定如下：

| 文件類型 | 唯一責任 | 不得做的事 |
|---|---|---|
| 本文件 | 全域排序、跨子系統依賴、工作包狀態、下一步、階段放行 | 不取代技術規格與測試細節 |
| plans/ 下的專項文件 | 單一子系統的詳細步驟、契約、測試矩陣、風險與驗收 | 不另訂跨專案優先順序、不自行宣告全專案下一步 |
| design/ | 原始架構意圖、原則與歷史產品路線 | 不直接代表目前工程排程 |
| docs/ | 已選定或收斂中的正式子系統規格 | 不以規格存在代表實作完成 |
| research/ | 程式碼觀察、稽核、外部研究與缺口證據 | 不直接變成 runtime 契約 |
| records/ | 已發生的實作、測試、事故、決策與驗收證據 | 不記錄預期結果為完成 |
| PROJECT_STATUS.md | 本文件的簡短狀態摘要與證據索引 | 不維護第二套工作排序 |

**衝突裁決：** 本文件 > 專項計畫的排序敘述 > README/狀態摘要。技術規格若與本文件的安全或依賴條件衝突，先停止受影響工作，修訂規格與本文件後才能繼續。

### 0.1 狀態字典

- NOT STARTED：尚未開始。
- RESEARCH：正在盤點或證據不足。
- SPECIFIED：契約/設計已寫明，尚未實作。
- IMPLEMENTED：程式碼已存在。
- TESTED：指定測試範圍通過；不自動代表整合或安全驗證。
- INTEGRATED：已接入指定上游/下游。
- VERIFIED：只在明確列出的環境與條件下驗證。
- BLOCKED：有明確前置條件未滿足。
- DEFERRED：有意延後，不是遺漏。
- ACCEPTED：工作包驗收完成，仍需保留其已知限制。

一個工作包可同時有不同成熟度，例如「IMPLEMENTED + TESTED（純記憶體 mock），kernel VERIFIED = NO」。

### 0.2 工作包共同交付規則

每一工作包必須有唯一 ID、範圍/非目標、六類依賴（import/call/data/lifecycle/resource/security）、公開契約版本、資源上限、成功/失敗/取消/重試/關閉路徑、正負向測試、實際驗收命令與結果、風險/回退、文件與 records 追溯。

未達此要求不得標記 ACCEPTED。不得以 mock 測試宣稱 kernel isolation、硬體、效能或真實裝置能力已驗證。

### 0.3 依賴循環與根因最小切割

- 當問題、Owner、契約或階段互相依賴形成閉環時，先找出最小 cycle core（最少節點與有向依賴邊），追查共同因果根因；不得為每個症狀各加一層 adapter、callback、revision、Gate 或工作階段。
- 依賴必須按 import/call/data/lifecycle/resource/security 六個維度標出方向與具體契約。只拆 import 不代表已拆除跨域生命週期或資源循環。
- 優先以單一 canonical owner、neutral immutable contract、authority-issued capability/receipt、單向 event/command、staged reserve→work outside locks→revalidate→publish 打破循環。Shared Gate 是序列化基礎設施，不是用來掩蓋雙向 Owner 依賴。
- 設計收斂後必須重畫六維依賴圖，證明沒有把循環搬到另一層、重複建立權威／計數器，或把獨立依賴線不必要地串成長鏈。
- 階段收尾時將症狀按共同根因合併，找出最小切割與依賴順序；獨立工作線可在穩定中立契約上分別前進，僅在真正需要共同資料／權威時匯合。
- 詳細診斷與驗收程序：docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md。


### 0.5 Demo 前常規工作之持續授權

使用者已授予 W7.10 Runnable Common-Application Demo 前的主計畫常規工作持續授權：凡排定在 W7.10 之前且未觸及排除操作的文件／研究、一般 Runtime 實作、純軟體／mock／synthetic、明確範圍測試及 E0 整合，可依唯一 NEXT 自動繼續，不必逐個小階段重問。若來源證據發現完成既定前置成果必須新增一般軟體工作，可先登錄主計畫、明列依賴與驗收後自動納入；不得藉此擴張到無關功能或繞過安全閘門。完整範圍與排除事項以 [PRE_DEMO_STANDING_AUTHORIZATION_POLICY.md](../docs/PRE_DEMO_STANDING_AUTHORIZATION_POLICY.md) 為準。

此授權不覆蓋 tests/l5、未篩選全測試、日用主機真實 Guest／kernel／driver／device 操作、實體儲存寫入、VM kernel/Guest、破壞性操作、commit/push 或其他明列排除事項。W7.4/W7.5、W2.6/W2.15 等原有獨立核准仍有效。W6.1-R 硬體規格／driver／firmware 只讀研究可在相關工作需要時提前；實際專用硬體 bring-up、boot/firmware/driver 與實體 backend 移至 W7.10 後的 W8，仍須新設備及獨立核准。

### 0.4 階段參考來源使用規則

- 每個 W0–W8 工作包表格都必須有「參考入口（必讀／條件式）」欄；它是階段執行要求，不是裝飾性連結。
- 開始工作包前，先按該列 ID 開啟 docs/MAINSPACE_REFERENCE_CATALOG.md 對應項；「必讀」者在 source review/acceptance record 記錄實際檢視的檔案、模組、版本與結論。
- 「條件式」要同時寫明觸發條件；未觸發時記錄未使用原因，不可假稱已參考。
- 無直接參考時明確標記無，不為填表而硬套不相關來源。
- 階段收尾 record 必須記錄已查閱／未查閱／採納／改造／拒絕／待驗證；新來源先登錄 Catalog。
- 參考只提供待檢驗模式；Mainspace 契約、source evidence、測試與實驗才決定採納。嚴禁直接搬運未除錯的外部程式碼。
- 專項計畫內部分期亦須標註參考 ID；本表是全域入口，專項文件不得另建平行參考清單。
- **歷史階段聲明：** 已完成階段現在新增的參考欄只作後續回歸、重開、跨階段整合與設計修訂的導航；不追溯宣稱當時已查閱這些來源，也不改寫既有 acceptance evidence。


---

## 1. 全域不可變限制

### 1.1 A 級日用主機保護

- 日用主機是受保護的開發與觀察平台，不是實驗設備。
- 允許靜態閱讀、文件、編譯、純函式、純記憶體模型、mock syscall boundary、synthetic/replay 測試。
- 禁止在日用主機執行 Mainspace/translated Guest、Mainspace KVM API/核心整合、VFIO、namespace/mount/Landlock/seccomp kernel integration、device node/ioctl、GPU/DRM、實體音訊/顯示、DMA、firmware/driver 修改、實體磁碟寫入或破壞性儲存操作。通用 Linux VM 僅可作為軟體測試隔離層，且每次須另行明確核准、一次性映像、資源上限、無網路/host share/硬體 passthrough；B0 核准不延伸到其他工作包。
- 不得執行 tests/l5；不得用未篩選的全測試命令。
- VM 不等於零風險。任何 VM kernel integration 都需要獨立核准、一次性映像、CPU/RAM/IO/process/time 上限、無硬體 passthrough。
- T6 實體硬體 Bring-up 必須使用另行指定的專用實驗設備，且需要新的明確核准；本計畫不授權啟動。
- 測試環境、mock、VM、專用設備的證據必須分開記錄。

權威細節：HOST_SAFE_DEVELOPMENT_PLAN_2026-12-05.md、records/TEST_BOUNDARY_DEVIATION_2026-12-05.md、research/HARDWARE_ACCESS_INVENTORY.md。

### 1.2 系統優先級

全系統資源與故障優先順序固定為：

1. OS 核心與系統可恢復性。
2. Presentation continuity（桌面/畫面/輸入回應的最低自持能力）。
3. 一般應用與背景工作。

OS critical 時，顯示子系統保留 last-known-good 狀態與最低控制預算；不得因單一 App stall 清空桌面。此軟體政策不保證 GPU reset、modeset 或實體 link 故障時螢幕不黑屏。

### 1.3 架構不變式

- Graph-native app 以 typed graph、immutable ExecutionPlan、CAS/Registry 版本固定為主；目錄只作 legacy projection。
- Handle/Capability 與 Graph Node identity 不可互相替代。
- Adapter/translator 不持有任意硬體權限、不實作 Mainspace 核心語意；未知操作預設拒絕。
- Presentation、Audio、Input、Accessibility、美術資產與音效是 OS 一級子系統，不是最後才加的裝飾。
- Unified AI 採 clean-room 重建；原 Unified-AI-Project 僅作唯讀來源研究，不整庫複製。
- 儲存先完成虛擬語意、容量帳與遷移模型，不得自動接管或重分割日用主機實體磁碟。

---

## 2. 全域依賴圖與執行順序

下列順序是跨子系統的主序列。相同波次內可在依賴已滿足時平行工作；不得跨越波次偷跑下游整合。

| 波次 | 全域階段 | 必要成果 | 放行條件 | 參考入口（必讀／條件式） |
|---|---|---|---|---|
| W0 | 治理、安全與事實基線 | A 級限制、硬體入口清單、模組/資料/生命週期依賴圖、成熟度清冊 | 風險入口已分類；測試命令有明確白名單 | R-GOV-001（必讀） |
| W1 | 核心契約與所有權正確性 | Gate、Handle、Object、Job、Policy、Finalizer、ResMgr accounting/lock 契約 | P0 權限/生命週期/相容性測試與未解鎖序問題有明確結論 | R-GOV-001（必讀）；R-APP-001、R-UX-005（條件式：Graph/Input owner） |
| W2 | FS 與 Storage 底層抽象 | FS backend、aggregate quota、CAS/Graph storage adapters、Storage Fabric placement/migration contracts | 不再以不穩定 path reopen 當安全邊界；容量/lease/GC 一致 | R-GOV-001（必讀）；R-APP-001、R-AI-001（條件式：CAS/Memory） |
| W3 | Graph-native 執行與應用生命週期 | Graph/CAS/Registry/Supervisor 整合、loader、版本切換、隔離邊界設計 | immutable plan、rollback、資源/權限/關閉行為可驗收 | R-GOV-001、R-APP-001（必讀） |
| W4 | Presentation 完整軟體鏈 | Scene/Asset/CPU render、Window/Theme/Text/Accessibility/Input/Audio、資源仲裁 | 完整 fake/replay 資料流與降級/恢復行為可驗收 | R-GOV-001、R-UX-002–007、R-AI-004（依工作包必讀） |
| W5 | Unified AI clean-room 建置 | U0–U8 逐包完成，成為 graph-native app | 神經、學習、記憶、模型適配、生命週期與 UI 均有獨立契約 | R-GOV-001、R-AI-001–004、R-UX-001/003、R-APP-001（依工作包必讀） |
| W6 | 轉譯與相容層軟體工程（Demo 前限軟體／fake／virtual；實體 bring-up 延後） | Guest/Host ABI、HLE/syscall、DBT、GPU/Audio/Input/Storage adapters、fake/virtual Device Backend | 選定相容路線的語意、權限、資源、失敗回退及 conformance 通過；T6 實體 bring-up 不屬本波次放行 | R-GOV-001、R-HW-001（必讀） |
| W7 | 虛擬整合、Runnable Demo 與系統驗收 | E0/E1 可重現整合、Runnable Common-Application Demo pilot、故障注入、回滾、效能基線、release audit | 獨立 VM 核准與完整驗收報告；不依賴日用主機硬體 | R-GOV-001（必讀）；依整合域回指 R-* |
| W8 | 專用設備 Bring-up / Early OS | 真實 boot、device lifecycle、核心/顯示/輸入/音訊/儲存最小閉環 | 新設備、新核准、分階段硬體安全驗收；最後才可宣稱 Early OS | R-GOV-001、R-HW-001（必讀） |

**依賴關係：** W0 → W1 → W2 → W3；W3 與 W4 的軟體契約可在部分依賴滿足後交錯，但 W5 依賴 W3/W4；W6 的 Demo 前軟體相容工作（W6.1–W6.13）依賴 W1 並消費 W2/W3/W4 契約；W7.10 只依賴所選相容路線，不依賴 W6.14 實體 bring-up 或 W6.15 Early OS；W8 依賴 W7.10 與獨立核准。W6.14 移交 W8.1/W8.2 後，W6.15 在 W8.6 後；W4 的 OS 優先權與 Presentation 基礎模型已提前完成，不代表 W4 全部完成。

---

## 3. 唯一工作包總表（目前狀態與先後）

### W0 — 治理、安全與事實基線

| ID | 工作包 | 狀態 | 後續/放行條件 | 參考入口（必讀／條件式） |
|---|---|---|---|---|
| W0.1 | A 級主機安全政策與禁止清單 | ACCEPTED（政策決策）；M0 入口盤點仍 PARTIAL | 完成全 repo shell/test/subprocess/indirect entry audit | R-GOV-001（必讀） |
| W0.2 | 測試風險分級與安全命令白名單 | PARTIAL | 固定 E0/E1/E2/E3 測試清單；tests/l5 永不列入日用主機 | R-GOV-001（必讀） |
| W0.3 | import/call/data/lifecycle/resource/security 六類依賴圖 | PARTIAL | 補齊動態呼叫、callback、持久化、資源與安全邊 | R-GOV-001（必讀） |
| W0.4 | 文件治理與唯一主計畫 | IN PROGRESS（本版建立） | 子計畫降級為技術細節，所有工作包納入本表 | R-GOV-001（必讀） |
| W0.5 | 公開版本準備 | BLOCKED | 第三方授權盤點、完整 secret scan、工作目錄審查、release gate | R-GOV-001（必讀） |

### W1 — 核心契約、所有權、同步與模組邊界

| ID | 工作包 | 狀態 | 後續/放行條件 | 參考入口（必讀／條件式） |
|---|---|---|---|---|
| W1.1 | G0 Supervisor/GraphSupervisor 模組邊界 | ACCEPTED（既有入口保留） | 後續相容性持續回歸 | R-GOV-001（必讀）；R-APP-001（條件式：Graph/Registry owner） |
| W1.2 | B2.1 HandleTable state/generation/lease | IMPLEMENTED + TESTED | 補齊 golden ABI 與所有 P0 覆蓋證據 | R-GOV-001（必讀） |
| W1.3 | B2.2 namespace/tenant/persona ownership | IMPLEMENTED + TESTED | 持續負向權限回歸 | R-GOV-001（必讀） |
| W1.4 | B2.3 object reference ledger/finalizer ownership | IMPLEMENTED + TESTED | finalizer failure/retry 與 cross-owner regression | R-GOV-001（必讀） |
| W1.5 | B2.4 Gate operation leases | IMPLEMENTED + TESTED | ABI compatibility gate | R-GOV-001（必讀） |
| W1.6 | B2.5 bounded Job drain/revocation | IMPLEMENTED + TESTED | shutdown/race regression | R-GOV-001（必讀） |
| W1.7 | B2.6 fail-closed Policy/Gate enforcement | IMPLEMENTED + TESTED | 未知 policy/exception 持續 fail closed | R-GOV-001（必讀） |
| W1.8 | B2.7 service finalizer/MemService accounting | IMPLEMENTED + TESTED | accounting reconciliation | R-GOV-001（必讀） |
| W1.9 | B2.8 synchronization/race/fault tests | PARTIAL（in-process G1 ACCEPTED；durable G2 DEFERRED） | Mainspace/Handle/Policy/Mem concurrency first pass and ResMgr G1 facade audit accepted; production cross-process authority moved to W2.16 G2 gate | R-GOV-001（必讀） |
| W1.10 | B2.9 OPEN rollback / B2.10 least privilege / B2.11 callback lock boundary / B2.12 bounded FS I/O | IMPLEMENTED + TESTED（指定軟體測試） | 不代表 FS path boundary 安全 | R-GOV-001（必讀） |
| W1.11 | ResMgr child-manager ownership、callback 外移、lock order、跨程序協定 | PARTIAL（G1 ACCEPTED；G2 DEFERRED 至 W2 durable backend） | **G1 in-process ownership/lock/finalizer gate 已接受**：8 個 child views allowlist/read-only、AST lock coverage audit、Migration/Scrubber/Update callback boundary、shared lifecycle、四個 child history adapters、optional transaction journal read-only adapter；合併指定純記憶體驗收 109 passed。**G2 production durable authority 未實作**：durable lease/epoch、storage-side fencing、WAL/fsync、跨程序共享、torn-write/uncertain-commit recovery、durable checkpoint 與 participant atomic projection；其實作依賴 W2 FS/Storage backend，移至 W2.16 durable integration gate，不再反向阻塞 W2.3 mock/backend interface。D0/D1 contract/reference model 已 ACCEPTED，非 production durability | R-GOV-001（必讀） |
| W1.12 | B2 ABI golden compatibility K01–K05 | ACCEPTED（74 selected pure-memory tests） | Literal GateCall/GateResult bytes, Gate/Method IDs, all rights bits, all MsError codes and legacy public caller forms frozen; see W1_12 record | R-GOV-001（必讀） |
| W1.13 | Module extraction B0–B7 | PARTIAL / NOT GLOBAL NEXT（B0 ACCEPTED；B1 Graph package extraction ACCEPTED；B2-A0 ownership audit ACCEPTED；B2-A1 Supervisor/Mainspace drain-restart ACCEPTED；B2-A2 trusted namespace/memory bounds ACCEPTED；B2-A3 Wire ingress ACCEPTED；B2-A4.0 API consumer/compatibility audit ACCEPTED（static inventory）；B2-A4.1 immutable object views ACCEPTED（44 selected pure/in-memory tests）；B2-A4.2 HandleTable mutable-entry containment ACCEPTED（52 selected pure/in-memory tests）；B2-A4.3 scoped service context/observation facade ACCEPTED（73 selected pure/in-memory tests）；B2-A4.4 job-scoped StickyCache identity/argument indexing ACCEPTED（80 selected pure/in-memory tests）；B2-A4.5 bounded job tombstones/event lifecycle ACCEPTED（89 selected pure/in-memory tests）；B2-A4.6 final compatibility review/closure ACCEPTED（100 selected pure/in-memory tests）；B2-A4 CLOSED；B3.0–B3.3 ResMgr decomposition ACCEPTED; B3.4-A0/A1/A2 child lifecycle audit and detached observations ACCEPTED; B3.4-A3.1/A3.2/A3.3 typed transfer, reversible U↔R and reference-aware fake GC handoff ACCEPTED (75 selected pure/in-memory tests); B3.4-A3 CLOSED; B3.5-A1 typed Decision/Event ports ACCEPTED (36 selected pure/in-memory tests); B3.5-A2.1 child DecisionSink migration ACCEPTED (45 selected pure/in-memory tests); B3.5-A2.2.1 evidence export/pinning and A2.2.2 pre-effect evidence capacity/backpressure ACCEPTED (79 selected pure/in-memory tests); B3.5 CLOSED; B3.6-A0 extraction boundary/API compatibility audit ACCEPTED (static); B3.6-A1 compatibility baseline fixtures ACCEPTED (87 selected pure/in-memory tests); B3.6-A2 Decision query service extraction ACCEPTED (19 pure-only rerun; one tmp_path boundary deviation separately recorded); B3.6-A3 KeyRotation boundary audit ACCEPTED (static); B3.6-A3.1 KeyRotation compatibility fixtures ACCEPTED (27 selected pure/in-memory tests); B3.6-A3.2 bounded admission/retention + ResMgrKeyRotationCoordinator ACCEPTED (33 selected pure/in-memory tests); B3.6-A4.0 Migration extraction boundary audit ACCEPTED (static only); B3.6-A4.1 Migration compatibility baseline fixtures ACCEPTED (47 selected pure/in-memory tests); B3.6-A4.2 admission/retention + detached callback snapshot contract ACCEPTED (design only); B3.6-A4.3 bounded admission/payload lifecycle/snapshot implementation ACCEPTED (57 selected pure/in-memory tests); B3.6-A4.4 ResMgrMigrationCoordinator extraction ACCEPTED (60 selected pure/in-memory tests); B3.6-A5.0 Quarantine extraction boundary audit ACCEPTED (static only); B3.6-A5.1 Quarantine compatibility baseline fixtures ACCEPTED (68 selected pure/in-memory tests); B3.6-A5.2 Quarantine capacity/retention contract ACCEPTED (design only); B3.6-A5.3 bounded admission/metadata retention/acknowledgement implementation ACCEPTED (81 selected pure/in-memory tests); B3.6-A5.4 ResMgrQuarantineCoordinator extraction ACCEPTED (132 selected pure/in-memory tests); B3.6 CLOSED (scoped ResMgr decomposition/extraction; original final 134 selected tests; expanded cross-domain revalidation 230 selected pure/in-memory tests); B4 Presentation W4.9 P6b.0 audit ACCEPTED; P6b.1 inherited scene clipping ACCEPTED (79 selected presentation tests); P6b.2 bounded asset decoder contract ACCEPTED (original 27 tests; expanded 47 selected asset/decode tests); P6b.3 async asset lifecycle/fallback REMAINDER（not global NEXT；須依唯一主計畫重新排序）；B5 L5；B6 CLI/Web UI；B7 Unified AI） | B0 15-test VM PASS; B1 scoped F2/F3-C6/F6 VM evidence PASS; Graph package facades ACCEPTED; B2-A0 audit 100 PASS; B2-A1 66 baseline pure/fake cases PASS plus 112-case supplemental Gate/finalizer drain hardening; B2-A2 four exact new pure tests PASS; A3.1/A3.2 pure/fake acceptance and A3.3 eight-node disposable-VM matrix 8 PASS | R-GOV-001（必讀）；R-APP-001（條件式：Graph/Registry owner） |
| W1.14 | G0 Mainspace ownership audit / FS Object / lock-order follow-up | PARTIAL | 完成跨程序 ownership、callback、path-level lock 與 lifecycle owner 清單 | R-GOV-001（必讀） |

> **既有實作先於契約凍結的注意事項：** SF2–SF4 的純記憶體 planner/reservation/migration simulator 已存在，但 SF1 domain schema 仍標為 SPECIFIED。這些程式先視為可用原型；W2.8 必須核對 schema/version/UNKNOWN provenance，W2.9–W2.11 才能完成正式契約對齊與 ACCEPTED，不可因程式已存在而跳過 SF1。

### W2 — FS、Storage、Memory 與 Resource Fabric

| ID | 工作包 | 狀態 | 後續/放行條件 | 參考入口（必讀／條件式） |
|---|---|---|---|---|
| W2.1 | FS-C0 RootCapability/FileDescription/backend contract | SPECIFIED | finalizer owner、錯誤表、鎖序與 injection API 審查 | R-GOV-001（必讀） |
| W2.2 | FS-C1 pure in-memory MockFsBackend | IMPLEMENTED + TESTED（9 focused tests） | 僅 mock；不得宣稱 OS FS 安全 | R-GOV-001（必讀） |
| W2.3 | FS-C2 FsService backend injection | READY AFTER W1.13-B0 FS boundary review | W1.11-G1 ownership/finalizer/lock gate and W1.12 ABI gate accepted; start with MockFsBackend, PathBased backend remains compatibility-only; no durable cross-process claim | R-GOV-001（必讀） |
| W2.4 | FS-C3 aggregate quota reservation ledger | NOT STARTED | concurrent reserve/commit/release、rollback、idempotency | R-GOV-001（必讀） |
| W2.5 | FS-C4 LinuxOpenAt2Backend code + mock syscall contract | DEFERRED | 僅在安全審查後寫程式；日用主機不做真實 syscall/kernel test | R-GOV-001（必讀） |
| W2.6 | FS-C5 disposable VM kernel validation | BLOCKED / approval required | 新核准、一次性 VM、無 passthrough | R-GOV-001（必讀） |
| W2.7 | SF0 Storage Fabric static audit | ACCEPTED（限定範圍） | 新發現更新研究紀錄 | R-GOV-001（必讀） |
| W2.8 | SF1 Storage domain contracts | SPECIFIED | schema/version/UNKNOWN provenance review | R-GOV-001（必讀） |
| W2.9 | SF2 inventory/placement planner | IMPLEMENTED + TESTED（in-memory） | 加入更多 stale snapshot/failure property tests | R-GOV-001（必讀） |
| W2.10 | SF3 capacity reservation/accounting | IMPLEMENTED + TESTED（in-memory） | 與 ResMgr accounting contract 對齊 | R-GOV-001（必讀） |
| W2.11 | SF4 migration transaction simulator | IMPLEMENTED + TESTED（in-memory） | 補足 fault matrix/lease-drain evidence | R-GOV-001（必讀） |
| W2.12 | SF5 CAS/Graph integration design | SPECIFIED | 依 CAS roots/pins/leases/GC/Registry snapshots 審查 | R-GOV-001（必讀）；R-APP-001（必讀：CAS/Graph） |
| W2.13 | SF6 read-only device observation contract | SPECIFIED / GATED | 僅 fixture；真實觀測需逐來源核准 | R-GOV-001（必讀） |
| W2.14 | SF7 ordinary/expert storage UI model | SPECIFIED | 等 Presentation Window/Accessibility contracts | R-GOV-001（必讀） |
| W2.15 | SF8 disposable VM storage validation | BLOCKED / approval required | 禁止接近日用主機實體磁碟 | R-GOV-001（必讀） |
| W2.16 | 多裝置 CAS、durability、flush/barrier、snapshot/COW/replica integration | NOT STARTED / G2 GATE | 依 W2.3、W2.12、W3 CAS/Registry contract，並完成 W1.11-G2 durable lease/WAL/storage-side fencing/recovery；先虛擬後端，再獨立核准 disposable target | R-GOV-001（必讀） |
| W2.17 | Memory Manager software contracts（六個 memory pools、reserve/commit、overcommit、reclaim ladder、zram/swap projection、OOM/freeze、latency-critical） | IMPLEMENTED + TESTED（軟體模型） | 對照 design/06-memory；不得宣稱 cgroup/kernel reclaim、真實 swap/zram 裝置或 VM balloon 已整合 | R-GOV-001（必讀）；R-AI-001（條件式：Memory/Context ownership 反例） |
| W2.18 | Memory/Resource Fabric integration（ResMgr accounting、CPU/RAM/IO budget、memory pressure/PSI、reclaim decision trace） | PARTIAL | 依 W1.11 ResMgr ownership 與 W4 resource decision pipeline；host metrics 只可走核准來源 | R-GOV-001（必讀）；R-AI-001（條件式：Memory/Context ownership 反例） |
| W2.19 | Hardware health/telemetry source policy（PSI、hwmon、EDAC、SMART/NVMe、DAMON、provenance/freshness/confidence） | PARTIAL / GATED | fixture-first；live sysfs/SMART/DAMON 來源逐項核准，未知值保持 UNKNOWN | R-GOV-001（必讀） |
| W2.20 | VM memory/balloon/huge pages/GPU VRAM physical accounting | NOT STARTED / GATED | 依 W6 Device Backend 與 W7 VM approval；日用主機不做實驗 | R-GOV-001（必讀） |
| W2.21 | Persistent System Instance + Virtualized Residency（邏輯系統實例持續存在、頁面／資源駐留、owner checkpoint、恢復與週期自動存儲） | PROPOSAL / UNSCHEDULED | 一般模式預設 30 分鐘、可調 10–60 分鐘；專家模式僅在已驗證平台 profile 內自訂。先對齊 W2.17/W2.18、W2.12/W2.16、W3.2/W3.10 與 W5 Personal AI continuity；不新增第二套 Memory／Storage authority，不改變目前唯一 NEXT | R-GOV-001（必讀）；R-APP-001（條件式：CAS/Graph/Registry）；R-AI-001（條件式：Memory/Context ownership） |

### W3 — Graph-native Runtime 與應用生命週期

| ID | 工作包 | 狀態 | 後續/放行條件 | 參考入口（必讀／條件式） |
|---|---|---|---|---|
| W3.1 | Typed Graph / immutable ExecutionPlan / lazy expansion | IMPLEMENTED + TESTED | 擴大 ABI/range/loader conformance | R-GOV-001（必讀）；R-APP-001（必讀：Graph application identity/Registry/Supervisor） |
| W3.2 | CAS catalog/pinning/GC/runtime lease/durable metadata | IMPLEMENTED + TESTED（軟體層） | 跨程序與 crash consistency 持續驗收 | R-GOV-001（必讀）；R-APP-001（必讀：Graph application identity/Registry/Supervisor） |
| W3.3 | Application Registry/version/active pointer/rollback | IMPLEMENTED + TESTED | 多程序與 atomic publication review | R-GOV-001（必讀）；R-APP-001（必讀：Graph application identity/Registry/Supervisor） |
| W3.4 | Graph Application Supervisor | IMPLEMENTED + TESTED（in-process） | 不可稱 OS process manager | R-GOV-001（必讀）；R-APP-001（必讀：Graph application identity/Registry/Supervisor） |
| W3.5 | Graph/CAS/Registry/Handle/Capability trust binding | PARTIAL | 把 Handle/Rights/Policy/ExecutionPlan/Artifact hash 串成完整授權鏈 | R-GOV-001（必讀）；R-APP-001（必讀：Graph application identity/Registry/Supervisor） |
| W3.6 | 通用語言/二進位 loader 與 artifact verification | NOT STARTED | 依 W3.5；先純軟體與簽章/manifest contract | R-GOV-001（必讀）；R-APP-001（必讀：Graph application identity/Registry/Supervisor） |
| W3.7 | 真正 OS process isolation/resource enforcement | NOT STARTED / GATED | 不在日用主機整合；先定義 VM/process boundary | R-GOV-001（必讀）；R-APP-001（必讀：Graph application identity/Registry/Supervisor） |
| W3.8 | legacy filesystem/path projection compatibility | NOT STARTED | 依 Graph identity/registry 與 FS backend | R-GOV-001（必讀）；R-APP-001（必讀：Graph application identity/Registry/Supervisor） |
| W3.9 | Graph/Registry/CAS multi-process recovery、index/cache eviction、schema migration | PARTIAL | 補 crash/fault matrix 與版本回復 | R-GOV-001（必讀）；R-APP-001（必讀：Graph application identity/Registry/Supervisor） |
| W3.10 | Legacy OS Runtime lifecycle：boot/shutdown、session、suspend/resume、wire service ownership、CLI/Web UI adapters | IMPLEMENTED + TESTED（多數軟體模組）；整體整合 PARTIAL | 保留 runtime.supervisor.Supervisor；GraphApplicationSupervisor 不可取代；端到端 recovery/side-effect audit 進 W7 | R-GOV-001（必讀）；R-APP-001（必讀：Graph application identity/Registry/Supervisor） |
| W3.11 | Observability：events/metrics/diagnostics/journal/decision trace/health state | IMPLEMENTED + TESTED（軟體層） | 跨子系統 schema、容量上限、敏感資料遮罩與 crash recovery 仍需整合驗收 | R-GOV-001（必讀）；R-APP-001（必讀：Graph application identity/Registry/Supervisor） |
| W3.12 | Graph Text schema/runtime/read-write contracts（與 Application Graph 分離） | SPECIFIED / PROPOSAL | 依 W2 CAS/schema 與 W3.5 trust binding；先定義 TextNode/Route/Relation/Source/Revision/ChangeSet、bounded read、provenance、conflict 與 atomic publication | R-GOV-001（必讀）；R-APP-001（必讀：Graph application identity/Registry/Supervisor）；R-UX-001、R-AI-001（必讀：Graph Text 與 AI context 分界） |

### W4 — Presentation / Audio / Input / Accessibility

| ID | 工作包 | 狀態 | 後續/放行條件 | 參考入口（必讀／條件式） |
|---|---|---|---|---|
| W4.1 | P0 contracts/Graph vocabulary/Scene/Audio policy | IMPLEMENTED + TESTED（資料契約） | 持續版本相容 | R-GOV-001（必讀）；R-UX-006（條件式：Presentation semantics） |
| W4.2 | P1 Resource Priority Arbiter | IMPLEMENTED + TESTED（synthetic） | 接入 unified decision pipeline 前保持純模型 | R-GOV-001（必讀）；R-UX-006（條件式：resource degradation） |
| W4.3 | P2 Presentation Supervisor/last-known-good | IMPLEMENTED + TESTED（in-memory） | 非 compositor；保留故障模型 | R-GOV-001（必讀）；R-UX-002、R-UX-006（必讀：presentation continuity） |
| W4.4 | P3 Frame deadline/priority inversion | IMPLEMENTED + TESTED（synthetic） | 真實 scheduler 未驗證 | R-GOV-001（必讀）；R-UX-006（條件式：motion/deadline UX） |
| W4.5 | P4a multi-resource budget | IMPLEMENTED + TESTED（synthetic） | host metrics/cgroups/block IO 未接 | R-GOV-001（必讀）；R-UX-006（條件式：resource pressure degradation） |
| W4.6 | P4b replayable decision pipeline | IMPLEMENTED + TESTED（synthetic/replay） | bounded trace/decision schema 持續版本化 | R-GOV-001（必讀）；R-GOV-001（必讀：replay/evidence） |
| W4.7 | P5 Asset manifest/CAS loader/license provenance | IMPLEMENTED + TESTED（bounded software path） | decoder/cache/pin lifecycle 未完成 | R-GOV-001（必讀）；R-AI-004、R-UX-007（條件式：asset provenance/package） |
| W4.8 | P6a CPU geometry rasterizer | IMPLEMENTED + TESTED（CPU/in-memory） | 不代表 GPU/display output | R-GOV-001（必讀）；R-UX-007（條件式：drawing/render geometry） |
| W4.9 | P6b clipping/decoder/async assets/text/color and bounded raster integration | ACCEPTED（P6b.0–P6b.6.5；CPU/in-memory reference only） | compositor/display/GPU/device integration remains separately gated | R-GOV-001（必讀）；R-AI-004、R-UX-006、R-UX-007（條件式：assets/text/color pipeline） |
| W4.10 | Theme/design tokens/typography/motion/visual style | ACCEPTED（A0–A5 schema/adapters/CPU preview；software reference only） | 依 W4.9 Asset/Scene/Text/Color/Presentation contracts；專項計畫 `plans/MAINSPACE_THEME_DESIGN_SYSTEM_PLAN.md` | R-GOV-001（必讀）；R-UX-006（必讀：theme/accessibility semantics） |
| W4.10a | Spatial Desktop Shell Contract：workspace canvas、OS system rail、context dock、Conversation Timeline/Composer、Spatial Start（X 雙斜筆劃導覽軸）、Start Folder、Folder → Conversation pending-attachment handoff、AppCapsule、focus/opacity、accessibility/privacy/continuity | ACCEPTED — A1/B/C/D/E/F/G/H/I individual contracts and integrated semantic/specification gate; remediation GR-01/02/03 PASS; no Spatial runtime | Gate/re-review `docs/SPATIAL_DESKTOP_CROSS_CONTRACT_GATE_REVIEW.md`; acceptance `records/W4_10A_GATE_REMEDIATION_ACCEPTANCE_2026-12-06.md`; W4.11-A contract/design only; G1/G2 before runtime; no device access | R-GOV-001（必讀）；R-UX-002、R-UX-003、R-UX-004、R-UX-005、R-UX-006（必讀：Spatial Shell/Conversation/Start/Input/Accessibility） |
| W4.10b | Layered Experience & Documentation Entry Contract：普通用戶／專家／工程師 progressive-disclosure 入口、對應文件入口（User Guide／Expert Operations Guide／Engineering Manual & Reference）、contextual help（含對話自然語言檢索說明書）、canonical source/version/section/maturity、按需文件檢索、引用／版本錯配揭露、privacy/redaction、accessibility/localization；層級不授權、不改 capability/trust/priority | PROPOSAL（A0 已識別缺口；I 已補入 Conversational System Help requirement seed；完整規格仍待後續 W4.10b slice 排程；W4.10a integrated semantic gate 已 ACCEPTED） | 一套 OS／權限模型；三層資訊密度與文件導覽；OS-critical/recovery 各層可達；層級切換保留工作狀態；實際入口 runtime 依 W4.11/W4.12；專項需求見 `plans/MAINSPACE_THEME_DESIGN_SYSTEM_PLAN.md` 與 `research/THEME_DESIGN_SYSTEM_BOUNDARY_AUDIT_2026-12-06.md` | R-GOV-001（必讀）；R-UX-002、R-UX-003、R-UX-006（必讀：layered experience/help/accessibility） |
| W4.11 | Window Manager/workspace/focus/state restore | ACCEPTED（bounded in-process software reference; excludes semantic/privacy/platform runtime）— W4.11-A contract ACCEPTED; W4.11-B G1 pure in-memory model ACCEPTED (57 tests); W4.11-C G2 fake-owner replay ACCEPTED (27 tests); W4.11-D0 scope/schema gate ACCEPTED; W4.11-D1 request/capability schema hardening ACCEPTED (71 model tests); W4.11-D2A exact runtime scope review ACCEPTED; W4.11-D2B bounded runtime façade ACCEPTED (29 tests); W4.11-D2C owner integration readiness review ACCEPTED; W4.11-D3A0 shared spatial contract extraction scope review ACCEPTED; W4.11-D3A1 shared spatial contract extraction ACCEPTED (12 tests); W4.11-D3B0 Workspace service owner scope review ACCEPTED; W4.11-D3B1 Workspace service pure owner ACCEPTED (36 tests); W4.11-D3C0 DisplayMapping provider scope review ACCEPTED; W4.11-D3C1 DisplayMapping provider pure software owner ACCEPTED (53 tests); W4.11-D3D0 Capability Policy owner scope review ACCEPTED; W4.11-D3D1 Capability Policy adapter/rules ACCEPTED (30 tests); W4.11-D3E0 FocusPolicy owner scope review ACCEPTED (shared target gap found); W4.11-D3E0A FocusTarget/FocusScope shared contract scope review ACCEPTED; W4.11-D3E0B FocusTarget/FocusScope shared contract extension ACCEPTED (29 spatial tests); W4.11-D3E1 FocusPolicy pure software owner ACCEPTED (29 focused tests); W4.11-D3F0 Shell Composition Coordinator scope review ACCEPTED (static); W4.11-D3F0A ShellComposition transaction contract scope review ACCEPTED; W4.11-D3F0B neutral shared contract extension ACCEPTED (51 spatial tests); W4.11-D3F1 Shell Composition Coordinator pure software owner ACCEPTED (30 focused tests; 229 expanded owner regression); W4.11-D3G1 App lifecycle owner export and WindowManager adapter ACCEPTED (381 selected owner regression tests); W4.11-D3H0 cross-owner integration scope review ACCEPTED (static only); W4.11-D3H1 bounded cross-owner integration replay ACCEPTED (20 focused; 425 selected regression); W4.11-E0 integrated acceptance readiness review ACCEPTED (static only); W4.11-E1 bounded software integrated acceptance ACCEPTED（579 explicit tests passed） | 依 W4.10a canonical owner matrix、B/C focus/input contracts、A1 DisplayMapping transaction、F resource/continuity；A-grade host boundary unchanged | R-GOV-001（必讀）；R-UX-002、R-UX-004、R-UX-005、R-UX-006（必讀：workspace/focus/input/accessibility） |
| W4.12 | Accessibility semantic tree/navigation/assistive API | ACCEPTED — bounded in-process software reference (A0–A7.2); A3.2 and platform integrations remain BLOCKED/GATED | A2–A7.1 explicit acceptance evidence; no production OS accessibility, Privacy/Consent, dynamic content, Audio/Input/platform/WCAG or hardware claim; see `docs/ACCESSIBILITY_READINESS_AND_GAPS.md` | R-GOV-001（必讀）；R-UX-005、R-UX-006（必讀：input target 與 semantic/accessibility boundary） |
| W4.13 | Input normalized events/device identity/replay | ACCEPTED — A3.3.1 matrix complete; F-01–F-04 ACCEPTED within bounded in-process synthetic Input/Scene/Router boundary; 244 selected re-integration tests across eight explicit files passed; production OS/device/driver/kernel/hardware remains gated | SeatInputStateOwner/InteractionSceneOwner/Adapter/Router bounded software references; no hardware access | R-GOV-001（必讀）；R-UX-005（必讀：InteractionScene/Input Routing） |
| W4.14 | Audio engine/format/clock/buffer/mixer/device-loss | ACCEPTED — A1 bounded in-process deterministic mock stream/format/clock/buffer/device-loss engine; 29 selected Audio/Presentation tests passed | 完成 bounded fake stream/clock/latency/recovery contract；不代表真實音訊裝置或 driver 支援 | R-GOV-001（必讀）；R-UX-006（條件式：accessibility/audio feedback） |
| W4.15 | compositor/display backend integration | A0 STATIC REVIEW; A1/A2 CONTRACT + READINESS; A2.6 ACCEPTED — bounded in-process CPU single-window SoftwareCompositor; A3.0/A3.2/A3.4/A3.5/A3.6 STATIC REVIEWS and A3.7 FRAME AUTHORITY DESIGN ACCEPTED; A3.8 IMPLEMENTATION READINESS STATIC REVIEW ACCEPTED — NOT READY; A3.9 NEUTRAL OWNER MUTATION GATE PROTOCOL ACCEPTED (docs-only); A3.10 IMPLEMENTATION READINESS STATIC REVIEW ACCEPTED — NOT READY; A3.11 NEUTRAL OWNER MUTATION GATE STANDALONE IMPLEMENTATION ACCEPTED (26 selected tests); A3.12 SOFTWARE COMPOSITOR CRITICAL-SECTION STATIC REVIEW ACCEPTED — NOT READY; A3.12.1 SHORT-GATE TRANSACTION CONTRACT ACCEPTED (docs-only); A3.12.2 SHORT-GATE IMPLEMENTATION READINESS STATIC REVIEW ACCEPTED — NOT READY; A3.1 CONTRACT DESIGN and A3.3 NORMATIVE CLOSURE ACCEPTED | A2.6 remains 190 selected tests and single-window CPU only. A3.4: lifecycle AppInstanceRef source exists, but frame publication/Presentation/asset identity remains NOT READY. A3.5: no Runtime Shell visual catalog/order producer; InteractionSurfaceCatalogSnapshot is input-only/test-produced; SystemRail/Tray/recovery/security visual models and critical manifest absent; existing app fallback geometry violates Shell ownership. A3.6: image asset bytes/leases are bounded locally but namespace remains application_id-based; glyph prepared masks lack exact shaped-run/font/frame binding and provider lifecycle; aggregate resource admission absent. A3.7 cuts the frame-identity cycle with lifecycle-issued capability → one FramePublicationAuthority → immutable envelope consumers; A3.8 found the shared Gate/revocation protocol not implementation-ready due to a mandatory-revocation versus finite-admission liveness conflict: GraphApplicationSupervisor has no Gate/capability, and finite compositor Gate BUSY semantics can block mandatory STOPPING/FAILED/close_all revocation. A3.9 closed the protocol with neutral OwnerMutationGate ordinary/mandatory lanes, lifecycle transition table and shutdown semantics. A3.10 confirmed runtime/owner_mutation.py is absent; GraphApplicationSupervisor has no Gate/capability state; close_all remains sequential rather than one owner-wide revocation transaction; and A2.6 SoftwareCompositor holds its Gate across rasterization. Mandatory unique-intent capacity is derivable as 32 active sources + one close_all barrier (=33) only with per-instance duplicate-intent coalescing. A3.11 added only runtime/owner_mutation.py, compatibility re-export runtime/composition_freshness.py, tests/test_owner_mutation.py and compatibility regression update tests/test_composition_freshness.py; tests/test_compositor_domain.py and tests/test_software_compositor.py were selected compatibility regressions. 26 selected tests passed; no Graph/Frame/Compositor wiring. Shell coordinate-space snapshot remains a neutral independent input. A3.12 static review found compose() holds Gate through rasterization; Shell policy changes are not exposed in a freshness token; after splitting Gate, one-candidate reservation, complete owner revision vector and aggregate LKG/candidate/scratch budget are required. A3.12.1 normatively defines two short Gate sections, immutable compute outside locks, exact owner vector, Shell policy token, Presentation SystemShellSurface generation, exact-once retirement, aggregate pre-allocation admission and A3.12.2 falsifiable matrix; docs-only, no Runtime/test changes. A3.12.2 found a Phase-1 lock-order contradiction (compositor lock held while owner snapshots are read), missing Shell current-policy freshness snapshot, Presentation set_policy/set_system_message generation omissions, untracked externally retained PixelSurface outputs, no aggregate compositor budget profile, and no typed Shell critical security/recovery authority/failsafe. Existing raster limits are per-render only. No Runtime/test allowlist; A2.6 remains unchanged. No Runtime/test changes or tests in A3.12. No multi-surface or asset/glyph Runtime/test allowlist. Evidence: records/W4_15_A3_4_APP_INSTANCE_FRAME_IDENTITY_STATIC_SCOPE_REVIEW_2026-12-08.md, records/W4_15_A3_5_SHELL_VISUAL_CATALOG_SYSTEM_VISUAL_AUTHORITY_STATIC_SCOPE_REVIEW_2026-12-08.md, records/W4_15_A3_6_FRAME_BOUND_ASSET_GLYPH_RESOURCE_READINESS_STATIC_REVIEW_2026-12-08.md and records/W4_15_A3_7_APP_INSTANCE_FRAME_PUBLICATION_AUTHORITY_DESIGN_2026-12-08.md, records/W4_15_A3_9_NEUTRAL_OWNER_MUTATION_GATE_PROTOCOL_CLOSURE_2026-12-08.md and records/W4_15_A3_10_FRAME_PUBLICATION_AUTHORITY_IMPLEMENTATION_READINESS_REVIEW_2026-12-08.md | R-GOV-001（必讀）；R-UX-002／R-UX-005／R-UX-006 沿用 A3.5/A3.3 Shell/input/accessibility 約束；A3.12.1 不觸發 R-APP-001 |
| W4.16 | Audio/Input real device backend | NOT STARTED / GATED | 真實裝置存取不在日用主機 | R-GOV-001（必讀）；R-HW-001、R-UX-005、R-UX-006（必讀：driver dossier + software Input/Audio contracts） |
| W4.17 | Art Direction / UI component-state art / Motion & Sound Direction / Asset Pipeline / Theme Packs / Localization | SPECIFIED / NOT STARTED | 依 W4.9–W4.14 契約；專項計畫 `plans/MAINSPACE_PRESENTATION_ART_PIPELINE_PLAN.md`；概念圖僅 CONCEPT_ONLY，不得直接成為正式資產 | R-GOV-001（必讀）；R-AI-004、R-UX-002、R-UX-003、R-UX-006、R-UX-007（必讀：Creative/Spatial/Art direction） |
| W4.18 | Human Graph Text Workbench：Reading/Outline/Graph/Compare/Provenance、文字編輯、分支與 AI ChangeSet review | SPECIFIED / PROPOSAL | 依 W4.9 text shaping、W4.10 Theme、W4.12 Accessibility；可先以固定 fixtures 設計／原型，不改變全域 NEXT | R-GOV-001（必讀）；R-UX-001、R-UX-003、R-AI-001、R-AI-002（必讀：Graph Text/Conversation/AI/IDE） |
| W4.19 | Ratio-Native Drawing & Geometry Workbench：比例原生畫布、精確有理數座標、點線面／多邊形／圓橢圓／路徑／約束、每筆可編輯 StrokeObject、物件中心式構成（唯一 ownership、Group、跨群組 Display Order、Visibility/Isolation、Effect Association、Collections；Layer 為可選 Composition Scope）、per-stroke/per-group/per-scope 非破壞性 modifier、AI 結構＋像素雙重檢視、RenderTarget 映射、向量與點陣混合文件、系統 UI 語意元件與比例視覺資產分離及 code→asset→editor→UI→editor round-trip、Native Resource Package／PackageRef 直接調用與傳統路徑 bootstrap／相容 fallback | DESIGN PROPOSAL v0.7（W4.19.0–W4.19.10 專項計畫已建立；未實作；新增 W4.19.9a 系統 UI 比例視覺資產閉環與 Native Resource Package／PackageRef 雙軌資源入口、設計版本與相容性分軸、單資產 revision／參數覆寫分離、完整桌面外觀 profiles，以及 Traditional Bootstrap → Package Resolver → atomic post-boot resource switch 的雙階段啟動／回退生命週期） | 畫布長寬比、幾何比例、顯示輸出映射三者嚴格分離；每筆是具 identity/revision/provenance 的物件；modifier 依 scope/stage/version 可追溯且預設非破壞性；AI 需同時驗證語意結構與 revision-bound raster observation，修改以 ChangeSet 提案；依 W4.8/W4.9 raster/asset、W4.10a logical coordinate、W4.11 WindowManager、W4.12 Accessibility、W4.13 Input；專項計畫 plans/MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md；不改變目前唯一 NEXT | R-GOV-001（必讀）；R-UX-007、R-AI-004、R-UX-006（必讀：Ratio Drawing/Creative Agent/Presentation） |


**W4.13 internal sequence (does not create a second global ordering):** A0 static scope review ACCEPTED (`docs/INPUT_ROUTER_SCOPE.md`); A1 neutral input/1 immutable contract ACCEPTED (`docs/INPUT_EVENT_CONTRACT.md`; 8 focused tests); A2 static owner scope ACCEPTED (`docs/INPUT_ROUTER_A2_OWNER_SCOPE.md`); A2.1 bounded pure in-memory owner ACCEPTED (`docs/INPUT_ROUTER_OWNER_ARCHITECTURE.md`; 28 focused contract/router tests); W6.1-R1 Input generic upstream source/dependency research ACCEPTED (`docs/INPUT_HARDWARE_RESEARCH_R1.md`; versioned source bundle + SHA-256 manifest); A3.0 typed owner-adapter static scope review ACCEPTED (`docs/INPUT_ROUTER_A3_ADAPTER_SCOPE.md`); A3.1 shared-contract gap scope review ACCEPTED (`docs/INPUT_ROUTER_A3_1_SHARED_CONTRACT_SCOPE.md`); A3.1.1 versioned Input/Spatial shared-contract extension ACCEPTED (95 focused contract/snapshot tests; 121 cross-owner regression; input/1 preserved; input/2 typed provenance/resync/seat/decision contracts, generic spatial target/hit-test result, FocusPolicy consumed-WM stamp); A3.2.0 typed owner-adapter scope review ACCEPTED (static only; chose separately versioned input-router-projection/1 sidecar; A2.1 source_revision must use target-owner revision, not decision-authority revision; exact Shell FocusScope ID/generation and generic target kind preserved); A3.2.1 compatibility projection contract ACCEPTED (248 selected regression tests; exact Shell FocusScope/mapping/target-owner revision and v2 evidence sidecar; InputRouter A2.1 unchanged); A3.2.2.0 SeatInputStateOwner scope review ACCEPTED (static/API only; per-device contributions, aggregate baseline/resync, touch-baseline limitation and exact two-file allowlist); A3.2.2.1 SeatInputStateOwner bounded in-process reference ACCEPTED (26 focused owner tests, 123 combined input/router/contracts regression, 121 cross-owner regression; separate test-boundary deviation recorded); A3.2.3.0 InteractionSceneOwner scope review ACCEPTED (static/API only; trusted surface catalog, z-order/occlusion, independent spatial modal policy, DISPLAY_LOGICAL-only first wave; target generation-domain issue found); A3.2.3.1 InteractionSceneOwner synthetic reference ACCEPTED (41 focused; 285 selected regression); A3.2.1.1 target owner/object generation projection correction ACCEPTED (13 focused; 286 selected regression); A3.2.2.2 SeatInputStateOwner fence acknowledgement and A3.2.2.3 DeviceRef/InputStreamRef generation high-water are ACCEPTED; A2.1.1 lossless InputStreamCancellationV2 Router control ACCEPTED (30 focused; 311 selected regression); A3.2.4.0 adapter readiness review ACCEPTED (static; found SceneOwner preview/commit/rollback gap); A3.2.3.2 InteractionSceneOwner transaction scope ACCEPTED (static); A3.2.3.3 bounded preview/commit implementation ACCEPTED (45 focused; 270 selected regressions); A3.2.4.1 first-wave synthetic adapters ACCEPTED (8 focused; 335 selected regression) → A3.3.0 integration scope ACCEPTED → A3.3.1 real-owner test matrix COMPLETE (73 integration / 152 focused composition / 488 selected regression; end-to-end interface acceptance BLOCKED) → A3.3.2 interface-boundary design COMPLETE (design only; F-01 identity-domain split, F-02 typed stream-generation inspection, F-03 bounded admission reservation, F-04 head-of-line fence coordinator). A3.3.3.0 F-01 static scope review COMPLETE → A3.3.3.1 F-01 implementation ACCEPTED (190/155/505) → A3.3.3.2 F-02 static scope review COMPLETE → A3.3.3.3 F-02 implementation ACCEPTED (132 direct / 197 six-file / 162 composition tests; F-02 query-only boundary; accidental full-suite test-boundary deviation recorded) → A3.3.3.4 F-03 atomic admission static scope review COMPLETE → A3.3.3.5 F-03 paired SeatInputStateOwner/InputRouter reservation implementation ACCEPTED (bounded in-process synthetic Adapter; 166 explicit four-file tests; seven allowlisted files py_compile and git diff --check passed). Exact implementation/closure record: records/W4_13_A3_3_3_5_F03_ATOMIC_ADMISSION_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md. A3.3.3.6 F-04 head-of-line fence orchestration static scope review COMPLETE → A3.3.3.7 F-04 coordinator implementation ACCEPTED within bounded in-process synthetic boundary (168 F-04 tests + 76 explicit cross-regression tests; 244 selected tests total). Exact closure record: records/W4_13_A3_3_3_7_F04_FENCE_COORDINATOR_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md. A3.3 end-to-end synthetic interface matrix is ACCEPTED; production OS/device/driver/kernel/hardware and cross-process recovery remain gated. W4.13 work package is ACCEPTED within this bounded scope. A3.1.1 does not implement SeatInputStateOwner, InteractionSceneOwner, hit-test algorithm, adapters or Device Broker. R1 did not build/install/load/run drivers or access hardware. Device-specific compatibility and firmware remain in W8. Each implementation slice has a separate allowlist and acceptance record.

### W5 — Unified AI Mainspace clean-room

| ID | 工作包 | 狀態 | 後續/放行條件 | 參考入口（必讀／條件式） |
|---|---|---|---|---|
| W5.0 | Personal AI Pairing & Context Continuity：一個 UserProfile ↔ 一個穩定 PersonalAI 身分；跨對話／工作／模型切換的 canonical context root | SPECIFIED（design only；未實作） | W5.2 (U1) State Container、W5.3 (U2) lifecycle、W5.6 (U5) model adapters 與代理／多用戶設計都必須遵循；先確立 pair identity、context authority、model/agent identity separation，不允許以 conversation window 作唯一記憶來源；契約 docs/AI_PERSONAL_PAIRING_AND_CONTEXT_CONTINUITY_CONTRACT.md；外部 AI／產品與 Mainspace 交互設計來源統一由 docs/MAINSPACE_REFERENCE_CATALOG.md 導航 | R-GOV-001（必讀）；R-AI-001、R-AI-002、R-AI-003、R-AI-004、R-UX-003（必讀：Personal Pair 與產品基線） |
| W5.1 | U0 source freeze/module/call/data/lifecycle/resource/security audit | PARTIAL / CURRENT AI NEXT | 逐模組 ledger；未審查項標 UNREVIEWED | R-GOV-001（必讀）；R-AI-001（必讀：U0 source audit；逐項除錯，不直接複製） |
| W5.2 | U1 State Container contracts/initial implementation | IMPLEMENTED（初版） | 補 revision/snapshot/delta/hash/failure tests | R-GOV-001（必讀）；R-AI-001（必讀：stateful runtime/memory 隔離反例） |
| W5.3 | U2 lifecycle/event/task supervisor | NOT STARTED | 依 U1、Graph Supervisor；可取消/關閉/錯誤隔離 | R-GOV-001（必讀）；R-AI-001、R-AI-002（必讀：agent/task lifecycle 與 IDE orchestration） |
| W5.4 | U3 minimal neural core (LIF/SNN) | NOT STARTED | 依 U1/U2；step/reset/time semantics reproducible | R-GOV-001（必讀）；R-AI-001（條件式：neural runtime 與 memory/state 分離） |
| W5.5 | U4 learning vs memory causal separation | SPECIFIED / PARTIAL | LearningEvent/MemoryRecord/parameter update contract + causal tests | R-GOV-001（必讀）；R-AI-001（必讀：memory ownership/provenance/retention） |
| W5.6 | U5 model/provider adapters | NOT STARTED | capability/resource limits、可撤銷、故障隔離 | R-GOV-001（必讀）；R-AI-001、R-AI-002、R-AI-003、R-AI-004（必讀：model switch 與應用內 Agent 比較） |
| W5.7 | U6 graph application packaging | NOT STARTED | 依 W3 Registry/Graph Supervisor | R-GOV-001（必讀）；R-APP-001（必讀：Graph Application packaging/lifecycle） |
| W5.8 | U7 Presentation integration | NOT STARTED | 依 W4 Window/Scene/Input/Audio/Accessibility | R-GOV-001（必讀）；R-UX-002、R-UX-005、R-UX-006（必讀：Presentation/Input/Accessibility） |
| W5.9 | U8 integration/controlled validation | BLOCKED by U0–U7 | VM 另行核准 | R-GOV-001（必讀）；依實際整合域回指 R-AI-*、R-UX-*、R-APP-001（必讀） |
| W5.10 | 原版資料/權重/checkpoint/user memory migration | DEFERRED | 獨立 schema/consent/security review；不得默認匯入 | R-GOV-001（必讀）；R-AI-001（必讀：source ownership/consent/migration gaps） |
| W5.11 | Unified AI Graph Text adapter：bounded read/write、provenance、partial-read awareness、ChangeSet review policy | SPECIFIED / PROPOSAL | 依 W3.12 contracts、W5.1 U0 與相應 AI lifecycle/capability；外部 Graph Text 不等同模型內部 State Container | R-GOV-001（必讀）；R-UX-001、R-AI-001（必讀：Graph Text vs model State Container） |

### W6.1-R — Hardware / Driver / Firmware Source Research（跨波次背景研究）

**狀態：R1 Input = ACCEPTED（generic upstream evidence baseline）；R2–R8 PLANNED，不授權硬體操作。** 原 W6.1 T0 是程式碼／文件靜態盤點，並未完整研究外部硬體規格、上游 driver、firmware 與 build/runtime dependencies。R1 Input 已完成並 ACCEPTED（通用 upstream evidence baseline，供 W4.13-A3.0/A3.1 使用）；後續依消費順序研究 Display/GPU、Audio、Storage、Platform/Boot、Network、Sensors/Power、Virtual devices。下載與靜態查閱官方規格、上游 source、driver binding、Kconfig、module alias、package/build metadata、firmware 說明；保存版本、commit、SHA-256、license、來源與適用範圍，形成每裝置 evidence dossier 與六類依賴圖。研究結果供 W4/W6 契約與 W8 bring-up 使用；**不代表 driver 可用，不授權 build/install/load/run，不觸碰 device node/ioctl/sysfs write/firmware flashing/硬體狀態**。專項計畫：`plans/MAINSPACE_HARDWARE_DRIVER_RESEARCH_PLAN.md`。

### W6 — Translation / Compatibility / Device Backend

| ID | 工作包 | 狀態 | 後續/放行條件 | 參考入口（必讀／條件式） |
|---|---|---|---|---|
| W6.1 | T0 static implementation/support matrix audit | T0 ACCEPTED（限定範圍）；W6.1-R1 Input ACCEPTED，R2–R8 PLANNED | 原 T0 僅為 repo 靜態盤點；W6.1-R 分批搜尋、下載、查閱官方規格／上游 driver／firmware／依賴並建立版本/hash/license/provenance dossier；研究可提早並行，禁止安裝、載入、執行或操作硬體 | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.2 | T1-A Guest/Host ABI/Handle/Buffer/Error/Capability/Trace contract | SPECIFIED Draft 0.1 | 審查未決項；純資料實作 | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.3 | T1-B pure-data descriptor validation + conformance tests | NOT STARTED / NEXT | 不接真實 Guest、process_vm、seccomp | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.4 | T1-C Guest memory broker/wire encoding/async semantics | NOT STARTED | 先設計 bounded copy/lease/generation | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.5 | T2 HLE API inventory + fake services | NOT STARTED | Linux/Win32 分開列版本/語意 | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.6 | T2 syscall→Gate software translator | NOT STARTED | 先純資料 decode/encode + in-memory Gate fake | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.7 | T2 semantic/error/handle/thread/time/resource mapping | NOT STARTED | unknown operation fail-closed | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.8 | T3 external DBT engine evaluation/conformance harness | NOT STARTED | 不先自研通用 DBT | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.9 | T3 ISA bridge, code cache, relocation, exception/unwind/TLS | NOT STARTED | 依 T1/T2 與成熟引擎評估 | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.10 | T4 GPU API/command validation/feature capability | NOT STARTED | synthetic command stream first | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.11 | T4 Audio/Input/Storage adapter schemas | NOT STARTED | 消費 W2/W4 契約 | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.12 | T5 Device Broker/Backend lifecycle/capability/queue/fence/reset | NOT STARTED | 無任意裝置權限；fake/virtual devices | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.13 | T5 virtual device integration and replay | NOT STARTED | 先 E0，再經核准 E1 | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.14 | T6 dedicated hardware bring-up（實體操作移交 W8） | DEFERRED UNTIL AFTER W7.10 / NOT AUTHORIZED | 不屬 Runnable Demo 前置；移至 W8.1/W8.2，需獨立設備、新核准、風險評估 | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |
| W6.15 | T7 Early OS Lifecycle Gate | DEFERRED UNTIL AFTER W8.6 / FUTURE | boot、核心資源、storage、display/input/audio、app lifecycle 最小閉環；不是 Runnable Demo 前置 | R-GOV-001（必讀）；R-HW-001（必讀：版本化 primary-source dossier；研究不等於操作授權） |

### W7 — 系統整合、驗收與發布

| ID | 工作包 | 狀態 | 後續/放行條件 | 參考入口（必讀／條件式） |
|---|---|---|---|---|
| W7.1 | 全域 API/schema compatibility matrix | NOT STARTED | 所有公開契約有版本與消費者 | R-GOV-001（必讀）；R-APP-001（必讀：API/identity/Registry） |
| W7.2 | 整合故障注入/取消/重試/回滾/資源耗盡 | PARTIAL（各子系統局部測試） | 跨子系統 deterministic test | R-GOV-001（必讀）；依注入 owner 回指相應 R-*（必讀：失敗模式/循環檢查） |
| W7.3 | E0 全軟體整合 | NOT STARTED | 只用 mock/synthetic/in-memory | R-GOV-001（必讀）；依 E0 實際整合域回指 W1–W6 的 R-*（必讀） |
| W7.4 | E1 disposable VM integration plan | SPECIFIED / approval required | VM profile、資源上限、映像與 teardown | R-GOV-001（必讀）；R-GOV-001、R-HW-001（必讀：VM safety + device provenance） |
| W7.5 | E1 kernel/guest integration | BLOCKED / approval required | 單獨明確核准；無 passthrough | R-GOV-001（必讀）；R-GOV-001、R-HW-001（必讀；仍需獨立明確核准） |
| W7.6 | 效能/延遲/記憶體/IO 基線 | NOT STARTED | 先明確 workload、環境、測量方法 | R-GOV-001（必讀）；R-GOV-001（必讀：可重現 workload/measurement） |
| W7.7 | Release audit: license/third-party/assets/secrets/history/tests | BLOCKED | 所有 release blockers 關閉 | R-GOV-001（必讀）；R-GOV-001（必讀：license/supply-chain/release audit） |
| W7.8 | Design Preview release acceptance | NOT STARTED | 文件/程式/測試/限制一致 | R-GOV-001（必讀）；依 Design Preview 涵蓋應用回指 R-UX-*、R-AI-*、R-APP-001（必讀） |
| W7.9 | Application compatibility corpus: install/run/functional/failure/update/uninstall matrix across NATIVE/ADAPTED/TRANSLATED/VM-GUEST paths | PLANNED / BLOCKED by W3.5–W3.7 and relevant W4/W6 gates | 分類選取應用與版本；逐項記錄 API/ABI/ISA/backend、安裝與功能測試、權限/資源/復原；不得在日用主機盲目批量安裝執行；VM 另行核准 | R-GOV-001（必讀）；R-APP-001、R-AI-002、R-AI-003、R-AI-004、R-HW-001（必讀：compatibility corpus） |
| W7.10 | Runnable Common-Application Demo Gate（小型常見應用 pilot corpus；安裝、啟動、核心功能、檔案／資料、UI/input、更新回退與恢復） | PROPOSAL / UNSCHEDULED | 依 W3.5–W3.10、選定 W4、單一選定 W6 相容路線、W2.16/W2.21 persistence gate 與 W7.3 E0；實際 Guest/translated app 需獨立核准環境；不等於 Alpha 或 Early OS | R-GOV-001（必讀）；R-APP-001（必讀：application identity/Registry/Supervisor）；依選定 pilot path 查閱 R-AI-002/003/004 與 R-HW-001（條件式） |

### W8 — 專用硬體與 Early OS

| ID | 工作包 | 狀態 | 後續/放行條件 | 參考入口（必讀／條件式） |
|---|---|---|---|---|
| W8.1 | 專用實驗設備規格、回復方案與風險評估 | NOT STARTED | 獨立設備，不是日用主機 | R-GOV-001（必讀）；R-HW-001（必讀：device dossier/driver/firmware dependencies） |
| W8.2 | Boot/firmware/driver/device lifecycle 最小路徑 | BLOCKED by W8.1 approval | 每個裝置獨立核准與回復策略 | R-GOV-001（必讀）；R-HW-001（必讀：device dossier/driver/firmware dependencies） |
| W8.3 | Storage device backend / durability / recovery | BLOCKED | 不碰使用者日用資料 | R-GOV-001（必讀）；R-HW-001（必讀：device dossier/driver/firmware dependencies） |
| W8.4 | Display/compositor/input/audio hardware backend | BLOCKED | OS critical 與 presentation continuity 先驗收 | R-GOV-001（必讀）；R-HW-001（必讀：device dossier/driver/firmware dependencies）；R-UX-002、R-UX-005、R-UX-006（必讀：display/input/accessibility software contracts） |
| W8.5 | CPU/memory/resource manager hardware integration | BLOCKED | 資源保留、壓力恢復與故障降級 | R-GOV-001（必讀）；R-HW-001（必讀：device dossier/driver/firmware dependencies） |
| W8.6 | Early OS lifecycle acceptance | DEFERRED | 真實設備可啟動、管理資源、顯示自持、執行受控應用、可恢復/回滾 | R-GOV-001（必讀）；R-HW-001（必讀：device dossier/driver/firmware dependencies） |

---

## 4. 現在真正的下一步（全專案只允許一個主工作包）

**NEXT CANDIDATE = W4.15-A3.12.45 — E0 Provider Account / Quota / Cost Preflight and Provisioning Authorization Review (PROPOSED; read-only, owner-supplied evidence).** Verify whether an AWS account exists and is authorized for ap-east-2, inspect account quotas/allowed instance and service policies, produce a concrete cost estimate, and review the exact infrastructure-as-code plan. Do not enable a Region, create resources, alter IAM/VPC/network policy, launch an instance, upload source, run a no-op process or spend money. If account evidence is unavailable, pause for owner decision rather than silently switching providers. E0 target and Graph Runtime remain NOT READY. Evidence: docs/DISPOSABLE_E0_TARGET_PROVISIONING_PROPOSAL_AND_AUTHORIZATION_PACKAGE.md and records/W4_15_A3_12_44_DISPOSABLE_E0_TARGET_PROVISIONING_PROPOSAL_2026-12-09.md.

W4.10-A0 已完成並 ACCEPTED：對照 Color/Text/Asset/Scene/Rasterizer/Supervisor 契約與空間桌面設計，盤點 semantic token roles、raw visual values、色彩/alpha、typography fallback、motion、accessibility/localization、theme version/provenance，並識別分層使用者入口與文件系統缺口。證據見 `research/THEME_DESIGN_SYSTEM_BOUNDARY_AUDIT_2026-12-06.md`。W4.10-A1 已完成 `docs/THEME_DESIGN_TOKEN_CONTRACT.md` draft 1.0：定義 Theme/token identity/version/type/semantic role、bounded typed values、fallback、AssetManifest/CAS references、compatibility 與 authority boundaries；沒有實作 resolver 或選定最終視覺數值。W4.10-A2 已新增 `runtime/theme.py`：canonical bounded JSON parser、strict schema validation、semantic token value checks、runtime feature compatibility、fallback graph validation，以及 immutable `ResolvedThemeSnapshot`；`tests/test_theme.py` 31 passed。W4.10-A3 新增 `runtime/theme_adapters.py`：Color 透過既有 ColorTransformService 轉成 SceneNode sRGB/straight RGBA8；Typography 透過 exact AssetManifest identity provider 轉成 TextRun；Geometry 僅輸出 logical_px/Rect。顏色／文字／Scene 整合使用 fake shaper 與 in-memory SceneGraph。明確測試集 **117 passed in 0.26s**；py_compile、git diff --check 通過。無 file/CAS/native font/GPU/display/kernel/VM/hardware。A3 驗收見 `records/W4_10_A3_THEME_TOKEN_ADAPTERS_ACCEPTANCE_2026-12-06.md`。W4.10-A4 新增 bounded `state-v1` semantic tokens（focus/selected/pressed/disabled/loading/warning/error/recovery/os-owned-critical），每個狀態要求 label key、非顏色 cue、severity 與 announce policy；新增 `ThemeStateAdapter` 與 deterministic `ThemeMotionAdapter`，Reduced Motion 支援 instant/static/bounded fade，無 animation runtime。七檔明確回歸矩陣 **144 passed in 0.20s**；py_compile、git diff --check 通過。無 input/focus/accessibility runtime、screen reader、WindowManager、GPU/display/hardware。驗收見 `records/W4_10_A4_MOTION_AND_STATE_SEMANTICS_ACCEPTANCE_2026-12-06.md`。W4.10-A5 新增 `runtime/theme_preview.py`，將 resolved color/state/motion tokens 接至 SceneGraph 與 SoftwareRasterizer，提供 bounded deterministic light/dark/high-contrast preview；Reduced Motion 不改變幾何／像素。fake font provider/shaper 驗證 exact identity 與長文字 advance overflow metrics；現有 PresentationSupervisor 驗證 theme-version frame promotion、stale/backpressure 與 LKG 保留。明確十檔純記憶體矩陣 **210 passed in 0.61s**；py_compile、git diff --check 通過。限制：沒有實際 glyph rasterization/wrapping/native assets/theme installation/WCAG 全 UI/WindowManager/GPU/display/hardware。驗收見 `records/W4_10_A5_CPU_THEME_PREVIEW_ACCEPTANCE_2026-12-06.md`。W4.10 A0–A5 與 W4.10a-A/A1/B/C/D/E/F 語意契約已完成；W4.10b 仍 PROPOSAL。下一步 W4.10a-G Test & Acceptance Model。

理由：
1. B2.11 已把部分 callback 移出 ResMgr 全域鎖；Migration 自訂 copier 仍被 facade 拒絕，直到安全的 staged-copy/commit 協定成立。
2. W1.11-G1 已完成：8 個 child views read-only/detached、callback/lock boundary、shared lifecycle、四個 child history adapters、optional transaction journal read-only adapter；selected pure-memory suite 109 passed。W1.11-G2 durable operation authority 尚未實作，轉列 W2.16 前置 gate。
3. FS-C2 的 FileDescription finalizer/backend injection 所需 in-process owner/lock gate（W1.11-G1）已接受；W1.12 已完成；W2.3 可在 W1.13 的相關 FS 邊界審查後接 MockFsBackend。G2 durable authority 不阻擋 mock/backend interface，但 W2.16 真正 durability integration 必須等待 G2。
4. W1.12 ABI golden tests 是 W1 放行的另一個必要條件；可在 W1.11 設計完成後同波次處理，但不得跳過。
5. Lease/fencing、transaction journal 與 checkpoint/recovery 的 D0/D1 純記憶體 contract/model 已接受；production durable authority、WAL/fsync、storage-side fencing、torn-write 與 uncertain-commit recovery 不在 W1.12 前置路徑，明確移至 W1.11-G2 / W2.16，避免 W1 等待 W2 backend、W2 又等待 W1 的循環依賴。
6. 模組拆分 B0–B7 必須等待這些契約與依賴證據，不可先搬檔再補規格。

**W1.11-G1 接受後的順序：**
- W1.12 B2 ABI golden compatibility K01–K05 已 ACCEPTED（74 selected pure-memory tests）。
- W1.13-B0 已 ACCEPT：一次性 QEMU/KVM VM 中 15 項真實 socket/reconnect/跨程序 lock/entrypoint tests 全數通過。逐項驗收依據、資源限制、禁止範圍、原始 console 與雜湊見 `records/W1_13_B0_DISPOSABLE_VM_ACCEPTANCE_STANDARD_2026-12-05.md`、`records/W1_13_B0_DISPOSABLE_VM_EXECUTION_2026-12-05.md` 與 `records/evidence/`。已知 lstat/stat→unlink 非原子與 stale lock recovery 未實作，未被宣稱解決。下一步 B1。
- W1.13 按 B0→B1→B2→B3→B4→B5→B6→B7 的已審查批次拆分；若某批依賴未滿足就停在該批，不整批一次搬移。
- W2.1–W2.4 FS backend interface + quota；W2.3 可先使用 MockFsBackend，PathBased 僅相容層。
- W1.11-G2 durable authority 在 W2.16 前置條件滿足後重新啟動；須完成 durable lease/WAL/storage-side fencing/participant projection/recovery，才可放行真實 durability 與跨程序共享。
- W3.5 Graph/Handle/Capability trust binding，再進 loader/process isolation。
- W4.9 Presentation P6b，接著 Window/Theme/Accessibility/Input/Audio fake stream。
- W5.0 Personal AI Pairing & Context Continuity is a foundational design contract; W5.1 Unified AI U0 source audit may proceed independently, but U1 State Container and all later lifecycle/model/agent integrations must bind to W5.0 canonical pair/context identities. Then U1→U2→U3→U4→U5→U6→U7→U8.
- W6.3 T1-B 純資料實作，再依序 T1-C→T2→T3→T4→T5。
- W7 全域整合與 release audit。
- W8 只有在全前置條件與新核准成立後才開始。

---

## 5. 專項文件登錄表（確保沒有遺漏或雙重排程）

以下文件仍保留原內容，但權限改為本表指定用途；狀態與順序以本主計畫為準。

| 現有文件 | 主計畫接管的工作包 | 文件今後用途 |
|---|---|-----|
| HOST_SAFE_DEVELOPMENT_PLAN_2026-12-05.md | W0.1–W0.2、W7.4–W7.5、W8 | A 級政策細節、E0–E3 分級與安全驗收；M0 仍未完成 |
| IMPLEMENTATION_DEPENDENCY_MAP.md | W0.3、所有波次依賴 | 六類依賴的證據地圖；不得自行排程 |
| MAINSPACE_MODULE_BOUNDARY_SPLIT_PLAN.md | W1.1、W1.11–W1.13 | B0–B7 拆分細節；未放行前不做 broad extraction |
| research/MAINSPACE_ENTRYPOINT_COMPATIBILITY_AUDIT_2026-12-05.md | W1.13-B0 | Entrypoint/import/CLI/UI side-effect inventory and B0 residual gate |
| research/MAINSPACE_B1_GRAPH_NATIVE_BOUNDARY_AUDIT_2026-12-05.md | W1.13-B1 | Graph/CAS/Registry/GraphSupervisor importer, schema, lease/GC and extraction-risk inventory |
| research/MAINSPACE_B1_CATALOG_PUBLICATION_OWNERSHIP_AUDIT_2026-12-05.md | W1.13-B1-F2 | Publish-to-Registry GC race, lock ownership and two-stage lease handoff design |
| records/W1_13_B1_F2_CATALOG_LEASE_ACCEPTANCE_STANDARD_2026-12-05.md | W1.13-B1-F2 | Normative F2 lease-handoff invariants and disposable-target integration matrix |
| records/W1_13_B1_GOLDEN_COMPATIBILITY_ACCEPTANCE_STANDARD_2026-12-05.md | W1.13-B1 | Normative public API/plan/catalog/Registry golden compatibility rules |
| records/W1_13_B1_GOLDEN_COMPATIBILITY_2026-12-05.md | W1.13-B1 | Four golden fixtures and focused acceptance result |
| records/W1_13_B1_RISK_DISPOSITION_2026-12-05.md | W1.13-B1 | F1–F10 risk decisions and pre-extraction conditions |
| records/W1_13_B1_CONTRACT_SLICE_ACCEPTANCE_STANDARD_2026-12-05.md | W1.13-B1 | Normative F1/F6/F10 contract-slice acceptance invariants and pass/fail rules |
| records/W1_13_B1_GRAPH_CONTRACT_SLICE_2026-12-05.md | W1.13-B1 | Exact test command, 27-pass F1/F6/F10 result and residual blockers |
| records/W1_13_B1_F3_BOUNDED_ARTIFACT_ACCEPTANCE_STANDARD_2026-12-05.md | W1.13-B1 | Normative F3 bounded-reader invariants; pure slice accepted, filesystem verification open |
| records/W1_13_B1_F3_BOUNDED_ARTIFACT_CONTRACT_SLICE_2026-12-05.md | W1.13-B1 | Exact 49-pass pure F3 command/result |
| records/W1_13_B1_F3_FILESYSTEM_VERIFICATION_2026-12-05.md | W1.13-B1 | Six-test disposable-VM filesystem result plus separately accepted four-case F3-C6 closure reference |
| records/W1_13_B1_F3_C6_DISPOSABLE_INTEGRATION_MATRIX_2026-12-06.md | W1.13-B1-F3-C6 | Four exact raw/chunk blob symlink and FIFO tests; scoped disposable-VM acceptance: 4 passed |
| records/W1_13_B1_F3_C6_DISPOSABLE_VM_EXECUTION_2026-12-06.md | W1.13-B1-F3-C6 | Four-test disposable-VM execution, containment, preparation deviation and scoped acceptance evidence |
| records/evidence/W1_13_B1_F3_C6_VM_PROFILE_2026-12-06.txt | W1.13-B1-F3-C6 | Exact QEMU/KVM profile, limits, command and hashes |
| records/evidence/W1_13_B1_F3_C6_SOURCE_HASHES_2026-12-06.txt | W1.13-B1-F3-C6 | 99 runtime Python files plus exact F3-C6 test source hashes |
| records/evidence/W1_13_B1_F3_C6_VM_CONSOLE_2026-12-06.txt | W1.13-B1-F3-C6 | Successful guest console: 4 passed, guest exit 0 and poweroff |
| records/evidence/W1_13_B1_F3_C6_VM_CONSOLE_PREP1_2026-12-06.txt | W1.13-B1-F3-C6 | Preparation-only boot: mount applet links missing; pytest not reached |
| tests/integration/test_f3_c6_blob_path_handling.py | W1.13-B1-F3-C6 | Four bounded raw/chunk blob symlink/FIFO path tests; executed in disposable VM, 4 passed |
| records/W1_13_B1_F6_PERSISTED_CATALOG_FIXTURES_MATRIX_2026-12-06.md | W1.13-B1-F6 | Ten exact persisted valid/malformed root/shard fixture tests; scoped acceptance: 10 passed |
| records/W1_13_B1_IMPORTER_PUBLIC_COMPATIBILITY_REVIEW_2026-12-06.md | W1.13-B1 | Final AST importer inventory, public/private import contract and entrypoint compatibility; 23 pure tests passed |
| records/W1_13_B1_EXTRACT_01A_GRAPH_PACKAGE_FACADE_2026-12-06.md | W1.13-B1-EXTRACT-01A | Byte-identical Graph module move behind package facade; 23 pure compatibility tests passed |
| records/W1_13_B1_EXTRACT_01B_GRAPH_MODEL_TYPES_2026-12-06.md | W1.13-B1-EXTRACT-01B | Pure Graph identity/value/protocol declarations moved to model.py; 23 pure compatibility tests passed |
| records/W1_13_B1_EXTRACT_01C_EXECUTION_PLAN_2026-12-06.md | W1.13-B1-EXTRACT-01C | Immutable ExecutionPlan/deferred expansion moved to plan.py; 44 pure/in-memory tests passed |
| records/W1_13_B1_EXTRACT_01D_GRAPH_RUNTIME_2026-12-06.md | W1.13-B1-EXTRACT-01D | NodeHandle/GraphRuntime moved to runtime.py; 44 pure/in-memory tests passed |
| records/W1_13_B1_EXTRACT_01E_APPLICATION_GRAPH_2026-12-06.md | W1.13-B1-EXTRACT-01E | ApplicationGraph moved to application_graph.py; 44 pure/in-memory tests passed |
| records/W1_13_B1_EXTRACT_01F_RESOLVER_2026-12-06.md | W1.13-B1-EXTRACT-01F | Resolver algorithm moved to resolver.py with legacy staticmethod wrapper; 44 pure/in-memory tests passed |
| records/W1_13_B1_EXTRACT_01G_REMOVE_LEGACY_AGGREGATOR_2026-12-06.md | W1.13-B1-EXTRACT-01G | Removed _legacy_impl aggregator; facade directly assembles 18 exports; 44 pure/in-memory tests passed |
| records/W1_13_B1_EXTRACT_02_CATALOG_2026-12-06.md | W1.13-B1-EXTRACT-02 | CASGraphCatalog moved byte-identically to graph/catalog.py; 44 pure/in-memory tests passed |
| records/W1_13_B1_EXTRACT_03_REGISTRY_2026-12-06.md | W1.13-B1-EXTRACT-03 | ApplicationRegistry moved to graph/registry.py; old facade/private serializer retained; 44 pure/in-memory tests passed |
| records/W1_13_B1_EXTRACT_04_APPLICATION_SUPERVISOR_2026-12-06.md | W1.13-B1-EXTRACT-04 | GraphApplicationSupervisor moved to application_supervisor.py; old facade retained; 61 selected tests passed across final acceptance |
| records/W1_13_B1_GRAPH_PACKAGE_ACCEPTANCE_2026-12-06.md | W1.13-B1 | Graph package layout, old facades, scoped F2/F3/F6 evidence, deferred risks and B1 acceptance |
| records/W1_13_B1_F6_DISPOSABLE_VM_EXECUTION_2026-12-06.md | W1.13-B1-F6 | Ten-test disposable-VM execution, containment, preparation deviations and scoped acceptance evidence |
| records/evidence/W1_13_B1_F6_VM_PROFILE_2026-12-06.txt | W1.13-B1-F6 | Exact QEMU/KVM profile, limits, command and hashes |
| records/evidence/W1_13_B1_F6_SOURCE_HASHES_2026-12-06.txt | W1.13-B1-F6 | 99 runtime Python source hashes plus exact test and fixture bytes |
| records/evidence/W1_13_B1_F6_VM_CONSOLE_2026-12-06.txt | W1.13-B1-F6 | Successful guest console: 10 passed, guest exit 0 and poweroff |
| records/evidence/W1_13_B1_F6_VM_CONSOLE_PREP1_2026-12-06.txt | W1.13-B1-F6 | Preparation-only boot: missing resolved dynamic loader; zero tests |
| records/evidence/W1_13_B1_F6_VM_CONSOLE_PREP2_2026-12-06.txt | W1.13-B1-F6 | Preparation-only boot: missing libz symlink target; zero tests |
| records/evidence/W1_13_B1_F6_VM_CONSOLE_PREP3_2026-12-06.txt | W1.13-B1-F6 | Preparation-only boot: unresolved library symlink sibling; zero tests |
| records/evidence/W1_13_B1_F6_EVIDENCE_HASHES_2026-12-06.txt | W1.13-B1-F6 | SHA-256 ledger for successful profile/source/console and three preparation consoles |
| tests/integration/test_f6_persisted_catalog_fixtures.py | W1.13-B1-F6 | Ten persisted valid/malformed root/shard tests; executed in disposable VM, 10 passed |
| tests/fixtures/graph_catalog_v1/README.md and SHA256SUMS | W1.13-B1-F6 | Persisted valid/malformed catalog `/1` fixture inventory and byte hashes |
| tests/integration/test_f6_persisted_catalog_fixtures.py | W1.13-B1-F6 | Ten exact persisted valid/malformed root/shard fixture tests; syntax-checked only, not executed |
| records/W1_13_B1_F6_PERSISTED_CATALOG_FIXTURES_MATRIX_2026-12-06.md | W1.13-B1-F6 | Ten-node disposable-VM matrix; prepared, awaiting separate authorization |
| records/W1_13_B1_F2_CATALOG_LEASE_ACCEPTANCE_STANDARD_2026-12-05.md | W1.13-B1-F2 | F2 normative lease handoff criteria and current implementation/acceptance state |
| records/W1_13_B1_F2_PURE_CONTRACT_SLICE_2026-12-05.md | W1.13-B1-F2 | Seven pure fake-store lease ownership/order contract tests |
| records/W1_13_B1_F2_STATIC_API_CALLSITE_REVIEW_2026-12-06.md | W1.13-B1-F2 | Completed publish/Registry API compatibility, lease ownership and call-site review; F2 scoped acceptance passed |
| records/W1_13_B1_F2_DISPOSABLE_INTEGRATION_MATRIX_2026-12-06.md | W1.13-B1-F2 | F2-C1–C12 coverage map, exact executed node IDs, containment and authorization boundary |
| records/W1_13_B1_F2_DISPOSABLE_VM_EXECUTION_2026-12-06.md | W1.13-B1-F2 | Accepted ten-test disposable-VM execution, invariant mapping, containment and preparation deviations |
| records/evidence/W1_13_B1_F2_VM_PROFILE_2026-12-06.txt | W1.13-B1-F2 | Exact QEMU command, resource limits, kernel/initramfs/source hashes and execution result |
| records/evidence/W1_13_B1_F2_SOURCE_HASHES_2026-12-06.txt | W1.13-B1-F2 | 101 project Python source hashes embedded in the guest |
| records/evidence/W1_13_B1_F2_VM_CONSOLE_2026-12-06.txt | W1.13-B1-F2 | Successful guest console; 10 passed and guest poweroff |
| records/evidence/W1_13_B1_F2_VM_CONSOLE_PREP1_2026-12-06.txt | W1.13-B1-F2 | Preparation-only boot: omitted _pytest; zero tests collected |
| records/evidence/W1_13_B1_F2_VM_CONSOLE_PREP2_2026-12-06.txt | W1.13-B1-F2 | Preparation-only boot: omitted py.py shim; zero tests collected |
| tests/integration/test_f2_catalog_registry_lease.py | W1.13-B1-F2 | Seven dedicated real-CAS/flock/GC/process cases; executed with three selected Registry cases, 10 passed in disposable VM |
| records/W1_13_B0_ENTRYPOINT_PREFLIGHT_2026-12-05.md | W1.13-B0 | Static preflight and pure-memory framing acceptance; B0 closure evidence is linked below |
| records/W1_13_B0_DISPOSABLE_VM_ACCEPTANCE_STANDARD_2026-12-05.md | W1.13-B0 | Normative acceptance basis, invariant-by-invariant pass/fail and VM containment profile |
| records/W1_13_B0_DISPOSABLE_VM_EXECUTION_2026-12-05.md | W1.13-B0 | Accepted 15-test VM execution evidence, residual limitations and B1 handoff |
| records/evidence/W1_13_B0_VM_CONSOLE_2026-12-05.log | W1.13-B0 | Raw guest console output with pytest result and guest poweroff |
| records/evidence/W1_13_B0_VM_PROFILE_2026-12-05.txt | W1.13-B0 | Exact QEMU invocation, resource limits and kernel/initramfs hashes |
| MAINSPACE_OBJECT_HANDLE_GATE_CONTRACT.md | W1.2–W1.10、W1.12 | B2 契約、ownership、handle、policy、lifecycle 細節 |
| MAINSPACE_B2_REGRESSION_MATRIX.md | W1.2–W1.12 | B2 測試案例與 release gate |
| plans/MAINSPACE_B2_A1_SUPERVISOR_LIFECYCLE_PLAN.md | W1.13-B2-A1 | Supervisor/Mainspace drain/restart lifecycle; ACCEPTED pure/fake contract |
| records/B2_A1_SUPERVISOR_MAINSPACE_DRAIN_RESTART_2026-12-06.md | W1.13-B2-A1 | 66 pure/fake cases passed; scoped acceptance |
| plans/MAINSPACE_B2_A2_TRUSTED_SCOPE_AND_MEMORY_BOUNDS.md | W1.13-B2-A2 | Trusted namespace ownership and MemService range bounds; ACCEPTED |
| records/B2_A2_TRUSTED_SCOPE_MEMORY_BOUNDS_2026-12-06.md | W1.13-B2-A2 | Four exact new pure/in-memory tests passed; scoped acceptance |
| plans/MAINSPACE_B2_A3_WIRE_INGRESS.md | W1.13-B2-A3 | Frame/connection/worker/identity ingress bounds; A3.1/A3.2 accepted, A3.3 peer identity/socket access NEXT |
| records/B2_A3_1_WIRE_FRAME_SIZE_BOUND_2026-12-06.md | W1.13-B2-A3.1 | 1 MiB payload / 1,048,652-byte frame cap; 36 pure/fake tests passed |
| records/B2_A3_2_WIRE_CONNECTION_ADMISSION_2026-12-06.md | W1.13-B2-A3.2 | 32-worker default cap and absolute frame deadline; five new pure/fake tests passed |
| records/B2_A3_3_PEER_IDENTITY_AND_SOCKET_ACCESS_2026-12-06.md | W1.13-B2-A3.3 | SO_PEERCRED per-connection job and socket access; 51 pure/fake + 8 disposable-VM nodes passed |
| records/evidence/B2_A3_3_VM_PROFILE_2026-12-06.txt | W1.13-B2-A3.3 | Exact RAM-only QEMU/KVM containment, limits and hashes |
| records/evidence/B2_A3_3_SOURCE_HASHES_2026-12-06.txt | W1.13-B2-A3.3 | Runtime/test source SHA-256 manifest; L5 excluded from Guest payload |
| records/evidence/B2_A3_3_VM_CONSOLE_2026-12-06.txt | W1.13-B2-A3.3 | Successful Guest console: eight exact nodes passed |
| records/evidence/B2_A3_3_VM_CONSOLE_PREP1_2026-12-06.txt | W1.13-B2-A3.3 | Preparation boot: missing loader target; zero tests |
| records/evidence/B2_A3_3_VM_CONSOLE_ATTEMPT2_2026-12-06.txt | W1.13-B2-A3.3 | Initial fixture mismatch: 7 passed / 1 failed; corrected and rerun |
| records/evidence/B2_A3_3_EVIDENCE_HASHES_2026-12-06.txt | W1.13-B2-A3.3 | SHA-256 ledger for profile, source and console evidence |
| plans/MAINSPACE_B2_A4_API_ENCAPSULATION.md | W1.13-B2-A4 | Mainspace/Object/Handle/Sticky/job-lifecycle API encapsulation; A4.0–A4.6 ACCEPTED / CLOSED |
| records/B2_A4_0_API_CONSUMER_COMPATIBILITY_AUDIT_2026-12-06.md through records/B2_A4_6_FINAL_COMPATIBILITY_REVIEW_2026-12-06.md | W1.13-B2-A4 | A4.0–A4.6 scoped acceptance records; final 100-test compatibility review; B2-A4 CLOSED |
| research/RESMGR_DECOMPOSITION_SOURCE_AUDIT_2026-12-06.md | W1.13-B3.0 | ResMgr source/consumer/lock/callback/persistence static audit; ACCEPTED |
| research/RESMGR_CHILD_LIFECYCLE_SOURCE_AUDIT_2026-12-06.md | W1.13-B3.4-A0 | Migration/Quarantine/Scrub/KeyRotation ownership, callback, lock and consumer audit; ACCEPTED static only |
| research/RESMGR_QUARANTINE_TRANSFER_AUDIT_2026-12-06.md | W1.13-B3.4-A2 | Quarantine U↔R transfer, failure compensation and expiry/GC reachability audit; ACCEPTED static only |
| records/B3_4_A1_DETACHED_CHILD_OBSERVATIONS_2026-12-06.md | W1.13-B3.4-A1 | Child-owned detached observations; ResMgr no longer reads mutable child maps/lists; 123 selected pure/in-memory tests passed |
| records/B3_4_A3_2_REVERSIBLE_QUARANTINE_TRANSFER_2026-12-06.md | W1.13-B3.4-A3.2 | Typed, replayable and reversible in-memory U↔R transfer; exact record restoration; effect-then-raise reconciliation; 65 selected pure/in-memory tests passed |
| records/B3_4_A3_3_REFERENCE_AWARE_GC_HANDOFF_2026-12-06.md | W1.13-B3.4-A3.3 | Quarantine-owned fake GC roots, final-root candidate handoff, shared/unknown root retention, pending accounting fail-closed; 75 selected pure/in-memory tests passed |
| records/B3_5_A1_TYPED_DECISION_EVENT_PORTS_2026-12-06.md | W1.13-B3.5-A1 | Typed DecisionSink/EventStore and explicit JSONL append receipts; ResMgr/EventManager integration; 36 selected pure/in-memory tests passed |
| records/B3_5_A2_1_CHILD_DECISION_SINK_MIGRATION_2026-12-06.md | W1.13-B3.5-A2.1 | Migrated child/policy/supervisor decision callsites to typed sink; 45 selected pure/in-memory tests passed |
| records/B3_5_A2_2_1_OPERATION_EVIDENCE_EXPORT_PINNING_2026-12-06.md | W1.13-B3.5-A2.2.1 | Detached content-addressed evidence export, durable archive receipt gate and bounded pin registry; 49 selected pure/in-memory tests passed |
| records/B3_5_A2_2_2_PRE_EFFECT_EVIDENCE_BACKPRESSURE_2026-12-06.md | W1.13-B3.5-A2.2.2 | Bounded lifecycle ledger, reserved compensation budget and pre-effect backpressure; 79 selected pure/in-memory tests passed |
| research/RESMGR_DECISION_EVENT_EVIDENCE_PORT_AUDIT_2026-12-06.md | W1.13-B3.5 | Source audit of decision/event append semantics and unbounded operation evidence |
| research/RESMGR_EXTRACTION_BOUNDARY_AND_COMPATIBILITY_AUDIT_2026-12-06.md | W1.13-B3.6-A0 | Static ResMgr extraction boundary, lock/callback and compatibility consumer audit; no module movement |
| records/B3_6_A1_RES_MGR_COMPATIBILITY_BASELINE_2026-12-06.md | W1.13-B3.6-A1 | Frozen ResMgr public API/import/result/JSONL shape and lock introspection; 87 selected pure/in-memory tests passed |
| records/B3_6_A2_DECISION_QUERY_SERVICE_EXTRACTION_2026-12-06.md | W1.13-B3.6-A2 | Extracted read-only decision query service behind locked ResMgr wrappers; 19 pure-only tests passed; deviation separately recorded |
| records/TEST_BOUNDARY_DEVIATION_2026-12-06_B3_6_A2.md | W1.13-B3.6-A2 | Accidental execution of eight tmp_path decision-log tests; exact scope and corrective action recorded |
| research/RESMGR_KEYROTATION_EXTRACTION_BOUNDARY_AUDIT_2026-12-06.md | W1.13-B3.6-A3 | Static KeyRotation ownership, callback, caller write-back and unbounded retention audit |
| records/B3_6_A3_1_KEYROTATION_COMPATIBILITY_BASELINE_2026-12-06.md | W1.13-B3.6-A3.1 | Frozen detached ownership, terminal write-back, lock/callback and API behavior; 27 pure/in-memory tests passed |
| records/B3_6_A3_2_KEYROTATION_ADMISSION_RETENTION_COORDINATOR_2026-12-06.md | W1.13-B3.6-A3.2 | Bounded pre-publication admission/retention, terminal payload release, explicit acknowledgement and lock-free coordinator; 33 pure/in-memory tests passed |
| research/RESMGR_MIGRATION_EXTRACTION_BOUNDARY_AUDIT_2026-12-06.md | W1.13-B3.6-A4.0 | Static Migration ownership/callback/lock/retention/callsite audit; no runtime changes |
| records/B3_6_A4_1_MIGRATION_COMPATIBILITY_BASELINE_2026-12-06.md | W1.13-B3.6-A4.1 | Frozen Migration wrapper, callback/lock, retry, generation, pause and recyclable contracts; 47 selected pure/in-memory tests passed |
| records/B3_6_A4_2_MIGRATION_CAPACITY_AND_CALLBACK_SNAPSHOT_CONTRACT_2026-12-06.md | W1.13-B3.6-A4.2 | Design contract for bounded admission, 3x payload reservation, recyclable-aware release, explicit acknowledgement and parent-lock detached callback snapshots |
| records/B3_6_A4_3_MIGRATION_BOUNDED_ADMISSION_AND_SNAPSHOT_2026-12-06.md | W1.13-B3.6-A4.3 | Implemented bounded admission/retention, payload release, explicit acknowledgement and parent-lock detached callback actions; 57 selected pure/in-memory tests passed |
| records/B3_6_A4_4_MIGRATION_COORDINATOR_EXTRACTION_2026-12-06.md | W1.13-B3.6-A4.4 | Extracted lock-free ResMgrMigrationCoordinator while preserving parent RLock and callback phases; 60 selected pure/in-memory tests passed |
| research/RESMGR_QUARANTINE_EXTRACTION_BOUNDARY_AUDIT_2026-12-06.md | W1.13-B3.6-A5.0 | Static Quarantine ownership/transfer/GC/callback/retention/consumer audit; no runtime changes |
| records/B3_6_A5_1_QUARANTINE_COMPATIBILITY_BASELINE_2026-12-06.md | W1.13-B3.6-A5.1 | Frozen Quarantine imports, wrappers, readonly view, evidence and transfer/GC failure behavior; 68 selected pure/in-memory tests passed |
| records/B3_6_A5_2_QUARANTINE_CAPACITY_RETENTION_CONTRACT_2026-12-06.md | W1.13-B3.6-A5.2 | Design contract for bounded item/journal metadata, preflight, explicit terminal acknowledgement and bounded expiry batches |
| records/B3_6_A5_3_QUARANTINE_BOUNDED_ADMISSION_RETENTION_2026-12-06.md | W1.13-B3.6-A5.3 | Implemented item/journal limits, preflight, explicit GC-proof acknowledgement and rotating 64-item expiry batches; 81 selected pure/in-memory tests passed |
| records/B3_6_A5_4_QUARANTINE_COORDINATOR_EXTRACTION_2026-12-06.md | W1.13-B3.6-A5.4 | Extracted lock-free ResMgrQuarantineCoordinator with late-bound AccountingPort callback; 132 selected pure/in-memory tests passed |
| records/B3_6_A5_5_QUARANTINE_FINAL_REVIEW_AND_B3_6_CLOSURE_2026-12-06.md | W1.13-B3.6-A5.5 | Final source/API/ownership review; all transfer/restore/handoff facade wrappers delegate to coordinator; B3.6 scoped extraction closed; original 134-test acceptance plus expanded 230-test cross-domain pure/in-memory revalidation |
| plans/MAINSPACE_B3_RESMGR_DECOMPOSITION.md | W1.13-B3 | ResMgr decomposition sequence; B3.0–B3.4-A3 ACCEPTED; B3.5-A1 typed ports ACCEPTED (36 selected pure/in-memory tests); B3.5-A2.1 child DecisionSink migration ACCEPTED (45 selected pure/in-memory tests); B3.5-A2.2.1 evidence export/pinning and A2.2.2 pre-effect evidence capacity/backpressure ACCEPTED (79 selected pure/in-memory tests); B3.5 CLOSED; B3.6-A0 extraction boundary/API compatibility audit ACCEPTED (static); B3.6-A1 compatibility baseline fixtures ACCEPTED (87 selected pure/in-memory tests); B3.6-A2 Decision query service extraction ACCEPTED (19 pure-only rerun; one tmp_path boundary deviation separately recorded); B3.6-A3 KeyRotation boundary audit ACCEPTED (static); B3.6-A3.1 KeyRotation compatibility fixtures ACCEPTED (27 selected pure/in-memory tests); B3.6-A3.2 bounded admission/retention + ResMgrKeyRotationCoordinator ACCEPTED (33 selected pure/in-memory tests); B3.6-A4.0 Migration extraction boundary audit ACCEPTED (static only); B3.6-A4.1 Migration compatibility baseline fixtures ACCEPTED (47 selected pure/in-memory tests); B3.6-A4.2 admission/retention + detached callback snapshot contract ACCEPTED (design only); B3.6-A4.3 bounded admission/payload lifecycle/snapshot implementation ACCEPTED (57 selected pure/in-memory tests); B3.6-A4.4 ResMgrMigrationCoordinator extraction ACCEPTED (60 selected pure/in-memory tests); B3.6-A5.0 Quarantine extraction boundary audit ACCEPTED (static only); B3.6-A5.1 Quarantine compatibility baseline fixtures ACCEPTED (68 selected pure/in-memory tests); B3.6-A5.2 Quarantine capacity/retention contract ACCEPTED (design only); B3.6-A5.3 bounded admission/metadata retention/acknowledgement implementation ACCEPTED (81 selected pure/in-memory tests); B3.6-A5.4 ResMgrQuarantineCoordinator extraction ACCEPTED (132 selected pure/in-memory tests); B3.6-A5.5 final compatibility review ACCEPTED; B3.6 CLOSED (scoped; original 134-test matrix plus expanded cross-domain 230 selected pure/in-memory tests) |
| runtime/resmgr_contracts.py + records/B3_1_ACCOUNTING_DOMAIN_CONTRACTS_2026-12-06.md | W1.13-B3.1 | Frozen capacity/accounting domain types and ports; 8 pure contract tests passed; live implementation not wired |
| runtime/capacity_ledger.py + records/B3_2_CAPACITY_LEDGER_EXTRACTION_2026-12-06.md | W1.13-B3.2 | C/U/R/P/X state extraction behind ResMgr facade; 104 selected pure/in-memory tests passed; no package move |
| runtime/resmgr_accounting.py + records/B3_3_TYPED_ACCOUNTING_PORT_2026-12-06.md | W1.13-B3.3 | Typed Update/Snapshot/GC accounting port, full operation payload identity, 118 selected pure/in-memory tests passed |
| records/W1_12_ABI_GOLDEN_COMPATIBILITY_2026-12-05.md | W1.12 | K01–K05 golden bytes/IDs/rights/errors/legacy callers acceptance |
| MAINSPACE_FS_CAPABILITY_BOUNDARY_PLAN.md | W2.1–W2.6 | FS-C0–C5 技術設計與 VM 限制 |
| MAINSPACE_STORAGE_FABRIC_PLAN.md | W2.7–W2.16 | SF0–SF8 技術細節；SF2–SF4 已有實作 |
| MAINSPACE_TRANSLATION_AND_HARDWARE_BRINGUP_PLAN.md | W6.1–W6.15 | T0–T7 技術細節與安全 gate |
| UNIFIED_AI_MAINSPACE_MIGRATION.md | W5.1–W5.10 | U0–U8 來源 ledger、clean-room 遷移細節 |
| design/13-roadmap.md | W3–W8 的產品願景對照 | 原始 Phase 0–7 是歷史產品路線，不作當前全域排程 |
| docs/GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md | W3 | Graph-native 架構規格 |
| docs/GRAPH_TEXT_ARCHITECTURE.md | W3.12、W4.18、W5.11 | AI 原生 Graph Text schema/read-write 與人類閱讀／編輯 Workbench；PROPOSAL，未實作 |
| docs/PRESENTATION_SYSTEM_ARCHITECTURE.md | W4 | Presentation 正式架構規格 |
| docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md | W4.10a / W4.17 | 空間式桌面體驗規格、Conversation Timeline、X 雙軸 Spatial Start、Start Folder 並行頁籤、Folder → Conversation 拖放交接與可重用概念提示詞 |
| plans/MAINSPACE_PRESENTATION_ART_PIPELINE_PLAN.md | W4.17 | Art Direction、組件狀態美術、Motion/Sound、資產 provenance、主題包與本地化專項計畫 |
| plans/MAINSPACE_THEME_DESIGN_SYSTEM_PLAN.md | W4.10 | Semantic Theme/Design Token schema、resolver、color/typography/geometry/motion adapters 與 CPU preview；A0–A5 ACCEPTED |
| docs/THEME_DESIGN_TOKEN_CONTRACT.md | W4.10-A1 | Theme/token schema、semantic roles、bounded values、fallback、version/provenance 與權限邊界 |
| research/THEME_DESIGN_SYSTEM_BOUNDARY_AUDIT_2026-12-06.md | W4.10-A0 | Theme/Design System static boundary audit findings A0-01..A0-10 |
| runtime/theme.py / tests/test_theme.py | W4.10-A2 | Bounded Theme manifest parser, semantic token validator, fallback resolver and immutable snapshot; 31 pure-memory tests |
| records/W4_10_A2_THEME_RESOLVER_ACCEPTANCE_2026-12-06.md | W4.10-A2 | Pure-data resolver acceptance, exact test scope and limitations |
| runtime/theme_adapters.py / tests/test_theme_adapters.py | W4.10-A3/A4 | Explicit Color/Typography/Geometry adapters plus deterministic Motion/State semantic adapters; CPU/in-memory SceneGraph integration |
| records/W4_10_A3_THEME_TOKEN_ADAPTERS_ACCEPTANCE_2026-12-06.md | W4.10-A3 | Adapter acceptance, compatibility guarantees, test scope and limitations |
| records/W4_10_A4_MOTION_AND_STATE_SEMANTICS_ACCEPTANCE_2026-12-06.md | W4.10-A4 | Bounded Reduced Motion decisions and nine non-color semantic state contracts; 144 selected pure/in-memory tests |
| runtime/theme_preview.py / tests/test_theme_preview.py | W4.10-A5 | Bounded SceneGraph/SoftwareRasterizer Theme CPU preview; contrast fixtures, fake font metrics, version/LKG/stale/backpressure tests |
| records/W4_10_A5_CPU_THEME_PREVIEW_ACCEPTANCE_2026-12-06.md | W4.10-A5 | Ten-file explicit pure/in-memory regression matrix; 209 passed; exact limitations |
| plans/MAINSPACE_SPATIAL_DESKTOP_PLAN.md | W4.10a | 空間式桌面工作包切片、依賴、owner 與驗收標準 |
| records/W4_10A_A_SPATIAL_COMPOSITION_CONTRACT_AUDIT_2026-12-06.md | W4.10a-A | L0–L5、X 雙軸、Start Folder、拖放交接與 OS/App 邊界的 SPECIFIED/OPEN/CONFLICT 靜態稽核 |
| docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md | W4.10a-A1 | SystemRail/SystemTray、通知 canonical owner/projections、logical coordinate/responsive 與 component owner 契約 |
| docs/SPATIAL_CANONICAL_OWNER_MATRIX.md | W4.10a remediation | Canonical state-domain owner matrix、input routing authority 與 atomic composition-generation transaction |
| plans/MAINSPACE_WINDOW_MANAGER_PLAN.md | W4.11 | WindowManager contract、G1/G2 model/replay、runtime release boundaries and acceptance sequence |
| plans/MAINSPACE_ACCESSIBILITY_PLAN.md | W4.12 | Accessibility semantic tree/navigation/assistive pipeline; A0–A7.1 accepted; A7.2 static final readiness review next; A3.2 live adapters privacy-gated |
| docs/ACCESSIBILITY_NAVIGATION_ARCHITECTURE.md | W4.12-A4.1 | Independent cursor owner/traversal/fallback architecture |
| records/W4_12_A4_1_ACCESSIBILITY_NAVIGATION_ACCEPTANCE_2026-12-07.md | W4.12-A4.1 | 32 focused and 194 selected regression tests; bounded cursor acceptance |
| docs/ACCESSIBILITY_NAVIGATION_CURSOR_SCOPE.md | W4.12-A4.0 | Accessibility navigation cursor/focus/input boundary review |
| docs/ACCESSIBILITY_NAVIGATION_CURSOR_SCOPE.md | W4.12-A4.0 | Navigation cursor/focus/input/action/audio boundary review |
| docs/ACCESSIBILITY_ASSISTIVE_ACTION_SCOPE.md | W4.12-A5.0 | Target-owner action API inventory, revalidation rules and A5.1 exact allowlist |
| docs/ACCESSIBILITY_ASSISTIVE_ACTION_ARCHITECTURE.md | W4.12-A5.1/A5.3 | Bounded action bridge protocol, typed policy/target ports and activation adapter integration boundary |
| docs/ACCESSIBILITY_WINDOW_ACTIVATION_ADAPTER_SCOPE.md | W4.12-A5.2 | Exact WindowRef resolver source, policy/owner generation mapping, follow-up request boundary and A5.3 allowlist |
| docs/ACCESSIBILITY_ASSISTIVE_OUTPUT_SCOPE.md | W4.12-A6.0 | AnnouncementIntent/Theme/Audio/Privacy boundary, quotas and A6.1 exact allowlist |
| docs/ACCESSIBILITY_ANNOUNCEMENT_ARCHITECTURE.md | W4.12-A6.1 | Bounded STATIC_PUBLIC announcement intent, fixed severity, dedup/coalescing and read/ack queue |
| docs/ACCESSIBILITY_INTEGRATION_ACCEPTANCE_SCOPE.md | W4.12-A7.0 | Test-only multi-owner integration boundary, 13 deterministic scenarios and A7.1 allowlist |
| docs/ACCESSIBILITY_INTEGRATION_ACCEPTANCE_ARCHITECTURE.md | W4.12-A7.1 | Deterministic multi-owner integration topology, test evidence and explicit privacy/focus/workspace/audio/platform exclusions |
| docs/INPUT_ROUTER_SCOPE.md | W4.13-A0 | InputRouter owner boundary, routing precedence, risk inventory and A1–A4 allowlist |
| docs/INPUT_EVENT_CONTRACT.md | W4.13-A1 | Immutable normalized input/1 event/device/stream/receipt schema and privacy/dependency boundary |
| plans/MAINSPACE_HARDWARE_DRIVER_RESEARCH_PLAN.md | W6.1-R | Research-only upstream hardware/driver/firmware/dependency dossiers; no hardware operations |
| docs/ACCESSIBILITY_READINESS_AND_GAPS.md | W4.12-A7.2 | Final maturity decision, implementation traceability, owner matrix, residual gates G1–G10 and dependency recommendations |
| docs/INPUT_ROUTER_SCOPE.md | W4.13-A0 | Static InputRouter owner/source review, frozen routing precedence, input/1 requirements and A1–A4 gates |
| records/W4_13_A0_INPUT_ROUTER_SCOPE_ACCEPTANCE_2026-12-07.md | W4.13-A0 | Static acceptance, legacy focus/grab conflicts, device/replay/backpressure/privacy boundaries |
| runtime/accessibility_window_activation.py | W4.12-A5.3 | Exact snapshot resolver, canonical PolicyCapabilityAdapter mapping and WindowManager ACTIVATE target adapter |
| records/W4_12_A5_0_ACCESSIBILITY_ACTION_SCOPE_ACCEPTANCE_2026-12-07.md | W4.12-A5.0 | Static action/target-owner review acceptance |
| records/W4_12_A5_1_ACCESSIBILITY_ACTION_BRIDGE_ACCEPTANCE_2026-12-07.md | W4.12-A5.1 | Typed bridge protocol/reference implementation acceptance; 13 focused tests |
| records/W4_12_A5_2_WINDOW_ACTIVATION_ADAPTER_SCOPE_ACCEPTANCE_2026-12-07.md | W4.12-A5.2 | Static resolver/WindowManager activation API feasibility review; A5.3 allowlist |
| records/W4_12_A5_3_WINDOW_ACTIVATION_ADAPTER_ACCEPTANCE_2026-12-07.md | W4.12-A5.3 | Real in-process WindowRef resolver, PolicyCapabilityAdapter and WindowManager activation; 10 focused tests |
| records/W4_12_A6_0_ASSISTIVE_OUTPUT_SCOPE_ACCEPTANCE_2026-12-07.md | W4.12-A6.0 | Static AnnouncementIntent/Audio/Theme/Privacy scope review; A6.1 allowlist |
| records/W4_12_A6_1_ANNOUNCEMENT_INTENT_ACCEPTANCE_2026-12-07.md | W4.12-A6.1 | Bounded in-process STATIC_PUBLIC AnnouncementIntent queue; 20 focused tests |
| records/W4_12_A7_0_ACCESSIBILITY_INTEGRATION_SCOPE_ACCEPTANCE_2026-12-07.md | W4.12-A7.0 | Static test-only multi-owner integration scope review; A7.1 allowlist |
| records/W4_12_A7_1_ACCESSIBILITY_INTEGRATION_ACCEPTANCE_2026-12-07.md | W4.12-A7.1 | 5 focused integration tests, 321 selected regression tests; bounded in-process acceptance |
| records/W4_12_A7_2_ACCESSIBILITY_READINESS_ACCEPTANCE_2026-12-07.md | W4.12-A7.2 | Static final readiness review; W4.12 accepted at bounded in-process software reference maturity; A3.2/platform gates remain |
| tests/test_accessibility_integration_acceptance.py | W4.12-A7.1 | Test-only composition of semantic tree, navigation, ACTIVATE, workspace/focus boundaries and announcement freshness |
| docs/ACCESSIBILITY_SEMANTIC_TREE_MODEL.md | W4.12-A2 | pure in-memory semantic tree validation/replay model |
| docs/ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md | W4.12-A1 | semantic-tree/1 immutable schema, privacy envelope and quotas |
| docs/ACCESSIBILITY_RUNTIME_SCOPE.md | W4.12-A0 | Accessibility semantic owner/privacy boundary static review |
| docs/WINDOW_MANAGER_ARCHITECTURE_CONTRACT.md | W4.11-A | Window identity/state/geometry/visibility/workspace membership/focus integration/restore/failure and G1/G2 oracles |
| records/W4_11_A_WINDOW_MANAGER_CONTRACT_ACCEPTANCE_2026-12-06.md | W4.11-A | WindowManager canonical contract acceptance、legacy conflict ledger、15 invariants/20 scenarios與安全界線 |
| records/W4_11_B_WINDOW_MANAGER_G1_MODEL_ACCEPTANCE_2026-12-06.md | W4.11-B | Pure in-memory WindowManager reference model、G1 explicit tests 57 passed 與安全界線 |
| docs/WINDOW_MANAGER_G2_REPLAY_MODEL.md | W4.11-C | Fake-owner topology、deterministic replay ordering、acknowledgement and failure boundaries |
| records/W4_11_C_WINDOW_MANAGER_G2_REPLAY_ACCEPTANCE_2026-12-06.md | W4.11-C | G2 fake-owner replay 27 passed、84 combined G1+G2、AST boundary audit and safety |
| docs/WINDOW_MANAGER_RUNTIME_RELEASE_GATE.md | W4.11-D0 | Static source findings, canonical owner topology, capability IDs, exact runtime scope and release checklist |
| records/W4_11_D0_WINDOW_MANAGER_RUNTIME_RELEASE_GATE_2026-12-06.md | W4.11-D0 | Runtime boundary review accepted; D1 is now accepted; W4.11-D2B remains blocked pending D2A scope approval |
| records/W4_11_D1_WINDOW_MANAGER_REQUEST_CAPABILITY_SCHEMA_ACCEPTANCE_2026-12-06.md | W4.11-D1 | wm-model/2 request/capability binding, owner generations, replay cursor and 71 model tests |
| docs/WINDOW_MANAGER_D2_RUNTIME_SCOPE.md | W4.11-D2A | Exact bounded in-process runtime API, RLock serialization, owner boundary and source/test allowlist |
| records/W4_11_D2A_WINDOW_MANAGER_RUNTIME_SCOPE_ACCEPTANCE_2026-12-06.md | W4.11-D2A | Exact software-only scope accepted; external owner/backend/hardware integration remains excluded |
| records/W4_11_D2B_WINDOW_MANAGER_RUNTIME_ACCEPTANCE_2026-12-06.md | W4.11-D2B | Bounded in-process façade, 29 runtime tests, 127 combined explicit regressions and safety boundary |
| docs/WINDOW_MANAGER_OWNER_INTEGRATION_READINESS.md | W4.11-D2C | Canonical owner readiness matrix, missing runtime services, dependency order and integration gate |
| records/W4_11_D2C_WINDOW_MANAGER_OWNER_READINESS_ACCEPTANCE_2026-12-06.md | W4.11-D2C | Static source audit accepted; actual cross-owner integration remains blocked |
| docs/SPATIAL_OWNER_CONTRACT_EXTRACTION_SCOPE.md | W4.11-D3A0 | Neutral spatial type set, import direction, compatibility and D3A1 exact source/test allowlist |
| records/W4_11_D3A0_SPATIAL_OWNER_CONTRACT_SCOPE_ACCEPTANCE_2026-12-06.md | W4.11-D3A0 | Pure-software extraction scope accepted; no code or owner integration |
| docs/SPATIAL_OWNER_CONTRACTS.md | W4.11-D3A1 | Neutral `spatial/1` immutable identity/projection values and canonical owner boundaries |
| records/W4_11_D3A1_SPATIAL_OWNER_CONTRACTS_ACCEPTANCE_2026-12-06.md | W4.11-D3A1 | Shared type extraction, compatibility identity checks, 12 new tests and 139 combined regressions |
| docs/WORKSPACE_SERVICE_SCOPE.md | W4.11-D3B0 | Canonical Workspace ownership, create/select/reorder scope, close/delete exclusion and D3B1 allowlist |
| records/W4_11_D3B0_WORKSPACE_SERVICE_SCOPE_ACCEPTANCE_2026-12-06.md | W4.11-D3B0 | Workspace owner scope accepted; no code; membership-drain prerequisite for close/delete |
| docs/WORKSPACE_SERVICE_ARCHITECTURE.md | W4.11-D3B1 | Bounded canonical Workspace owner, request/decision model, immutable snapshot and selection acknowledgement |
| records/W4_11_D3B1_WORKSPACE_SERVICE_ACCEPTANCE_2026-12-06.md | W4.11-D3B1 | 36 Workspace tests, 175 combined explicit regressions and implementation evidence boundary |
| docs/DISPLAY_MAPPING_PROVIDER_SCOPE.md | W4.11-D3C0 | DisplayMapping canonical owner, logical coordinate/safe-inset model, generation/invalidation and D3C1 exact allowlist |
| records/W4_11_D3C0_DISPLAY_MAPPING_PROVIDER_SCOPE_ACCEPTANCE_2026-12-06.md | W4.11-D3C0 | Static source review, accepted logical-only provider scope and hardware exclusions |
| docs/DISPLAY_MAPPING_PROVIDER_ARCHITECTURE.md | W4.11-D3C1 | Canonical logical mapping owner, immutable snapshots, safe-area geometry and generation/replay semantics |
| records/W4_11_D3C1_DISPLAY_MAPPING_PROVIDER_ACCEPTANCE_2026-12-06.md | W4.11-D3C1 | 53 provider tests, 192 combined explicit regressions and software-only evidence boundary |
| docs/CAPABILITY_POLICY_OWNER_SCOPE.md | W4.11-D3D0 | Canonical PolicyModule authority, exact grants, generation fencing and D3D1 allowlist |
| records/W4_11_D3D0_CAPABILITY_POLICY_SCOPE_ACCEPTANCE_2026-12-06.md | W4.11-D3D0 | Static policy audit, accepted typed adapter scope and fail-closed grant semantics |
| docs/CAPABILITY_POLICY_OWNER_ARCHITECTURE.md | W4.11-D3D1 | Canonical PolicyModule grant authority, typed consumer adapter and generation/revocation semantics |
| records/W4_11_D3D1_CAPABILITY_POLICY_ACCEPTANCE_2026-12-06.md | W4.11-D3D1 | 30 policy tests, 261 combined explicit regressions and in-memory evidence boundary |
| docs/FOCUS_POLICY_OWNER_SCOPE.md | W4.11-D3E0 | FocusPolicy ownership, WindowRef-only target gap, Shell focus target and D3E0A prerequisite |
| records/W4_11_D3E0_FOCUS_POLICY_SCOPE_REVIEW_2026-12-06.md | W4.11-D3E0 | Static FocusPolicy review and explicit shared-target implementation blocker |

| records/W4_10A_A1_COORDINATE_SYSTEM_SURFACE_OWNERSHIP_2026-12-06.md | W4.10a-A1 | System surface、notification、coordinate、responsive 與 owner matrix acceptance record |
| docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md | W4.10a-B | 正交 workspace/overlay/focus/attention/lifecycle state、focus arbitration/restoration 與失效回退語意契約 |
| records/W4_10A_B_STATE_AND_FOCUS_CONTRACT_2026-12-06.md | W4.10a-B | State & Focus semantic contract acceptance、OPEN 項目與無 runtime/hardware 驗收界線 |
| docs/SPATIAL_COMPONENT_CONTRACTS.md | W4.10a-C | 邏輯組件 canonical owner、input/output、lifecycle、error/fallback、capability 與依賴方向契約 |
| docs/SPATIAL_VISIBILITY_AND_MOTION_POLICY.md | W4.10a-D | Visibility/opacity/contrast、attention、motion、Reduced Motion/Transparency、pinning 與資源壓力降級政策 |
| records/W4_10A_D_VISIBILITY_AND_MOTION_POLICY_2026-12-06.md | W4.10a-D | Visibility & Motion policy acceptance、交叉契約一致性、OPEN 項目與安全界線 |
| docs/SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md | W4.10a-E | Semantic tree/navigation parity、privacy classification、consent stages、redaction/revocation contract |
| records/W4_10A_E_ACCESSIBILITY_AND_PRIVACY_ACCEPTANCE_2026-12-06.md | W4.10a-E | Accessibility & Privacy acceptance、交叉契約一致性、OPEN 項目與安全界線 |
| docs/SPATIAL_RESOURCE_AND_CONTINUITY_CONTRACT.md | W4.10a-F | Spatial Desktop 與既有 Presentation P1–P6b/Theme 資源、LKG、privacy freshness、failure/degradation/recovery 整合契約 |
| docs/SPATIAL_DESKTOP_TEST_AND_ACCEPTANCE_MODEL.md | W4.10a-G | Shared invariants、29 個 G fault-injection scenarios、A1/B/C/D/E/F/H/I traceability（含 H/I per-invariant rows）、G0–G4 maturity 與 audited upstream test allowlist |
| docs/SPATIAL_CONVERSATION_TIMELINE_CONTRACT.md | W4.10a-H | Timeline/Composer canonical ownership、chronology、fade/virtualization、IME、privacy/accessibility/continuity semantic contract |
| records/W4_10A_H_CONVERSATION_TIMELINE_ACCEPTANCE_2026-12-06.md | W4.10a-H | H contract acceptance、12 invariants、18 deterministic scenarios 與 documentation-only boundary |
| docs/SPATIAL_START_NAVIGATOR_CONTRACT.md | W4.10a-I | X 雙軸／四分支、hit/depth/wheel、activation/focus、Start Folder/SystemTray 與 modality equivalence semantic contract |
| records/W4_10A_I_SPATIAL_START_ACCEPTANCE_2026-12-06.md | W4.10a-I | I contract acceptance、12 invariants、20 deterministic scenarios 與 conversational-help W4.10b requirement seed |
| records/W4_10A_G_TEST_AND_ACCEPTANCE_MODEL_2026-12-06.md | W4.10a-G | Test & Acceptance Model acceptance、AST audit、非 runtime 驗收範圍與 A 級安全界線 |
| records/W4_10A_F_RESOURCE_AND_CONTINUITY_ACCEPTANCE_2026-12-06.md | W4.10a-F | Resource & Continuity acceptance、既有 owner 對齊、OPEN 項目與 A 級安全界線 |
| records/W4_10A_C_COMPONENT_CONTRACTS_ACCEPTANCE_2026-12-06.md | W4.10a-C | Component Contracts acceptance、兩項 owner ambiguity resolution、OPEN 項目與安全界線 |
| plans/MAINSPACE_GRAPH_TEXT_PLAN.md | W3.12、W4.18、W5.11 | Graph Text schema/runtime、Human Workbench 與 Unified AI adapter 的分期與驗收；不自行宣告 NEXT |
| docs/PERSISTENT_SYSTEM_INSTANCE_AND_VIRTUALIZED_RESIDENCY.md | W2.21（PROPOSAL / UNSCHEDULED） | 邏輯系統實例持續存在、虛擬化駐留、checkpoint／recovery；不改全域 NEXT |
| docs/SYSTEM_AUTOSAVE_AND_CHECKPOINT_POLICY.md | W2.21（PROPOSAL / UNSCHEDULED） | 自動週期 checkpoint：預設 30 分鐘、一般模式 10–60 分鐘可調、專家模式依已驗證平台 profile；不宣稱 durable backend 已完成 |
| docs/DEMO_READINESS_AND_PROJECT_PLAN_AUDIT_2026-12-08.md | W7.10（PROPOSAL / UNSCHEDULED） | 常見應用 Runnable Demo 的成熟度、阻礙與依賴順序；不改全域 NEXT |
| docs/SHELL_CRITICAL_SURFACE_AUTHORITY_CONTRACT.md | W4.15-A3.12.5 | Shell critical/recovery/security surfaces 的 canonical authority、required manifest、failsafe 與 LKG invalidation 契約；no Runtime implementation |
| docs/COMPOSITOR_AGGREGATE_RESOURCE_PROFILE_AND_MEASUREMENT_PLAN.md | W4.15-A3.12.6 | Aggregate compositor allocation/lifetime inventory, static ceilings and target-specific measurement protocol; no guessed profile values |
| records/W4_15_A3_12_7_SHORT_GATE_END_TO_END_READINESS_STATIC_REVIEW_2026-12-08.md | W4.15-A3.12.7 | End-to-end source readiness findings; migration NOT READY; identifies profile/ledger cycle cut |
| docs/PRE_DEMO_STANDING_AUTHORIZATION_POLICY.md | W0.6 / W7.10 boundary | User-granted standing authorization for registered pre-Demo work and explicit excluded operations |
| docs/PRODUCT_COMPETITIVENESS_AND_ECOSYSTEM_SURVIVAL_MODEL.md | 產品策略／競爭假設 | 比較應用內 AI Agent（IDE／Office／創意工具）、外部 AI + VM 與 Mainspace 原生路徑；定義增量價值、生存／生態假設及可證偽指標；不改全域 NEXT |
| docs/COMPOSITOR_INTEGRATION_CONTRACT.md | W4.15-A1–A2.6 | Backend-neutral compositor 契約；A2.6 已實作並接受單視窗 CPU SoftwareCompositor；多視窗、system surfaces、asset/text 與 backend completion/recovery、硬體均 deferred |
| docs/COMPOSITOR_CROSS_OWNER_FRESHNESS_PROTOCOL.md | W4.15-A2.4–A2.6 | 四個 compositor input owner 的 mutation inventory、Gate API、鎖順序、Presentation reservation/callback protocol 與 bounded failure；A2.6 已於限定軟體範圍實作並接受 |
| records/W4_15_A2_5_COMPOSITOR_FRESHNESS_IMPLEMENTATION_READINESS_REVIEW_2026-12-08.md | W4.15-A2.5 | 實作 readiness 結論、四 Owner mutation audit、Gate API、Presentation reservation、精確 Runtime/test 白名單與驗收矩陣 |
| records/W4_15_A2_6_COMPOSITION_FRESHNESS_AND_SOFTWARE_COMPOSITOR_ACCEPTANCE_2026-12-08.md | W4.15-A2.6 | Shared Gate、Presentation callback/lease lifecycle、AssetAsync serialization、single-window CPU SoftwareCompositor 的精確 allowlist、190 項 selected tests、限制與後續缺口 |
| records/W4_15_A3_0_MULTI_WINDOW_SYSTEM_SURFACE_STATIC_SCOPE_REVIEW_2026-12-08.md | W4.15-A3.0 | AppInstanceRef/frame identity、visual stack authority、system surfaces、asset/glyph lifetime、Accessibility/InteractionScene revision binding 靜態審查；無 Runtime/test allowlist |
| docs/STATE_CONTRACT_EXTRACTION_SCOPE.md | 未排程候選 STATE-CONTRACT-A0 | 跨域 owner／identity／generation／revision／sequence／fence／provenance 靜態盤點範圍；PROPOSAL only，不授權 Runtime 遷移 |
| docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md | W0.1、W4.2–W4.6 | OS/Presentation/App 優先權不變式 |
| docs/MAINSPACE_STORAGE_FABRIC_ARCHITECTURE.md | W2.7–W2.16 | Storage Fabric 架構規格 |
| docs/TRANSLATION_ABI_BOUNDARY_CONTRACT.md | W6.2–W6.4 | Guest/Host ABI 邊界規格 |
| docs/APP_COMPATIBILITY_VALIDATION_PLAN.md | W3.5–W3.8、W4、W6、W7.9、W8 | Mainspace 原生、Linux/Win32 HLE/syscall、DBT、Wine-like、VM guest 與硬體應用相容性分層驗收；目前 SPECIFIED/PLANNED，未執行應用相容性普查 |
| docs/PROJECT_DOCUMENTATION_GOVERNANCE.md | W0.4 | 文件分區與成熟度語意 |
| docs/RESMGR_OWNERSHIP_AND_LOCK_PROTOCOL.md | W1.11 | ResMgr owner、lock order、callback 與跨程序邊界草案；未完成前不代表接受 |
| docs/RESMGR_DURABLE_OPERATION_AUTHORITY_CONTRACT.md | W1.11 | Durable operation authority、WAL、fencing、projection、compensation、checkpoint/recovery 與 crash matrix；SPECIFIED，未實作 |
| research/IMPLEMENTATION_GAP_REPORT.md | W0.3、W3–W8 | 設計/實作差距來源；定期對照本表 |
| research/MAINSPACE_CODE_AUDIT_2026-12-05.md | W0.1、W1、W6 | 安全與程式碼缺口證據 |
| research/HARDWARE_ACCESS_INVENTORY.md | W0.1、W6、W7、W8 | 硬體存取入口證據 |
| plans/MAINSPACE_HARDWARE_DRIVER_RESEARCH_PLAN.md | W6.1-R（跨波次研究） | 外部硬體規格、上游 driver/firmware、依賴、版本/hash/license/provenance dossier；research-only，不授權硬體操作 |
| plans/MAINSPACE_TRANSLATION_AND_HARDWARE_BRINGUP_PLAN.md | W6、W8 | HLE/syscall/DBT/device backend 與專用硬體 bring-up 分期；T4 adapter 消費 W6.1-R 外部研究證據 |
| research/MAINSPACE_TRANSLATION_AND_HARDWARE_T0_AUDIT_2026-12-05.md | W6.1 | T0 靜態盤點證據 |
| research/MAINSPACE_STORAGE_FABRIC_SF0_AUDIT_2026-12-05.md | W2.7 | SF0 靜態盤點證據 |
| research/MAINSPACE_FS_OBJECT_SERVICE_AUDIT_2026-12-05.md | W1.10–W2.3 | FS/Object 現況證據 |
| research/RESMGR_LOCK_ORDER_AUDIT_2026-12-05.md | W1.11 | ResMgr lock/callback 證據 |
| research/RESMGR_FACADE_OWNERSHIP_AUDIT_2026-12-05.md | W1.11-G1 | 8 個 child views、AST lock coverage 與 G1 acceptance evidence |
| research/MAINSPACE_STATIC_IMPORT_MAP_2026-12-05.md | W0.3、W1.13 | import/data/lifecycle 邊界證據 |
| research/unified_ai/SOURCE_MANIFEST.md | W5.1 | 原版來源 commit/path 清單 |
| records/ | 對應所有工作包 | 唯一完成事實與驗收證據，不另立計畫 |

若新增任何 plan/spec/research/record，必須同時更新本登錄表或明確標記為不屬於執行路線。不得留下未被主計畫接管的有效計畫。

---

## 6. 原始設計 Phase 0–7 與新主序列的對照

design/13-roadmap.md 保留原始產品方向，但它不是目前實作順序。對照如下：

| 原始設計階段 | 現在由哪些工作包承接 | 必要修正 |
|---|---|-----|
| Phase 0 打樁/契約/顯示骨架 | W0、W1、W3、W4 | 不可把 Linux kernel config、真實 KVM 或硬體自檢當日用主機首階段 |
| Phase 1 FS/Mem/Gate/Sticky | W1、W2 | 先完成 ownership、quota、backend 與安全邊界 |
| Phase 2 資源自治/儲存/記憶體 | W1、W2、W4 | 以 synthetic/in-memory 驗證，再逐步整合 |
| Phase 3 Wine/HLE | W6.5–W6.7 | HLE 語意與隔離先於實際應用相容性承諾 |
| Phase 4 L5 | W0、W6、W7 | L5 kernel integration 僅未來 VM/專用環境核准 |
| Phase 5 Decomposer/DBT | W6.8–W6.9 | 先評估成熟 DBT，不把 trap 插入等同可執行翻譯 |
| Phase 5.5 AI 顧問 | W5.5、W5.6（U4/U5） | AI 建議不得直接取得系統/硬體權限 |
| Phase 5.6 AI 工作界面/契約生成 | W1.12、W3.5、W5 | 依實際 ABI/schema 建立生成器，不提前假設 catalog 完整 |
| Phase 5.7 硬體能力帳 | W0、W2.13、W6、W8 | 未量測能力標 UNKNOWN/DECLARED，不讀取未核准硬體來源 |
| Phase 6 跨 ISA | W6.8–W6.9 | 成熟引擎與 conformance 先於效能目標 |
| Phase 7 L4/KVM/VFIO | W6.12–W8 | 最後且不在日用主機；VFIO passthrough 需獨立核准 |

原始 Roadmap 的性能數字、啟動時間、FPS、cycles 等均屬目標假設；除非有指定硬體、工作負載、測量方式與可重現結果，不得當成已達成承諾。

---

## 7. design/ 原始卷冊覆蓋索引

每一卷都已映射到主工作包，避免只追蹤新建立的專項計畫而漏掉原始 OS 設計：

| 設計卷 | 主計畫承接位置 | 追蹤重點 |
|---|---|-----|
| 01 Principles | 全域限制 1.2–1.3、W0–W8 | 不變式、使用者體驗與安全優先權 |
| 02 Layers | W3、W6、W8 | L1–L5 邊界、VM/guest 與硬體層級 |
| 03 Mainspace | W1、W3 | Object/Handle/Job/namespace、主空間執行語意 |
| 04 Resources | W1、W2.18–W2.19、W4 | 容量恆等式、ResMgr、感測與決策記錄 |
| 05 Storage | W2.1–W2.16 | CAS、分層、快照、GC、遷移、故障域 |
| 06 Memory | W2.17–W2.20 | 六個池、reserve/commit、reclaim、zram/swap、OOM、VM/GPU memory |
| 07 Adapter | W6 | HLE、syscall、binary translation、GPU/Audio/Input/Storage adapters |
| 08 Kernel | W0、W6、W7、W8 | kernel feature boundary、L5、namespace、Landlock、seccomp |
| 09 Contract | W1、W6 | Gate ABI、method/error/rights compatibility、translation wire contract |
| 10 Security | W0、W1、W3、W6、W7 | trust、policy、capability、sandbox、fail-closed、audit |
| 11 Runtime | W3、W4、W7 | supervisor、session、display/input、scheduler、suspend/resume、health |
| 12 Components | W3、W4、W6 | 元件責任與依賴，不允許跨邊界暗中持有權限 |
| 13 Roadmap | 本文件第 6 節 | 原始 Phase 0–7 與目前 W0–W8 的對照 |
| 14 Observability | W3.11、W7 | diagnostics/events/metrics/journal/miss heatmap/trace |
| 15 Risks | 所有工作包 DoD 與 W7/W8 gates | 風險、回退、失效模式、測試邊界 |
| 16 Glossary | 文件治理與所有契約 | 統一術語，不另立執行工作 |
| 17 Agent Surface | W3、W5、W6 | AI advisor、bindings/catalog/manifest/trial/decomposer 的權限邊界 |
| 18 Hardware | W0、W2.19–W2.20、W6、W8 | hardware ledger、capability inventory、device lifecycle |
| 19 Runtime Lifecycle | W3.10、W7、W8 | 啟停、復原、版本切換、Early OS lifecycle |

## 8. 不得遺漏的跨系統驗收清單

在 W7 整合前逐項關閉：

- [ ] Boot、shutdown、crash recovery、safe mode、rollback。
- [ ] Mainspace Object/Handle/Job/Policy/Finalizer ownership 與 cross-job/tenant/persona 隔離。
- [ ] Gate ABI golden bytes、method IDs、rights bits、error codes、legacy API compatibility。
- [ ] ResMgr reservation/commit/release/accounting、callback lock boundary、跨程序一致性。
- [ ] FS RootCapability、stable FileDescription、aggregate quota、path traversal/TOCTOU、finalizer close-once。
- [ ] CAS durability、atomic metadata publication、root pin/lease/GC、snapshot/COW、schema migration、crash recovery。
- [ ] Storage placement/failure domain、容量保留、遷移 transaction、驗證/rollback、UNKNOWN telemetry。
- [ ] Graph dependency closure、version pinning、artifact hash/trust、loader、registry atomic switch、GC roots。
- [ ] Graph Application Supervisor 與 OS Runtime Supervisor 分離；process isolation 不可由 in-process model 冒充。
- [ ] OS CPU/RAM/IO/thread budgets、pressure transitions、recovery、OOM/degradation policy。
- [ ] Memory reserve/commit、overcommit、六個 memory pools、reclaim levels、zram/unified swap、pagefile projection、OOM victim/freeze、latency-critical protection。
- [ ] Hardware health/telemetry provenance、freshness、confidence、UNKNOWN handling、decision journal、diagnostic/event/metric retention and redaction。
- [ ] Presentation last-known-good、frame deadline、window/workspace、theme/typography、asset decoder/license、animation。
- [ ] Input focus/grab/timestamp/hotplug/accessibility semantic tree。
- [ ] Audio format/clock/latency/buffer/mixer/ducking/device loss。
- [ ] GPU command validation、capability negotiation、fence/reset/device loss；不宣稱 GPU 支援直到後端驗證。
- [ ] Unified AI State、neural dynamics、learning update、memory records/retrieval、model adapters、lifecycle cancellation/resource isolation。
- [ ] Translator ABI、buffer/handle/error/capability mapping、thread/TLS/signal/time semantics、deterministic trace。
- [ ] HLE/syscall/DBT/GPU/audio/input/storage adapters 的版本與 conformance matrix。
- [ ] Device Broker grant/revoke、queue/fence/cancel/reset/quiesce/shutdown。
- [ ] 資安：default-deny、unknown fail-closed、secret handling、provenance、license、audit trace。
- [ ] 測試分層：pure/mock、synthetic/replay、VM kernel integration、專用硬體，證據不可互相替代。
- [ ] 視覺美術、音效、動態效果、字型、無障礙與本地化作為正式產品工作流驗收。

---

## 9. 變更控制

1. 每次只推進一個可驗收工作包；同波次平行工作必須先確認沒有共用 mutable owner/lock。
2. 新增工作包先分配全域 ID、依賴、驗收與主計畫位置，再建立專項文件。
3. 子計畫不得把自己的「下一步」覆蓋本文件的 NEXT；如有新證據，先提案更新主計畫。
4. 工作包完成時同步更新本文件、PROJECT_STATUS.md、對應 records/README.md；研究發現同步更新 research index。
5. 修改契約時同步更新消費者、版本、遷移策略、golden tests 與 dependency map。
6. 不得未盤點依賴就搬移/刪除/重命名模組。
7. 不得把 mock/synthetic 結果升格為 kernel/hardware verified。
8. 不自動 commit/push；不改寫 Git 歷史、不更改 Repository 可見性。

## 10. 本次整併紀錄

初始整併時只統一計畫權威與排序、建立文件登錄表及跨系統驗收清單；該次沒有刪除子計畫、搬移 runtime 或執行測試/硬體操作。後續工作包的實際變更與驗收另由對應 records/research 證據記錄；遇到舊文件狀態衝突時以本表的明確證據與成熟度標籤為準。


- W4.13-A3.3.1 latest test-only update: 54 real-owner integration tests; 133 focused composition tests; 469 selected regression tests. A deterministic stream-generation race now applies old-stream END and next-generation BEGIN after Adapter validates the old exact receipt but before Router admission; the old retained receipt is still admitted and publishes capture. This extends the known TOCTOU family beyond Device/Provider/Seat identity replacement. No Runtime/shared-contract changes; A3.3.1 remains IN PROGRESS pending the scoped interface design/disposition of stale replay and admission atomicity.

- W4.13-A3.3.1 generation-replacement fence-prefix update: a DeviceRef replacement with active POINTER capture and TOUCH stream now exercises ordered two-fence cleanup where the first prefix is acknowledged, then Router BACKPRESSURE on the second cancellation holds the upstream high-water exactly at the first fence. Exact-fact retry plus SceneOwner DUPLICATE and Router cancellation/ack permits only then reclaiming the second fence. Latest selected counts: 55 integration, 134 focused composition, 470 selected regression. No Runtime/shared-contract changes; A3.3.1 remains IN PROGRESS.

- W4.13-A3.3.1 ProviderRef replacement / Router acknowledgement interaction: two active modality streams produce two provider-replacement fences while SceneOwner local fence capacity is one. The exact upstream fence application path clears bindings directly and does not allocate SceneOwner-local retirement fences. Router acknowledgement BACKPRESSURE on the second fence retains its exact accepted cancellation and prevents upstream prefix reclamation; ack-only retry completes the prefix. Latest selected counts: 56 integration, 135 focused composition, 471 selected regression. No Runtime/shared-contract changes; A3.3.1 remains IN PROGRESS.

- W4.13-A3.3.1 SeatRef replacement / cancellation-acknowledgement retry: two old device streams produce ordered SeatStateFence facts. After the first prefix is acknowledged, Router accepts the second cancellation but its acknowledgement returns BACKPRESSURE. Re-reading from the acknowledged prefix yields the identical second fence; the upstream acknowledgement cursor remains at the first fence. Ack-only retry completes Router acknowledgement before the second upstream prefix is reclaimed. Router acceptance already removes the queued/live stream; only the exact cancellation acknowledgement remains pending. Latest selected counts: 57 integration, 136 focused composition, 472 selected regression. No Runtime/shared-contract changes; A3.3.1 remains IN PROGRESS.

- W4.13-A3.3.1 SeatRef replacement / upstream prefix-acknowledgement retry: two ordered fences; the first prefix is reconciled and reclaimed. For the second, SceneOwner cleanup and Router cancellation/acknowledgement complete, but SeatInputStateOwner prefix acknowledgement returns BACKPRESSURE. The exact second fence remains readable; upstream high-water remains at the first fence. Replaying downstream owners returns DUPLICATE with unchanged state, then an upstream-only retry reclaims the second prefix. Latest selected counts: 61 integration, 140 focused composition, 476 selected regression. No Runtime/shared-contract changes; A3.3.1 remains IN PROGRESS.


- W4.13-A3.3.1 three-fence middle-prefix Router acknowledgement BACKPRESSURE: SeatRef replacement across three active POINTER streams emits three ordered immutable fences. The first is reconciled and reclaimed. The middle fence is reconciled in SceneOwner and accepted by Router, but Router acknowledgement is forced to BACKPRESSURE; the third fence remains unread. Directly acknowledging the unread third fence is rejected, and a read cursor jump beyond the delivered high-water is rejected. Re-reading from the acknowledged prefix returns the exact middle fence. Ack-only Router retry permits reclamation of the middle prefix, after which the third fence can be read, reconciled and reclaimed. Latest counts: 59 integration, 138 focused composition, 474 selected regression. No Runtime/shared-contract changes; A3.3.1 remains IN PROGRESS.


- W4.13-A3.3.1 three-fence middle-prefix Router cancellation-submission BACKPRESSURE: SeatRef replacement across three active POINTER streams emits three ordered fences. After the first prefix is reconciled and reclaimed, SceneOwner clears the middle binding but Router cancellation submission is forced to BACKPRESSURE. No Router cancellation record is retained and the two remaining Router streams/deliveries/captures remain live. The third upstream fence remains unread and cannot be acknowledged or skipped. Re-reading from the acknowledged prefix returns the exact middle fence. Exact cancellation submission retry, Router acknowledgement and upstream prefix reclamation succeed before the third fence is read and reconciled. Latest counts: 60 integration, 139 focused composition, 475 selected regression. No Runtime/shared-contract changes; A3.3.1 remains IN PROGRESS.


- W4.13-A3.3.1 three-fence middle-prefix upstream acknowledgement BACKPRESSURE: SeatRef replacement across three active POINTER streams emits three ordered fences. The first prefix is reconciled and reclaimed. The middle fence is fully reconciled in SceneOwner and Router cancellation is accepted and acknowledged, then SeatInputStateOwner prefix acknowledgement is forced to BACKPRESSURE. Router has no pending cancellation and the stream is already removed; the exact middle upstream fence and unread third fence remain. Direct acknowledgement of the unread third fence is rejected; exact middle-fence re-read succeeds. Downstream SceneOwner/Router replay returns DUPLICATE without state changes. An upstream-only acknowledgement retry reclaims the middle prefix before the third fence can be read and reconciled. Latest counts: 61 integration, 140 focused composition, 476 selected regression. No Runtime/shared-contract changes; A3.3.1 remains IN PROGRESS.


- W4.13-A3.3.1 test 62 — multi-DeviceRef SeatRef replacement capacity recovery: a SeatRef owns two live POINTER streams from distinct DeviceRefs (one DeviceRef generation 1, one generation 2), while the upstream fence ledger has capacity one. Replacing the SeatRef requires two fences and returns BACKPRESSURE atomically; the complete Seat snapshot/revision, fence cursors/ledger, SceneOwner revision/captures and Router state remain unchanged. A real POINTER END is then routed through SeatInputStateOwner, Adapter, Router and SceneOwner, freeing one obligation. Retrying the exact same SeatRef generation candidate succeeds and emits the remaining exact fence. Injected Router cancellation-submission BACKPRESSURE retains that fence; exact replay and Router acceptance/acknowledgement precede upstream prefix reclamation. Latest counts: 62 integration, 141 focused composition, 477 selected regression. No Runtime/shared-contract changes.


- W4.13-A3.3.1 test 63 — mixed-modality SeatRef replacement capacity recovery across sibling devices: one DeviceRef carries an active POINTER stream and a sibling DeviceRef with a distinct generation carries an active TOUCH stream. With upstream fence capacity one, SeatRef replacement requiring both stream fences returns BACKPRESSURE atomically, preserving Seat snapshot/revision, fence ledger, SceneOwner bindings/revision and Router state. A real TOUCH END on the second device is then routed through SeatInputStateOwner, Adapter, Router and SceneOwner. Retrying the exact same SeatRef candidate succeeds; only the still-active POINTER stream is fenced, while the ended TOUCH stream is not. Both old device receipts are revoked, the new Seat snapshot inherits no old device contributions, and exact SceneOwner cleanup, Router cancellation/acknowledgement and upstream prefix reclamation complete in order. Latest counts: 63 integration, 142 focused composition, 478 selected regression. No Runtime/shared-contract changes.

## 跨階段問題治理規則（執行與收尾）

1. 執行階段中，對新發現的疑點、缺陷、風險及測試缺口先保留證據與重現條件，並標記確認程度；不因單一跨階段問題反覆打斷當前工作。
2. 階段收尾時進行一次完整問題盤點，合併重複項，重新核驗證據與影響範圍，區分確認缺陷、待驗證疑點、覆蓋缺口及已接受限制，避免誤報與漏檢。
3. 盤點後按依賴關係、風險、責任層級及修復先後，將問題排序到正確的後續階段／工作切片，附上建議方案、修改白名單與驗收條件。
4. 不得藉此擴大當前階段的修改範圍。需要跨界修改時，集中到後續階段的整批方案再請求授權；只有當前工作無法安全繼續或涉及不可逆風險時，才即時停下確認。

## 2026-12-07 — W4.13-A3.3.1 latest continuation (test 64)

A3.3.1 remains **IN PROGRESS** (test-only allowlist: `tests/test_input_pipeline_integration.py`). Test 64 composes a single SeatRef generation replacement over three DeviceRefs and three active streams: POINTER on DeviceRef 1, POINTER on DeviceRef 2, TOUCH on DeviceRef 3. It verifies deterministic exact SeatStateFence stream order across modalities/devices and full ordered reconciliation through SceneOwner → Router cancellation submission/acknowledgement → SeatInputStateOwner prefix reclamation. Final captures, touch bindings, Router queues/live streams and upstream fences are empty. Latest verification: **64 integration / 143 focused composition / 479 selected regression tests passed**; py_compile and git diff --check passed. No runtime/shared-contract changes; no commit/push. Cross-stage issue consolidation is now governed by the phase-closure rule above. Existing open interface findings remain recorded and will be revalidated and collectively triaged at A3.3.1 closure.

## 2026-12-07 — W4.13-A3.3.1 latest continuation (test 65)

Tests 65–67 extend middle-prefix failure recovery to a three-DeviceRef, mixed-modality SeatRef replacement (two POINTER streams and one TOUCH stream), covering Router cancellation acknowledgement BACKPRESSURE, cancellation submission BACKPRESSURE, and upstream SeatInputStateOwner prefix acknowledgement BACKPRESSURE after downstream reconciliation. In each case the final POINTER fence remains unread; exact middle-fence replay, unread-tail acknowledgement rejection/cursor-jump protection, retry of only the failed operation, and ordered final-prefix reclamation are verified. The upstream-ack case also confirms downstream replay is idempotent (DUPLICATE) without SceneOwner revision or Router-stat changes. Test 68 adds head-fence Router cancellation-submission BACKPRESSURE before any prefix is reclaimed. Tests 69–70 add head-fence Router cancellation-acknowledgement and upstream prefix-acknowledgement BACKPRESSURE, each with two later facts pending. Tests 71–73 add the corresponding three failure points at the tail after the first two prefixes have been reclaimed. The complete three-device mixed-modality matrix now exercises head, middle and tail positions. The owner-level delivered-prefix versus orchestration-order boundary is explicitly documented: later delivered fences are technically acknowledgeable by the owner, so orchestration must prevent premature acknowledgement. Latest verification: **73 integration / 152 focused composition / 488 selected regression tests passed**; py_compile and git diff --check passed. No runtime/shared-contract changes; no commit/push. A3.3.1 remains IN PROGRESS.


## 2026-12-07 — W4.13-A3.3.1 phase closure audi

The test-only real-owner integration matrix is complete at bounded in-process maturity: **73 integration / 152 focused composition / 488 selected regression tests passed**; targeted py_compile and git diff --check passed. Tests 65–73 complete the three-DeviceRef POINTER/POINTER/TOUCH SeatRef replacement matrix across head, middle and tail positions for Router cancellation submission BACKPRESSURE, Router cancellation acknowledgement BACKPRESSURE, and upstream SeatInputStateOwner prefix-acknowledgement BACKPRESSURE.

The phase-closure audit consolidates four findings: F-01 confirmed SeatRef generation versus SeatInputStateOwner instance-generation conflation; F-02 retained receipt from superseded stream generation is not rejected before Router (compensated fail-closed, but not early stale rejection); F-03 Device/Provider/Seat/Stream generation revocation can race exact receipt validation and Router admission; F-04 downstream completion ordering is an orchestration responsibility, not enforced by SeatInputStateOwner's delivered-prefix acknowledgement API. Evidence, classifications, impact, residual maturity and proposed follow-up are in records/W4_13_A3_3_1_PHASE_CLOSURE_AUDIT_2026-12-07.md.

**Disposition:** A3.3.1 test matrix COMPLETE (73/152/488); end-to-end interface acceptance BLOCKED, not ACCEPTED. A3.3.2 interface-boundary design COMPLETE (design only; no runtime/shared-contract/test changes). F-01–F-04 design decisions and ordered slices are recorded in `records/W4_13_A3_3_2_INTERFACE_BOUNDARY_DESIGN_2026-12-07.md`. Next candidate is A3.3.3.0 F-01 static implementation scope/allowlist review, pending separate authorization. Each implementation slice requires its own allowlist and explicit authorization. No commit/push.


## 2026-12-07 — W4.13-A3.3.3.0 F-01 scope review

Static scope review complete. Proposed implementation allowlist is four runtime files (`input_contracts.py`, `seat_input_state.py`, `input_adapter_contracts.py`, `input_adapters.py`) and six test files (`test_input_v2_contracts.py`, `test_seat_input_state.py`, `test_input_adapter_contracts.py`, `test_input_adapters.py`, `test_interaction_scene.py`, `test_input_pipeline_integration.py`). Design uses an immutable `OwnerIdentityStamp(owner_id, generation, instance_id)`; SeatRef stays independent; owner-issued receipts and spatial evidence bind the exact owner instance; missing bindings fail closed at Adapter admission. Full compatibility, acceptance and non-scope rules are in `records/W4_13_A3_3_3_0_F01_IDENTITY_SCOPE_REVIEW_2026-12-07.md`. **Implementation is not authorized.**


## 2026-12-07 — W4.13-A3.3.3.1 F-01 implementation acceptance

F-01 identity-domain correction is ACCEPTED within the bounded in-process synthetic Adapter boundary. Implemented immutable OwnerIdentityStamp(owner_id, generation, instance_id), independent SeatRef and state-owner provenance binding, owner-issued receipt binding, spatial-point instance binding, and Adapter fail-closed checks. The SeatRef generation 2 / Owner generation 1 case routes successfully; old SeatRef and foreign same-ID/same-generation Owner instance evidence are rejected before downstream mutation. Verification: **190 authorized-file tests, 155 focused composition tests and 505 selected regressions passed**; all ten allowlisted files compile and git diff --check passes. Exact files and residual maturity boundaries are in records/W4_13_A3_3_3_1_F01_IDENTITY_IMPLEMENTATION_ACCEPTANCE_2026-12-07.md. F-02/F-03/F-04 were not implemented; no commit/push.

## 2026-12-07 — W4.13-A3.3.3.2 F-02 static scope review

Static source/API review complete; no Runtime/shared-contract/test changes. Confirmed that the Owner's private stream high-water and active maps do not by themselves distinguish a stream retired by its exact END/CANCEL from one retired by resync/fence. The proposed API therefore includes a bounded current-generation retirement fact tied to the existing non-evictable (DeviceRef, stream_id) identity. Because Adapter receives its receipt after apply_event(), BEGIN/UPDATE inspect as CURRENT_ACTIVE; END/CANCEL may pass only with exact current terminal event ID/sequence, not merely because the stream is inactive. Superseded or fenced receipts fail before Scene/Router mutation. Exact two-runtime/three-test-file proposed allowlist and acceptance matrix: records/W4_13_A3_3_3_2_F02_STREAM_INSPECTION_SCOPE_REVIEW_2026-12-07.md. Implementation is NOT AUTHORIZED. F-03 query-to-admission race remains explicitly open.


## 2026-12-08 — W4.13-A3.3.3.3 F-02 implementation acceptance

F-02 is ACCEPTED within the bounded in-process synthetic Adapter boundary. Added typed immutable `inspect_stream_generation()` and bounded exact terminal/fenced retirement metadata in `runtime/seat_input_state.py`; Adapter now rejects superseded/fenced/unknown/inactive streamed POINTER/TOUCH receipts before Scene preparation or Router admission, while accepting exact current BEGIN/UPDATE and terminal END/CANCEL evidence. Exact two-Runtime/three-test allowlist is recorded in `records/W4_13_A3_3_3_3_F02_STREAM_INSPECTION_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md`. Verification: **132 direct F-02 tests / 197 six-file F-01+F-02 tests / 162 focused composition tests passed**; ten allowlisted files compile and `git diff --check` passes. F-02 does not solve query-to-admission TOCTOU. An accidental repository-wide `pytest -q` entered prohibited `tests/l5`; the run ended 2377 passed/1 failed and is explicitly excluded from acceptance evidence, with containment/correction recorded in `records/TEST_BOUNDARY_DEVIATION_2026-12-08_F02_FULL_PYTEST.md`.

## 2026-12-08 — W4.13-A3.3.3.4 F-03 atomic admission static scope review

Static review confirms four deterministic TOCTOU injections: SeatRef, DeviceRef, ProviderRef and InputStreamRef generation changes can occur after Adapter receipt validation and before Router admission. F-02 inspection remains read-only. A SeatInputStateOwner-only reservation is insufficient because InputRouter independently owns provider/device registration, event sequence/replay, stream high-water, queue and capture state. Proposed F-03 therefore uses paired bounded reservations acquired in fixed order (SeatInputStateOwner then InputRouter), coordinated by SyntheticInputAdapter and retained through Scene commit or exact cancellation compensation; Scene's own exact revision validation remains authoritative. Proposed implementation allowlist: `runtime/seat_input_state.py`, `runtime/input_router.py`, `runtime/input_adapters.py`, and `tests/test_seat_input_state.py`, `tests/test_input_router.py`, `tests/test_input_adapters.py`, `tests/test_input_pipeline_integration.py`. Full protocol, mutation conflict matrix, acceptance and exclusions: `records/W4_13_A3_3_3_4_F03_ATOMIC_ADMISSION_STATIC_SCOPE_REVIEW_2026-12-08.md`. **Implementation is NOT AUTHORIZED.** F-04 remains separate; A3.3 end-to-end acceptance remains BLOCKED.


## 2026-12-08 — W4.15-A2.6 bounded compositor implementation acceptance

W4.15-A2.6 **ACCEPTED within bounded in-process CPU software reference scope**. Implemented CompositionFreshnessGate and exact injection into WindowManagerService, ShellCompositionCoordinator, DisplayMappingProvider and PresentationSupervisor; Presentation local RLock plus two-phase per-app begin/poll reservations and callback/lease release outside Gate/owner locks; independent AssetAsyncCoordinator lock; non-canonical CompositorDomain; and single-window SoftwareCompositor with explicit scene extent, mapping transform, safe/window/target/command clipping, CPU PixelSurface and one Software Output LKG. Verification: **190 selected tests passed across eight explicitly enumerated test files**; exact eight Runtime/eight test files py_compile; git diff --check passed. No full pytest, tests/l5, VM, hardware, display backend or physical device. Known limitations: application_id-only frame join (not exact AppInstanceRef), multi-window visual order, system surfaces, assets/text, Accessibility/InteractionScene same-revision binding, cross-process recovery and physical backend remain deferred. Full evidence: records/W4_15_A2_6_COMPOSITION_FRESHNESS_AND_SOFTWARE_COMPOSITOR_ACCEPTANCE_2026-12-08.md.

後續範圍提案（與第 4 節唯一 NEXT 相同）：W4.15-A3.0 先靜態處理 exact app-instance/frame identity、trusted visual stack order、system surface geometry/order/accessibility/input relationship、asset/glyph lease atomicity 與 Accessibility/InteractionScene revision binding；未核准前不實作更廣的 compositor。

## 2026-12-08 — W4.15-A3.1 cross-domain binding contract design

W4.15-A3.1 **ACCEPTED — documentation-only**. Defined exact AppInstanceRef + per-instance frame source revision, optional exact WindowRef association, Shell-owned VisualSurfaceCatalogSnapshot with total order, first-class system/recovery/security surfaces, frame-bound prepared image/glyph resource bundle and separate resource/output leases, reservation/prepare/revalidation protocol, CompositionBundle revision vector, and distinct InteractionScene/SemanticTree projections with privacy boundary. No Runtime/test allowlist; no tests or py_compile. Full design: docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md; acceptance: records/W4_15_A3_1_CROSS_DOMAIN_BINDING_CONTRACT_DESIGN_2026-12-08.md.

Historical follow-up proposal at the time of the A3.1 acceptance: W4.15-A3.2 — Cross-Domain Composition Implementation Readiness Static Review. It remains subject to the single active NEXT in Section 4 and separate authorization.

## 2026-12-08 — W4.15-A3.0 multi-window/system-surface static scope review

W4.15-A3.0 **ACCEPTED — static source/contract review only**. Exact source identity, visual stack authority, system surface rendering, prepared asset/glyph lifetime and Accessibility/InteractionScene revision coherence were inspected. Confirmed: WindowProjection carries AppInstanceRef but PresentationSupervisor remains keyed by application_id and SceneFrame has no instance identity; Shell projections are identity-sorted; InteractionScene stack_order is for hit testing and no production Shell catalog producer exists; Presentation system/fallback surfaces lack a renderable stable identity/content/geometry/order contract; PreparedFrameAssets contains immutable image bytes but lacks a named atomic compositor capture bundle, while glyph masks lack frame-scoped ownership; SemanticTree and InteractionScene have independent revisions and no exact common composition binding. **No Runtime/test allowlist**; no tests or py_compile were run. Full evidence: records/W4_15_A3_0_MULTI_WINDOW_SYSTEM_SURFACE_STATIC_SCOPE_REVIEW_2026-12-08.md.

後續候選提案（與第 4 節唯一 NEXT 相同）：W4.15-A3.1 為文件契約設計，處理 exact app/frame identity、Shell-owned visual surface catalog、InteractionScene projection、system/recovery surfaces、prepared asset/glyph bundle lifetime 與 accessibility revision binding；A3.2 readiness review 必須先於任何實作提案。

## Candidate document — Cross-domain State Contract Extraction Scope

Proposal only: docs/STATE_CONTRACT_EXTRACTION_SCOPE.md defines the read-only A0 inventory boundary, semantic classification, import constraints and acceptance criteria. It is not scheduled or authorized and does not change global NEXT. Its purpose is to establish whether a minimal neutral shared vocabulary exists before proposing any Runtime migration. Review disposition: records/EXTERNAL_MAINSPACE_ARCHITECTURE_REVIEW_DISPOSITION_2026-12-08.md.

## 2026-12-08 — 外部架構評析核對與跨域狀態契約候選

已核對外部代理對 Mainspace 的架構評析，排除 AI 開發工具與 runtime AI 邊界混淆、把既有應用說成完全不存在、把 W4.13 已接受成果判為未完成，以及把 Wine 重用／I1-I18／I24 推論寫成既定缺陷等誤報。確認值得後續研究的方向為「可追溯的狀態權威」、Graph Text 人機共用同一份 canonical state、相容性 wrong-but-looks-hit／保守退化率、Guest 資源治理矩陣、核心觀測契約，以及安全 CI。另記錄產品採用假設：設計上人機共用，但因既有 OS 習慣與介面成本，日常入口可能實際由 AI／Agent 主導；需保留人類直接使用、檢視、接管能力，並以實際採用資料驗證，不預設為 AI-only 架構。完整核對與文件處置：records/EXTERNAL_MAINSPACE_ARCHITECTURE_REVIEW_DISPOSITION_2026-12-08.md。

**候選 STATE-CONTRACT-A0 尚未排程／授權**：先靜態盤點 owner／identity／generation／revision／sequence／fence／provenance 語義，再決定是否抽取中立 leaf contract；不得先批次遷移。此候選不覆蓋目前唯一全域 NEXT W4.14-A1。PROJECT_STATUS.md 精簡與 CI 均列為 W0 治理後續，不在本輪直接實作。

本次另修正 W1.13 表格的局部 NEXT 標記：W1.13 仍為 PARTIAL，但其 P6b.3 remainder 不再標成全域 NEXT；全域排序仍以本節唯一 NEXT 為準。無 Runtime／測試變更、無全 repo pytest、無 tests/l5、無 commit／push。


## 2026-12-08 — W4.14-A1 bounded Audio engine implementation

W4.14-A1 **ACCEPTED（bounded in-process deterministic mock/software reference only）**。依授權 2 Runtime + 2 Test 白名單新增 typed AudioDeviceRef/AudioStreamRef/AudioFormat/AudioClockSnapshot/AudioBuffer/typed receipts，完成 exact generation binding、sample format/rate/channel allowlist、global bounded frame queue、sequence/frame continuity、exact/ conflicting replay handling、BACKPRESSURE、deterministic frame clock、pause/resume、per-stream consumed/underrun/overrun/latency accounting、device loss generation revoke 與 fresh-generation recovery/reopen。保留 AudioMixer mute/master gain/priority preemption/speech ducking 行為；無 decoder、TTS、Accessibility fan-out 或實體音訊。**29 selected tests passed**（Audio contracts + Audio + Presentation regression）；四檔 py_compile、git diff --check passed。完整驗收與非目標：records/W4_14_A1_AUDIO_ENGINE_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md。W6.1-R3 Audio research、W4.16/W8 real backend 仍 gated。無全 repo pytest、無 tests/l5、無硬體操作、無 commit/push。


## 2026-12-09 — W4.15-A3.12.41 OwnerMutationGate Protocol v2 implementation acceptance

- **ACCEPTED（narrow Runtime/test slice）**：Protocol v2 現在以 caller-facing ContextManager signatures 宣告 hold/mandatory/deadline_exceeded；具體 Gate 新增 Condition-guarded mandatory admission/context counts，close() 僅在 holder、queues、intent map 與兩種 counts 全部 quiescent 時原子 DRAINING→CLOSED，否則 fail-closed 並維持 DRAINING。
- Duplicate joiners、capacity waiters、execute=False context receipt inspection 均被納入 shutdown lifetime；True executor 先釋放 exact ticket 再結束 context。既有容量、ordinary FIFO/mandatory priority、direct low-level compatibility 與 legacy aliases 保持。
- 明確測試集 **26 passed**（tests/test_owner_mutation.py、tests/test_composition_freshness.py）；三個指定 Python 檔 py_compile PASS；git diff --check PASS。確定性等待測試只使用 test-local Condition proxy/Events。
- 沒有 Graph/Frame/Compositor integration、assembly root、Native Probe、E0、hardware、numeric profile、package install、commit/push。Graph lifecycle receipts/capability integration 仍 NOT READY。完整 evidence：records/W4_15_A3_12_41_OWNER_MUTATION_GATE_V2_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md。
- 唯一 NEXT：W4.15-A3.12.42 獨立 Source/API Review 與 Graph Integration Boundary Reconciliation（docs-only/static）。


## 2026-12-09 — W4.15-A3.12.42 Gate v2 independent review / Graph integration boundary

- **ACCEPTED（documentation-only/static）**：A3.41 Gate v2 符合 A3.40；mandatory_admissions、mandatory_contexts、duplicate/capacity waiter lifetime 與 fail-closed close linearization 均通過獨立 source review。Legacy CompositionFreshness alias 保持同一實作。
- 精確複驗：Gate + Graph 四檔 pytest **43 passed**；指定四檔 py_compile PASS。沒有 broad pytest、stress、benchmark、hung callback、package install 或 E0 workload。
- Graph 整合仍 **NOT READY**：沒有 Gate injection、operation tokens/receipts、bounded per-instance ledger、canonical AppInstanceRef、close state machine 或 close_all barrier receipt；G-RACE-01 factory-cancellation close race、G-RACE-02 FAILED-state close/STOP race 仍在；factory metadata cleanup、BaseException settlement、rollback/resource handoff、callback termination 與 measured aggregate profile 也未解決。
- A3.38/ A3.37 歷史文件中「Gate Protocol v2 尚缺」的狀態已加 supersession note；不改寫當時的歷史證據。Graph lifecycle NOT READY 判定仍有效。
- 唯一 NEXT：W4.15-A3.12.43 disposable E0 target availability/no-op control-plane readiness review（docs-only/static）；不 provision、不 workload、不選數值 quota。完整證據：docs/OWNER_MUTATION_GATE_V2_GRAPH_INTEGRATION_READINESS_REVIEW.md。


## 2026-12-09 — W4.15-A3.12.43 E0 target availability / control-plane review

- **ACCEPTED（documentation-only/static discovery）**：目前沒有已驗證可用的 disposable E0 target。Repository worktree/tracked inventory 未找到 CI workflow、Docker/Compose、tox/nox/Makefile runner 或 E0 manifest；root pyproject 只有 package/pytest metadata。
- GitHub private repository catcatAI/Mainspace；對 exact local HEAD fb03eff92ea26ef9e9c89a9fc9dfa46a01c01009，push / pull_request workflow runs 均空、combined status 無 entries。這不代表 Actions disabled，也不能排除外部 CI。
- 開發主機為互動式 GNOME/Linux；檢查的 user cgroup ancestors CPU/memory 均 unlimited；僅 broad user slice 有 pids.max=36647。systemd-run、bwrap、unshare 存在，但沒有因此建立 isolation/teardown 證明；Docker/Podman/nerdctl/ctr 與常見 daemon sockets 不存在。
- No-op target lifecycle/teardown check **未執行**，因沒有 admitted target。沒有 VM/container/runner provisioning、package install、host/cgroup/network 修改、stress/hung callback、benchmark 或 numeric quota selection。
- E0 target **NOT READY**；Graph Runtime/measurement workload 持續 blocked。唯一 NEXT：A3.12.44 disposable E0 provisioning proposal + explicit authorization package（docs-only）；任何實際 provisioning/no-op execution 需另行明確批准。


## 2026-12-09 — W4.15-A3.12.44 disposable E0 target provisioning proposal

- **ACCEPTED（documentation-only proposal）**：比較 GitHub-hosted standard runner、AWS CodeBuild on-demand VPC build、AWS EC2 disposable VM 與 persistent self-hosted runner。
- 條件式首選：AWS EC2 Linux disposable VM in Taipei ap-east-2，外部 controller 建立、監控與終止；private subnet/no public IP/no ingress/no general internet route；source 由 controller 固定 SHA/hash 後送入 S3；target 僅有最小化 S3 endpoint path 和 workload role；controller credentials 不進 VM。未選 instance size 或 numeric quota。
- AWS ap-east-2 為 opt-in；EC2 types 與 SSM endpoint 有列示。CodeBuild endpoint list 沒列出 Taipei，故候選地點須在香港/新加坡並處理跨區資料位置；CodeBuild on-demand machines build 後由服務銷毀。GitHub hosted VM 是 ephemeral，但標準 runner 不滿足本案 network default-deny；larger runner 私有網路受 Team/Enterprise eligibility 限制。
- 沒有驗證 AWS account、permissions、quota、budget 或 GitHub plan；不推定可用。實際 provisioning 需 P0 read-only account/cost preflight、P1 infrastructure apply approval、P2 no-op teardown approval 分別通過。
- 沒有 region enablement、IAM/VPC/network 修改、資源建立、instance launch、source upload、no-op process、workload、stress、benchmark 或費用產生；沒有 Runtime/tests/build changes。
- 唯一 NEXT：A3.12.45 owner-supplied AWS account/quota/cost preflight + IaC review（read-only）；無帳戶證據則停下等 owner 決定，不自動換 provider。完整方案與官方來源：docs/DISPOSABLE_E0_TARGET_PROVISIONING_PROPOSAL_AND_AUTHORIZATION_PACKAGE.md。
