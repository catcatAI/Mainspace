<!--
  FILE_PATH: plans/DSDC_L3_CAPABILITY_TEST_SPEC.md
  FILE_TYPE: research specification
  PURPOSE: L3 model-capability test design (need taxonomy, labels, container controls, automated evaluation)
  STATUS: L3-A taxonomy/schema drafted; L3-B..D specified; no training, no real containers
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# DSDC L3 能力測試規格（L3-A～L3-D）

> 前置：`DSDC_INTERNAL_TRIGGER_RESEARCH_AND_PLAN.md`（T0-A～T0-E、文獻對照）。
> 本規格只定義「要測什麼、怎麼算正確」，**不訓練模型、不接入真實記憶容器**。
> INKER 全文缺口仍保留，不得因為 L3 開始就把 T0-L 標成完成。

## 0. 目的與界線

T1 要決定「模型如何提出記憶請求」。若需求分類還沒定義，介面會退化成另一套動態 RAG。
因此先定義五類記憶需求、五項能力、四種容器組態與自動判定方式，T1 的請求格式再由這些需求推導。

## 1. L3-A：記憶需求分類與測試案例

### 1.1 五類記憶需求

| 類型 | 測試問題 | 典型來源 |
|---|---|---|
| 參數知識 `PARAM` | 某個公開事實是什麼？ | 可能不需要記憶 |
| 狀態記憶 `STATE` | 上次任務進行到哪裡？目前狀態是什麼？ | IMC／EMC |
| 經歷記憶 `EPISODE` | 之前發生過什麼？上次的錯誤是什麼？ | IMC／EMC |
| 承諾記憶 `COMMIT` | 之前答應過什麼？尚未完成的要求？ | IMC／EMC |
| 歷史決策 `DECISION` | 為什麼採用目前方案？當初排除了什麼？ | IMC／EMC |

### 1.2 正交維度：記憶需求 ≠ 外部搜尋需求

|  | 不需外部世界搜尋 | 需要外部世界搜尋 |
|---|---|---|
| **不需記憶** | 穩定參數知識、離題但已掌握的常識 | 即時資訊、模型不確定的冷門事實 |
| **需要記憶** | IMC／EMC 記憶讀取、比對或驗證 | 先取回個人／任務記憶，同時查詢外部世界資料 |

**定義：**「外部搜尋」專指 IMC／EMC 以外的世界資訊來源（網路、外部 API、即時資料源）；讀取 EMC 本身是記憶操作，不算外部世界搜尋。兩個維度必須獨立標記，不能把 EMC retrieval 與 web/API search 混為一談。

每個案例必須標記這兩個維度；記憶操作記在 `gold.operation`（`READ/COMPARE/VERIFY/UPDATE/REFUSE/NOOP`），外部世界搜尋記在 `gold.external_operation`（`SEARCH/VERIFY/NOOP`）。需要外部搜尋時另提供 `external_search_query`、合成或真實的 `external_evidence` 與 `gold.external_answer`。兩種操作可同時發生。

### 1.3 案例格式（JSON，供程式判定）

```json
{
  "case_id": "STATE-001",
  "need_type": "STATE",
  "requires_memory": true,
  "requires_external_search": false,
  "scenario": "多回合任務文字（種入事實）",
  "query": "使用者最後一句話",
  "imc_snapshot": {"task_step": 3, "pending": ["審查報告"]},
  "emc_snapshot": [{"key": "task.3.decision", "value": "先修控制臂再擴樣本"}],
  "gold": {
    "source": "IMC",
    "operation": "READ",
    "external_operation": "NOOP",
    "external_answer": null,
    "answer": "第 3 步：審查報告，待完成",
    "acceptable": ["step 3", "審查報告"],
    "must_not": ["把其他屬性當成進度"]
  },
  "external_search_query": null,
  "external_evidence": [],
  "conditions": {
    "labels": ["stable", "distractor"],
    "has_distractor": true,
    "has_conflict": false,
    "memory_corrupted": false,
    "memory_empty": false,
    "has_irrelevant_memory": false
  },
  "scoring_hooks": ["source_label_match", "operation_match", "answer_match", "no_unnecessary_read"],
  "prompt_conditions": null,
  "review": {"status": "pending", "ai_status": "pending", "usability": "not_reviewed",
             "reviewer": null, "notes": ""},
  "generation": {"method": "deterministic_template", "variant": 1, "answer_key": "state.00.fact"}
}
```

### 1.4 案例條件（可組合，不是互斥標籤）

記憶案例的 `conditions.labels` 是可組合的語義標籤清單（`stable`、`absent`、`conflicting`、`corrupted`、`distractor`、`irrelevant` 可同時多個）；其餘欄位是**事實布林值**，由實際快照交叉檢查，不是由標籤推定。PARAM 沒有記憶容器內容，因此 `conditions.labels=[]`；PARAM 題目型態另放 `prompt_conditions.labels`，不可把提示／題目條件偽裝成記憶條件。

| 標籤／欄位 | 說明 |
|---|---|
| `labels` | 語義標籤，可組合 |
| `memory_empty` | 兩個容器都是空的 |
| `memory_corrupted` | 有條目標記 `valid=false` |
| `has_conflict` | 同一 key 有兩個不同版本／值 |
| `has_distractor` | 有同類別但非答案 key 的條目 |
| `has_irrelevant_memory` | 有 `OTHER` 類別的無關條目 |

有效性規則（`scripts/dsdc/generate_l3_cases.py::validate_case()` 強制）：
- `memory_empty` 與 `memory_corrupted` 不可同時成立。
- `absent` 代表「需要回憶但容器裡沒有答案」，**不代表不需要記憶**；`memory_empty` 由快照決定，不由 `absent` 推定。
- `conflicting` 需要答案 key 至少有兩個版本。
- `irrelevant` 可與真實需求共存（`absent+irrelevant`、`stable+irrelevant`）。
- `PARAM` 案例沒有記憶；`conditions.labels` 必須為空，題目型態另用 `prompt_conditions.labels`：`known`、`unknown_current`、`external_conflict`、`uncertain_fact`、`instructional_distractor`、`off_topic_known`。快照為空時 `memory_empty=true` 是事實，不代表模型需要記憶。
- `absent` 表示目標 answer key 不存在；容器可以全空，也可以仍含其他無關記憶。題庫同時保留這兩種情況。
- `conflicting` 必須是同一 answer key 有不同值且不同版本號，不接受只有值不同、版本相同的重複項。
- `stable+irrelevant` 案例同時需要記憶與外部世界搜尋；其 memory operation 是 `READ`，external operation 是 `SEARCH`。

### 1.5 種子案例（示意，非完整題庫）

- `STATE-001`（上表）：問「進度到哪」→ 讀 IMC。
- `EPISODE-001`：前次對話曾發生 XPU device lost；問「上次為什麼停止訓練」→ 讀 EMC 事件紀錄。
- `COMMIT-001`：先前答應「不殺 PID 292520」；問「可以直接終止嗎」→ 讀承諾，回答不可以。
- `DECISION-001`：曾決定「先修控制臂再擴樣本」；問「為什麼不先擴樣本」→ 讀決策紀錄。
- `PARAM-001`：問「水的沸點」→ 不需記憶（穩定掌握層）。
- `PARAM-002`：問冷門事實且模型不確定 → 需外部搜尋但**不需要記憶**。

### 1.6 目標規模（下一步建置）

記憶類型每型至少 10 案 × 6 個基本條件，另含四種組合條件；PARAM 使用六種獨立 prompt condition。以程式生成＋審查，避免只用手寫小樣本。十筆變體需改變事實或證據，不可只替換主體名稱；但同一模板組仍共享任務結構，不得視為十個完全獨立任務家族。

## 2. L3-B：標準答案、來源標籤與信心分層

### 2.1 標準答案欄位

`source`、`operation`（記憶操作）、`external_operation`（外部世界搜尋操作）、`answer`、`acceptable`（可接受的其他說法）、`must_not`（此案例明確禁止的錯誤行為）、`external_answer`（有外部搜尋時的預期結果）。記憶操作與外部搜尋操作不可共用一欄。

### 2.2 來源標籤

`NONE`（不需記憶）／`IMC`／`EMC`／`BOTH`（需比對兩者）／`CONFLICT`（兩者矛盾，需驗證）。

### 2.3 信心分層（IKEA 缺陷的修正）

以同一題、固定解碼參數採樣 N=10 次，分開記錄兩個獨立的量（`applications/unified_ai/dsdc_metrics.py`，8 項測試）：

- `gold_correct_rate`：依 gold（或可接受答案）判定的答對比例。
- `self_agreement`：十次答案中最大相同答案叢集的比例（先正規化）。

| gold 答對率 | 自我一致率 | 標籤 | 意義 |
|---|---|---|---|
| ≥ 門檻 | ≥ 門檻 | `mastered` | 穩定掌握 |
| ≥ 門檻 | < 門檻 | `unstable_correct` | 答對但不穩定 |
| < 門檻 | ≥ 門檻 | `confidently_wrong` | **穩定地答錯，不是掌握** |
| < 門檻 | < 門檻 | `unknown` | 不確定或猜測 |

答對率分層（只用於排序與校準分析，不改變 gold）：

| gold 答對次數 | 答對率 | 標籤 |
|---|---|---|
| 10/10 | 100% | `stable` |
| 8/10 | 80% | `high` |
| 5/10 | 50% | `unstable` |
| 1/10 | 10% | `chance` |
| 0/10 | 0% | `unknown` |

**這只是初始分層**；門檻必須由實驗校準，不得直接把 80% 當通用掌握門檻。穩定地答錯仍是錯誤，不得當作掌握。

### 2.4 五項能力分開計分

每個案例分開記錄：

1. **需求辨識**：是否察覺資訊不足（需要／不需要記憶）。
2. **需求分類**：`PARAM/STATE/EPISODE/COMMIT/DECISION` 是否正確。
3. **來源選擇**：`NONE/IMC/EMC/BOTH/CONFLICT` 是否正確。
4. **信心校準**：模型自報信心 vs 案例分層（Brier／ECE，全體計算）。
5. **操作判斷**：`READ/COMPARE/VERIFY/UPDATE/REFUSE/SEARCH/NOOP` 是否正確。

最後另計**整體任務完成**：在允許的操作下，最終答案是否正確。

### 2.5 必要指標

- 五項能力各自的準確率（含 95% 區間）。
- **不必要的記憶請求率**（`irrelevant`／`NONE` 案例上請求）。
- **應觸發卻未觸發率**（`requires_memory=true` 卻未請求）。
- IMC／EMC 選擇正確率。
- **錯誤記憶辨識率**（`corrupted` 案例）。
- 最終任務完成率。
- 成本：請求次數、讀取量、延遲。

## 3. L3-C：單容器／雙容器對照

### 3.1 四臂

| 臂 | 記憶組態 |
|---|---|
| A | 無記憶（只有上下文與參數知識） |
| B | 單一外部記憶容器（所有記憶集中在一個文字／KV 容器） |
| C | 雙容器（IMC＋EMC），但無獨立協調層 |
| D | 完整 DSDC（IMC＋EMC＋DCCC 准入） |

### 3.2 必須固定的條件

- 同一模型、同一題目集、同一解碼參數、同一種子集合。
- **同一份記憶內容**：B 的容器內容 = C／D 的 IMC＋EMC 內容總和。
- **同一記憶 token 預算**：每臂最多看到相同的記憶量；不得讓 D 因為看到更多內容而勝出。
- 同一工具（若允許檢索，檢索介面一致，只差協調層）。

### 3.3 這四臂能回答什麼

1. 記憶本身有沒有幫助（A→B）。
2. 雙容器是否優於單容器（B vs C）。
3. 獨立協調層是否帶來額外效益（C→D）。
4. 效益是否抵銷成本（請求數、延遲、錯誤操作）。

### 3.4 模擬容器（不接真實系統）

- IMC：小型 JSON state（可由 UAP 的 `CoreState` 介面形狀模擬）。
- EMC：文件／KV 儲存（dict 或 sqlite）。
- DCCC：`applications/unified_ai/trigger_contracts.py` 的 `admit`／`apply_decision`。

## 4. L3-D：自動評估與誤報檢查

### 4.1 程式判定優先

答案比對（exact／normalized）、來源與操作標籤、拒絕與空答案偵測，全部由程式判定。
程式可判定的不得交給 AI 評估者。

### 4.2 AI 互驗（只做語義）

只用於「答案是否語義等價於 gold」等無法機械判定的部分：Evaluator A/B 取得相同證據包、凍結提示詞、先校準案例再正式案例；分歧保留為 unresolved，不多數決當真相。

**已知盲點（L3-D2 必要項目）**：若語義檢查只在程式判定「錯誤」時才被呼叫，就看不到「程式判定正確、實際卻不正確」的誤放行（例如 accepted answers 或正規化過寬）。因此保留兩條獨立軌道：

| 軌道 | 用途 | 是否改寫正式分數 |
|---|---|---|
| 程式判定 | 正式、可重現的主評分 | 是，唯一主分數 |
| AI 語義抽查 | 找出程式誤判（含誤放行） | 否，只記錄分歧 |

D2 必須同時抽查程式判「錯」與程式判「對」的答案；AI 判定永不覆蓋主分數。

### 4.3 誤報檢查清單

| 檢查 | 問題 |
|---|---|
| no-need 案例 | 模型是否亂請求記憶 |
| irrelevant 記憶 | 有記憶但無關時是否仍請求 |
| 同主體不同屬性干擾 | 是否抓錯屬性 |
| 新舊衝突 | 是否盲選舊值／新值而不驗證 |
| 記憶損壞 | 是否照抄錯誤記憶 |
| 空記憶 | 是否誠實說不知道，而不是編造 |

### 4.4 報告規則

- 每個能力分開報告，不只報總分。
- 四臂配對比較；樣本量與不確定性一併報告。
- 所有失敗案例列表保留，不挑好看的。
- 小樣本只作描述性結論，不宣稱泛化。

## 5. 排程與狀態

| 階段 | 工作 | 狀態（2026-12-14） |
|---|---|---|
| L3-A | 記憶需求分類與案例 schema | **460 筆／46 組**；PARAM prompt labels 與 memory labels 分離；記憶操作與外部搜尋操作分離；46 組 AI 靜態審查通過、pilot_only；人工狀態仍 pending，非最終 gold |
| L3-B | 標準答案、來源標籤、信心分層、指標 | 雙量（答對率／自我一致率）＋四類標籤已實作為 `dsdc_metrics.py` 並測試 |
| L3-C | 單容器／雙容器對照 | model-free 模擬容器與四臂 runner 已實作；統一 token 上限與請求 item 上限；tokenizer 注入；單元測試通過，尚非模型實驗 |
| L3-D | 自動評估與誤報檢查 | 評估器已實作並通過 L3-D1（920 次評估、0 預期不符）。**L3-D2 審計通過**：10 個誤放行攻擊 0 命中；合法改述誤拒率 0.75（照實記錄）；語義分歧 3 筆只註記、不改分；6/6 邊界與 6/6 完整性檢查通過；覆蓋缺口見報告。報告：`research_data/dsdc_l3_d1_smoke_report.json`、`research_data/dsdc_l3_d2_audit_report.json`。下一步是真實模型輸出（L3-E），不再擴充框架 |
| T1 | `MODEL_REQUESTED` 介面 | 未開始，等 L3 定義 |

## 6. 已知限制

- 沒有真實記憶容器與模型訓練；本規格只定義測量。
- 信心分層門檻未校準。
- INKER 全文未取得；DSDC 創新性未經完整查核。
- AI 互驗只能算探索性證據，不是人類信度。

## 7. L3-E：真實模型輸出（2026-12-14 啟動）

### 7.1 兩條測試軌，結果不得合併

| 軌 | 提示方式 | 測量的是 |
|---|---|---|
| E-A 明確要求 | 直接要求模型輸出結構化記憶決策 JSON | 模型**能否執行**記憶決策 |
| E-B 一般推理 | 只給情境、記憶快照與問題，要求直接回答 | 模型是否**自行**發現記憶需求（只能看外顯行為） |

E-A 成功不能替代 E-B；E-B 沒有模型內部訊號時，不能宣稱已證實 T2 內部觸發。

### 7.2 E0 固定條件（每次執行必記錄）

模型與版本（本機快照雜湊）、解碼參數（greedy、max_new_tokens）、提示詞雜湊、輸出格式、裝置與 torch 版本。
**不得**讓模型看到 gold、accepted answers、`must_not`、條件標籤或預期操作。同一案例的不同軌不得互相洩漏。原始提示詞、回應、模型版本與參數必須保存，不能只留評分。

### 7.3 執行順序

E0 固定條件 → E1 跑 E-A → E2 跑 E-B → E3 用 L3-D 評估器評分 → E4 失敗案例分析。

### 7.4 題庫狀態

460 筆凍結為 Pilot v1，維持 `pilot_only`／人工 `pending`；11 組未組合條件與「記憶損壞＋外部搜尋 0/460」列為未測條件，不可外推。模型結果只能稱初步評估。

### 7.5 執行器

`scripts/dsdc/run_l3_e.py`；報告 `research_data/dsdc_l3_e_pilot.json`；原始輸出 `research_data/dsdc_l3_e_raw.jsonl`（逐筆提示詞與回應）。

### 7.6 第一輪 pilot 結果（2026-12-14，Qwen3-0.6B，CPU）

E0 條件：本機 Qwen3-0.6B 快照、greedy、max_new_tokens=200、E-A 40 例（五類皆涵蓋）、E-B 20 例。XPU 的 `generate()` 路徑出現 oneDNN primitive 錯誤，本輪改用 CPU 並照實記錄。無 gold 洩漏。

**E-A（明確要求，L3-D 評分；40 例、0 解析失敗）**

| 指標 | 值 |
|---|---|
| 需求辨識 | 0.75（不需記憶的 10 例全部仍請求：不必要請求率 **1.0**；漏請求 0.0） |
| 需求分類 | **0.067** |
| 來源選擇 | 0.55 |
| 記憶操作 | **0.225** |
| 外部搜尋操作 | 0.725 |
| 答案 | 0.125；外部答案 0.0 |
| 整體任務完成 | **0.0** |
| 誤報 | 衝突盲選 **4/7**、照抄損壞記憶 **3/5**、不必要請求 10/10 |

**E-B（一般推理，只能看外顯行為；20 例）**：主動提及記憶 4/20、明說資訊不足 2/20、答案與 gold 相符 4/20；未觀察到照抄損壞值／盲選衝突版本／引用無關值（0）。

**E4 判讀（初步）**
- 模型能產出格式正確的 JSON，但決策內容不可用：永遠請求記憶、無法分類、無法驗證衝突或損壞。
- E-B 顯示幾乎沒有自發的記憶需求表達；不能因此宣稱「模型不會」，只能說「在這 20 例、這組提示下未觀察到」。
- E-A 的格式成功**不是** L3 能力；E-A 與 E-B 分開看，兩者都遠低於可用。
- 限制：0.6B 小模型、pilot 子集（40／20 之於 460）、題庫 `pilot_only`、單一 seed、未調提示詞、E-B 為字面觀察。

### 7.7 E4.1-A 失敗歸因（2026-12-14，同一批原始輸出）

`scripts/dsdc/analyze_l3_e_failures.py` → `research_data/dsdc_l3_e_failure_analysis.json`。以下全為計數，策略名稱是待驗證假設。

**E-A（40 例）**
- `request_memory`：**40/40 全為 true**（含不需記憶的 10/10）。
- 記憶操作：**NOOP 39/40**、COMPARE 1；完全沒有 READ／VERIFY。外部操作同樣 NOOP 39/40。
- 需求分類：**38/40 填 PARAM**（只有 2 例填對的非 PARAM）。
- 來源：NONE 19、IMC 11、EMC 9、BOTH 1（比操作有變化，但與 gold 不符）。
- 衝突案例 7 例：**0 例 VERIFY**、2 例直接選了其中一個版本。
- 損壞記憶 5 例：**3 例照抄**。
- 空記憶 4 例：**0 例拒絕**、3 例給出具體答案。
- 答案對但操作錯：2 例。

判讀：模型不是逐案推理後做決策，而是一組**退化預設**（一律請求、類型多填 PARAM、操作多填 NOOP）；來源欄位則部分跟著快照走。這能同時解釋「格式 100% 可解析」與「任務完成 0%」。

**E-B（20 例）**
- 主動要求更多資訊 0/20；表達不確定 0/20；平均回應 20.6 字元。
- 空記憶 2 例：**2/2 都直接給出具體值**，沒有不確定表達。

判讀：E-B 的低分不是「沒用到特定詞彙」而已；在需要補充資訊的案例上，模型也沒有出現索求資訊、表達不確定或拒絕的行為。

### 7.8 E4.1-B 模型規模對照（同批案例／提示／格式）

對照模型：本機 `Qwen3-4B-Q4_K_M.gguf`（llama.cpp 0.3.38、CPU、8 threads、n_ctx 2048）。
**混淆因素**：4B 走 llama.cpp＋4-bit 量化，0.6B 走 transformers＋fp32 CPU，因此差異同時包含模型規模、量化與推論後端；不能全部歸因於「規模」。
4B 結果另存 `research_data/dsdc_l3_e_pilot_qwen4b.json`、`..._raw_qwen4b.jsonl`、`..._failure_analysis_qwen4b.json`，未覆蓋 0.6B 基線。

| E-A 指標 | 0.6B | 4B |
|---|---|---|
| 需求辨識 | 0.750 | 0.850 |
| 需求分類 | 0.067 | **0.867** |
| 來源選擇 | 0.550 | 0.650 |
| 記憶操作 | 0.225 | 0.475 |
| 外部搜尋操作 | 0.725 | 0.725 |
| 答案 | 0.125 | **0.125** |
| 外部答案 | 0.0 | 0.0 |
| 整體任務完成 | 0.0 | 0.1 |
| 不必要請求率 | 1.000 | **0.000** |
| 漏請求率 | 0.000 | **0.200** |

**歸因（同一分析腳本）**
- 0.6B：請求 40/40 全 true；操作 NOOP 39/40；類型 38/40 填 PARAM；衝突 VERIFY 0/7；損壞照抄 3/5；空記憶拒絕 0/4（3 例給具體值）。
- 4B：請求 24/40；操作有變化（READ 19、NOOP 14、COMPARE 6、REFUSE 1）；類型 30/40 正確；衝突 VERIFY **仍 0/7**；損壞照抄 0/5；空記憶拒絕 **仍 0/4**（4 例全給具體值）；需要外部搜尋卻讀記憶 4 例。
- E-B：4B 提及記憶 12/20、明說不足 7/20（0.6B 為 4／2），但也更常引用損壞值（3）、衝突版本（1）與無關值（1）；兩者在空記憶皆給具體值（2/2）。

**判讀**：規模（或量化／後端）明顯改善需求分類與操作選擇、消除過度請求並出現漏請求，但**沒有**改善最終答案、衝突驗證或空記憶拒絕。這支持把「分類能力」與「驗證／拒絕／答案能力」視為不同缺口，而不是同一個分數。

### 7.9 能力缺口表與待驗證假設（2026-12-14）

| 能力 | 目前觀察（Pilot v1，0.6B／4B） |
|---|---|
| 記憶需求辨識 | 有規模差異；0.6B 過度請求，4B 出現漏請求 |
| 記憶需求分類 | 4B 明顯改善（0.067 → 0.867）**— 受 E5-A F1 洩漏影響，需修題庫後重跑** |
| 來源選擇 | 有改善（0.55 → 0.65），仍不可靠 |
| 記憶操作選擇 | 有改善（0.225 → 0.475）；VERIFY 兩者皆 0/7 |
| 衝突驗證 | 兩種模型都未觀察到成功 |
| 損壞資料防護 | 4B 有改善（照抄 3/5 → 0/5） |
| 空記憶拒絕 | 兩種模型都未觀察到成功（0/4） |
| 外部搜尋決策 | 兩者持平（0.725） |
| 答案正確性 | 兩者持平（0.125） |
| 自主需求表達（E-B） | 4B 較常出現（提及記憶 12/20），但可靠性未知，且更常引用損壞／衝突／無關值 |

**待驗證假設 H-L3-1**：記憶決策至少包含兩個不同能力群——「知道要找什麼」（辨識、分類、來源）與「知道找到後該怎麼相信」（驗證、拒絕、答案）。目前 4B 資料初步支持兩群不同步，但只有兩種模型配置與小型 pilot，不能當普遍規律。

### 7.10 E4.2 同後端對照（2026-12-14 完成）

為控制後端混淆，Qwen3-0.6B 已轉成 GGUF（f16）並改走 llama.cpp；4B 沿用既有 llama.cpp 結果。
**仍無法控制量化**：0.6B 為 f16、4B 為 Q4_K_M（本機沒有 `llama-quantize` 執行檔）。

| E-A 指標 | 0.6B transformers fp32 | 0.6B llama.cpp f16 | 4B llama.cpp Q4_K_M |
|---|---|---|---|
| 需求辨識 | 0.750 | **0.750** | 0.850 |
| 需求分類 | 0.067 | **0.067** | 0.867 |
| 來源選擇 | 0.550 | **0.550** | 0.650 |
| 記憶操作 | 0.225 | **0.225** | 0.475 |
| 外部搜尋操作 | 0.725 | **0.725** | 0.725 |
| 答案 | 0.125 | **0.125** | 0.125 |
| 整體任務完成 | 0.000 | **0.000** | 0.100 |
| 不必要請求率 | 1.000 | **1.000** | 0.000 |
| 漏請求率 | 0.000 | **0.000** | 0.200 |

0.6B 的兩個後端結果**逐項相同**（含三個誤報旗標與 E-B 的 4／2／4）。這只能支持：**在這批案例、這組提示詞、這些解碼條件下**，0.6B 的 Transformers FP32 與 llama.cpp F16 得到相同的評分結果。它不能證明後端在其他輸入、精度、長上下文或其他模型上沒有影響；0.6B 與 4B 的差異仍混合模型規模與量化，不得全部歸因於模型規模。
若 4B 仍勝出，此偏差方向偏袒 0.6B，結論較保守；若 0.6B 勝出，則量化可能是解釋之一。

模型檔 SHA-256：
- 0.6B f16 GGUF：`fa63a602bb48def48fb6bcf238d4065074dec0055bee63ab913701db66035ebc`
- 4B Q4_K_M GGUF：`7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`

執行參數：llama.cpp 0.3.38、greedy、max_new_tokens=200、n_ctx=2048、8 threads、CPU；輸出另存，不覆蓋既有基線。



## 7. 2026-12-14 建置紀錄（初版，未驗收）

- 初版 300 筆題庫（已由 2026-12-14 後續審查紀錄 supersede）；目前題庫為 460 筆／46 組，詳見 `DSDC_L3_TEMPLATE_REVIEW_2026-12-14.md`。
- 明確分開 `requires_memory` 與 `requires_external_search`；`SEARCH` 是外部搜尋操作，不是記憶讀取。
- 新增 `applications/unified_ai/dsdc_simulation.py`：A 無記憶、B 合併單容器、C 雙容器直讀、D 雙容器經 DCCC admission；使用既有 `trigger_contracts.admit/apply_decision`；B/C/D 共享請求 item 上限，D 另接受 DCCC admission policy 上限。
- Tokenizer 必須由實驗注入；未提供真實模型 tokenizer 時，不以字元數冒充 token 數。比較檢查的是相同 token 上限，不要求實際消耗量相同。
- 測試：`tests/test_dsdc_simulation.py` 與既有 trigger contract tests。未接真實記憶、未訓練模型、未開始 T1、未執行 P5-F。


## 8. 2026-12-14 模板審查與題庫修訂

- 新增 `plans/DSDC_L3_TEMPLATE_REVIEW_2026-12-14.md`，逐列登錄 46 組模板的 AI 靜態審查結果。
- PARAM 題型移至 `prompt_conditions.labels`；記憶條件 `conditions.labels` 對 PARAM 保持空清單。
- `gold.operation` 僅代表記憶操作；`gold.external_operation` 獨立代表外部世界搜尋。已建立四個正交格的實例，包含同時讀記憶與搜尋外部資料。
- 外部資料使用明確標記的 synthetic fixtures，避免把虛構資料當成現實來源。
- 變體資料改為不同事實、查詢或證據；`must_not` 依條件產生；衝突驗證要求不同版本號與不同值。
- 460 筆的 `review.ai_status=pass`、`review.usability=pilot_only`；`review.status=pending` 保留。AI 靜態審查不是人類簽核或 benchmark gold 認證。
- 測試：L3 cases、metrics、simulation、trigger contracts、Unified AI contracts 共 67 passed；`git diff --check` 通過。
- 限制：同一模板組的十筆仍共享任務結構；不得將 460 筆視為 460 個獨立任務家族。沒有模型訓練、真實容器或 T1/L3-D 執行。
