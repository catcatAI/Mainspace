# DSDC 模型內記憶需求觸發器：研究與計畫

- 日期：2026-12-14
- 狀態：RESEARCH PROPOSAL / NOT IMPLEMENTED / NOT VALIDATED
- 所屬：W5 Unified AI；W5.1 U0 source audit 範圍內的研究支線
- 架構主文件：plans/UNIFIED_AI_LAYERED_MEMORY_ARCHITECTURE.md
- 全域排序權威：plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- 本文件定義研究問題與放行條件，不代表模型目前已能自我觸發記憶，也不授權改動 RMT 預註冊實驗。

## 1. 問題與研究動機

若 DSDC（模型內容器 IMC、模型外容器 EMC、雙容器計算協調層 DCCC）只在外部輸入抵達、模型輸出完成或固定排程時觸發，就存在結構性盲區：

- 模型在一輪推理中途可能發現缺少歷史資訊，需要回憶或查證。
- 模型可能發現 IMC 狀態不足、過期、互相矛盾，或需要更新。
- 模型可能在回答完成前已形成值得保存的中間狀態、關係或任務進度。
- 若 DCCC 只在外部流程節點運作，模型的記憶需求未必能傳達給 DCCC；DCCC 也可能無法及時將 EMC 資訊補入 IMC。

因此，模型推理期間的記憶需求觸發通道應成為 DSDC 的核心研究項目。它不是一般排程器，也不只是 I/O 攔截器，而是讓模型運算中的記憶需求能被表達、傳遞、仲裁及驗證的機制。

## 2. 核心研究問題

模型在接收輸入與進行推理時，能否在真正需要記憶的時點產生可觀察的觸發訊號，使 DCCC 及時讀取、寫入提案、更新或檢查 IMC/EMC，且不破壞推理穩定性？

拆成五個可驗證問題：

1. 可表達性：模型能否表示需要回憶、保存、校驗或更新等不同需求？
2. 時機性：觸發是否發生在資訊仍有用的推理階段，而非只能在回答完成後補救？
3. 可觀察性：訊號能否被 DCCC 可靠接收，並保留來源、session、任務與推理步驟關聯？
4. 可控性：DCCC 能否決定是否執行、查詢哪個容器、注入多少內容，以及拒絕不安全操作？
5. 效益與代價：觸發是否提升任務級完成率，且誤觸、漏觸、延遲、token、RAM/GPU 成本可接受？

## 3. 觸發來源分級：不得混稱

| 類型 | 產生位置 | 能證明什麼 | 不能證明什麼 |
|---|---|---|---|
| T0 外部流程觸發 | 輸入抵達、輸出完成、工具回傳、固定排程 | 系統能在已知邊界啟動記憶流程 | 不能證明模型在推理中主動提出需求 |
| T1 模型介面觸發 | 模型輸出結構化 memory request、專用 token/function call、adapter event | 模型能透過明確介面表達需求 | 若訊號由模板或外部分類器產生，不能證明源自模型內部計算 |
| T2 模型運算內觸發 | forward/generation 路徑中的可訓練 gate、auxiliary head、控制 token/狀態通道 | 可檢驗內部運算訊號是否與記憶需求相關 | 單一 gate 活動或 logit 變化不等於理解、正確回憶或可靠自主性 |

T1 是可先實作的介面研究；T2 是更深層的研究假說，需獨立設計與驗證。T0 保留為安全底線與對照組，不可移除。

## 4. DCCC 觸發與執行邊界

### 4.1 觸發不是直接執行

模型可以提出需求，但不應直接任意讀寫容器。閉環分為：

1. Trigger Signal：來源、session/task、觸發類型、步驟、需求摘要、信心/分數、相關 IMC 狀態版本。
2. Memory Request：READ / WRITE_PROPOSAL / UPDATE_PROPOSAL / VERIFY / REPAIR / NOOP。
3. DCCC Admission：驗證身份、scope、權限、預算、速率、重入與取消狀態。
4. Container Operation：決定查 IMC、查 EMC、兩者比對、產生投影，或拒絕。
5. Result Projection：將有來源、版本與預算限制的結果送回模型可讀通道。
6. Outcome Record：記錄是否採用、是否改善任務；觸發成功不等於記憶使用成功。

### 4.2 推理路徑與 I/O 邊界

- T2 訊號可在模型 forward/generation 期間形成，但外部儲存 I/O 不應在任意 tensor operation 或不可中斷的 forward 內同步執行。
- 應由明確安全交接點（generation step boundary、adapter event loop 或可取消的 controller yield point）把請求交給 DCCC。
- 若模型架構不支援中途暫停/續行，先以 T1 的明確 function-call/yield 介面研究；不得假稱已做到 T2。
- DCCC 回傳內容後，標明來源與版本，並以受控方式重新進入模型推理。
- 必須設 timeout、取消、重入保護、每輪觸發上限、查詢 token/byte 預算及失敗退化路徑。服務失效時不得卡死或無限重試。

### 4.3 觸發方向

| 方向 | 目的 | 可能操作 |
|---|---|---|
| 模型 → DCCC → EMC | 回憶長期或可追溯資訊 | 查詢 canonical record/event |
| 模型 → DCCC → IMC | 檢查或更新模型原生狀態 | 讀取可觀測狀態、提出 state update |
| DCCC → IMC → 模型 | 外部資料進入模型原生運算 | 篩選後投影至 IMC |
| IMC 狀態變化 → DCCC | 模型內狀態可能更新或退化 | 記錄可觀測差異、提出 EMC write proposal |
| EMC 變更 → DCCC → IMC | canonical 記憶更新後同步投影 | 標記 stale、重投影或延後同步 |

IMC 若沒有讀取/事件回報介面，DCCC 必須標記不可觀測，不得虛構已同步。

## 5. 可檢驗假說

- H1 觸發缺口：僅靠 T0 會漏掉部分推理中途出現的記憶需求。
- H2 介面可表達：加入 T1 後，模型可在受控任務提出部分記憶請求，其 precision/recall 可量測。
- H3 內部訊號增益：T2 可能比 T1 更早或更準確地觸發需求。
- H4 閉環效益：只有觸發結果確實被模型使用，T1/T2 才可能改善記憶依賴任務。
- H5 穩定性：缺少 admission control、去重、速率限制與隔離時，觸發會增加重複查詢、延遲、狀態污染或無限循環。
- H6 雙容器互補：IMC-only、EMC-only、IMC+EMC 有不同效益與失效型態，觸發器應依需求選擇容器。

所有假說均待驗證，不預設成立。

## 6. 實驗設計

### 6.1 觸發對照組

在相同模型版本、資料、任務、推理參數與資源預算下比較：

- A：無記憶觸發 baseline。
- B：T0 only。
- C：T1 only。
- D：T0 + T1。
- E：T0 + T1 + T2（僅在 T2 實作/訓練方法已獨立審查後）。

容器組合另作正交比較：neither、IMC-only、EMC-only、IMC+EMC。先做小型可控任務，不一次混入所有變因。

### 6.2 任務類型

1. 延遲回憶：資訊先出現，後續多步推理才需要。
2. 中途缺口：推理開始後才發現需要歷史事實。
3. 衝突校驗：IMC 與 EMC 版本衝突，測試 VERIFY。
4. 新資訊保存：中途出現穩定且有用的新資訊，測試 WRITE_PROPOSAL。
5. 任務狀態續接：跨多輪恢復目標、已完成步驟與未完成項目。
6. 無需記憶的負例：檢查是否過度觸發。

### 6.3 主要指標

- Trigger recall：應觸發案例中的實際觸發比例。
- Trigger precision：觸發案例中真正需要記憶的比例。
- Timing utility：觸發相對首次需要記憶的步驟延遲。
- Request validity：請求類型、查詢範圍與目標容器是否正確。
- Retrieval usefulness：回傳內容是否被採用且有助任務。
- Task success/exactness：以任務級整體通過率為主，不只看單項命中。
- False-write rate、duplicate/retry rate、loop rate、timeout/cancel rate。
- Latency、extra tokens、CPU/GPU/RAM、容器讀寫量。
- Session isolation violations、stale projection、conflict detection。
- Degraded-mode success：DCCC/EMC 不可用時是否安全降級。

每個指標先定義分母、標註規則與判定者。先以小樣本核對標註基準，再評估自動規則/AI 互驗；不可只以模型自評作唯一真值。

### 6.4 必要消融

- 移除 T1/T2，確認提升是否來自觸發器。
- 固定查詢次數與 token 預算，排除只是多拿到上下文。
- 打亂或延遲觸發訊號，測試時機重要性。
- 加入無需記憶任務，測試誤觸。
- 關閉結果回灌，區分能觸發與能利用。
- 逐一關閉 IMC、EMC、DCCC admission/去重，定位效益與失效來源。

## 7. 風險與失敗模式

| 風險 | 表現 | 防護/驗證 |
|---|---|---|
| 漏觸發 | 需要記憶卻沒有請求 | T0 fallback、recall、困難案例集 |
| 過度觸發 | 每步都查記憶 | precision、budget、cooldown、dedup |
| 觸發太晚 | 回答已生成才請求 | step timestamp、timing utility |
| 錯誤請求 | 查錯容器/使用者/任務 | typed scope、owner/session 驗證 |
| 無限循環 | 查詢結果再次觸發相同查詢 | request fingerprint、hop limit、loop breaker |
| 狀態污染 | 共用 IMC 位址簿或觸發佇列 | per-session state、並行隔離測試 |
| I/O 阻塞推理 | forward 同步等待資料庫 | yield boundary、timeout、async handoff |
| 假內省 | 外部分類器被誤稱模型內部意圖 | T0/T1/T2 證據分級 |
| 只看訊號 | gate/logit 變化但任務未改善 | retrieval usefulness/task success |
| 不安全寫入 | 猜測被當事實保存 | proposal、provenance、驗證、權限、版本 |

## 8. 與既有 RMT 研究的界線

- 現有 RMT [1,128,1024] runtime State 是 forward 路徑中的模型原生狀態候選；不等於模型權重內永久記憶。
- 已觀察的 mem_gate 是依問題首 token embedding 產生的 sigmoid scalar，作用於整體 read memory；不等於模型判斷自己需要記憶的語意觸發器。
- 現有 probe 的 logits/EOS 變化不能單獨證明模型提出記憶需求、正確讀取或使用記憶。
- mem_readout 在目前 probe 路徑未被呼叫，不能當成已驗證觸發器。
- P5-F 是獨立的位置/內容效應研究，已預註冊但尚未正式執行；本計畫不得修改其條件、借用 dry-run 當正式結果，也不得因此自動執行。
- 在完成 RMT source/call-path 審查前，不得把 trigger hook 接入現有共享 slot_keys、slot_lru、_write_count；session isolation 是前置條件。

## 9. 分階段研究與實作計畫

| 階段 | 工作 | 產物 | 放行條件 |
|---|---|---|---|
| T0-A 來源稽核 | 盤點 forward/generation、adapter、callback、state read/write、session ownership、取消與錯誤路徑 | call graph + trigger capability matrix | 每個觸發點有來源證據；未知標 UNREVIEWED |
| T0-B 介面定義 | 定義 TriggerSignal、MemoryRequest、AdmissionDecision、MemoryResult、TriggerOutcome | 版本化 typed contracts | scope、來源、去重、預算、timeout、取消、重入語意明確 |
| T0-C 外部基線 | 實作/測量 T0 only | 可重現測試與指標 | 邊界觸發可追蹤且不污染 session |
| T1-A 模型介面 | 透過結構化介面提出 READ/VERIFY/WRITE_PROPOSAL | T1 adapter prototype | 可記錄、拒絕、重試、取消；不直寫 canonical memory |
| T1-B 閉環驗證 | 回灌檢索結果，比較 T0/T1 | benchmark report | 任務效益與觸發指標分開；成本/誤觸達預設門檻 |
| T2-A 內部觸發可行性 | 評估 auxiliary head、專用 token/gate 或內部控制通道 | 方法比較 + 最小 prototype | 能區分模型內訊號與外部 heuristic |
| T2-B 訓練/校準 | 標註資料、訓練/校準策略、holdout | 觸發器模型/資料卡 | 無資料洩漏；報告 precision/recall/calibration |
| T2-C 穩定性 | 並行、多 session、取消、故障、長對話與負例壓測 | fault/concurrency report | 無跨 session 污染、無無限循環；退化路徑可用 |
| T3 雙容器整合 | 將觸發器接入 IMC/EMC/DCCC | 最小雙容器觸發閉環 | IMC/EMC 可分別失效與恢復；來源/版本完整 |
| T4 產品化閘門 | 可觀測性、資源預算、隱私/權限、UI 與使用者控制 | release checklist | 高風險操作可解釋、可取消、可稽核 |

T0-A/T0-B 可在 U0 稽核範圍進行；runtime 實作須等契約、session ownership 與失敗路徑審查。T2 不應阻塞 T1；先證明可用的模型介面閉環，再研究更深的內部觸發。跨層工作仍須由主執行計畫登錄與排序。

## 10. 暫定決策與待驗證項目

### 暫定決策

1. DSDC 同時保留外部邊界觸發與模型推理期間可表達的記憶需求通道。
2. T1 是第一個可操作研究入口；T2 是待證明的更深層機制，不預先宣稱必要或已存在。
3. 模型提出請求不等於取得讀寫權；DCCC 必須 admission-control。
4. 記憶 I/O 不直接塞進不可中斷的 forward operation；使用明確交接點。
5. T0 fallback 永遠保留，避免 T1/T2 漏觸發造成整個系統失憶。
6. 成功標準是需求被適時提出、正確執行、結果被有效使用且系統穩定，不是觸發次數變多。

### 待驗證

- 現有模型/adapter 是否支援 generation 中途 yield 或結構化 function-call。
- 模型能否不依賴外部 heuristic 而可靠提出記憶需求。
- 專用 token、auxiliary head、learned gate、adapter tool-call 哪種方式可行。
- 觸發訊號與真正記憶需求的關聯能否跨任務/長度泛化。
- T1/T2 是否改善任務級完成率，而非只提高檢索次數。
- T2 訓練資料、標註成本、校準與模型改動是否值得收益。
- 觸發頻率、查詢預算與延遲如何影響穩定性。
- IMC 不可觀測時，DCCC 如何維持誠實的一致性狀態。
- 多 session/並行下，觸發佇列、IMC 位址簿與結果回灌如何隔離。

## 11. 完成定義

只有在下列條件全部具備時，才能宣稱「模型內記憶需求觸發機制已驗證」：

- 清楚區分 T0/T1/T2，證據不混稱。
- 有可重現任務集、基線、資料切分與預先定義的指標/門檻。
- 報告 trigger precision、recall、timing、request validity、任務效益及成本。
- 包含無需記憶負例、錯誤記憶與衝突案例。
- 消融證明效果不是只來自額外 token、查詢或上下文。
- session isolation、timeout、cancel、dedup、loop breaker、degraded mode 通過測試。
- 寫入經 proposal/validation/authority；模型輸出不直寫 canonical store。
- 失敗、漏觸發、誤觸與不可觀測狀態均有紀錄。

達成前維持 RESEARCH / NOT VALIDATED。本文件是研究計畫，不是功能完成報告。

## 12. T0-A 來源稽核（2026-12-14，只讀）

範圍：Unified-AI-Project 生產路徑（本機工作樹）與 Mainspace 文件；沒有修改任何程式。

### 12.1 Call graph（程式事實）

生產回覆路徑（文字生成）：

```
chat_routes → services/llm/router.generate_response → provider backend.generate / generate_stream
                                                   → stream_callback（文字 delta）
```

RMT native adapter **不在**這條路徑上。

Opt-in 連續性路徑：

```
chat_routes._advance_stateful_core（chat_routes.py:2062）
  → ai/core/stateful_runtime.get_runtime().advance(user_message, session_id, user_id)
  → ChatCoreRuntime（ANGELA_STATEFUL_CORE=1 才啟用；預設關）
  → _load_core：只接受 checkpoint 宣告的 gru 或 ssm（stateful_runtime.py:385-413）
  → generation_gate.stateful_core_active() 讀 carries_continuity()
```

RMT native adapter（尚未接線）：

```
QwenRMTStep（apps/backend/src/ai/core/qwen_rmt_step.py）
  init_state → attach_state → ai_step(tokens, state) → (logits, state')
                             al_step(dt_s, state)   → state'（設計的衰減，非學習）
  沒有被任何程式碼實例化（兩個 repo 都沒有；Mainspace MIGRATION_LEDGER 記為 OBSERVED partial static）
```

應用層事件（不是模型內部訊號）：`core/system/module_manager/events.py` EventBus（on/emit）；`core/backbone/learning.py` 訂閱 `routing.response_generated`；`emotion.updated`、`lifecycle.decision` 由各模組 emit。

### 12.2 觸發能力矩陣

| 位置 | 現有訊號 | T1 接收點潛力 | 證據 | 狀態 |
|---|---|---|---|---|
| `CoreStep.ai_step` 回傳 | logits + state | 高：介面層可觀察，不需改模型 | qwen_rmt_step.py:199 | REVIEWED |
| `StatefulCore.token_logits`／`consume` | 每步 logits／state snapshot | 高（opt-in 路徑） | stateful_decoder.py:270-310 | REVIEWED |
| `StatefulCore.end_turn`／`cache_write` | 回合結束／每 token 寫入 hook（預設 no-op） | 中 | stateful_decoder.py:291-310 | REVIEWED |
| `QwenRMTStep.al_step` | 時間衰減 | 低（設計機制，非學習觸發） | qwen_rmt_step.py:223 | REVIEWED |
| LLM provider `stream_callback` | 文字 delta | 低：只有文字，例外被吞 | providers/base.py:135,156-160 | REVIEWED |
| CNS EventBus | 應用事件 | 只算 T0 外部觸發 | events.py、learning.py:39 | REVIEWED |
| 模型內部 T2（auxiliary head／專用 token／gate） | 無 | 不存在 | 全 repo 無對應程式 | NOT PRESENT |

### 12.3 Session ownership

- `CoreState` 帶 `user_id`／`session_id`／`weights_hash`；`attach_state` 會拒絕不同 weights_hash 的 state（qwen_rmt_step.py:167-180）；runtime 另有 per-session 檔案鎖（stateful_runtime.py:184-256）。
- 但 `GatedQwenRMT` 的 `slot_keys`／`slot_lru`／`_write_count` 是模型級共享（見 Unified-AI-Project `RMT_CONTAINER_ARCHITECTURE_AUDIT_2026-12-14.md` §11）→ 修好前不得接 hook（與本文件 §8 一致）。

### 12.4 取消與錯誤路徑

- `stream_callback` 的例外被 `logger.debug` 吞掉（base.py:156-160）→ 不可作控制通道。
- `advance()` 的例外只記 warning，不影響回覆（chat_routes.py:2062-2068）。
- `ai_step` 在 `no_grad` 下執行；目前沒有 timeout／cancel 介面。
- UNREVIEWED：跨程序鎖在取消時的行為、XPU 中斷、並行 session 的完整競態。

### 12.5 T0-A 結論

- 目前能接收「模型內部訊號」的既有位置只有兩個：`CoreStep` 的回傳值與 `StatefulCore` 的 decode hooks；兩者都在研究／opt-in 路徑，不在預設生產路徑。
- 生產聊天路徑唯一的中途訊號是文字 `stream_callback`，不足以承載記憶需求。
- T2 完全不存在；不得把它寫成已具備。
- T0-B 的接收點優先序建議：`ai_step` 回傳 > `token_logits` > `end_turn`；先定契約，不改模型。

## 13. T0-B 契約定義（2026-12-14）

實作：`applications/unified_ai/trigger_contracts.py`；測試：`tests/test_unified_ai_trigger_contracts.py`（20 passed；既有 `tests/test_unified_ai_contracts.py` 8 passed 不受影響）。

### 13.1 型別

| 型別 | 欄位重點 | 強制規則 |
|---|---|---|
| `TriggerSignal` | source（T0/T1/T2）、producer、session、task、step、need、confidence、reason、state_version、observed_at、model_kind、internal_signal、caused_by_request_id、depth | T0 不得帶 model_kind／internal_signal；T1/T2 必須帶 model_kind；T2 必須帶 internal_signal；confidence ∈ [0,1]；depth ≤ 2 |
| `MemoryRequest` | request_id、trigger、kind（READ／WRITE_PROPOSAL／UPDATE_PROPOSAL／VERIFY／REPAIR／NOOP）、scope、payload、budget_items | 綁定 trigger 的 session 與 state_version；payload 不可變且可 JSON 序列化；`idempotency_key()` 供去重 |
| `AdmissionDecision` | decision（ALLOW／DENY／DEFER／REQUIRE_CONFIRMATION）、policy、admitted_state_version、scope、budget、limits、reason、retry_after_s | ALLOW 必須有 scope＋budget＋version；非 ALLOW 必須有 reason 且不得授予任何資源；DEFER 必須有 retry_after_s |

### 13.2 狀態轉換

`PROPOSED → ALLOWED／DENIED／DEFERRED／CONFIRMATION_REQUIRED／WITHDRAWN`
`ALLOWED → EXECUTED／FAILED／EXPIRED`
`DEFERRED → ALLOWED／DENIED／EXPIRED`
`CONFIRMATION_REQUIRED → ALLOWED／DENIED／WITHDRAWN／EXPIRED`

其他轉換一律 `ContractError`。

### 13.3 合法／非法案例（測試）

合法：T1 訊號、T2 帶 internal signal、延遲（memory 不可用）、預算內 ALLOW、NOOP。
非法：T0 冒充模型內部、T1 缺 model_kind、T2 缺 internal_signal、depth 超限、巢狀訊號未指明原因、scope 格式錯、payload 不可序列化、ALLOW 缺 scope／budget、非 ALLOW 帶資源、stale state、跨 session 決策、非法狀態轉換。

### 13.4 必須保留的語義

- 模型提出請求 ≠ 取得讀寫權：`WRITE_PROPOSAL`／`UPDATE_PROPOSAL` 只會得到 `REQUIRE_CONFIRMATION`。
- 冪等：同一訊號＋kind＋scope＋version 重送得到同一 `idempotency_key`；version 不同則不同。
- 重入：巢狀觸發必須 `caused_by_request_id` 且 depth+1；上限 2。
- Session 隔離：決策只能套用到同一 request_id 且同一 session 的請求。
- 降級：memory 不可用時回 `DEFER`，不拋例外。
- 可觀測性：三型別都有 `to_dict()`，JSON round-trip 測試通過。

### 13.5 本階段沒有做的事

沒有接入任何執行路徑、沒有改模型、沒有碰 `slot_keys`／`slot_lru`／`_write_count`、沒有實作 IMC／EMC 寫入。介面存在不代表觸發能力已驗證。

## 14. T0-C 接收點映射與最小基線（2026-12-14）

> 基線測試：`Unified-AI-Project/tests/ai/test_stateful_runtime.py`（T0-C 段，9 個新測試）→ **36 passed**、flake8 乾淨。只觀察，不改生成路徑。

### 14.1 實際呼叫鏈（實測）

生產聊天路徑（opt-in，預設關）：

```
chat_routes._advance_stateful_core（chat_routes.py:2062）
 → ChatCoreRuntime.advance(text, session_id, user_id, expected_version)
   → per-session stripe lock + 跨程序檔案鎖（timeout）
   → _load_or_init（CoreState.load → attach_state：model_kind／weights_hash／user_id 檢查）
   → al_step(dt)            （僅當 dt > 0）
   → ai_step(tokens, state) （tokens = hash_token_ids(user_message)；**回傳值被丟棄**）
   → 磁碟版本核對
   → export_state(state).save(state_path)
```

研究／訓練路徑：

```
scripts/probe_qwen_rmt_contract.py、scripts/probe_cross_model_behavior.py → QwenRMTStep.ai_step／al_step
scripts/train_pantry_deduction.py → token_logits／consume／end_turn／cache_write
ai/core/stateful_decoder.py 內部 decode 迴圈（TokenCacheCore 等）→ token_logits／consume／cache_write
```

`token_logits`／`consume`／`end_turn`／`cache_write` **不在**聊天 runtime 路徑上（基線測試以參數化固定）。

### 14.2 能力矩陣

| 接收點／能力 | 狀態 | 證據 |
|---|---|---|
| `CoreStep.ai_step` 回傳值（logits＋state） | **ADAPTABLE** | 介面存在，但 runtime 目前丟棄回傳值（測試固定）；呼叫端接收即可，不需改模型 |
| `ai_step` 內可見的 State 欄位 | **SUPPORTED** | `CoreState` 帶 session_id、user_id、state_version、ticks、weights_hash；測試確認 |
| `StatefulCore.token_logits`／`consume` | **ADAPTABLE** | 介面存在且在 decoder／訓練路徑被呼叫；聊天 runtime 不呼叫 |
| `end_turn`／`cache_write` | **ADAPTABLE**（補充） | 預設 no-op；runtime 不呼叫 |
| Session 隔離（CoreState 層） | **SUPPORTED** | 每 session 檔案＋雙層鎖＋user_id／weights_hash 拒絕外來 state |
| Session 隔離（RMT 模型內部） | **UNSAFE** | `slot_keys`／`slot_lru`／`_write_count` 跨 session 共享（M2 審計）；修好前不得接 hook |
| Task／Step 識別 | **NOT_PRESENT** | `CoreState` 沒有 task_id／step 欄位 |
| 冪等／去重 | **NOT_PRESENT** | 相同文字連送兩回合會各自 advance（測試固定） |
| 取消／逾時 | **REQUIRES_CHANGE** | 鎖有 timeout；`ai_step` 本身沒有 timeout／cancel；核心例外會拋出 runtime，由 route 層吞掉 |
| T2 模型內部訊號 | **NOT_PRESENT** | 全 repo 無對應程式 |
| `QwenRMTStep` 接入生產路徑 | **NOT_PRESENT** | 沒有任何程式實例化 |

### 14.3 基線測量的實際數字

- 一回合＝1 次 `ai_step`；新 session 不呼叫 `al_step`；有時間差的回合＝1 次 `al_step`＋1 次 `ai_step`。
- `ai_step` 回傳值不會出現在 `advance()` 的 provenance dict。
- 核心內 `state_version` 在呼叫時可見且正確；`task_id`／`step` 不存在。
- `ai_step` 拋例外時會向外傳播，state 檔案逐位元不變（runtime 不吞例外；route 層才吞）。
- 相同輸入沒有去重。

### 14.4 已知限制與未解風險

- 基線只證明「介面能否承接」，**不證明模型有記憶需求自我察覺能力**。
- `ai_step` 是否為「模型主動觸發」的位置仍未證實；它也可能只是外部包裝層取得模型輸出的地方。
- 無 `task_id`／`step`／去重／timeout；RMT 共享 metadata 未修。
- 單一 SSM core 的基線；RMT adapter 未接線，不能推定相同。

### 14.5 T0-D 是否可開始

**可以，但範圍受限**：T0-D 可先把 `ai_step` 回傳值映射成 `TriggerSignal`（ADAPTABLE），同時把 task／step 補成呼叫端欄位、去重放在 admission 契約（已具備 idempotency key）。不得把 hook 接到 RMT 共享 metadata，也不得把介面能力寫成模型能力。

## 15. T0-D 結果（2026-12-14）

### 15.1 實作

| Repository | 檔案 | 內容 |
|---|---|---|
| Unified-AI-Project | `apps/backend/src/ai/core/dsdc_trigger.py`（新） | `observe_ai_step()`：只描述回傳值；`claim=return_observed`；`model_request` 目前永遠是 `None` |
| Unified-AI-Project | `apps/backend/src/ai/core/stateful_runtime.py` | `advance(task_id, step_id)`；捕捉 `ai_step` 回傳；provenance 增加 `dsdc_observation` |
| Mainspace | `applications/unified_ai/trigger_contracts.py` | `ReturnObservation`＋`to_trigger()`：只有明確請求才會變成 T1 |

測試：UAP `tests/ai/test_stateful_runtime.py` **41 passed**；Mainspace `tests/test_unified_ai_trigger_contracts.py`＋`test_unified_ai_contracts.py` **33 passed**；flake8 乾淨（UAP）。

### 15.2 D1：來源必須明確區分

- `RETURN_OBSERVED`：已實作並測試。收到 `(logits, state)` 只記錄觀察。
- `MODEL_REQUESTED`：**目前不存在**。`CoreStep` 契約沒有請求通道，所以 `to_trigger()` 對裸回傳一律回 `None`。
- 契約層拒絕「觀察卻帶請求」與「宣稱請求卻沒有請求內容」；T2 仍必須提供 `internal_signal`。
- 不得由 logits 或 state 自動生成 T1／T2：由測試固定。

### 15.3 D2：task／step 識別

- `advance(..., task_id="", step_id=0)` 由呼叫端提供，寫入觀察紀錄；`step_id` 必須是非負整數、`task_id` 必須是字串。
- 測試：不同 session／task／step 的回合各自識別，互不混淆。

### 15.4 D3：只接 Admission，不做記憶 I/O

契約層測試涵蓋：合法請求、stale version、重複請求（idempotency key）、nested trigger、跨 session、memory unavailable（DEFER）、例外、timeout／cancel 能力。

照實記錄：
- **去重在 runtime 仍是 NOT_PRESENT**：相同文字連送兩回合會各自 advance；去重必須由 admission 消費端用 `idempotency_key` 實作。
- **取消／timeout**：鎖有 timeout；`ai_step` 沒有 timeout／cancel → REQUIRES_CHANGE。
- **例外**：`ai_step` 例外會外傳，state 檔案不變（route 層才吞）。
- 沒有接入 IMC／EMC 讀寫。

### 15.5 D4：非干擾性

| 比較項 | 結果 |
|---|---|
| State tensors（觀察開 vs 關） | 逐位元相同 |
| state_version／ticks | 相同 |
| Provenance 欄位 | 除了 `dsdc_observation` 以外完全相同（含 weights_hash、dt_s、created） |
| 觀察建構成本 | 10,000 次 9.3 ms → **0.9 µs／次** |
| 例外／取消行為 | 未改變（既有測試） |
| 生成文字 | 此層沒有解碼迴圈（core 只回 logits），不適用；logits 未被修改 |

### 15.6 一個照實記錄的潛在缺陷（未修）

runtime 儲存的是**傳入的** state，不是 `ai_step` 回傳的 state。SSM core 原地修改所以沒差；但若某個 core（例如 `QwenRMTStep`）回傳**新** state，該回合的更新會被丟棄。建議的一行修法是 `state = core.ai_step(tokens, state)[1]`，但本輪不改生產行為，只記錄。

### 15.7 D5 階段結論

1. 現有 runtime 能接收模型介面的結構化記憶請求？**不能**；目前只能觀察回傳值，請求通道需新增。
2. 是否只有回傳值觀察？**是**。
3. T1 是否已具備實作條件？**契約與接收點已具備，模型端缺少請求格式**（T1 要新增介面通道；本輪未改模型）。
4. T2 是否仍缺模型內部訊號？**是，NOT_PRESENT**。
5. 隔離／去重／取消／錯誤是否足夠？隔離（CoreState 層）足夠；去重與取消不足；錯誤路徑行為不變。
6. 是否值得進下一階段？**值得做 T1 介面原型（不改權重）**，但不得宣稱 L1 已達成。

## 16. 文獻對照（2026-12-14，已核對原文摘要頁）

> 只核對到摘要頁與書目資料；完整方法章節尚未逐篇閱讀，照實標記。

| 文獻 | 版本／來源 | 記憶型態 | 相同點 | 不同點 | 尚待查證 |
|---|---|---|---|---|---|
| Recurrent Memory Transformer（Bulatov et al., NeurIPS 2022） | arXiv 2207.06881（2022-07-14） | memory tokens 加在輸入／輸出，端到端訓練 | 模型內 recurrent memory、跨 segment 狀態 | 無雙容器、無准入層、未分離請求與權限 | 完整方法與實驗設定 |
| MemGPT（Packer et al., 2023） | arXiv 2310.08560（2023-10-12；v2 2024-02-12） | 分層外部記憶＋中斷控制流 | **模型主動管理記憶**、函式呼叫 | 只有外部記憶；模型直接操作；沒有 proposal／admission 分離 | 完整方法 |
| Self-RAG（Asai et al., 2023；ICLR 2024） | arXiv 2310.11511（2023-10-17） | reflection tokens 決定何時檢索 | 模型自行決定何時取用外部知識 | 檢索外部文件；無 IMC、無版本／准入 | 完整方法 |
| Titans（Behrouz et al., NeurIPS 2025） | arXiv 2501.00663（2024-12-31） | 測試時學習的神經長期記憶模組 | 模型內部記憶模組 | 屬權重／測試時學習，不是 runtime state 容器；無外部容器協調 | 完整方法 |
| INKER（Zhou et al., 2026） | IP&M 63(3) 104534；DOI 10.1016/j.ipm.2025.104534 | 內部－外部知識整合與動態檢索時機 | **內部／外部知識整合**是最接近的概念 | 為 RAG 知識整合，不是 runtime state 容器或准入 | **全文不可取得（需訂閱）**：只核對到書目紀錄 |

結論：不能在此宣稱 DSDC 首創。MemGPT 已有模型主動管理外部記憶、Self-RAG 已有自適應檢索、INKER 已涉內外部知識整合；我們的差異集中於「雙容器（runtime state＋外部）＋獨立准入層＋版本／重入契約」，但 INKER 的方法尚未讀到，必須保留。

## 17. T0-E：State 回傳與持久化語意（研究與實作規格，尚未修改程式）

> 缺陷：`stateful_runtime` 儲存的是傳入的 state，不是 `ai_step` 回傳的 state（見 §15.6）。

### 17.1 設計審查結果（六項確認）

| # | 問題 | 實測結果 |
|---|---|---|
| 1 | 各 core 的回傳型態 | 全部回傳 `(logits, CoreState)`；`SlotMemoryCore.ai_step` 另有 `return_trace=True` 的選項，但不改變主回傳 |
| 2 | 原地修改 or 新 state | `GRUCore`、`TurnStoreCore`、`TokenCacheCore`、`SSMCore`、`SlotMemoryCore` 都原地改 `state.tensors[...]`、`state.bump()`、回傳**同一物件**；`QwenRMTStep` 回傳**新 CoreState**（不修改輸入） |
| 3 | `state_out` 是否可為 None | 現有實作都不會；契約型別是 `Tuple[Any, CoreState]`。建議 runtime 把 None 視為契約違反並明確報錯，不得靜默存舊 state |
| 4 | 儲存失敗／版本衝突／例外 | `CoreState.save` 是原子寫入（tensors 再 meta，checksum 同時涵蓋兩者）→ 崩潰殘檔在 `load` 被拒絕，不會被當成正常 state；版本衝突在儲存前就拒絕；`ai_step` 例外時不儲存 |
| 5 | 與 ticks／state_version／weights_hash 的一致性 | `bump()` 遞增 `state_version`；ticks 由 chunk 換算；`weights_hash` 由 state 攜帶並在 `attach_state` 被檢查 |
| 6 | 舊呼叫者相容性 | 採用回傳 state 對五個原地 core 是 no-op（同一物件）；只有 `QwenRMTStep` 行為改變（修好遺失更新）。忽略回傳值的呼叫者不受影響；probe／訓練腳本本來就用回傳值 |

### 17.2 最小修復設計（已依審查修正）

| 驗證項目 | 規則 |
|---|---|
| 回傳值 | 必須是 `(logits, CoreState)` |
| None | 拒絕，明確報錯 |
| state 類型 | 必須符合 `CoreState` 契約 |
| session／user | 必須與原請求一致 |
| weights_hash | 必須符合目前載入的模型 |
| state_version | 不得倒退 |
| ticks | 不得違反既有時間狀態規則 |
| 物件身分 | 依 core 的更新模式判斷，不設全域不變條件 |

更新模式：

- `IN_PLACE`：回傳的 state 必須是原物件（五個既有 decoder core）。
- `REPLACEMENT`：允許新物件，但必須通過完整歸屬與版本驗證（`QwenRMTStep`）。
- 未宣告的 core 預設 `REPLACEMENT`（寧可寬鬆接受合法 state，也不錯誤拒絕）。

**設計時發現的關鍵點**：原地 core 突變後，`previous` 與 `next_state` 是同一個物件，事後比較永遠相等。因此必須在呼叫 `ai_step` **之前**快照身分欄位（model_kind、user_id、session_id、state_version、ticks），驗證時與快照比較。

所有驗證在儲存前完成；任何失敗都不得覆蓋舊 state。

### 17.3 必要的回歸測試（已實作）

1. **非原地 core**：只回傳新 state、不修改輸入的測試 core；兩回合必須延續（輸入 version 0 → 保存 version 1 → 第二回合 ≥2）。
2. **非干擾**：SSM core 的 state tensor 與觀察開／關時逐位元相同（T0-D 測試）。
3. **身分驗證**：cross-session、weights_hash 不一致 → 拒絕且不儲存。
4. **版本倒退與 None／錯誤型別** → 拒絕且不儲存。
5. **IN_PLACE 違規**：原地模式回傳不同物件 → 拒絕。
6. 既有 runtime 測試全數維持通過。

### 17.4 實作結果（2026-12-14）

- `StatefulCore.state_update_mode = "in_place"`；`QwenRMTStep.state_update_mode = "replacement"`。
- `stateful_runtime`：呼叫前快照 → `ai_step` → `_validated_next_state`（`CoreStateInvalid`）→ 觀察紀錄 → 以回傳 state 做版本核對與存檔。
- 證據：replacement 測試中輸入 version 0、保存 version 1（舊語意會保存 0）；6 種非法回傳全部被拒，state 檔案逐位元不變。
- `pytest tests/ai/test_stateful_runtime.py` → **48 passed**；flake8 乾淨。
- 沒有接 T1、沒有改模型、沒有執行 P5-F、沒有 commit。

## 18. T0-L：文獻補充對照（INKER 與鄰近研究）

### 18.1 INKER 目前可確認的內容

已取得（ScienceDirect 頁面，經使用者整理）：
- **IE-KRT**（Internal-External Knowledge Retrieval Trigger）：結合外部問題複雜度與模型生成過程中的**內部信心表徵**，判斷何時觸發檢索。
- **IE-KQF**（Internal-External Knowledge based Query Formulator）：以原始問題＋生成的關鍵 token 形成查詢。
- 四個 QA 資料集；報告平均減少約 40% 檢索次數。
- 書目：Zhou, Tang, Zeng, Zhao (2026), Information Processing & Management 63(3), 104534。

未能取得：
- 完整方法細節、內部信心表徵如何取得（是否需要白盒 hidden states）、訓練需求、消融實驗。
- arXiv 上沒有 INKER 預印本（2026-12-14 以 arXiv API 查證，0 結果）。

### 18.2 修正後的重疊程度

| DSDC 研究面向 | INKER 重疊 |
|---|---|
| 外部訊號參與檢索觸發 | 高 |
| 模型內部訊號參與檢索觸發 | 高 |
| 生成過程中的動態檢索 | 高 |
| 內外部知識共同決定檢索內容 | 高 |
| 兩個獨立、持久化的記憶容器 | 尚未證實 |
| 獨立准入協調層 | 目前未見證據 |
| 跨容器版本、來源、衝突、修復 | 目前未見證據 |
| 記憶生命週期與長期狀態管理 | 尚未證實 |

**「內外部訊號共同觸發檢索」不得再被當成 DSDC 獨有。**

### 18.3 新增的鄰近研究（本輪查到）

- **IKEA**（arXiv 2505.07596，2025-05-12，Huang et al.）：「Reinforced Internal-External Knowledge Synergistic Reasoning for Efficient Adaptive Search Agent」。模型辨識**自己的知識邊界**、優先使用內部知識、內部不足才搜尋；以知識邊界感知的獎勵與資料訓練。與 DSDC 的「模型能否判斷自己缺少記憶」高度相關，必須納入正式對照。
- **S2K**（arXiv 2508.15213，EMNLP 2025 Findings）：內外部知識自選取＋選擇性 SFT，屬同族但較偏領域 QA。

### 18.4 待辦

1. 繼續找 INKER 作者版／機構典藏；未取得前保持「方法概述已讀、全文未讀」。
2. ~~閱讀 IKEA 的獎勵設計與知識邊界判定方法~~（2026-12-14 完成，見 18.5）。
3. 不得在比較完成前宣稱 DSDC 創新性。

### 18.5 IKEA 全文核對（2026-12-14）

來源：ACL Anthology 正式 PDF（Findings of EMNLP 2026，`2026.findings-emnlp.2184`），已抽文字、逐節核對。

**方法（原文）**
- 訓練：GRPO；模型 Qwen2.5-3B／7B（base 與 instruct），含 `-Zero` 變體。
- 動作格式：`<THINK>…</THINK>` ＋ `<SEARCH>[query]</SEARCH>` 或 `<ANSWER>[answer]</ANSWER>`；檢索到的 `<CONTEXT>` 在 loss 中被遮罩。
- 獎勵：Exact Match 獎勵 `rans` ＋ **knowledge-boundary aware reward**：
  - 答對（`rans=1`）時給 `rkb+`，且檢索次數越多扣越多（鼓勵用內部知識）；
  - 答錯（`rans=0`）時給 `rkb-`，鼓勵外部檢索；
  - 設計上 `rkb- ≪ rkb+`，避免過度檢索；附錄實測 `rkb-` 建議約 0.05，太大會讓訓練崩潰。
- 資料建構：以 3 個 Chain-of-Thought 範例 in-context 探測模型自身知識，每題採樣 N 次；**至少答對一次＝Qeasy，否則 Qhard**；訓練集 1:1 混合。
- 測試集同樣分 easy／hard，含 2 個 in-distribution 與 2 個 out-of-distribution 資料集；指標 EM 與有效檢索次數 RT。

**消融（原文 Table 2、3、6、Figure 4）**
- `w/o rkb`（等於 R1 式只靠 EM）：EM 相近，但檢索次數顯著增加。
- `w/o rkb-`：EM 明顯下降，檢索次數大減。
- 只用 easy 資料訓練：檢索與回應長度持續下降，測試時檢索變少、EM 下降；只用 hard：相反；**混合最好**。
- `rkb+` 門檻（0.4／0.6／0.8）相對不敏感；`rkb-` 過大會訓練崩潰。

**與 DSDC 的界線（保留）**
- IKEA 判斷的是「**參數知識能否回答**」，動作是「要不要外部搜尋」；它沒有 runtime state 容器、沒有雙容器、沒有准入層。
- 「是否需要外部搜尋」**不等於**「是否需要記憶」：DSDC 的記憶需求還包含狀態、經歷、承諾、歷史決策等非參數知識。
- 可直接借鏡的是：知識邊界探測的資料建構方式、正負獎勵平衡、以及「easy＝至少答對一次」的**不穩定性風險**（我們設計 L3 時應改以多次一致率而非單次命中標註）。

**目前狀態**：T0-L 的 IKEA 部分已核對；INKER 全文仍未取得；DSDC 創新性仍未經完整查核。

## 19. L3 能力測試規格（2026-12-14）

L3-A～L3-D 規格已寫入 `plans/DSDC_L3_CAPABILITY_TEST_SPEC.md`，並登錄於 W5.1。

- L3-A：五類記憶需求（參數／狀態／經歷／承諾／決策）＋「記憶需求 ≠ 外部搜尋需求」正交維度＋案例 schema／六種條件／種子案例（題庫尚未建置）。
- L3-B：gold 欄位、來源標籤（NONE／IMC／EMC／BOTH／CONFLICT）、多次一致率分層（門檻未校準）、五項能力分開計分、必要指標。
- L3-C：四臂（無記憶／單容器／雙容器無協調／完整 DSDC）與固定條件（同一記憶內容、同一 token 預算）。
- L3-D：程式判定優先、AI 互驗只做語義、六類誤報檢查。
- **T1 介面原型尚未開始**，等 L3 需求分類定稿；沒有訓練模型、沒有接入真實記憶容器。
- INKER 全文缺口保留，T0-L 未標成完成。
