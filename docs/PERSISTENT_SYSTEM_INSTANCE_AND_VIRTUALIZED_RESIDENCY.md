# Persistent System Instance & Virtualized Residency

**Status:** ARCHITECTURE PROPOSAL — UNSCHEDULED; no Runtime implementation authorized  
**Date:** 2026-12-08  
**Scope:** Logical system-instance continuity, virtualized memory residency, durable state and recovery.  
**Authority:** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md remains the sole global execution-order authority. This proposal does not change the current NEXT.

## 1. 核心構想

Mainspace 不應把「系統存在」等同於「所有系統資料都必須實際鎖在 RAM」。

本提案將兩件事分離：

- **邏輯存在（logical existence）：** 系統實例具有穩定身份、版本、物件／服務關係、資源命名空間、權限與可恢復狀態。
- **物理駐留（physical residency）：** 頁面、程式碼、資源或工作集目前位於 RAM、壓縮記憶體、交換空間或持久化儲存，亦可能在需要時重新載入或重建。

系統實例在邏輯上持續存在；其執行載體與資料頁面由記憶體及儲存管理依需求安排。RAM 是執行期間的主要工作載體，不是系統身份或全部狀態的唯一真相來源。

**簡要定義：Persistent System Instance + Virtualized Residency（持續存在的邏輯系統實例＋虛擬化駐留）。**

這是架構提案，不是已實作能力，也不表示一般斷電後 RAM 內容仍可保留。

## 2. 與虛擬記憶體的關係及差異

虛擬記憶體提供穩定的邏輯位址空間，讓執行中的程式不必直接管理每個頁面的實際物理位置。頁面可駐留於 RAM，也可在適當條件下由交換空間或其他 backing store 提供；檔案映射與 page cache 是相關但不同的機制。

Mainspace 借用「邏輯身份與物理駐留位置分離」的原則，將它提升到系統資源與狀態生命週期層級，但不能混淆：

| 概念 | 解決的問題 | 不代表 |
|---|---|---|
| Virtual memory / page mapping | 位址空間與頁面駐留管理 | 整個 OS 的邏輯狀態已持久化 |
| Swap / pagefile | 部分匿名記憶體頁面的換出與換入 | 可安全保存任意執行緒、鎖或裝置狀態 |
| File-backed mapping / page cache | 以檔案內容提供頁面與快取 | 檔案內容等於目前執行實例的完整狀態 |
| Checkpoint / durable journal | 保存可驗證、可恢復的邏輯狀態 | RAM 位址、指標與硬體上下文可原樣重播 |
| Suspend / hibernation | 平台支援下的睡眠或休眠恢復 | 一般軟體 checkpoint 自動具有相同硬體恢復能力 |

本提案不是重新發明虛擬記憶體，也不是把 swap 當成系統快照。它要定義的是：哪些 Mainspace 物件在邏輯上仍存在、誰擁有其真相、如何選擇駐留位置，以及被回收或重啟後如何恢復。

## 3. 目標與非目標

### 3.1 目標

1. 系統核心、服務、應用、AI context 與工作狀態不因暫時離開 RAM 而失去邏輯身份。
2. 將駐留、換出、重載、重建、固定與回收變成有 owner、權限、預算及可追溯原因的生命週期決策。
3. 將持久化狀態與執行期瞬態分離，支援一致性檢查點、日誌恢復與版本遷移。
4. 在記憶體壓力下優先保住 OS 核心與恢復能力，再保護 Presentation continuity，最後才是一般應用與背景工作。
5. 讓應用、服務、Personal AI 與工作上下文可恢復，而不必把整個 RAM 映像當成唯一保存形式。
6. 以可測量實驗比較傳統按需載入與 Mainspace 常駐／恢復策略，不預先宣稱效能優勢。

### 3.2 非目標

- 不把所有 RAM 永久 pin 住；不允許無上限的不可回收常駐。
- 不以 swap 或 pagefile 取代 CAS、Storage Fabric、正式資料庫或 canonical owner。
- 不把任意程序記憶體映像、核心指標、鎖、執行緒堆疊、DMA buffer、裝置 handle 或硬體上下文當成可攜式 durable state。
- 不宣稱一般斷電時可以靠軟體把 RAM 自動寫入磁碟；普通 RAM 斷電即失去內容。UPS、平台 hold-up、NVDIMM 等斷電保護硬體必須另立研究與核准工作。
- 不授權實體磁碟、swap、kernel、VM、硬體或 driver 操作。
- 不改變目前 W4.15-A3.12.4 的全域 NEXT，也不授權 Runtime 或測試變更。

## 4. 系統狀態分層

持續存在的系統實例不是單一巨大記憶體區塊。至少分開管理：

| 狀態類別 | 典型內容 | 保存／恢復方式 |
|---|---|---|
| Immutable artifacts | 核心映像、應用版本、資源包、模型／字型／UI 資產 | 版本化 manifest + CAS/content hash；按需載入與驗證 |
| Durable logical state | 系統設定、服務設定、物件關係、已提交工作資料、授權與版本指標 | canonical owner + schema/version + journal/checkpoint |
| Resumable work state | 工作進度、任務佇列、AI context references、未完成但可恢復的操作 | 各自 owner 的版本化 snapshot、provenance 與恢復協定 |
| Volatile runtime state | 執行緒、stack、鎖、暫存指標、排程器內部狀態 | 不直接持久化；重啟時重建 |
| Reconstructable cache | page cache、解碼資產、索引快取、預取頁面 | 可丟棄；依來源版本與 hash 重建 |
| External device state | GPU/audio/input/儲存控制器與裝置狀態 | 由各 device/backend lifecycle 重新初始化 |

系統實例的身份與 canonical logical state 必須能跨執行期重建；並不要求每一個執行期位元組都被保存。

## 5. 駐留層級與回收政策

以下是候選分類，不是已凍結的記憶體 pool schema。必須與既有 W2.17 Memory Manager 的六個 memory pools、reserve/commit、overcommit、reclaim ladder、zram/swap projection 及 W2.18 Resource Fabric integration 對齊，不能另造一套記憶體管理權威。

| 候選層級 | 意義 | 管理原則 |
|---|---|---|
| L0 — Bootstrap / recovery minimum | 最小啟動、記憶體管理與恢復所需基礎 | 獨立保留預算；不得依賴尚未載入的完整系統服務 |
| L1 — Critical resident working set | 核心與 OS-critical 控制路徑 | 有界、明確 owner、受保護；只能由受控策略撤銷 |
| L2 — Service / interactive working set | 互動服務、目前工作集、Presentation continuity | 按優先級、延遲與工作狀態調整駐留 |
| L3 — Reclaimable cache / prefetch | 快取、預取、可重算資料 | 壓力時優先回收；不可作為唯一資料副本 |
| L4 — Non-resident backing | 未駐留頁面、CAS 資產與持久化狀態 | 按需載入、校驗版本與完整性；保留 durable owner |

### 5.1 Pin 不是永久豁免

每個 pin 必須綁定 owner、用途、權限、容量預算、到期／撤銷條件及可觀測原因。禁止「系統重要」成為無上限 pin 的藉口。不可回收集合必須有硬上限；無法取得預算時，操作應拒絕、降級或延後，而不是靜默超額承諾。

### 5.2 回收階梯

候選順序如下，最終順序須由 W2.17/W2.18 與 OS resource priority 合併驗證：

1. 丟棄可重建快取與預取資料。
2. 停止低優先級預取、索引與背景工作。
3. 解除已無 lease 的資產／頁面駐留。
4. 對可換出的工作集做受控換出；先檢查延遲、加密、完整性與 backing capacity。
5. 暫停或節流可恢復的低優先級工作。
6. 在明確政策下終止可重建的非關鍵工作，保留其最後一致的 durable checkpoint。
7. 若 L0/L1 或恢復保留預算仍不足，進入明確的 critical pressure / fail-safe 路徑；不得破壞 canonical state 或任意釋放關鍵資源。

OS criticality 與 Presentation continuity 的既有優先級不可被快取命中率或一般應用效能分數覆蓋。

## 6. 所有權與依賴方向

本提案不建立一個包辦所有狀態的「System Memory Object」。不同領域仍由其 canonical owner 管理真相：

- **System / Boot authority：** 系統實例身份、版本、必要恢復根與啟動信任鏈。
- **Memory Manager / Resource Manager：** 頁面／pool 駐留、reserve/commit、壓力、回收與容量帳；不擁有應用或 AI 的語意資料。
- **Storage / CAS authority：** durable object、內容完整性、root generation、pin/lease 與 GC；不決定服務的邏輯身份。
- **Graph Registry / Application Supervisor：** 應用版本、AppInstance lifecycle、執行能力與恢復入口；不直接管理實體頁面。
- **各服務 canonical owner：** 自己的 durable state schema、checkpoint 與恢復語意。
- **PersonalContextAuthority：** 在 exact PersonalPairRef 下管理 canonical AI context；模型 execution 與暫時 agent 不擁有個人記憶真相。
- **Composition root / recovery coordinator：** 只負責依序組裝與協調，不反向成為各領域資料的第二個 owner。

依賴方向應保持單向：

    Boot / Recovery minimum
             |
             v
    System identity + trusted root
             |
             +----> Storage / CAS authority
             |              |
             |              v
             |       Durable objects / checkpoints
             |
             +----> Memory / Resource Manager
             |              |
             |              v
             |       Residency decisions / leases
             |
             +----> Service / App / AI canonical owners
                            |
                            v
                  Versioned logical state

Memory Manager 可要求 owner 依 lease／policy 釋放或降低駐留，但不得直接改寫 owner 的邏輯資料。Storage authority 保存 owner 提交的版本化資料，但不得自行推斷應用或 AI 的語意狀態。

## 7. 循環依賴的根因與最小切割

必須防止以下啟動循環：

- Memory Manager 需要完整 Storage Service 才能取得 backing page；
- Storage Service 又需要 Memory Manager 才能載入自身程式碼與 metadata；
- Recovery Coordinator 需要完整應用／服務才能恢復；
- 完整應用／服務卻必須先由 Recovery Coordinator 恢復。

共同根因是「啟動基礎設施依賴自己」。不得逐個加入 bootstrap callback、第二套 cache 或額外 Gate。

候選最小切割：

1. 定義極小、可獨立啟動的 bootstrap memory primitives 與固定恢復工作集。
2. 由可信 boot root 提供最小 storage read／manifest verification 能力；不得依賴完整 Storage Fabric。
3. 先載入 Memory Manager 與必要的儲存讀取路徑，再逐層啟動一般服務。
4. 一般服務只能依賴已建立的中立契約與 authority；底層 bootstrap 不得反向 import 或呼叫一般服務。
5. Recovery coordinator 只編排依賴 DAG；每個 owner 恢復自己的狀態，不把所有狀態複製到 coordinator。

實作前必須按 docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md 重畫 import/module、call/control、data/identity/revision、lifecycle、resource/lease/lock、security/authority 六維依賴圖，找出最小 cycle core，並以測試證明啟動、失敗與關閉路徑無閉環。

## 8. 持久化、Checkpoint 與恢復

### 8.1 只保存可恢復的邏輯狀態

Checkpoint 應保存 schema-versioned logical state、owner identity、revision、source provenance、完整性 hash、依賴版本與資源引用。不得直接保存並依賴：

- RAM 虛擬／實體位址或裸指標；
- mutex、condition variable、鎖持有狀態；
- 任意執行緒 stack、暫存暫存器與排程器內部指標；
- 未完成 DMA、GPU command buffer 或裝置 queue；
- 未經 device/backend 契約確認可恢復的 file descriptor、device handle 或硬體上下文。

這些執行期物件必須在恢復時由各自 owner 重新建立。

### 8.2 Checkpoint 與 journal

候選提交流程：

1. 固定 checkpoint 所涵蓋的 owner revision vector 與 schema versions。
2. 各 owner 產生有界、不可變的 checkpoint payload／reference。
3. 寫入 temporary generation，驗證長度、hash、owner、schema 與依賴。
4. 確保資料與必要 journal 已達到所選 backend 的 durability contract。
5. 原子發布新的 root/checkpoint generation。
6. 保留上一個已驗證 generation，直到新 generation 完成恢復驗證與保留期。
7. 啟動時先驗證 root、journal、generation 與所有必要依賴，再按 DAG 恢復；不完整或未知狀態 fail closed，回退到上一個已驗證 generation。

「原子發布」與「真正 durable」必須由 W1.11-G2、W2 Storage backend 的正式契約定義；純記憶體模型或單檔 rename 不得被宣稱為跨程序／斷電 durability。

### 8.3 寫入頻率與成本

週期性 checkpoint、事件日誌與乾淨關機 snapshot 是不同工具。頻率需依資料重要性、重建成本、寫入量、儲存耐久度、恢復時間目標與一致性成本決定。快取不必 checkpoint；不可替代的使用者資料不能只依賴偶爾 snapshot。

### 8.4 斷電邊界

普通 DRAM 在失去供電後內容會消失。若未來要求斷電瞬間保存 RAM，必須證明硬體具備足夠 hold-up energy／UPS／非揮發性記憶體與寫入完成保證，並納入專用設備、控制器、韌體、資料原子性與故障注入研究。否則正確承諾只能是「恢復到最後已完成 durable commit 的狀態」，不能承諾零資料損失或保存斷電瞬間所有記憶體內容。

## 8.5 週期性系統自動存儲（正式需求，尚未實作）

Mainspace 必須提供系統級週期性 checkpoint。這是保存系統邏輯狀態，不是 swap/pagefile，也不是無差別 RAM dump。完整產品政策見 docs/SYSTEM_AUTOSAVE_AND_CHECKPOINT_POLICY.md。

- 一般模式預設自動保存開啟，預設週期 **30 分鐘**；使用者可在 **10–60 分鐘**範圍內調整。
- 專家模式可設定一般範圍以外的週期與進階策略，但只能在已驗證平台上下限、I/O、容量、耐久度與恢復預算內。
- 定時 checkpoint 只保存 canonical owner 提供的版本化邏輯狀態；不保存任意 RAM 位址、鎖、stack、暫存器或裝置上下文。
- 重要使用者資料與關鍵系統狀態依 durable commit 契約立即保存，不等待定時器；週期 checkpoint 用於一致性恢復點與縮短 journal replay。
- 乾淨關機、重啟、更新前建立一致恢復點。失敗時保留上一個有效 generation，不更新「最後成功保存」時間。
- W1.11-G2 與 W2.16 未完成前，不得宣稱可靠硬碟自動保存或斷電恢復。

## 9. 啟動、執行、關閉與恢復生命週期

| 階段 | 行為 | 必須維持的條件 |
|---|---|---|
| Cold boot | 從可信 boot root 載入最小 bootstrap 與 system identity | 不依賴完整 Memory／Storage Service 自我載入 |
| Restore | 驗證 checkpoint/journal，依依賴 DAG 恢復各 owner | 版本、身份、權限與完整性驗證通過 |
| Resident operation | 系統服務持續運作，頁面按工作集管理 | 所有駐留與 lease 有界、可追蹤 |
| Pressure / reclaim | 回收 cache、換出可回收頁面、節流低優先工作 | 不破壞 canonical state；OS critical 優先 |
| Checkpoint | 對 owner revision 建立一致的 durable generation | 只發布完整驗證的 generation |
| Clean shutdown | 停止新工作、排空必要 lease、提交最後 snapshot | 失敗時保留上一個有效 checkpoint |
| Crash / power loss recovery | 依 durable journal/root 回復到已提交狀態 | 不假設 volatile state 尚存；明確揭露恢復缺口 |

「常駐」指系統實例與服務生命週期連續，不表示關機後程序仍在執行，也不表示 suspend、hibernate 與 cold boot 是同一種恢復模式。

## 10. 與既有 Mainspace 工作的整合位置

| 既有工作 | 本提案的關係 | 不可重複建立的責任 |
|---|---|---|
| W2.17 Memory Manager software contracts | 駐留層級、回收、swap/zram 與壓力策略的既有基礎 | 不另建第二套 pool／reclaim authority |
| W2.18 Memory/Resource Fabric integration | 將 residency 決策納入 ResMgr、CPU/RAM/I/O budget 與壓力 trace | 不另造資源優先級或 accounting |
| W2.12 Storage/CAS/Graph integration、W2.16 durable gate | durable object、root、pin/lease、checkpoint publication 與 crash recovery 的持久化基礎 | 不把 swap 當 CAS，也不把 cache 當 durable replica |
| W3.2/W3.3 Graph/CAS/Registry | 應用 artifact、版本、root generation 與 lazy loading | Graph application identity 不等同物理頁面位置 |
| W3.4/W3.10 Supervisor 與 Runtime lifecycle | 服務／應用啟停、session、suspend/resume 與恢復入口 | Supervisor 不接管 Memory Manager 的頁面帳 |
| W5 Personal AI pairing/context continuity | AI context 依 PersonalPairRef 與 canonical owner 持續存在；模型執行與視窗 context 可替換 | 不以模型 KV cache 或 session_id 作 canonical memory |

R-AI-001 的來源審查指出，參考專案的 session path／memory persistence 有 owner binding、atomicity、locking、integrity 與 budget 缺口；本提案採用其反例作為必要檢查，而不採用其 JSON memory manager 作 canonical durable store。R-APP-001 提供 Graph identity、CAS、lazy loading、Registry、lease 與 Supervisor 的邊界參考。R-GOV-001 的六維依賴與循環最小切割政策為全程必讀。

## 11. 預期優勢與必須驗證的假設

可能的優勢不是「RAM 比硬碟快」這個單一事實，而是減少不必要的完整重建：

- 核心服務與常用工作集保持可用，降低重複初始化與載入成本。
- 資源可按需駐留，不必要求整個系統映像同時佔滿 RAM。
- 工作狀態由 canonical owner 與 checkpoint 管理，服務重啟或模型切換不必等於工作上下文消失。
- 可把 cache、working set、durable state 與恢復能力納入同一套 owner／revision／resource accounting。
- 在合適工作負載下，可能減少重複 I/O、初始化延遲與部分 SSD 寫入；是否成立需測量，不能先宣稱。

比較至少應包含：傳統按需載入／一般 page cache、傳統 OS + swap／hibernate、Mainspace virtualized residency + owner checkpoint/recovery。

在相同硬體、資料集與可重播工作負載下，測量 cold boot、restore time、first-use latency、warm operation latency、major/minor page faults、storage read/write bytes、checkpoint overhead、peak/resident RAM、reclaim pause、pressure survival、crash recovery point、資料完整性與長時間穩定性。分別報告平均值、尾端延遲、記憶體壓力與失敗情境；不可只挑有利指標。

## 12. 尚待決定的設計問題

1. 系統實例身份由哪個既有 boot/system authority 擁有？generation、rollback 與 trust root 如何綁定？
2. W2.17 六個 memory pools 如何對應 L0–L4？哪些只是 residency policy class，而非新增 pool？
3. 哪些服務需要 durable checkpoint，哪些只需重啟重建？每類恢復時間與資料損失目標為何？
4. 如何對多個 owner 的 checkpoint 建立一致 revision vector，又避免全域鎖與長時間停頓？
5. backing store 不可用、損毀、空間不足或加密金鑰未就緒時，如何有限度啟動與安全降級？
6. pin／不可回收工作集的全系統硬上限、租約期限與撤銷優先序為何？
7. swap、zram、CAS、檔案映射與 checkpoint 是否共用部分後端？各自的語意與故障域如何隔離？
8. 斷電保護若成為產品要求，哪些平台硬體與電源失效條件必須實測？
9. 個人 AI context、對話歷史、工作狀態與模型執行快取如何維持各自 canonical owner，避免複製出第二份可變真相？

## 13. 後續研究與驗收方向（尚未排程／授權）

未來若依主計畫排入工作，建議依序進行：

- **A. Source/owner inventory：** 讀取 W2.17/W2.18、Storage Fabric、CAS/Graph、Supervisor lifecycle 與 Personal AI continuity 的現有契約／實作；列出六維依賴與已有能力，避免重複設計。
- **B. Residency contract：** 以既有 memory pool 為基礎，定義 residency class、owner lease、pin quota、eviction eligibility、re-fault/reload、failure 與 accounting。
- **C. Durable state contract：** 定義 owner checkpoint schema、revision vector、journal ordering、atomic root publication、retention、rollback 與 crash recovery。
- **D. Bootstrap cycle review：** 以最小 cycle core 驗證 boot root、Memory Manager、Storage read path、Recovery Coordinator 的依賴方向。
- **E. Pure in-memory model：** 在明確 allowlist 下建立 synthetic residency/checkpoint/recovery model；測試 quota、stale revision、partial checkpoint、corruption、owner revocation、pressure 與 failure。
- **F. Comparative experiment：** 先使用可重播 synthetic workload；任何 VM、kernel、真實 swap、實體儲存或硬體測試均需獨立安全審查與核准。

最低驗收 oracle：

- 回收一個非駐留資源不會改變其 canonical identity 或已提交邏輯狀態。
- stale owner revision、錯誤 hash、未知 schema、權限撤銷與容量不足均 fail closed。
- pin／lease 不可超過明確總預算；重複釋放與競態不能造成 accounting 漏帳。
- 不完整 checkpoint 永不取代最後有效 generation。
- cold boot 不依賴完整 Memory／Storage Service 自我載入。
- 任何 crash recovery 宣稱都以明確故障模型、backend durability 與測試證據為限。
- 六維依賴圖無循環；若有 cycle，記錄 root cause、最小 cycle core 與最小安全切割。
- 所有結果清楚區分純記憶體模型、VM、kernel 與實體硬體證據。

## 14. 成熟度聲明

目前只有架構提案。W2.17 的軟體記憶體管理模型、W2.18 的部分整合、Storage Fabric、CAS/Graph 與 Runtime lifecycle 各自有既有成熟度與限制；它們不等於本提案已整合。

本文件不授權新增 Runtime、測試、主機觀測、swap 操作、磁碟操作、VM、kernel、driver 或硬體工作。排程、依賴與唯一 NEXT 一律以 plans/MAINSPACE_MASTER_EXECUTION_PLAN.md 為準。

