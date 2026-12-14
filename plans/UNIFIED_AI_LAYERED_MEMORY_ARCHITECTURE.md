# Unified AI 分層記憶與計算架構

- 日期：2026-12-14
- 狀態：ARCHITECTURE PROPOSAL / SOURCE AUDIT IN PROGRESS
- 所屬：W5 Unified AI；依附 W5.1 / U0 source audit
- 治理：全域排序仍以 `MAINSPACE_MASTER_EXECUTION_PLAN.md` 為準
- 原則：本文件是唯一分層記憶架構工作稿；不另建平行手冊或第二套執行排程

## 1. 目標

建立獨立於特定 LLM、可持續保存、可計算、可檢索、可回寫、可更換模型的記憶系統。

核心流程：

```
輸入 / 感知
  -> 原始事件保存
  -> 記憶計算與索引
  -> 查詢／權限／預算裁決
  -> 不可變 ContextSnapshot
  -> Model Adapter
  -> 模型推理
  -> Write Proposal
  -> 驗證／授權／衝突處理
  -> 新事件與記憶版本
  -> 索引更新
```

這不是單向線性管線：索引、摘要、embedding、native state 都是可重建的衍生物；原始來源與已批准的 canonical records 才是持續性依據。

## 2. 架構層與唯一責任

| 層 | Owner / 主要資料 | 責任 | 不得承擔 |
|---|---|---|---|
| Input & Ingestion | Ingestion service、InputEvent | 接收對話、工具結果、使用者確認、外部資料；附來源與時間 | 不直接寫模型隱藏狀態 |
| Canonical Storage | RawEvent、MemoryRecord、UState、WorkRef | 保存原始事件與已核准記憶；版本、來源、範圍、保留政策 | 不把 embedding 或摘要當原始事實 |
| Memory Compute | Extract/Normalize/Link/Conflict/Index jobs | 產生候選記憶、關聯、索引、摘要、衰退/保留建議 | 不直接覆寫 canonical source |
| Retrieval & Context Assembly | RetrievalQuery、ContextSnapshot | 權限篩選、相關性排序、時間／範圍裁剪、token budget、遺漏報告 | 不改寫記憶；不隱藏缺失來源 |
| Model Interface | ModelExecutionRef、InferenceRequest/Response | 模型/provider 能力、上下文投影、超時、取消、資源界線 | 不擁有 PersonalAI identity 或 canonical memory |
| Native State Adapter | NativeStateArtifact、AdapterManifest | 可選地把已選記憶投影到 RMT/SNN/其他模型內部狀態 | 不成為唯一真實來源；不假設跨模型張量等價 |
| Write-back Authority | MemoryWriteProposal、Decision/Receipt | 驗證來源、衝突、使用者授權、作用範圍，再建立新版本 | 不接受模型輸出直接覆蓋既有記憶 |
| Lifecycle & Ownership | PersonalPairRef、SessionRef、TaskRef | 個人 AI 身分、session 隔離、任務生命週期、取消與關閉 | 不以 process singleton 代表所有使用者 |

## 3. 必須分開的五種資料

1. **原始事件 RawEvent**：實際輸入、對話訊息、工具回應、使用者更正。追加保存，不因摘要更新而消失。
2. **Canonical MemoryRecord**：經來源與規則驗證、可供未來使用的事實／偏好／事件／關係；具有 revision、provenance、scope、confidence、retention、supersedes/contradicts。
3. **Canonical Identity/Work State（UState 等）**：身份、職務、承諾、工作進度；不是所有 episodic memory 的替代品。
4. **Derived Index/Projection**：embedding、keyword index、entity graph、摘要、統計、壓縮結果；可刪除並由 canonical records 重建。
5. **Native Model State / KV Cache**：RMT slots、SNN state、KV cache 等模型專屬執行資料；可選、可失效、不可當成 canonical memory。KV cache 不跨步持久化的現行 RMT probe 結論只適用該路徑。

## 4. 儲存與計算的邊界

- Mainspace CAS 適合保存不可變 payload/blob；Graph Catalog 適合保存節點與 typed relations；兩者可組成記憶物件的持久化基礎，但尚未完成 AI Memory adapter。
- Canonical metadata 必須能追到 raw event、來源 owner、revision、content hash、權限/consent receipt。
- 索引與摘要必須記錄來源 revision 與計算器版本；來源變更時標記 stale 並重算，不可靜默沿用。
- 計算工作採可重試、冪等、可取消的 job；結果先寫成候選 artifact，再由 owner 驗證與發布。
- 不把 Mainspace 的 `runtime/memory.py` 當 AI memory：它是 OS 級 RAM/回收模擬。也不把 `runtime/storage.py` 的 legacy journal/checkpoint 當第二個 canonical memory store。
- Graph/CAS 持久化協定與 legacy runtime journal/checkpoint 是兩套不同 owner，不可混用。

## 5. 既有資產盤點（初步，非完整 U0）

| 來源 | 初步判定 | 可用方向 | 限制／後續 |
|---|---|---|---|
| Mainspace `applications/unified_ai/contracts.py` | IMPLEMENTED + TESTED（純資料契約） | revision/delta/snapshot/hash、來源時間與 confidence | scalar-only；無 MemoryRecord、持久化、CAS 發布、session authority |
| Mainspace Graph / CAS / Registry / Supervisor | 已有獨立基礎元件 | 記憶 artifact、版本、引用、生命週期整合 | 尚無 AI Memory graph schema/adapter；不得直接假定已整合 |
| Unified `CoreState` | OBSERVED（需完整測試核對） | model-native tensor state 的保存、checksum、schema/weights binding | 受 model_kind/weights 綁定；不是通用語意記憶 |
| Unified `UState` | OBSERVED | identity/duties/commitments 的 canonical state 雛型 | mutable；欄位驗證與多 writer concurrency 不足；不是完整 episodic store |
| Unified `state_adapter.py` | OBSERVED / LIMITED | 固定 universe 的序列化研究 | decode 仍依賴 adapter universe；source 被改成 container；不代表模型理解；需校正舊文件宣稱 |
| Unified `QwenRMTStep` / RMT probes | RESEARCH ONLY | NativeState adapter 的研究候選 | 不得直接作為記憶真相；近期 probe 尚未證明穩定 learned retrieval；session metadata 有共享缺陷 |
| Unified `vector_store.py` | OBSERVED / EXPERIMENTAL | 可比較的衍生檢索索引候選 | Chroma/NumPy backend 混用；NumPy hashing embedding 不等於語意 embedding；需品質與重建測試 |
| Unified `MemoryContextManager` / in-memory context storage | LEGACY / LIMITED | 可參考短期快取 API | process-local、非持久；LRU 可能淘汰；不可當 canonical store |
| Unified HAM / LU / CDM / UnifiedMemoryCoordinator | PARTIAL / UNREVIEWED | 待逐模組檢查其演算法與接口 | 不整包遷入；責任混合與來源/授權契約未完成 |
| StateMatrix / DigitalLifeIntegrator | PARTIAL STATIC OBSERVATION | 僅供狀態與生命週期設計參考 | singleton、背景 task、process-wide event 等風險；不直接遷移 |

所有 OBSERVED / PARTIAL / EXPERIMENTAL 均不等於可直接接入。未審查來源維持 UNREVIEWED。

## 6. 必須先修正的已知問題

1. RMT 模型實例持有共享 `slot_keys`、`slot_lru`、`_write_count`；正式多 session 會互相污染。probe 的手動重置不構成 production isolation。
2. `UState` 的 mutable object 與 save/load 契約需要補 schema validation、revision/concurrency、完整 provenance、原子耐久性與大小界線；先測後改。
3. 舊 `UStateAdapter` 的固定 universe、source loss、timestamp 固定值與 portability 文件說法需校正；不得把 deterministic serialization 稱為 neural transfer。
4. 向量索引必須可由 canonical records 重建，並驗證跨程序一致性、embedding version、刪除/更新與檢索品質。
5. Model output 必須先成為 write proposal；不可直接呼叫 canonical storage 的任意寫入接口。
6. 每個 session 的記憶 namespace 與 PersonalPair ownership 必須明確；禁止 process singleton 保存跨使用者的可變記憶位址簿。

## 7. 目標架構：最小可驗證閉環

第一個閉環不做自主代理、不做跨架構神經狀態遷移、不做大規模向量服務：

1. 接收一筆輸入，產生 RawEvent。
2. 以 deterministic rules 建立一筆 MemoryRecord candidate，保留 RawEvent reference。
3. 通過 schema/provenance/permission validation 後發布 canonical record。
4. 由 Memory Compute 建立一個可重建的簡單索引（先 keyword，不預設 embedding）。
5. 用 query 找回 record，建立 immutable ContextSnapshot（含來源、revision、omission）。
6. 透過 provider-neutral Model Interface 把 snapshot 送給模型。
7. 模型回覆後只產生 WriteProposal；測試明確拒絕未授權或來源不足的寫入。
8. 接受後追加新 RawEvent / MemoryRecord revision，並使舊索引 stale、重建索引。

驗收：重啟後資料仍在；不同 session 互不污染；模型切換不改 PersonalAIRef；索引刪除後可重建；模型輸出不會直接覆蓋 canonical memory；每個回答可追溯使用了哪些記憶。

## 8. 實作順序（受 W5.1 U0 閘門約束）

- **A / U0 source audit（現在）**：完成來源凍結、call/data/lifecycle/resource/security 六維盤點；修正 migration ledger 的過時或過度宣稱。
- **B / U1 contract completion**：補 MemoryRecord、RawEvent、MemoryWriteProposal、RetrievalQuery、ContextSnapshot 的 typed contracts；不先接模型。
- **C / persistence adapter**：用 Mainspace CAS + Graph Catalog 建立最小 append-only 記憶保存與 revision 引用；測 crash/reopen、hash、stale revision。
- **D / deterministic memory compute**：keyword/index/relationship 的最小可重建計算；先不用 embedding。
- **E / retrieval/context assembly**：權限、相關性、budget、provenance、omission report。
- **F / model adapter**：先接一個可替換 provider adapter；RMT 作獨立 native adapter 候選，等 P5-F 等研究結論後再決定。
- **G / write-back**：proposal → validate → authority publish；增加拒絕、衝突、重試與冪等測試。
- **H / integration**：接入 PersonalPair、Conversation、Task、Graph Application lifecycle；完成後才擴展多模型與自主循環。

## 9. 不在本階段做

- 不匯入 Unified-AI-Project 的既有使用者記憶、向量資料庫、模型權重或 checkpoint。
- 不直接把 RMT 的 512 KiB State 當作長期記憶庫。
- 不因 P5-F 尚未完成而停下 canonical storage / deterministic memory compute 的設計與純軟體工作。
- 不宣稱跨模型功能連續性、權重學習、主觀身份連續性或自主生命已成立。
- 不碰日用主機 GPU/DRM、kernel、driver、實體裝置與實體儲存整合；遵守 Mainspace A 級保護。

## 10. 本文件的完成條件

本文件不代表任何 runtime 已完成。只有當每層有唯一 owner、typed contract、版本化資料格式、可重建衍生物、失敗/取消/重試路徑、資源與安全邊界，以及實際驗收證據時，才能逐項提升成熟度。



## 11. 架構核心修正：雙源雙容器（DSDC）

> 本節修正本文件前述將 Native Model State 僅視為可選投影的表述。後續設計以「模型內容器 + 模型外容器 + 雙容器計算協調層」為核心；前述儲存、計算、檢索、治理與模型介面仍保留，但重新歸屬到雙容器架構。

### 11.1 核心命題

本系統不是一般外部資料庫記憶，也不是外部資料庫單向餵給模型。它包含兩個一級記憶容器：

- **模型內容器（Internal Memory Container, IMC）**：模型原生運算路徑可直接讀取、更新的內部記憶狀態。其表示形式可以是 RMT state、SNN state 或未來其他模型原生記憶結構。
- **模型外容器（External Memory Container, EMC）**：獨立於模型、可持續保存、可追溯、可驗證、可重建的記憶資料。
- **雙容器計算協調層（Dual-Container Compute Coordinator, DCCC）**：同時理解兩個容器的能力、狀態與限制，負責雙向轉換、讀寫協調、比對、驗證、修復、容量管理與模型調用。

兩個容器都屬於系統記憶架構的一級成員，但不要求儲存相同格式或相同粒度，也不假設兩邊永遠逐位元一致。

### 11.2 概念架構

```
輸入 / 感知 / 工具結果
       |
       v
  雙容器計算協調層 <------------------------------+
       |                                          |
       +----> 模型外容器 EMC                      |
       |       原始事件、canonical records、版本   |
       |       provenance、關係、可重建索引        |
       |                                          |
       +----> 模型內容器 IMC                      |
       |       模型原生表示、可直接運算的記憶狀態   |
       |                                          |
       +----> 模型調用 / 推理 ---------------------+
       |                 |
       |                 v
       +<---------- 模型輸出 / 內部狀態變化
```

### 11.3 計算協調層的責任

1. **雙向寫入**：將新資訊保存到 EMC；判斷哪些資訊值得轉換並寫入 IMC。模型內部更新也要能被觀察、記錄或以可驗證的差異回報。
2. **雙向讀取**：讀取 IMC 的可觀測狀態與能力；從 EMC 檢索模型當下需要的內容。若 IMC 不支援可解碼讀取，必須標示不可觀測，不可假裝知道它記住了什麼。
3. **一致性與差異管理**：辨識兩邊的共同資訊、缺失、過期、衝突與不可比較項。不同表示之間以語意/任務級驗證為主，不要求張量相等。
4. **功能健康檢查**：分別驗證 IMC 能否寫入、保留、讀取與影響任務；驗證 EMC 能否持久保存、檢索、版本追溯與重建。
5. **修復與重建**：IMC 遺失或失效時，可依 EMC 的來源資料重新投影；EMC 索引損壞時可由 canonical records 重建。不得宣稱所有模型內狀態都能從外部記錄無損還原。
6. **容量與資源協調**：決定資訊留在 EMC、投影到 IMC、摘要後投影、或只在任務期間載入；記錄淘汰與壓縮造成的資訊損失。
7. **模型介面協調**：組裝 EMC 檢索結果與 IMC 狀態，呼叫模型；模型輸出成為候選更新，經驗證後才寫回兩個容器。

### 11.4 雙容器不是雙份備份

| 面向 | IMC 模型內容器 | EMC 模型外容器 |
|---|---|---|
| 主要價值 | 讓模型直接在自身運算中使用記憶 | 讓系統持續保存、查找、驗證與修復記憶 |
| 表示 | 模型專屬向量、狀態、內部結構 | 原始事件、結構化記錄、關係與索引 |
| 可讀性 | 可能不可直接解碼 | 必須可追溯與可檢查 |
| 可攜性 | 依賴模型/架構/權重/版本 | 應盡量與模型無關 |
| 失效處理 | 可由 EMC 重新投影，但不保證無損 | canonical source 保留；衍生索引可重建 |
| 驗證方式 | 寫入/保留/讀取/任務效益測試 | 持久性/來源/版本/檢索/重建測試 |

### 11.5 三種不同的「模型內記憶」不可混為一談

- **Runtime native state**：如目前 RMT 的 `[1,128,1024]` FP32 State，在 forward 路徑中提供給模型；目前不是模型權重的一部分，也不代表永久記住。
- **Persisted native-state snapshot**：把 runtime state 保存到外部檔案或 checkpoint；可在條件相容時重新載入，但仍依賴模型版本與權重。
- **Weight-integrated learning**：透過訓練把資訊或能力改變固化進模型參數；與 runtime State、checkpoint 保存是不同機制。

目前 RMT 研究只能支持第一種 runtime native state 的部分觀察；不可把它宣稱為權重內永久記憶。

### 11.6 第一個雙容器最小閉環

1. EMC 接收並保存一筆帶來源的原始事件與 canonical memory。
2. DCCC 選取一項適合模型內使用的記憶，產生有版本與來源的 projection request。
3. IMC 接受寫入；記錄實際寫入結果、位置、權重/adapter 身分與可觀測性。
4. 執行任務，分別測試 IMC-only、EMC-only、IMC+EMC、neither 的表現。
5. 驗證 IMC 是否保留並有效使用資訊，而不只看 logits 變化；同時驗證 EMC 是否可獨立找回原始記憶。
6. 對模型輸出提出的更新建立 proposal；通過來源、衝突與權限驗證後更新 EMC，再決定是否重新投影到 IMC。
7. 清除/重建 IMC，確認 EMC 能否恢復任務所需資訊；清除衍生索引，確認 EMC canonical records 能重建索引。

### 11.7 必須採用的雙容器驗收指標

- IMC write success / retention / retrieval / task-use accuracy。
- EMC durability / provenance completeness / retrieval accuracy / rebuild success。
- IMC↔EMC semantic consistency、conflict rate、stale projection rate。
- Recovery success：IMC 丟失後由 EMC 重建的任務恢復率。
- Independence：IMC 不可用時 EMC 仍可保存與檢索；EMC 暫時不可用時 IMC 的既有狀態能否有限度工作。
- Cost：計算延遲、模型 token、State bytes、儲存空間、CPU/GPU/RAM 使用量。
- Isolation：跨 session、跨 PersonalPair 與並行寫入不互相污染。

### 11.8 當前實作決策

- RMT 是 IMC 的第一個研究候選，不是整套架構。
- Mainspace CAS + Graph Catalog 是 EMC 的候選持久化基礎，仍需建立 AI memory schema 與 adapter。
- 計算協調層是新的核心整合工作，尚未實作。
- 第一個最小閉環應先使用 deterministic projection 與簡單任務；不先假設 embedding、LLM 摘要或 RMT 寫入已可靠。
- P5-F 仍是 RMT 位置/內容效應的獨立研究，不因 DSDC 架構提出而改寫預註冊或提前執行。


## 12. 模型內記憶需求觸發器（新增研究主線）

> 詳細研究假說、觸發分級、實驗矩陣、風險與階段計畫見：plans/DSDC_INTERNAL_TRIGGER_RESEARCH_AND_PLAN.md。

雙容器架構不能只依賴輸入抵達/輸出完成時的外部觸發。模型可能在推理中途發現需要回憶、查證、保存或更新；若沒有可觀察的模型需求通道，DCCC 無法及時知道這項需求。這是目前架構尚未解決的觸發缺口，列為研究問題，不先宣稱現有模型已具備。

觸發來源分三級：
- T0：外部流程觸發（輸入、輸出、工具回傳、排程），保留作安全 fallback。
- T1：模型介面觸發（結構化 memory request / function call / adapter event），作為第一個可實作研究入口。
- T2：模型運算內觸發（forward/generation 內可訓練 gate、auxiliary head 或控制通道），屬待驗證的深層機制。

T1/T2 的訊號都只是需求提案，不是容器操作授權。DCCC 必須進行 scope、權限、預算、去重、重入、timeout、取消與 session isolation 仲裁。外部 I/O 不應在任意 forward tensor operation 內同步執行，應透過明確且可取消的 generation/adapter yield boundary 交接。IMC 不可觀測時必須如實標示。

成功標準不是觸發次數增加，而是觸發及時、請求正確、記憶結果確實被使用、任務級效益可重現，且誤觸、漏觸、延遲與資源成本受控。RMT 現有 mem_gate 不得直接視為語意觸發器；P5-F 預註冊與執行狀態保持不變。
