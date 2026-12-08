# Unified-AI-Project — Mainspace 原生重建與遷移計畫


> **計畫治理：** 本文件是專項技術計畫；全專案排序、依賴裁決與唯一 NEXT 以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。本文件不得自行改變跨子系統執行順序。

- 建立日期：2026-12-05
- 狀態：架構原則已確立；來源只讀初勘完成；尚未搬入原始碼、權重或執行資料
- 來源：獨立的 Unified-AI-Project 研究倉庫（唯讀參考）
- 目標：Mainspace 主空間作業系統
- 目標識別：unified-ai-mainspace
- 最高限制：A 級硬體保護


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-AI-001；R-AI-002；R-AI-003；R-AI-004；R-UX-001；R-UX-003；R-APP-001**。
- **階段對應：** M0–M5：M0 除錯原專案；M1 定義 Mainspace 契約；M2–M3 查 State/Memory；M4 查 Graph Application；M5 依領域比較 IDE/Office/Creative Agent。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 0. 決策

**採用 clean-room / specification-first 重建，不 fork、不複製整倉、不把原專案目錄直接掛進 Mainspace。**

原版 Unified-AI-Project 保留為唯讀研究來源。Mainspace 版本是一個新的、獨立的 graph-native application。只有經審查的規格、演算法概念、資料格式說明與可重現實驗結論可以建立追溯關係；不繼承原版目錄結構、依賴樹、啟動器、全域狀態、隱含副作用或未證實的功能宣稱。

這不是否定原版成果，而是把「研究資產」與「可維護產品實作」分離。任何原版功能都必須重新回答：它解決什麼問題、依賴什麼狀態、輸入輸出是什麼、可否測量、失敗如何隔離、是否值得成為 Mainspace 節點。

**參考來源導航：** Unified-AI-Project、應用內 AI/IDE/Office/Creative Agent，以及 Mainspace 的 Graph Text、Spatial Desktop、Conversation Timeline、InteractionScene、Presentation 與 Drawing 設計統一登錄於 [docs/MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)（R-AI-001 等）。本計畫只保留 AI 原生重建的專項契約與遷移決策；不另維護一份平行參考目錄。

## 0.1 個人 AI 一對一配對與上下文連續性（W5.0 基礎契約）

Mainspace 個人使用的基礎關係固定為 **一個 UserProfile ↔ 一個穩定的 PersonalAI 身分**。這不是一個 conversation 對一個模型 process；多個對話、任務與暫時代理都隸屬同一 PersonalPair。模型/provider/runtime 可切換，但不能因此更換 PersonalAI 身分或重置 canonical context。

- PersonalAIRef 是穩定個人 AI 關係身分；ModelExecutionRef 是可替換的模型/provider 執行身分，兩者不可混用。
- ConversationRef 是對話分支，不是個人記憶唯一容器。對話視窗/token context 是暫態推理投影，不是唯一真實來源。
- PersonalContextAuthority 保存有來源、revision、範圍、授權與生命週期的 canonical context；推理時建立有 provenance、freshness、consent 與 omission report 的 bounded ContextSnapshot。
- AgentExecutionRef 是任務範圍的臨時委派工作者，不是第二個 Personal AI；代理輸出回到權威 Owner 審核，不能直接改寫個人記憶。
- 多用戶各自有獨立 PersonalPair 與私有 context namespace；共享協作另有 CollaborationContextRef，不默認合併個人記憶。
- AI/model 切換保留 PersonalPairRef，透過明確 ContextSnapshot 交接；替換 PersonalAI 身分則是獨立、需使用者同意的 handover。
- 若上下文來源遺失、過期或無權讀取，必須明示連續性缺口，不可用猜測填補。

完整規範與驗收 oracle：docs/AI_PERSONAL_PAIRING_AND_CONTEXT_CONTINUITY_CONTRACT.md。W5.0 是設計基礎，沒有授權 Runtime 實作；W5.1 U0 source audit 可獨立進行，但 U1 State Container 與 U2/U5 等整合必須遵守 W5.0。

## 1. 為什麼不直接搬

2026-12-05 對原版的只讀初勘顯示：

- 原版是大型混合式 monorepo：Python backend、JS/TS workspace、桌面程式、Web 應用、遊戲、硬體研究、資料、模型與大量文件共存。
- 根目錄 AGENTS.md 規定 Angela Matrix 標註、既有核心檔案 surgical edits、特定 venv 測試等原專案慣例。這些是原專案規範，不應自動成為 Mainspace 規範。
- README 的啟動鏈同時涉及 Python backend、pnpm workspace、desktop/web 等不同執行環境。
- apps/backend/pyproject.toml 將 numpy/scipy/networkx/FastAPI 等列為 base；Torch、transformers、向量資料庫、媒體、GPU、cache 等採 optional extras。Mainspace 不應照搬整套依賴；每個節點只宣告實際 ABI、能力與必要依賴。
- 原版同時存在 ED3N SNN、GARDEN TensorSNN、token-level SNN、StateMatrix、DigitalLifeIntegrator、HAM memory、Unified AI Engine 等多條實作與文件線。它們不能只因名稱相似就視為同一個已驗證核心。
- docs/03-technical-architecture/UNIFIED_AI_ENGINE.md 記錄 hash n-gram 與神經層比較、GARDEN/ED3N 混合狀態，以及記憶與參數學習的區別。
- 同日 docs/06-project-management/plans/ANGELA_NEURAL_LEARNING_CAUSAL_DIAGNOSIS_PLAN_2026-12-05.md 記錄：L2 in-session 成立；L3 權重獨立回想未成立（base 0/15）；參數層泛化尚未測試；記錄層因果成立。記錄／檢索成功不能被重新命名成 SNN 權重已學會。
- 原版架構文件保留歷史狀態、已刪除模組、不同階段結論與更新記錄。直接搬目錄會把歷史包袱和現行真相混在一起。

初勘是靜態檔案與文件檢視，不代表完成原版全倉稽核。以上是遷移設計的風險訊號，不是對原版全部程式品質的最終判決。

## 2. Mainspace 版本的目標定位

Mainspace 版本不是「把舊 Angela 改成新資料夾」，而是將 Angela / Unified AI 的能力重新定義為一組可版本化、可解析、可授權、可按需載入的圖節點。

- Application Node：Unified AI 應用身份與版本。
- Executable / Runtime Nodes：推理步驟、模型執行器、狀態轉移器。
- Library Nodes：純計算核心、數學／神經網路運算。
- Data / State Nodes：持久狀態、工作狀態、事件紀錄、模型參數。
- Config Nodes：有版本與 schema 的參數。
- Capability Nodes：允許使用的模型後端、記憶讀寫、外部 I/O 等權限。
- Service Nodes：記憶服務、學習服務、排程與觀測服務。

啟動時解析成固定 ExecutionPlan；執行期間以 Handle 命中已解析節點。只有宣告的 loads 邊才在首次需求時延遲展開。版本更新透過 ApplicationRegistry 的 immutable version + active pointer 切換；既有 Runtime 固定舊 Plan，新 Runtime 才使用新版本。

## 3. 目標模組邊界

| 邏輯域 | 責任 | 明確不負責 |
|---|---|---|
| contracts | typed I/O、ABI、錯誤型別、狀態 schema | 模型推理 |
| state | 系統化狀態容器、版本、快照、增量與狀態轉移 | 對話文字記憶 |
| neural | SNN/LIF、權重、可重現 forward/update | 自行保存任意使用者資料 |
| learning | 訓練步驟、更新來源、因果驗證、checkpoint contract | 把檢索命中冒充參數學習 |
| memory | 持久記錄及檢索 | 假稱記錄就是神經參數 |
| reasoning | 將任務分解為 graph node calls | 直接管理硬體 |
| model_adapters | LLM / 本地模型 / 外部模型標準化介面 | 決定主空間安全政策 |
| lifecycle | 啟停、版本、健康狀態、資源預算介面 | 目前階段啟動 OS process 或硬體裝置 |
| presentation | 視窗／場景／渲染／美術資產／音訊／動畫／輸入／無障礙 | AI 私有地直接控制顯示或音訊硬體 |

這是責任邊界，不是要求把所有程式塞進一個 package。每個責任可成為獨立 GraphNode，按需組裝。

## 4. 遷移規則：每個元件都要過門

任何來源元件建立遷移紀錄，至少填入：原版來源路徑與 commit、宣稱用途、實際程式行為、輸入輸出、狀態／檔案副作用、直接與隱含依賴、測試有效性、可重現數據、Mainspace NodeKind/ABI/Relations、新測試與驗收條件。

遷移狀態只能使用：

- UNREVIEWED：尚未檢視。
- OBSERVED：已靜態讀碼／文件，行為範圍有紀錄。
- SPECIFIED：新契約與測試已定義。
- REIMPLEMENTED：Mainspace 已獨立實作。
- VERIFIED：Mainspace 自有測試與對照實驗通過。
- REJECTED：不遷移，記錄理由。
- DEFERRED：保留研究價值，但缺證據或風險過高。

禁止把原版「有檔案」「有 class」「有測試」直接映射成 Mainspace 的 VERIFIED。

## 5. 首批候選與初步判斷

| 原版領域 | 初勘線索 | Mainspace 初步決策 |
|---|---|---|
| StateMatrix / 狀態同步 | apps/backend/src/core/engine/state_matrix.py、adapter、DLI 使用鏈 | 高優先研究；先定義狀態容器 schema、轉移與持久化，不直接複製 class |
| ED3N SNN | apps/backend/src/ai/ed3n/snn/snn_core.py；LIF、關係群、batch/sparse engines、hormonal modulation | 研究候選；拆成純 LIF kernel、拓樸、調制器、執行政策分開驗證 |
| GARDEN TensorSNN | apps/backend/src/ai/garden/snn_core.py；Torch/NumPy backend、權重矩陣、checkpoint sidecar | 研究候選；先查記憶體界線、稀疏格式、checkpoint 安全與真實訓練效果 |
| Token SNN | apps/backend/src/ai/ed3n/token_snn.py；token vocabulary、RNN/attention 設定 | 獨立研究支線；不可與關係型 SNN 混成一個未定義模型 |
| Neural learning chain | 2026-12-05 因果診斷記錄 | 保留「記錄層成功」與「權重層尚未成立」的區別 |
| HAM / persistent memory | 原版記憶系統及多種記錄格式 | 先定義 Mainspace Data/State Node 與權限；資料匯入另立 schema migration |
| LLM / model adapters | 原版多模型路由與 optional dependencies | 只遷移 provider-neutral contract；每個 provider 是獨立 capability adapter |

第一條垂直切片應先建立 State Container Contract，接著以小型、純軟體、可重現的 LIF/SNN 節點驗證狀態更新，再接學習因果測試。不要先搬整個 Angela 大腦。

## 6. 不可直接遷入的項目

- 原版整個 apps/backend/src、apps、packages 目錄。
- 原版啟動器、FastAPI lifecycle、全域 singleton、全域 config 與環境變數。
- sys.path 注入、動態 import、隱式 fallback、跨模組直接共享 mutable object。
- 原版所有 dependencies/extras；依實際 node contract 重建最小依賴。
- 原版測試資料庫、cache、使用者記憶、checkpoint、訓練產物與 context storage。
- 未審核的 .pt pickle checkpoint；禁止直接載入或在 Mainspace runtime 內反序列化未知 pickle。
- hardware、desktop automation、pyautogui、GPU probing、driver/device control、firmware、DMA、PCIe 等功能。
- 只有名稱或文件宣稱、沒有可重現行為證據的「自主」「學習」「生命」能力。

舊 checkpoint 若未來值得保留，只能另做離線、受控、格式白名單的轉換器；先讀取 tensor metadata／shape／dtype／hash，轉成明確資料格式，通過數值一致性測試後才可匯入 CAS。不得讓來源 checkpoint 觸發任意程式碼執行。

## 7. 分階段執行

### M0 — 來源凍結與資產盤點（目前）

- [x] 確認原版 repo 本機存在且 git status clean（只讀）。
- [x] 檢視根目錄指引、README、Python packaging、主要架構文件、SNN 來源候選與 2026-12-05 因果診斷計畫。
- [ ] 對 StateMatrix、DLI、ED3N SNN、GARDEN SNN、Token SNN、HAM、model routing 做逐一 call-chain audit。
- [ ] 建立來源 commit 與檔案 hash manifest；原版後續變更不自動進入本次遷移基線。

### M1 — Mainspace contracts

- [ ] 定義 UnifiedAIState、StateDelta、StateSnapshot、LearningEvent、InferenceRequest/Result。
- [ ] 定義版本化 schema、單位／維度、時間語意、來源 provenance、可空／未知狀態。
- [ ] 定義狀態寫入權限與資料生命週期；記憶資料與神經參數分開。
- [ ] 每個 contract 有純函式驗證與序列化 round-trip 測試。

### M2 — 最小神經節點

- [ ] 只重寫 LIF neuron / SNN kernel 的必要數學，不搬原版整個 engine。
- [ ] 固定 seed、固定輸入、固定時間步、明確 reset/state carry 語意。
- [ ] CPU 純軟體參考實作先行；不探測 GPU、不載入硬體後端。
- [ ] 以 golden vectors、維度檢查、數值穩定、資源上限測試驗證。

### M3 — Learning / memory 因果分離

- [ ] parameter update、episodic record、retrieval index、cache 分成不同 NodeKind。
- [ ] cold / in-session / checkpoint / weights-only / ablation / restore 實驗各自隔離。
- [ ] 訓練題、改寫題、控制題、干擾題分開評分。
- [ ] 只有權重臂與消融／恢復因果成立，才允許宣稱參數層學習。

### M4 — Graph application packaging

- [ ] 建立 graph manifest：application/version/entry/required nodes/optional loads/capabilities。
- [ ] 發佈到 CASGraphCatalog；以 ApplicationRegistry 登記 immutable versions。
- [ ] Supervisor 啟動時 pin 版本，舊 Runtime 不受新版本啟用影響。
- [ ] 每個 node 的 trust、content hash、ABI、capability rights 明確。

### M5 — 逐域遷移

- [ ] 依 State → Neural → Learning → Memory → Reasoning → Model Adapters 順序。
- [ ] 每個遷移單位必須有 source audit、Mainspace implementation、獨立測試、效能與資源報告。
- [ ] 不設「整個 Angela 已遷移」這種模糊完成條件；以可驗收能力清單結案。

## 8. 安全與硬體邊界

目前只允許：靜態檢視、規格整理、純 Python／純數學函式、mock 邊界、有限測試、編譯與文件更新。

目前禁止：執行原版 Angela server、啟動原版桌面端、執行原版訓練／benchmark、下載模型、載入舊 checkpoint、GPU 探測、真實多 OS process 壓測、KVM guest、namespace/mount/Landlock kernel integration、device node/ioctl、driver/firmware、DMA/VFIO/PCIe passthrough、實體磁碟寫入或任何硬體實驗。

日常主機只作為受保護的開發與只讀觀察平台。未來若需要模型訓練或多進程實驗，另行設計一次性 VM、硬 CPU/RAM/disk/process/time cap 與可丟棄資料；VM 也不是零風險，未經單獨批准不執行。

## 9. 第一個可執行工作包

**M0-A：StateMatrix / DLI / SNN 的來源契約稽核。**

只讀追蹤，不執行來源模組：

1. state_matrix.py：狀態維度、更新方法、同步／持久化副作用。
2. digital_life_integrator.py：哪些元件讀寫狀態、生命週期如何啟停。
3. ed3n/snn/snn_core.py：forward 的狀態重置、神經元連線、外部調制依賴。
4. garden/snn_core.py：權重矩陣形狀、稀疏儲存、checkpoint 格式、backend 切換。
5. token_snn.py：與關係 SNN 的差異、輸入輸出與訓練狀態。

產出逐元件 migration ledger。完成前不搬任何原始碼或權重。

## 10. 驗收定義

- [ ] 沒有直接複製原版目錄／啟動鏈／全域狀態。
- [ ] 所有遷入元件有來源 commit、來源路徑與審核結論。
- [ ] 每個元件有獨立 ABI、輸入輸出、錯誤與權限契約。
- [ ] CAS hash、ExecutionPlan hash、Application version 可追溯。
- [ ] 可在不啟動原版 repo 的情況下獨立測試與執行。
- [ ] 記憶與參數學習有獨立資料路徑與因果測試。
- [ ] 所有測試聲明清楚區分純軟體、mock、VM kernel integration、硬體驗證。
- [ ] A 級硬體保護限制沒有被任何遷移工作繞過。

## 11. 本輪紀錄

- 2026-12-05：確認原版工作樹乾淨；只讀初勘完成。未執行原版程式、測試、訓練、benchmark、模型載入或硬體探測。
- 2026-12-05：建立 Mainspace 專屬遷移計畫與目標目錄；目前只放置規格與 ledger，不含舊程式碼。
- 2026-12-05：確認原版神經學習診斷不能支持「權重已學會事實」；Mainspace 版本必須保留這項區分。


## 12. M0-A 來源契約稽核 — 第一輪靜態觀察（2026-12-05）

本輪只讀取原始碼指定區段與方法索引，未 import、執行、初始化或測試原版元件。這是 partial static audit，不是完整 call-chain audit。

### StateMatrix4D

- 檔案約 1,873 行；公開操作包含七軸更新、跨維度 influence、history、callback、export/import。
- 文件與程式定義包含 alpha/beta/gamma/delta/epsilon/theta/zeta 七組狀態；名稱仍保留 StateMatrix4D，不能把名稱當成實際維度數。
- 每次更新可記錄 history，並同步 TemporalState；zeta 有觀測欄位追蹤，不應把預設值視為已觀測資料。
- export/import 目前提供 dict/JSON 字串介面；此處不是完整持久化儲存服務。
- get_shared_state_matrix() 提供 process-wide singleton；DLI 使用該共享實例。這會讓舊架構的狀態生命週期與 process 綁定，Mainspace 應改成明確 State Node / Handle / Snapshot，不照搬 singleton。
- callback 是外部副作用出口；新版需明確定義事件與錯誤隔離，不讓 callback 例外破壞狀態更新。

### DigitalLifeIntegrator

- 檔案約 1,355 行；它不是單純狀態資料結構，而是生命週期協調器。
- 建構時建立 BiologicalIntegrator、ActionExecutor、IntentManager 等子系統，並取得 get_shared_state_matrix()。
- initialize() 會啟動子系統初始化，之後透過 asyncio.create_task() 啟動 life-cycle 與 health-check 背景循環。
- shutdown() 會停止背景任務及子系統；另會將 AutonomousLifeCycle 狀態寫入 checkpoints/lifecycle/lifecycle_state.json。
- 會向 process-wide state_store 發送事件。這表示它有事件匯流排、背景任務與檔案持久化副作用，不能直接放進 GraphRuntime 的一般純函式節點。
- Mainspace 應拆成 lifecycle supervisor、state transition service、event producer、persistence adapter 等節點；背景任務必須由 Supervisor 管理並具備明確停止與資源上限。

### ED3N relation SNN

- SNNCore 由 LIFNeuron、HormonalModulator、RelationClassifier、BatchReorderEngine、SparseComputationEngine 等組成。
- forward() 會先 reset neuron/batch 狀態，再由 classifier 選 synonym/mapping/analogy group，套用 endocrine modulation，最後執行 bounded batch iteration。
- add_relation() 建立持久於 instance 的關係連線；但每次 forward 的動態 neuron state 會 reset。新版必須分開「拓樸／權重持久狀態」與「單次推理暫態」。
- compute config 可以關閉 SNN；batch engine 缺失時 forward 回傳空結果。這種隱式 fallback 不應直接成為新版契約，必須回傳明確狀態或錯誤。

### GARDEN TensorSNN

- 檔案約 1,314 行；包含 Torch/NumPy backend、動態 V×V 權重矩陣、詞彙索引、LRU eviction、Hebbian update、稀疏 checkpoint 與 reload。
- 建構路徑會觸發 backend 選擇，並讀取 RAM/capacity 設定以 clamp max_vocab；Torch backend 還會走 device resolver。這些是不可在目前日常主機初始化／探測的理由，本輪完全沒有執行。
- Torch backend availability 在部分平台會透過 subprocess import torch 探測。Mainspace 不應在一般 node resolution 或應用啟動時隱式做這件事。
- checkpoint 有 .pt 與 numpy sidecar（.npz/.npy + JSON）；numpy 載入使用 allow_pickle=False。未知 .pt 不可直接遷入或自動反序列化。
- GARDEN 核心含有 RAM sizing、動態矩陣成長、eviction、checkpoint I/O 等多個責任。新版先抽出純數學 kernel、容量規劃函式、明確 State/Weight Store contract，不直接複製整個類別。

### Token SNN

- 檔案約 1,949 行，與 ED3N relation SNN 是不同問題域：它處理 tokenization/vocabulary、序列網路、training、generation 與 checkpoint。
- TokenSNN checkpoint 使用 vocab/config/state_dict，load 路徑指定 weights_only=True；這比任意 pickle 載入安全，但仍需對 tensor shape、dtype、大小、模型設定及 hash 做 schema 驗證。
- 不能把 token-level sequence model 與 relation graph SNN 合併成一個模糊的「SNN 核心」。

### 本輪結論與下一步

1. Mainspace 第一個遷移單位應是 State Container Contract，不是 DLI，也不是完整 SNN。
2. 狀態至少分為：持久拓樸／參數、工作狀態快照、單次推理暫態、事件紀錄、文字記憶。
3. DLI 的背景任務與生命週期副作用由 Mainspace Supervisor 管理；不能讓 GraphRuntime 一般節點自行建立無界背景工作。
4. GARDEN 的硬體／容量探測從節點建構流程移除；第一個 reference kernel 固定 CPU、固定小維度、純軟體。
5. 下一輪繼續追 StateMatrix 的維度定義與更新驗證、DLI 的完整初始化／shutdown 邊界、GARDEN 的 forward/Hebbian update 數學及 TokenSNN 的訓練/生成契約。
6. 原版仍維持唯讀，不執行原版程式、測試、模型或硬體探測。


## 13. M1 — Mainspace Unified AI State Container Contract (first implementation)

New independent package root: applications/unified_ai/. No source file was copied from the original Unified-AI-Project.

Implemented in applications/unified_ai/contracts.py:

- UnifiedAIState: immutable state container, schema version, revision, namespaced paths, immutable value map.
- StateDatum: scalar value + source + timezone-aware observation time + optional confidence/unit. Non-finite numbers and invalid confidence are rejected.
- StateChange / StateDelta: SET/DELETE changes, unique paths, state identity and compare-and-swap base revision. A stale delta is rejected instead of overwriting newer state.
- StateSnapshot: deterministic canonical JSON serialization and SHA-256 content hash.
- LearningEvent: distinct targets for model_parameter, memory_record, retrieval_index and configuration. This makes the type-level distinction explicit; it does not itself prove learning.
- Unknown state is represented by absence, not a fabricated default. No global singleton, filesystem access, model import, thread/task creation, device probing, or hardware access exists in this package.

Focused tests include immutability, revision conflict, state identity, deletion, deterministic round-trip/hash, unknown-as-absence, invalid timestamps/non-finite values, and separation of parameter vs record events.

Validation: 89 tests passed across Unified AI contracts, registry/versioning, supervisor, graph store, CAS, graph runtime and engineering calculator suites. This is a focused software-only suite, not a full repository suite.

Not yet implemented: schema migration registry, vector/tensor-valued state, per-path schema/type/unit constraints, event persistence, CAS-backed StateSnapshot store, concurrent multi-writer merge policy, and graph-node publication of the contract package. These remain explicit next tasks; the current contract is a first scalar-state vertical slice.


## 14. Presentation System — OS 一級子系統（新增）

Unified AI 不應自行擁有一套私有 GUI／音訊系統。它是 Mainspace Presentation System 的使用者；所有視窗、場景、視覺資產、動畫、聲音、輸入及無障礙政策都由 OS 層提供。

- `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md` 定義 Window/Workspace、Scene/Compositor、Asset/Art、Theme/Design System、Animation、Audio、Input、Accessibility 與 PresentationSupervisor。
- 現有 `runtime/display.py`、`runtime/inputrouting.py` 是純軟體骨架；`runtime/winedisplay.py` 包含 X11/subprocess 邊界，不能當成無副作用純 API。
- 新增 `runtime/presentation.py`，先實作 AssetRef、WindowSpec、ThemeTokens、SemanticNode、AnimationSpec、AudioCue、AudioPolicy、AccessibilityProfile 等純資料契約。
- 目前沒有實際像素 compositor、Audio Engine、Asset Pipeline、完整 WindowManager 或 Accessibility Adapter；不能把契約通過說成完整 UI/audio 已完成。
- 音訊先以 Mock Sink / policy simulation 驗證；視覺先以 CPU-only reference renderer 驗證。GPU、DRM、實體音訊裝置與麥克風路徑均另行風險審查。
- 新增 7 個 presentation contract 測試；Graph Runtime / CAS Catalog 增加 presentation node/relation 持久化與 resolver 邊界回歸測試。
- 發現並修正 CASGraphCatalog.resolve_metadata 曾沿所有描述性關係展開節點、與 in-memory resolver 不一致的問題；現統一只展開 RESOLUTION_RELATIONS。
- 本輪合併聚焦測試：136 passed，包含既有 DisplayBroker/InputRouter/Wine bridge 軟體測試。


### Presentation Graph Integration

Graph vocabulary now includes dedicated node kinds for presentation apps,
windows, workspaces, scenes, widgets, semantic nodes, themes, design tokens,
art/font/material/model assets, animation/timeline, audio assets/scenes/policies,
input profiles, gesture maps, renderer/audio backend and accessibility profiles.
Descriptive presentation relations are persisted in graph snapshots but are
not treated as executable dependency edges. A graph reference to an audio
backend therefore cannot implicitly activate it.

### Presentation P1 Reference Components

- `runtime/scene.py` implements a bounded semantic SceneGraph that compiles
  nested nodes into deterministic DrawCommands, with inherited visibility and
  opacity, node/depth budgets and content-hash asset accounting. It is not a
  pixel renderer.
- `runtime/audio.py` implements AudioMixer + MockAudioSink policy simulation:
  mute, master gain, bounded voice count, priority preemption and speech ducking.
  It does not access real audio devices or play sound.
- Added regression tests for nested geometry, hidden parents, budgets,
  semantics, mock voices, priority and ducking. Current combined focused suite:
  148 passed. This does not imply visual or acoustic fidelity.


## 15. U0–U8 工程工作包拆分與依賴凍結（2026-12-05）

本節將原先的階段性方向拆成可單獨驗收的工作包。U 編號只屬於 Unified AI 遷移，不與 Mainspace 原始 Phase 或 Graph Phase 6.x 混用。

| ID | 工作包 | 前置依賴 | 明確交付 | 驗收門檻 | 狀態 |
|---|---|---|---|---|---|
| U0 | 來源凍結、模組盤點、依賴審計 | 無 | source manifest、逐模組 source ledger、六類依賴邊 | 每個來源單位有 commit/path/檢視範圍；未檢視標 UNREVIEWED | 進行中 |
| U1 | Mainspace State Container | Graph/CAS 資料契約方向 | schema、revision、snapshot、delta、hash | 純函式、可重現、revision conflict fail-closed | 初版已實作 |
| U2 | Lifecycle / Event / Task Supervisor | U1、Graph Supervisor lifecycle | 任務狀態機、event contract、cancel/shutdown | 背景工作可追蹤、可取消、可關閉；錯誤隔離 | 未開始 |
| U3 | Neural Core 最小垂直切片 | U1、U2、數值核心契約 | 獨立 LIF/SNN cell 與 step function | 狀態輸入輸出明確、時間步可重現、reset 語意明確 | 未開始 |
| U4 | Learning 與 Memory 因果分離 | U1、U3、record identity | LearningEvent、MemoryRecord、parameter update contract | 不以記憶寫入/檢索冒充權重更新；可追溯更新來源 | 契約初步定義 |
| U5 | Model / Provider Adapter | U1、capability/resource contract | provider-neutral API、各 provider adapter | 模型故障不影響 OS 核心；資源與權限可撤銷 | 未開始 |
| U6 | Graph Application Packaging | Graph Catalog、Registry、Supervisor | Unified AI app graph/catalog/manifest | 依賴完整、版本固定、可回滾 | 未開始 |
| U7 | Presentation Integration | Presentation contracts、Scene/Input/Audio policy | AI workspace/window/scene/semantic integration | AI 只經 OS API 使用顯示/音訊；不可持有硬體後端 | 未開始 |
| U8 | 系統整合與受控驗證 | U0–U7、Host Safety Gate | integration report、compatibility matrix、rollback plan | 完整回歸；VM 僅另行審查後進行 | 未開始 |

### U0 來源凍結

原版觀察點與初步來源單位已記錄於 `research/unified_ai/SOURCE_MANIFEST.md`。來源 commit 為 `400b515b80480f5c1f44507a1d8311dd9f737b05`，觀察時工作樹乾淨。這只固定初始觀察點；每次新一輪盤點都必須重新確認 commit 與工作樹。

### 六類依賴審計

每個來源單位必須獨立填寫：

1. Import：直接與動態模組匯入、插件註冊、entry point。
2. Call：函式呼叫、callback、factory、事件訂閱。
3. Data：schema、檔案、資料庫、checkpoint、CAS key、共享 mutable object。
4. Lifecycle：建立者、owner、啟動、取消、shutdown、清理與恢復。
5. Resource：CPU、RAM、thread、GPU、磁碟、網路、裝置與限額。
6. Security：trust、capability、sandbox、外部程序、硬體與資料存取邊界。

未完成六類依賴審計的元件不得進入 U1–U8 的正式整合。可先研究，但不能把未確認的關係假設成不存在。

### 每個工作包的退出條件

- 規格與資料契約已版本化。
- 上下游消費者、六類依賴邊與責任 owner 已列出。
- 正常、失敗、取消、超時、重試、關閉路徑均有測試。
- 來源原版與 Mainspace 實作不形成 runtime import dependency。
- 測試報告清楚區分 unit/mock、integration、VM/kernel、hardware。
- 完成後更新 migration ledger、dependency map、PROJECT_STATUS.md。

**當前下一步只有 U0：** 不擴大搬遷範圍，先把 StateMatrix4D、DigitalLifeIntegrator、ED3N、GARDEN、Token SNN 的 caller/data/lifecycle/resource/security edges 補齊；HAM memory 與 model routing 仍標示 UNREVIEWED 或 surface-only。
