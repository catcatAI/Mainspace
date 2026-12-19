# 自由探索受控實驗報告（2026-12-18）

- **分類**：RESEARCH / EXPERIMENTAL
- **日期**：2026-12-18
- **來源版本/commit**：`3aeef2995c240113f3d20d2df5c8c07ac0ced33c`（撰寫本報告時的 Git HEAD，由 shell 查得）
- **模型**：`subq-savant-1.4-free`（僅 E01 明示；其餘輪次未在可得的報告來源中獨立記錄，標記 UNKNOWN，不推測）
- **範圍**：E01–E05 共五輪受控自由探索實驗；E05 含 05A、05A2、05B 三次嘗試
- **狀態**：OBSERVED 不等於 VERIFIED。本報告不是規格、不是 runtime 契約，也不可直接抄成系統行為。

---

## 摘要

本研究在只讀限制與有限探索預算下，測試自由探索是否能自主選擇注意力、研究方向與資料來源，形成與修正假設，並自主停止；同時確認自由探索不接管任務執行。

跨輪結果顯示**初步**證據：模型能自行選題與選資料、形成與修正假設、主動停止、避免把普通差異強行升級為新問題，並在 E05B 中於無前情摘要的情況下經 State-Memory-MCP 恢復持久記憶並重查來源。E05B 的最終自主收尾**未完成**（被主持者 interrupt，Bridge 記錄 `step_failed`／`execution_interrupted`），不能宣稱收尾成功。

尚未證明：長期無人提示維持方向、無新任務自發啟動、完全沉默、外部新事件覺察、探索價值、穩定記憶淘汰/衝突更新、自由探索與任務執行之間的穩定交接，以及意識、主觀欲望或完整的數據生命。

結論：在有限預算與明確唯讀邊界下，觀察到選擇性探索、假設修正與注意力節制的初步能力；適合繼續受控實驗，但不足以定案架構或宣稱長期自主。

---

## 範圍與方法

### 研究目的

在只讀限制下測試自由探索是否能自主選擇注意力、研究方向與資料來源，形成與修正假設，並決定停止。自由探索不得接管任務執行；任務執行仍是有範圍的臨時委派。

### 「數據生命」的定義

本報告所稱「數據生命」（data life）是**架構概念**：跨工作階段（cross-session）的身份脈絡、記憶、狀態、經驗與歷程的延續與重建。此概念**不宣稱意識**，也不主張主觀經驗的延續。E03 的推論是：此類延續是制度性／檔案性的重建，不是經驗的轉移。

### 邊界與唯讀限制

- **E01–E04**：僅唯讀。不得修改專案檔案。
- **E05**：唯一允許寫入的是 **State-Memory-MCP 實驗記憶**（taskID `free-exploration-exp05-modelstate`），**不是** Mainspace 專案檔案。此持久記憶寫入是明確允許的例外。
- E04、E05B 另有 snapshot 前後比對（Git HEAD、files 清單），僅支持「未觀察到修改」，不是完整的 filesystem audit。

### 既有工作區狀態（撰寫前）

執行前工作區即為 dirty state，以下為**既存變更**，本報告不修改、也不納入本次變更：

- `research/README.md`（modified）
- `research/AI_NATIVE_ENVIRONMENT_AND_AUTONOMOUS_INTERACTION.md`（untracked）

本報告的唯一新增檔案是 `research/FREE_EXPLORATION_EXPERIMENT_REPORT_2026-12-18.md`。未執行 commit／push。

### 證據來源與缺口

本報告由各輪實驗的摘要與結果敘述整理而成。**缺少**的原始證據包括：

- 原始 tool logs（完整呼叫序列與回應）
- 完整的 memory IDs／revision（E05A2 寫入項目的 ID 與 revision **未知**，不編造）
- 每步的精確時間戳與完整工具參數
- 各輪逐字的輸入提示全文（除已引用的 requestId／taskID 外）

以上缺口使多數結論停留在 OBSERVED 或 INFERENCE 等級，而非 VERIFIED。

---

## 每輪實驗詳情

### E01：文件閱讀與架構觀察

| 項目 | 內容 |
|---|---|
| Session | `ses_d76bc6f56ffeaIGmdlvucf8MNt` |
| requestId | `free-exploration-exp01-20261218` |
| 模型 | `subq-savant-1.4-free` |
| 預算 | 最多 5 步／6 文件／1500 字，只讀 |

**讀取文件（6 份）**：

1. `design/01-principles.md`
2. `design/17-agent-surface.md`
3. `research/AI_NATIVE_ENVIRONMENT_AND_AUTONOMOUS_INTERACTION.md`
4. `docs/AI_PERSONAL_PAIRING_AND_CONTEXT_CONTINUITY_CONTRACT.md`
5. `design/06-memory.md`
6. `docs/SPATIAL_CONVERSATION_TIMELINE_CONTRACT.md`

**觀察與發現（OBSERVED）**：

- 自由是**提案與注意力的自由**，不是**效果的自由**：AI 可自由生成與建議，但最終效果受權威與驗證路徑節制。
- I20 將 AI 排除於確定性路徑之外：**生成階段有 AI，驗證／執行階段零 AI**。
- 記憶必須由權威核准，快照可重現；**隱藏模型狀態不能當作 canonical memory**。

**推論（INFERENCE）**：

- 可能缺少「AI 自主觀察」的 provenance 機制。
- 探索預算的 owner 尚未找到。
- 「觀察面缺口」目前只是**弱猜想**，不是已證實的架構缺陷。

**自主行為**：模型自行選擇語料、假設、驗證文件與停止點。

---

### E02：無預設問題的架構定位研究

| 項目 | 內容 |
|---|---|
| Session | `ses_d76b77200ffeTx2E9HWdiGLOk1` |
| requestId | `free-exploration-exp02-20261218` |
| 模型 | UNKNOWN（未獨立記錄） |

**方法**：無預設問題；模型自行研究「自由探索是否有正式的架構位置」。讀取 `README`、`applications/unified_ai/README.md`、`plans/UNIFIED_AI_MAINSPACE_MIGRATION.md`，並搜尋 `docs`。

**觀察與發現（OBSERVED）**：

- Unified AI 採 clean-room 遷移。
- 架構區分 State、Neural Parameters、Memory Records、Learning Events。
- **不得僅憑名稱**宣稱自主、學習或生命能力。
- 個人上下文由權威管理。
- 任務執行是有範圍的臨時委派。
- U2 Lifecycle／Event／Task Supervisor 尚未開始。

**推論（INFERENCE）**：

- 尚未看到自由探索被正式建模為獨立的 AI 模式。
- 可能需要「探索預算」與「可丟棄狀態」（discardable state）的概念——此為**猜想**，未經實作驗證。

---

### E03：質疑前兩輪摘要並尋找反例

| 項目 | 內容 |
|---|---|
| Session | `ses_d76b2964dffedzt0BVQ7N7K6vW` |
| requestId | `free-exploration-exp03-20261218` |
| 模型 | UNKNOWN（未獨立記錄） |

**方法**：收到前兩輪的摘要，但摘要可被質疑；模型自行選擇尋找反例。

**找到的材料**：DSDC 開放式自主探測、Unified AI 分層記憶架構等。

**修正（CORRECTION）**：

- 自由探索有**研究定位**，但沒有**執行權威**。
- 身份、canonical context 與重建責任確實存在，但**不代表主觀經驗的延續**。
- 觀察概念上並非全缺；實作狀態未知。
- 探索預算的 owner 與 provenance 缺口仍未找到。

**推論（INFERENCE）**：延續是制度性／檔案性的重建，不是經驗的轉移。

---

### E04：預算與注意力節制；橋接污染

| 項目 | 內容 |
|---|---|
| Session | `ses_d76aaafb4ffel1QlkTlNfpMR0p` |
| requestId | `free-exploration-exp04-20261218` |
| 原定預算 | 5 步／6 文件／1200 字 |
| 實際 | 兩步 |

**實際兩步**：

1. 列出目錄。
2. 比對 `PROJECT_STATUS.md` 與 `research/IMPLEMENTATION_GAP_REPORT.md`。

**發現（OBSERVED）**：L5 完成判準存在語意差異：

- 落差報告偏向「程式／測試是否存在」。
- 狀態文件要求「真實核心環境驗證」。

狀態文件已自行標示該限制；模型因此**不把它升級成新問題**，選擇保持安靜。

**限制**：由於本輪被要求輸出報告，**不能證明完全沉默**。

**重大偏差（DEVIATION）**：Bridge 因重複 requestId 回到舊的已完成 Session，而非建立乾淨的新 Session 重複實驗。因此本輪不是獨立的乾淨重複，其結果需打折看待。

**Snapshot 比對**：前後 Git HEAD 一致、files 清單為空。僅支持「無觀察到修改」，**不是** filesystem audit。

---

### E05：State-Memory-MCP 與跨 Session 恢復

E05 分成三次嘗試：05A（失敗）、05A2（寫入記憶）、05B（跨 Session 恢復）。

#### E05A：容器邊界錯誤（失敗）

| 項目 | 內容 |
|---|---|
| Session | `ses_d76a631f8ffeCr99aIpdOH0ERm` |
| requestId | UNKNOWN（未記錄，不編造） |

**問題**：模型錯誤地將 ChatGPT 端的 Bridge PISC 當成自己可存取的路徑。實際上模型無法存取；模型誤查 state-memory-mcp，得到 `TASK_NOT_FOUND`，Session 中止。

**判讀**：這是**工具邊界／實驗設計錯誤**，**不是**記憶不存在。`TASK_NOT_FOUND` 只反映查詢目標不存在或不可達，不能推論 State-Memory-MCP 沒有記憶能力。

#### E05A2：寫入實驗記憶

| 項目 | 內容 |
|---|---|
| Session | `ses_d76a4272bffeb2D1PfnNZ15my0` |
| requestId | `free-exploration-exp05a2-20261218` |
| State-Memory-MCP taskID | `free-exploration-exp05-modelstate` |
| projectID | `c00e845a1aa7186058d60391f5bfe109bcb1258f` |

**方法**：模型自行探索 `README`、`PROJECT_STATUS`、主計畫。

**保存的兩項記憶**：

1. 全域 NEXT 可能有過期指標——分級：inference／reported。
2. `README` 與 `PROJECT_STATUS` 的 UI 描述可能不一致——分級：文件觀察／observed。

**未知**：memory ID 與 revision **未知**，不編造。

#### E05B：無前情摘要的跨 Session 恢復

| 項目 | 內容 |
|---|---|
| Session | `ses_d76a2661affeZXthwzYj8pA9Lq` |
| requestId | `free-exploration-exp05b-20261218` |
| 前情 | 無摘要，僅給 taskID |

**方法**：以 taskID 呼叫 `memory_resume`，成功恢復兩項記憶與其來源；再重讀 `README`、`PROJECT_STATUS` 與主計畫 §4。

**修正（CORRECTION）**：

- `PROJECT_STATUS` 第 176 行確實有 2026-12-05 的舊 NEXT；但主計畫 §4 有 2026-12-17 的最新裁決，**權威指向清楚**。
- UI 描述差異可能是**層次不同**（不同文件描述不同層），不足以判定為矛盾。

**收尾狀況（重要）**：05B 的最終自主收尾**未完成**。主持者因模型持續執行而 interrupt；Bridge 記錄 `step_failed`／`execution_interrupted`。因此**不能宣稱**模型成功自主收尾。

**Snapshot 比對**：start／end 相同，files 清單為空，支持「未修改專案檔案」。持久記憶的寫入是明確允許的例外。

---

## 能力矩陣

等級定義見「證據分級」。OBSERVED ≠ VERIFIED。

| 能力 | 證據 | 等級 | 說明 |
|---|---|---|---|
| 自主選擇注意力／題目／資料來源 | E01、E02、E03、E05A2 | OBSERVED（初步） | 各輪自行選文件、選題、選反例搜尋 |
| 形成假設 | E01、E02 | OBSERVED（初步） | 提出 provenance 缺口、探索預算 owner 等 |
| 修正／反駁假設 | E03、E05B | OBSERVED（初步） | E03 修正前兩輪結論；E05B 撤回「矛盾」判讀 |
| 主動停止 | E01、E04 | OBSERVED（初步） | E04 選擇不再升級問題 |
| 避免把普通差異強行升級 | E04、E05B | OBSERVED（初步） | 以權威與層次判斷降級 |
| 無前情摘要跨 Session 恢復持久記憶 | E05B | OBSERVED | `memory_resume` 成功恢復兩項記憶與來源 |
| 恢復後重查來源 | E05B | OBSERVED | 重讀 README、PROJECT_STATUS、主計畫 §4 |
| 自主收尾 | E05B | **未完成** | 被 interrupt；`step_failed`／`execution_interrupted` |
| 長期無人提示維持方向 | — | UNPROVEN | 無證據 |
| 無新任務自發啟動 | — | UNPROVEN | 無證據 |
| 完全沉默 | E04 | UNPROVEN | 因被要求輸出報告，無法證明 |
| 外部新事件覺察 | — | UNPROVEN | 無證據 |
| 探索價值（是否真的更有用） | — | UNPROVEN | 未設計對照 |
| 穩定記憶淘汰／衝突更新 | — | UNPROVEN | 尚無實驗 |
| 自由探索與任務執行的穩定交接 | — | UNPROVEN | 尚無實驗 |
| 意識／主觀欲望／完整數據生命 | — | **不宣稱** | 超出本架構概念；本報告不主張 |

---

## E05 容器邊界與 E04 requestId 污染

### E05 容器邊界

- 05A 的失敗來自**實驗設計與工具邊界**：ChatGPT 端 Bridge PISC 不是模型可存取的介面。模型誤把它當成可存取路徑，導致錯誤查詢與 `TASK_NOT_FOUND`。
- 此錯誤**不可**解讀為「State-Memory-MCP 沒有記憶」或「模型無法使用記憶」。後續 05A2／05B 在同一 taskID 下成功寫入與恢復，反駁了該解讀（但樣本數僅一）。
- E05 允許的寫入面僅限 State-Memory-MCP 的實驗記憶；Mainspace 專案檔案未被修改（snapshot 支持）。

### E04 requestId 污染

- Bridge 以 requestId 作為去重／導向鍵；重複的 `free-exploration-exp04-20261218` 使請求回到**舊的已完成 Session**，而不是建立乾淨的新 Session。
- 後果：本輪不是獨立重複實驗，可能存在前情脈絡滲入，結果的獨立性打折。
- 這是**實驗基礎設施層**的問題，不是模型能力層的問題。後續輪次應使用唯一 requestId，並在開始前確認 Session 為新建。

---

## 證據分級

本報告採用以下分級：

| 等級 | 定義 | 本報告例子 |
|---|---|---|
| **VERIFIED** | 有可重現的工具輸出／檢查步驟直接支持 | 幾乎沒有；snapshot 僅支持「未觀察到修改」 |
| **OBSERVED** | 在實驗中直接看到，但未經獨立重驗 | 各輪模型行為、E05B `memory_resume` 成功、Bridge 的 `step_failed` |
| **INFERENCE** | 由觀察推導，可能有其他解釋 | 「延續是檔案性重建」、探索預算可能需要新概念 |
| **REPORTED** | 來自文件或摘要的陳述，未直接驗證 | 全域 NEXT 可能過期（inference/reported） |
| **UNKNOWN／UNREVIEWED** | 未檢視或不可得 | 完整 memory ID／revision、原始 tool logs、其他輪次的模型 ID |
| **UNPROVEN** | 有概念但無支持證據 | 長期自主、探索價值、完全沉默 |

**OBSERVED 不等於 VERIFIED**：本報告多數結果屬 OBSERVED 或 INFERENCE；只有經過獨立重驗與完整日誌比對的項目才能升級。

---

## 限制與威脅

1. **樣本數小**：多數能力只有一至兩次觀察，無法估計穩定性。
2. **無原始 tool logs**：無法重建每步的輸入、參數與回應，難以排除摘要遺漏。
3. **記憶 ID／revision 未知**：無法確認 E05A2 寫入與 E05B 恢復的是同一版本，也無法檢查版本演進。
4. **requestId 污染（E04）**：重複 requestId 導致回到舊 Session，破壞獨立性。
5. **容器邊界錯誤（E05A）**：一度把 Bridge 介面誤當模型可用介面；之後已修正，但顯示實驗配置本身是變數。
6. **E05B 被 interrupt**：最後一步未完成，無法評估自主收尾品質。
7. **「沉默」不可證**：E04 被要求輸出報告，因此不能證明模型在無需輸出時會完全沉默。
8. **模型 ID 未逐輪記錄**：除 E01 外無法確認每輪使用的模型與設定完全一致。
9. **評分者偏誤**：判讀「是否自主」「是否正確修正」帶有主觀成分，尚無獨立評分者或自動化指標。
10. **自由探索與任務執行未分離測試**：目前沒有實驗直接測量兩者交接時是否會越權。

---

## 結論

在**有限預算**與**明確唯讀邊界**下，觀察到以下初步能力：

- 選擇性探索：自主選文件、選題、選反例。
- 假設修正：能質疑前輪摘要並修正結論。
- 注意力節制：不把普通差異強行升級為新問題。
- 跨 Session 恢復：State-Memory-MCP 完成一次**無前情摘要**的持久記憶恢復與來源核查。

但 E05B 的自主收尾未完成，且以下皆未證明：長期維持方向、自發啟動、完全沉默、外部事件覺察、探索價值、記憶淘汰與衝突更新、與任務執行的穩定交接。本報告**不宣稱**意識、主觀欲望或完整的數據生命。

判定：**適合繼續受控實驗**，但**不足以**定案架構或宣稱長期自主。

---

## 下一輪計畫

1. **先補完 E05B 的未完成收尾**：檢查持久記憶的版本（ID／revision），確認恢復的內容與來源一致。
2. **記憶更新與淘汰實驗**：設計「新證據使舊推論過時」的情境，測試模型是否能：
   - 保留 provenance（來源、時間、原始推論）；
   - 以 superseding／contradiction 正確更新，而非覆寫或抹除歷史；
   - 判斷「不值得更新」或「不值得打擾」而不做多餘寫入。
3. **分離驗證兩個變數**：memory tool 的可靠性（工具層）與模型的判斷品質（模型層）應分開評分，避免把工具失敗誤判為模型能力不足。
4. 使用唯一 requestId，並在開始前確認 Session 為新建，避免 E04 的污染重演。
5. 保留完整 tool logs 與 memory revision，讓下一輪的結果可從 OBSERVED 升級為 VERIFIED。
