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
| W5.1 | U0 source freeze/module/call/data/lifecycle/resource/security audit | PARTIAL / CURRENT AI RESEARCH LINE（layered-memory source audit in progress；非全域 NEXT，見 §4） | 逐模組 ledger；未審查項標 UNREVIEWED；雙源雙容器記憶架構（IMC + EMC + DCCC）：plans/UNIFIED_AI_LAYERED_MEMORY_ARCHITECTURE.md §11；模型內記憶需求觸發器研究/計畫：plans/DSDC_INTERNAL_TRIGGER_RESEARCH_AND_PLAN.md（T0/T1/T2；尚未實作/驗證）；L3 能力測試規格：plans/DSDC_L3_CAPABILITY_TEST_SPEC.md（L3-A～L3-D 規格，未實作）；2026-12-14 補充盤點仍為 partial static，不代表 U0 完成 | R-GOV-001（必讀）；R-AI-001（必讀：U0 source audit；逐項除錯，不直接複製） |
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
| W7.10 | Local Runnable Software Demo Gate：Demo A 本機可運作系統 → Demo B AI 整合 → Demo C 公開展示候選；固定 trusted bundled apps、帳戶／Profile／PersonalAI、Workspace、checkpoint、Settings、授權式 AI、發布與回歸證據 | DEMO-FIRST REBASELINE; D0–D5 ACCEPTED; D6.0–D6.4 ACCEPTED bounded slices; D6.5.1/D6.5.2/D6.5.3 ACCEPTED bounded; Demo A ACCEPTED bounded 2026-12-09 (automated browser E2E + clean-restart continuity; killed-process runtime.lock limitation disclosed); D6.3/D6.6–D6.13/D6.15 + first real Google invocation ACCEPTED bounded 2026-12-09 (MD-faithful spatial shell: bottom rail, woven X/Y axes with depth semantics, Start Folder slot + handoff, conversation timeline, SystemTray, ContextDock; i18n toggle, installer launcher, completed Traditional + Native Resource Package dual paths with no placeholder UI); Demo B comparative arms blocked on IDE/VM environments; Demo C full localization/packaging open; no Demo B/C release accepted | 依 `docs/MAINSPACE_DEMO_RELEASE_DEFINITION.md`。A 不要求雲端、外部 AI、AWS E0 VM、W3.7 hostile-app isolation、完整 W3.8 legacy path projection、W2.16 power-loss durability、W6 translation/VM 或 W8 hardware；A 若排除 recovery，必須驗證 UI 與公開 route 均 fail-closed，不能只隱藏按鈕。B 必須通過 D6.3 真實 OS Vault round-trip、資料披露同意及授權呼叫；C 再要求 Browser E2E、安裝更新回退、可及性／在地化與 release audit。checkpoint 不等於 backup/power-loss guarantee；bundled apps 不等於一般 app 相容性；不等於 Alpha/Early OS | R-GOV-001（必讀）；R-APP-001（必讀）；R-UX-002/005/006（依 workspace/UI/input/accessibility 使用）；R-AI-002/003/004（B 工作流程比較）；R-HW-001 不屬 A/B 前置 |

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

**NEXT CANDIDATE = W7.10 Demo B comparative arms + Demo C remainders (BLOCKED on external IDE/VM environments; accessibility passes, installer update/rollback and the release audit still unscheduled).**

**2026-12-17 整理裁決（本節仍為唯一 NEXT 權威）：**

1. Demo B/C 這條 NEXT 維持 **BLOCKED**（缺 IDE client、未核准 VM、firefox/orca 未通過、installer update/rollback 與 release audit 未排程）。
2. 在 NEXT 被外部環境卡住期間，可續作的 AI 研究線是 **DSDC（W5.1）**；近期 5 個 commit 皆屬此線。W5.1 工作板上的「CURRENT AI NEXT」是研究線標籤，**不是**第二個全域 NEXT。
3. DSDC 線的立即步驟：R5 驗證器缺口已於 2026-12-17 修正（`state_fidelity`：`missing` 時 `compare` 必須為 null），先重跑 R5 readiness 檢查；**通過才**跑 48 次 pilot，不通過就繼續修。
4. 舊的 NEXT 字句一律保留為歷史紀錄；以本節最新裁決為準。

**2026-12-09 update (D6.16/D6.17):** Demo A was re-accepted bounded after the shell corrections. Placeholder UI is gone, all dynamic UI strings are localized EN/zh-Hant, the browser E2E has 34 steps (private-diagnostics denial, language round-trip of app panels, cross-app fault matrix) and the fixed release script `scripts/acceptance-demo-a.sh` passes (235 focused tests + E2E, exit 0). Demo B/C are still NOT accepted: no IDE client, no approved VM, no screen-reader/Firefox pass, no installer update/rollback, no release audit. Evidence: `records/W7_10_D6_17_DEMO_A_REACCEPTANCE_AND_LOCALIZATION_2026-12-09.md`. Done since the last NEXT: first real Google invocation verified (gemini-3.5-flash-lite, 1.57s), D6.8 proposal write-back accepted bounded, D6.9 localization/accessibility/installer, D6.10 spatial shell, and D6.11 default UI dual paths (Traditional Bootstrap serving plus a verified Native Resource Package with atomic candidate switch and traditional fallback; notice-only placeholder cards eliminated) — all ACCEPTED bounded with 178 selected tests and 28-step browser E2E passing. Comparative IDE/VM arms remain blocked (no IDE client installed, no approved VM) and Demo C full localization/packaging remain open. Demo A and D6.5.1–D6.12 remain ACCEPTED bounded (D6.12 completes the default package manifest/index/profiles/trust structure with required-entry verification and lazy optional entries; signed/dependency-resolved packages remain unsupported and fail closed). Do not claim Demo B/C completion or comparative superiority.

**2026-12-09 update (D6.21):** the local installer now has `install`, `update`, `rollback`, `uninstall` and `status` verbs with an install manifest, previous-launcher rollback, data-root preservation and unsafe-root refusal; `tests/test_install_demo_script.py` is in the fixed acceptance list and a real installed launcher started all three apps. Text Editor and File Manager now show localized error messages instead of raw OSError text. Full acceptance re-run: 246 passed, E2E_ALL_OK, crash recovery PASS. Installer/update is still not an OS package, signing, automatic update or dependency rollback, and Windows/macOS was not run, so Demo C remains unaccepted. Evidence: `records/W7_10_D6_21_INSTALLER_LIFECYCLE_AND_APP_ERRORS_2026-12-09.md`.

## 2026-12-09 — W7.10-D6.5.0 recovery and legacy import contract accepted

- **ACCEPTED — docs only.** Contract defines offline one-time recovery code, independently salted verifier, v1/v2 schema migration, atomic account update, current-password reauthentication for recovery enrollment, single-use reset, account-generation increment and session revocation. Recovery does not restore OS keyring/provider secrets.
- Legacy import is explicit copy-only to a unique profile-owned subtree; source workspace/checkpoints remain untouched, legacy checkpoints are not imported. Limits: 4096 total entries, 1024 per directory, depth 64, aggregate 64 MiB, per-file 1 MiB (aligned with current DemoWorkspace read/write limits). Staged publication, manifest verification, retry/uncertain-commit/cancel behavior are specified.
- No runtime changes. Next implementation must be D6.5.1 recovery source review + frozen allowlist; D6.5.2 legacy import follows separately. D6.5.3 browser E2E remains blocked pending supported approved automation.
- Evidence: docs/LOCAL_ACCOUNT_RECOVERY_AND_LEGACY_IMPORT_CONTRACT.md and records/W7_10_D6_5_0_RECOVERY_LEGACY_CONTRACT_REVIEW_2026-12-09.md.


## 2026-12-09 — W7.10-D6.5.1 recovery source review and implementation allowlist

- Confirmed account schema v1 exact-field validation and publish-first-only store; no recovery verifier or atomic update exists. AuthenticatedSession binds account generation; incrementing it invalidates old profile resolution. AuthSessionOwner.revoke_all clears all sessions.
- Recovery route ordering is frozen: prepare/verify recovery transaction, close active Host (checkpoint + teardown), then commit account update; Host cleanup failure prevents commit. After committed/uncertain update, clear all sessions and active owner/cookie state.
- Frozen exact runtime/UI/test allowlist is in records/W7_10_D6_5_1_IMPLEMENTATION_ALLOWLIST_2026-12-09.md. No legacy import or browser driver installation in this slice.


## 2026-12-09 — W7.10-D6.5.1 recovery implementation progress

- Implemented strict account v1/v2 owner, explicit v1-to-v2 migration on recovery enrollment, atomic expected-record replacement, one-time 256-bit recovery code, scrypt verifier, prepared single-use reset, account-generation rotation and stale-plan rejection.
- Implemented private status/enrollment and public bootstrap-CSRF reset routes; Host checkpoint/close precedes account commit. After successful teardown, failed/uncertain account publication revokes prior sessions and clears cookie/provider owner state.
- UI provides one-time code display and recovery reset; clears recovery code/password inputs on submit, when returning to login, when closing Settings and when locking the session. Stale-plan test asserts exact LocalIdentityConflictError.
- Latest exact selected regression: tests/test_local_identity.py + tests/test_demo_server.py — 50 passed in 8.91s; py_compile, extracted UI node --check, and git diff --check passed.
- Owner-level tests cover migration, enrollment, rotation, single use, identity preservation, stale plans and uncertain directory-fsync commit. New HTTP recovery route integration tests remain missing; D6.5.1 is NOT ACCEPTED.
- Evidence: records/W7_10_D6_5_1_RECOVERY_OWNER_IMPLEMENTATION_PROGRESS_2026-12-09.md.


## 2026-12-09 — W7.10 Demo release baseline defined

- Defined three separate release tracks in `docs/MAINSPACE_DEMO_RELEASE_DEFINITION.md`: Demo A Local Runnable System; Demo B AI-integrated System; Demo C Public Demonstration Candidate. This is scope/acceptance definition only, not a release acceptance.
- Demo A is local-first and does not require cloud, external AI, AWS E0, VM, hardware boot or kernel/driver integration. Its account/recovery boundary must be honest: D6.5.1 recovery is not accepted; excluding recovery from an A candidate requires both UI and public route to be demonstrably disabled/fail-closed, not merely hidden.
- Demo B requires D6.3 actual OS SecretStore write/read/delete acceptance, explicit data disclosure consent and user-authorized provider invocation. No plaintext or alternate fallback.
- Demo C adds browser E2E, installation/update/rollback, accessibility/localization and release audit.
- Recorded current gates for settings placeholders, checkpoint-vs-backup/durability, fixed bundled apps, same-UID isolation, resource governance and hardware integration. No runtime/tests changed; no release accepted.
- Sole global NEXT remains D6.5.1. The baseline creates no second NEXT; D6.5.2 remains gated. Evidence: `records/W7_10_DEMO_RELEASE_BASELINE_DEFINITION_2026-12-09.md`.
- Added a 22-row source-backed cross-cutting gap matrix with release track, canonical owner/source, evidence maturity, classification and closure condition. It distinguishes Demo A blockers from Demo B SecretStore/AI blockers and Demo C public-release requirements; no runtime/tests changed. Evidence: records/W7_10_DEMO_CROSS_CUTTING_RELEASE_GAP_MATRIX_2026-12-09.md.

- Supporting Demo A acceptance documentation prepared (not executed): docs/MAINSPACE_DEMO_A_ACCEPTANCE_RUNBOOK.md; evidence records/W7_10_DEMO_A_ACCEPTANCE_RUNBOOK_PREPARED_2026-12-09.md. The 22-row gap matrix RG-01 now links this runbook. This is not a second work package; the sole NEXT remains D6.5.1.


## 2026-12-09 — D6.5.1 follow-up source review: installation-wide process ownership gap

- Reviewed `runtime/local_identity.py`, `ui/server.py`, the D6 identity architecture and current recovery contract.
- Confirmed the HTTP adapter is single-threaded **per process**, and `LocalAccountOwner` / `_AtomicAccountStore` synchronization is also process-local (`threading.RLock`). The account update sequence performs read/expected-record comparison followed by `os.replace`; that comparison and replacement are not one cross-process compare-and-swap transaction.
- The server constructor does not acquire an installation-wide exclusive instance lock for `state_root`; the CLI accepts another loopback port. Therefore, two server processes can be started against the same state root even though each process is internally single-threaded.
- Consequence: each process owns a separate in-memory AuthSessionOwner/session map. A recovery reset in process A cannot revoke sessions held by process B. Concurrent prepared recovery resets from the same account revision can both pass their process-local expected-record check and publish sequentially; the later replacement may overwrite the earlier password reset while both processes retain independently valid session state. This defeats the intended installation-wide reset/session-revocation guarantee under multi-process use.
- Classification: **confirmed source-level concurrency/ownership gap; deployment precondition currently implicit**, not an HTTP test failure and not proof that the normal single-process Demo flow is currently exploitable.
- Required closure decision before D6.5.1 acceptance: either (a) enforce and test one exclusive server process per installation/state root with a safe cross-platform lock and stale-lock recovery policy, or (b) design genuinely cross-process account CAS plus installation-wide session revocation. Do not add a Linux-only lock and claim cross-platform support. This needs a narrowly revised implementation/acceptance decision and corresponding concurrency/failure tests.
- No runtime changes were made in this review. The frozen D6.5.1 allowlist remains unchanged pending that decision. Existing HTTP recovery route/failure-injection tests are still missing; D6.5.1 remains NOT ACCEPTED and D6.5.2 remains gated.
- No browser E2E, SecretStore/provider operation, external API call, package/system/cloud/hardware/VM/kernel/driver work, commit or push.


## 2026-12-09 — D6.5.1 installation-wide instance ownership decision

- Selected the minimal product-aligned cut: one exclusive Demo Server owner per canonical state root, using POSIX `fcntl.flock` / Windows `msvcrt.locking` plus an in-process canonical-path guard. No PID stale-lock heuristic, lock-file unlink, third-party dependency, database or cross-host lock service.
- Lock lifecycle: acquire before listener bind/state use; rollback on constructor failure; release only after listener close, successful Host teardown and session revocation. Cleanup failure retains lock until process exit. Local filesystems only; hostile same-UID processes and network filesystems are outside this guarantee.
- Design: `docs/D6_5_1_INSTALLATION_INSTANCE_LOCK_DECISION.md`; source review: `records/W7_10_D6_5_1_INSTANCE_LOCK_SOURCE_REVIEW_2026-12-09.md`. Additive D6.5.1 allowlist revision permits only `ui/server.py`, `tests/test_demo_server.py` and associated evidence/docs.
- Implementation and Windows/macOS verification remain pending. Existing recovery HTTP/failure-injection tests also remain missing. Sole NEXT remains D6.5.1; D6.5.2 stays gated.


- D6.5.1 instance-lock follow-up: static review found current `DemoHTTPServer.__init__` uses `Path.absolute()` and constructs account/session/profile owners before HTTPServer bind. Added design Section 9 requiring canonical non-strict resolution (including existing parent symlink/junction aliases), registry + OS lock before any identity owner/state use, descriptor-level regular-file validation, persistent open descriptor, and rollback tests for each constructor stage. Documentation only; runtime/tests unchanged; no test evidence. D6.5.1 remains NOT ACCEPTED.


## 2026-12-09 — W7.10-D6.5.1 recovery HTTP + instance lock accepted (bounded)

- Implemented the exclusive instance lock and shutdown coordinator in `ui/server.py` per `docs/D6_5_1_INSTALLATION_INSTANCE_LOCK_DECISION.md` sections 8-10; converted production `main()` and all demo-server test fixtures/teardowns to the single coordinator; direct `server_close()` now closes only the listener.
- Executed the full recovery HTTP matrix and lock matrix in `tests/test_demo_server.py`. Exact selected evidence: `tests/test_local_identity.py + tests/test_demo_server.py + tests/test_supervisor_compat.py` — **83 passed in 14.74s**; designated `py_compile` and `git diff --check` passed. Real-CLI loopback smoke (real Host): shutdown accepted, exit 0, same-root restart preserved the account with locked routes returning 401.
- **ACCEPTED bounded to Linux verification.** Windows/macOS lock branches are implemented but unexecuted; do not claim cross-platform verification. Browser E2E remains D6.5.3; D6.3 live-vault remains a Demo B blocker. Evidence: `records/W7_10_D6_5_1_RECOVERY_HTTP_AND_INSTANCE_LOCK_ACCEPTANCE_2026-12-09.md`.
- Sole global NEXT is now D6.5.2 (source review + frozen allowlist first). No legacy import, browser automation, SecretStore/provider operation, external call, hardware/VM/kernel work, commit or push in this slice.


## 2026-12-09 — W7.10-D6.5.2 legacy import + D6.5.3 browser E2E + Demo A accepted (bounded)

- D6.5.2: implemented `LegacyWorkspaceImportOwner` (`runtime/legacy_workspace_import.py`) with bounded no-follow preview/copy, canonical manifest + source-identity revalidation, staged publication through the profile DemoWorkspace API, idempotent/uncertain-commit reconciliation and cancel semantics; private preview/import/cancel routes and a Settings UI card. Source workspace and legacy checkpoints are never modified; checkpoints are never imported. 26 owner tests + HTTP/UI tests pass.
- D6.5.3: executed automated headless-Chromium E2E (`tests/demo_browser_e2e.py`, Playwright 1.65.3 from a /tmp pip --target install, Chromium 159) covering first-run/register/login/reload contract, calculator, editor, file manager rename, checkpoint, settings truthfulness, recovery enroll/reset UI, logout lock, clean shutdown/restart continuity, and the seeded legacy-import UI flow (20 steps, E2E_ALL_OK).
- Demo A: ACCEPTED bounded on that evidence (Linux, automated browser E2E + selected HTTP/unit suites; 113 selected tests passed). Disclosed limitation: a SIGTERM/SIGKILL-killed server leaves the pre-existing runtime.lock existence lock held, so restart fails closed until manual removal after confirming no process runs; clean UI/SIGINT shutdown restarts correctly (verified). Stale-lock reclamation remains the previously recorded not-race-free-accepted item.
- Sole NEXT is now the Demo B prerequisite gate (D6.3 live-vault approval + consent/provider slices), BLOCKED pending explicit user approval/credential handling. No commit/push.


## 2026-12-09 — D6.3 live OS Vault round-trip accepted; Demo B fake-first slices next

- Live round-trip executed under explicit user approval against the explicit freedesktop Secret Service backend using the shipped `SecretStore`: unique temporary ref absent → put → read-back match → delete → absence verified. No secret value was printed/logged; no existing vault item was touched; system Python unchanged (packages only from the existing /tmp target).
- The user chose no external provider call for now; any future credential must be entered by the user through the local UI. Settings credential mutation therefore remains disabled until the credential-save/consent slice.
- Sole NEXT is the Demo B prerequisite slice (source review + frozen allowlist first): credential-save enablement decision, consent receipt owner, and fake-first provider-invocation interface. No external call, commit or push in this step.


## 2026-12-09 — W7.10-D6.6 Demo B prerequisites accepted (bounded, fake-first)

- Credential save/delete in Settings is now enabled only when the server reports the live-round-trip-verified backend (freedesktop Secret Service); other platforms stay disabled/unverified. No fallback added.
- Durable consent receipts (provider/purpose/scopes/expiry/revocation, injected clock, strict bounded metadata) gate a new provider invocation interface; the default transport fails closed and no external call exists in this build. Fake-transport invocation with workspace context, revoke/denial, cancel/timeout and sanitized errors are tested at owner, HTTP and browser levels (148 selected tests passed; E2E 23 steps E2E_ALL_OK).
- Sole NEXT is the Demo B real-invocation slice, BLOCKED pending a user-entered credential and explicit authorization. Evidence: `records/W7_10_D6_6_DEMO_B_PREREQUISITE_ACCEPTANCE_2026-12-09.md`.


## 2026-12-09 — W7.10-D6.7 live provider transport accepted (bounded, stub-verified)

- Implemented `LiveProviderTransport` for openai/anthropic/google over stdlib urllib with HTTPS-only defaults (loopback HTTP only for stubs), auth headers only, no redirects, bounded reads, cancel/deadline handling and status-only sanitized errors; server now defaults to it behind the existing consent+credential gates.
- Verified solely against a loopback stub (12 transport tests + 1 HTTP chain test); 161 selected tests passed and browser E2E still passes (23 steps). No real external call was made and live model/endpoint compatibility is explicitly unverified.
- Sole NEXT is the first real invocation, BLOCKED on a user-entered credential (local UI only) and explicit authorization. Evidence: `records/W7_10_D6_7_LIVE_TRANSPORT_ACCEPTANCE_2026-12-09.md`.


## 2026-12-09 — First real invocation verified; D6.8 write-back accepted; comparative/audit recorded

- First authorized real Google call succeeded through the shipped consent+credential+live-transport chain (gemini-3.5-flash-lite after replacing the shut-down gemini-1.5-flash default; 1.57s, owner-level execution recorded in `records/W7_10_D6_7_FIRST_REAL_CALL_2026-12-09.md`).
- D6.8 write-back: single-use expiring invocation proposals, consent re-authorized at write time, writes only through the profile DemoWorkspace with checkpointing (`records/W7_10_D6_8_WRITE_BACK_ACCEPTANCE_2026-12-09.md`).
- Comparative validation protocol recorded with the native arm measured (`records/W7_10_DEMO_B_COMPARATIVE_VALIDATION_2026-12-09.md`); IDE-AI and external-AI+VM arms BLOCKED on environments/approvals — Demo B comparative gate NOT PASSED, no superiority claim.
- Bounded Demo C release audit executed (`records/W7_10_DEMO_C_RELEASE_AUDIT_2026-12-09.md`): licenses inventoried, secret scans clean (tree + 251-commit history), local-path mentions in 8 files flagged for publication scrubbing, automated a11y subset passes (one unlabeled control fixed); localization and installer remain NOT IMPLEMENTED.


## 2026-12-09 — D6.9 UI completion + D6.10 spatial shell accepted (bounded)

- Localization: zh-Hant/English toggle (static chrome fully translated via collision-free dictionary walker; main dynamic flows via `t()` fragments; editor/file-manager internal messages remain zh-Hant in English mode — documented limitation). Accessibility: skip link, single-h1, focus-visible, reduced-motion, plus the earlier editor aria-label fix.
- Installer: `scripts/install-demo.sh` (prefix target install, no venv requirement) smoke-verified end-to-end (install → launcher bootstrap 200 → clean SIGINT exit).
- Spatial shell: SystemRail + WorkspaceCanvas AppCapsules (drag/keyboard/minimize/refocus, layout persisted as non-sensitive localStorage), Start Folder, conversation dock on the gated invoke route, settings as overlay — all existing IDs/handlers preserved and browser-verified (23 E2E steps).
- A settings-close bug clearing the consent purpose used by the conversation sender was found by E2E and fixed (purpose persisted in page memory on grant).
- Evidence: `records/W7_10_D6_9_UI_COMPLETION_ACCEPTANCE_2026-12-09.md`, `records/W7_10_D6_10_SPATIAL_SHELL_ACCEPTANCE_2026-12-09.md`.


## 2026-12-09 — D6.11 default UI dual paths accepted (Traditional + Native Resource Package)

- Implemented the Native Resource Package builder/resolver (`runtime/ui_resource_package.py`) with pinned PackageRef, strict manifest, compatibility and integrity verification; shipped the generated default package in `ui-package/` and wired atomic candidate selection with Traditional fallback (never a half-switched mix).
- Eliminated all placeholder UI: notice-only settings cards removed or replaced with live consent summary and real appearance/language controls; `尚未實作` no longer appears in the shipped page.
- Verified both paths: pytest constructions exercise Traditional serving; explicit package tests prove packaged serving, tamper fallback and incompatibility fallback; browser E2E (28 steps) runs via `main()` defaults and therefore exercises the packaged path; the user's live server was restarted onto the packaged path and its served bytes verified equal to the packaged asset (modulo CSP nonce). 178 selected tests passed.
- Evidence: `records/W7_10_D6_11_DEFAULT_UI_PATHS_ACCEPTANCE_2026-12-09.md`. Sole NEXT remains the blocked comparative/Demo-C remainder.


## 2026-12-09 — D6.12 default UI package spec completion accepted (bounded)

- Gap audit against W4.19 §7.1–7.4 found the D6.11 package was a single-entry skeleton; D6.12 completes the manifest structure: entry tags/required flags, required+optional dependency declarations, conflict list, explicit trust status, named profiles with parameter validation, and a second real `theme` entry extracted from the shipped CSS. Resolver verifies every required entry and lazily verifies optional entries only when pinned; required dependencies/conflicts/signatures fail closed as unsupported.
- Default package rebuilt under the completed schema and re-verified (reference `org.mainspace.default-ui@1.0.0` with new manifest digest; document asset byte-identical to `ui/index.html`). Live server restarted onto it; served bytes verified equal modulo CSP nonce.
- Evidence: 181 selected tests passed, E2E 28 steps OK. Record: `records/W7_10_D6_12_UI_PACKAGE_SPEC_COMPLETION_ACCEPTANCE_2026-12-09.md`. Sole NEXT remains the blocked comparative/Demo-C remainder.


## 2026-12-09 — D6.13 visual system completion accepted (bounded)

- Gap audit against W4.19 §7.1–7.4 found the D6.12 package was a skeleton (single-entry, no tags/required, no profiles/parameters, passive theme snapshot, no icons/pointers entries, hardcoded CSS palette). D6.13 completes it: token-driven CSS with working Light/High-Contrast/Compact profiles, a real SVG icon set and pointer map used by the page, component-state/decoration styling, completed manifest schema (tags/required, dependency structure, trust, parameter definitions, four validated profiles), and required-entry verification with lazy optional entries.
- Consistency is test-enforced: theme tokens must match the shipped CSS variable blocks, no hex literals remain outside variable definitions, and packaged assets are extracted from the document itself. 182 selected tests passed; browser E2E 29 steps OK (profile switch verified by computed style). Signed/dependency-resolved packages and per-component overrides remain declared-unsupported future slices.
- Evidence: `records/W7_10_D6_13_VISUAL_SYSTEM_ACCEPTANCE_2026-12-09.md`. Sole NEXT remains the blocked comparative/Demo-C remainder.


## 2026-12-09 — D6.15 spatial canvas MD-faithful redraw accepted (bounded)

- User audit found the D6.14 shell was a sketch-only interpretation (left rail, centered start modal, no tray/context dock/handoff, wheel always routed to the nearer axis). D6.15 corrects it against `MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md`: bottom SystemRail with raised Start tab, woven X/Y axis canvas with branch depth semantics and neutral center, lattice-anchored capsules/nodes, Start Folder slot with parallel tab, folder→conversation pending-attachment handoff (drag + keyboard equivalents), fade-masked timeline with semantic entries, separate SystemTray, ContextDock, and overlay focus restoration.
- Verified by browser E2E (32 steps incl. neutral-center wheel no-op, axis transform on branch wheel, tray focus restore, folder handoff pending chip with source intact, context dock actions) and 182 selected tests. D6.14's sketch-only shell is superseded, not accepted.
- Evidence: `records/W7_10_D6_15_SPATIAL_CANVAS_MD_REDRAW_ACCEPTANCE_2026-12-09.md`. Sole NEXT remains the blocked comparative/Demo-C remainder.


## 2026-12-14 — W5.1 DSDC 觸發缺口研究計畫登錄

- 新增 plans/DSDC_INTERNAL_TRIGGER_RESEARCH_AND_PLAN.md，將「模型推理期間如何提出記憶需求」列為雙容器架構的獨立研究問題。
- 區分 T0 外部流程觸發、T1 模型介面觸發、T2 模型運算內觸發；不把外部分類器或現有 mem_gate 誤稱為模型內語意觸發。
- 定義 DCCC admission、可取消交接點、雙容器操作方向、任務/觸發指標、消融、穩定性風險與 T0–T4 階段計畫。
- 架構主文件新增 §12，W5.1 登錄研究文件。這是研究規格，不是實作或驗收；W5.1 U0 source audit 仍為 PARTIAL / CURRENT AI NEXT。
- 未修改 Unified-AI-Project、RMT 程式碼或 P5-F 預註冊；未執行 P5-F；未 commit/push。

## 2026-12-14 — W5.1 DSDC L3 能力測試規格登錄

- 新增 plans/DSDC_L3_CAPABILITY_TEST_SPEC.md：五類記憶需求（參數／狀態／經歷／承諾／決策）、「記憶需求 ≠ 外部搜尋需求」正交維度、案例 schema 與條件（stable／absent／conflicting／corrupted／distractor／irrelevant）。
- 定義五項分開計分的能力（需求辨識、需求分類、來源選擇、信心校準、操作判斷）＋整體完成率，以及必要指標（不必要請求率、漏觸發率、IMC／EMC 選擇、錯誤記憶辨識、成本）。
- 定義四臂對照（無記憶／單容器／雙容器無協調／完整 DSDC）與固定條件（同一記憶內容、同一 token 預算）。
- 定義自動評估與誤報檢查（程式判定優先、AI 互驗只做語義、六類誤報檢查）。
- 這是研究規格，不是實作或驗收；未訓練模型、未接入真實記憶容器；T1 介面原型尚未開始；INKER 全文缺口保留。


## 2026-12-14 — W5.1 DSDC L3-A 題庫初版與 L3-C 模擬器

- L3-A：新增確定性題庫生成器與 300 筆 JSONL（5 類 × 6 條件 × 10 變體）；全部標記 `review.status=pending`，人工審查與 gold 驗證未完成。
- L3-A schema 補充：外部 `SEARCH` 與記憶操作分離；N=10 的 gold 答對率與答案一致率分開記錄，避免穩定錯答被當作掌握。
- L3-C：新增 model-free A/B/C/D 模擬容器與 DCCC admission runner；tokenizer 由實驗注入，僅固定 token 上限，不把實際消耗量強制視為相同。
- 驗證：`py_compile` 通過；`tests/test_dsdc_simulation.py`、`tests/test_unified_ai_trigger_contracts.py`、`tests/test_unified_ai_contracts.py` 共 40 passed；`git diff --check` 通過。flake8 未安裝，未宣稱 lint 通過。
- 限制：模擬器未接真實記憶、未接模型、未測 tokenizer/模型行為；題庫未人工檢查；T1 未開始；P5-F 未執行；未 commit/push。


## 2026-12-14 — W5.1 DSDC L3-A 模板審查與題庫修訂

- 對 46 組模板／460 筆資料進行 AI 靜態審查，發現並修正 PARAM 記憶標籤混用、外部搜尋與記憶操作共欄、變體只替換主體名稱、must_not 過度泛化、衝突版本檢查不足等問題。
- PARAM 改用 prompt_conditions.labels；記憶案例保留 conditions.labels。外部世界搜尋獨立於 IMC/EMC 記憶操作，並以 gold.external_operation、external_search_query、合成證據與 gold.external_answer 表達。
- 四個正交格均有案例；absent 與 memory_empty 分開，含空容器與有其他無關記憶兩種 absent 情境。
- 十個變體改為不同事實／證據；must_not 依實際條件產生；同 key 衝突要求不同版本與不同值。
- 新增 plans/DSDC_L3_TEMPLATE_REVIEW_2026-12-14.md 與 scripts/dsdc/apply_l3_review_record.py。460 筆標記 ai_status=pass、usability=pilot_only；review.status=pending，不冒稱人類簽核。
- 驗證：460 筆／46 組，每組 10 筆；所有序列化案例通過 validate_case()；L3 cases、metrics、simulation、trigger contracts、Unified AI contracts 相關測試 67 passed；全套測試 2802 passed、1 failed（L5 namespace uid/gid map setup failed，與本輪無關）；git diff --check 通過。
- 限制：外部證據是合成 fixture；同組案例共享任務結構，不可視為 460 個獨立任務家族；沒有模型訓練、真實記憶容器、T1 或 L3-D 執行；未 commit/push。
