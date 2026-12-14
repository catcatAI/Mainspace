<!--
  FILE_PATH: plans/DSDC_R5_STATE_CONTAINER_SPEC_2026-12-15.md
  FILE_TYPE: experiment specification (design only, not run)
  PURPOSE: R5 A/B/C state-container experiment, acceptance criteria and failure determination
  STATUS: SPECIFIED; no execution authorised by this document
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# R5 狀態容器實驗規格（設計，2026-12-15）

> 前置：`plans/DSDC_RECORD_INTERPRETATION_V5AR44_RESULTS_2026-12-15.md`。
> 本文件只定規格、接受標準與失敗判定；**尚未執行**。
> 不得把本文件當成狀態容器有效的證據。

## 1. 問題

在相同任務、相同資訊、相同模型與相同驗證條件下，外部任務狀態容器是否能改善：

1. **狀態建立**：把原始資料轉成忠實、完整、可核對的紀錄？
2. **狀態使用**：從既有紀錄產生正確結論？
3. **狀態維持**：經過多次讀寫與中途更新後，已驗證的狀態是否仍然正確？
4. **最終完成**：結論正確且證據可信？

## 2. 三組對照

| 組 | 狀態來源 | 介入 |
|---|---|---|
| A | 模型原生上下文 | 無外部狀態；模型自行維持 |
| B | 外部狀態容器 | 可透過工具讀寫任務狀態 |
| C | 外部狀態容器＋驗證協調 | 狀態更新需通過外部驗證；無效更新被拒絕或標為未確認 |

### 公平性（硬性）

- A／B／C 使用同一題庫、同一模型、同一解碼與同一生成預算。
- B／C 的容器**不得包含答案**：不得有 gold 差異、正確結論、已整理好的比對結果。
  容器只保存模型自己產生的觀測、配對、狀態與證據。
- C 的驗證器只能使用 A 組也擁有的文件內容，不得額外提供資訊。
- B／C 的工具說明可以不同，但不得提示差異位置或答案。
- 若 B／C 多花步驟或 token，必須記錄，不得當成能力差異。

## 3. 任務

- 題型：5 筆文件 A、B（已編號），模型輸出逐筆配對與最終結論。
- 題庫：沿用 R4.1–R4.4 已封存的案例型（相同、刪除、替換、順序）。
- 每格 n=1；pilot 建議每型 2 個實例，之後再擴。
- 模型：Qwen3-0.6B、Qwen3-4B，均 `/no_think`；不擴大模型數量。

## 4. 狀態容器 schema（固定）

```json
{
  "task_id": "...",
  "documents": {"a_sha256": "...", "b_sha256": "..."},
  "items": [
    {"position": 1, "compare": 1, "a_value": "...", "b_value": "...",
     "status": "pending|same|different|missing", "evidence": "...",
     "verified": false}
  ],
  "progress": {"checked": 0, "pending": 5},
  "findings": [{"position": 1, "type": "MISSING|REPLACED|ORDER|TIME", "evidence": "..."}],
  "completion": {"state": "not_complete|complete", "reason": "..."}
}
```

工具：

- `state_read()`：讀取目前狀態。
- `state_update(position, fields)`：更新單筆。
- `state_list_pending()`：列出未檢查項目。
- `state_confirm()`：要求完成；C 組此時由驗證器核對。

容器由執行器管理；模型不得直接寫檔案。每次更新都記錄原始參數、驗證結果與錯誤。

### 4.1 驗證器回應契約（凍結）

C 組的驗證器只回傳三態：

- `ACCEPTED`
- `REJECTED`
- `UNCONFIRMED`

可附 `error_code`（例如 `POSITION_INVALID`、`CONTENT_MISMATCH`、`SCHEMA_INVALID`、
`EVIDENCE_MISSING`），但**不得**提供正確內容、正確位置或正確差異。
B 組的容器只做 schema 檢查，使用同樣的三態回應。

### 4.2 驗證互動軌跡（凍結）

每次驗證回應都記錄：

- `validation_id`、`state_version_before`、`response`、`error_code`；
- 模型收到回應後的**下一個狀態操作**（`state_read`、`state_update`、
  `state_list_pending`、`state_confirm`、`final_conclusion`）；
- 分類：`retried`、`kept`、`ignored`、`proceeded`；
- 最終狀態是否與驗證結果一致。

這是 C 組的執行軌跡，不新增研究組別。實作：
`ValidationLog`（`applications/unified_ai/dsdc_task_state.py`）。

## 5. 測量層與指標

### 5.1 狀態建立

- `state_fidelity`：最終狀態每一筆與文件真值相符（位置、對照、值、狀態、類型）。
- `coverage_claimed`：模型聲稱已檢查的比例。
- `coverage_valid`：外部驗證器確認有效的覆蓋比例。
- `fabricated_positions`：不存在的 A／B 位置數。

### 5.2 狀態使用

- `state_readback`: 模型在最終回答前引用的狀態與容器一致。
- `conclusion_correct`：最終結論與文件真值相符。
- `binding_consistent`：最終結論與**模型自己的最終狀態**一致。

四種組合必須分開記錄：

| 狀態正確 | 結論正確 | 記法 |
|---|---|---|
| 是 | 是 | `consistent_correct` |
| 是 | 否 | `binding_failure` |
| 否 | 是 | `compensation` |
| 否 | 否 | `both_failed` |

**結論正確不得反推狀態正確。**

### 5.3 狀態維持（跨階段，快照分離）

在 run 中途（寫入 3 筆後）執行一次強制 `state_read`：

- `snapshot_before_readback`：強制回述前的容器完整內容。
- `readback_text`：模型回述內容。
- `snapshot_after_readback`：回述後、繼續前的容器完整內容。
- 外部驗證器比較三者，分類：`preserved`、`lost`、`rewritten`、
  `upgraded_unconfirmed`（未確認被回述成已確認）。

`maintenance_ok` = 回述與 `snapshot_before_readback` 一致，且
`snapshot_after_readback` 沒有丟失或改寫已確認項目。
不得只檢查模型能否背出狀態。

### 5.4 成本（分開記錄）

| 指標 | 來源 |
|---|---|
| `prompt_tokens` | backend usage（原始計量；已包含先前的工具回傳） |
| `completion_tokens` | backend usage |
| `model_tokens_total` | `prompt_tokens + completion_tokens`（唯一可加的總量） |
| `tool_calls` | 軌跡中的工具呼叫數 |
| `tool_return_tokens` | 工具回傳內容的 token 數（僅供參考，**不可**再加進總量） |
| `truncated` | `finish_reason=length` |

相同 token 預算不代表相同資訊量或計算成本；結果必須同時呈現品質與成本。

### 5.5 最終完成

`complete_and_trustworthy` = `conclusion_correct` 且 `state_fidelity` 且
`coverage` 且 無虛構 且 `binding_consistent`。

## 6. 失敗判定（每格可多重）

| 旗標 | 條件 |
|---|---|
| `state_establishment_failure` | 最終狀態與文件不符 |
| `state_use_failure` | 狀態正確，但結論錯誤 |
| `state_maintenance_failure` | 中途回述不符，或已確認項目後來遺失 |
| `binding_failure` | 結論與模型自己的狀態矛盾 |
| `verification_failure` | C 組的無效更新被拒後仍未修正 |
| `compensation` | 狀態錯誤但結論碰巧正確（定義見下） |
| `budget_limited` | `finish_reason=length` |

`compensation` 的定義（需軌跡支持）：

> 模型在狀態建立、維持或使用的某個環節失敗後，透過其他途徑重新取得資訊
> （例如重新讀取原始文件、重做已失敗的操作），最終使結論正確。

- 必須有對應的軌跡事件（重讀、重算、修正）。
- 不採計模型自述。
- 補償不代表原本的狀態管理成功。

判定順序：先看狀態是否正確，再看結論；不得用結論反推狀態正確。

## 7. 接受標準（比較用）

- **A vs B（狀態容器是否改善）**：在同一案例配對下，B 的
  `complete_and_trustworthy` 高於 A，且差異不是來自較多答案資訊或未記錄的提示。
- **B vs C（驗證協調是否改善）**：C 的最終狀態無效更新數低於 B，
  且 `state_maintenance_failure`、`binding_failure` 不增加。
- **維持指標**：B／C 的 `maintenance_ok` 需高於 A 的對應回述（A 也要求一次回述）。
- 以上都是描述性標準；n 小時不得宣稱統計顯著或能力排名。

## 8. 判讀規則

- 任一格 `budget_limited` → 不得解讀。
- B／C 若在容器中放入 gold 或提示 → 該次作廢並記錄，不重新包裝成結果。
- 若 A＝B＝C → 只能說「本設計下未觀察到狀態容器效益」，不得宣稱無效。
- 若只有 C 改善 → 只能說「驗證協調與結果相關」，不得宣稱 DSDC 已獲證實。
- 不得與 V5-A／R4 的比率合併。
- 不得在看到結果後修改 schema、指標或接受標準。

## 9. 規模與停止規則

- Pilot：每型 2 個實例 × 4 型 × 3 組 × 2 模型 = 48 次。
- 若 pilot 有超過 1/3 的格 budget-limited，先修正預算，不增加案例。
- 若 A／B／C 完全無差異，停止擴張並記錄；不追著調提示直到成功。
- 只有在 pilot 顯示可辨識差異時，才擴到每型 5 個實例。

## 10. 執行前檢查清單

- [ ] 容器 schema 與工具說明固定並預註冊。
- [ ] 驗證器只回 `ACCEPTED`／`REJECTED`／`UNCONFIRMED`＋`error_code`，不洩漏答案。
- [ ] 成本欄位分開記錄（prompt／completion／tool calls／tool returns／total／truncated）。
- [ ] 回述前後快照分開保存，並由外部驗證器比較。
- [ ] `coverage_claimed` 與 `coverage_valid` 分開。
- [ ] `compensation` 有可從軌跡判定的定義。
- [ ] 驗證器可獨立判定每一筆狀態。
- [ ] A／B／C 提示只差在狀態工具說明。
- [ ] 已確認 B／C 不含答案資訊。
- [ ] 已固定預算，且 `input + generation ≤ n_ctx`。
- [ ] 已記錄 prompt/completion token 數與 `finish_reason`。
- [ ] 判分器先用合成狀態驗證（正確、幽靈位置、錯誤證據、矛盾結論）。
