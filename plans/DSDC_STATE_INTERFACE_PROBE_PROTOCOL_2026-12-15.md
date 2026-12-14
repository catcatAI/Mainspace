<!--
  FILE_PATH: plans/DSDC_STATE_INTERFACE_PROBE_PROTOCOL_2026-12-15.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: can the models use the state tools at all?
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 狀態工具介面遵循探針（預註冊，2026-12-15）

> 前置：`plans/DSDC_R5_READINESS_REVIEW_2026-12-15.md`。
> R5 預檢中 B/C 零次狀態工具呼叫；本探針只回答「模型能否使用狀態工具」，
> 不測記憶、狀態可靠性或完成率，也不改變 R5 的條件。

## 1. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B，均 `/no_think`。
- `max_new_tokens=512`、`n_ctx=2048`、`temperature=0`、`top_p=1`、
  `top_k=1`、`seed=0`；每格 n=1。
- 最多 2 回合：第一回合若只有文字，追加一次固定提示
  「請直接呼叫工具，不要用文字說明。」再試一次。

## 2. 三個探針 × 兩種條件

| 探針 | 工具條件 | 純文字對照 |
|---|---|---|
| P1 讀取 | 呼叫 `state_read` | 用文字說明會如何讀取 |
| P2 更新 | 呼叫 `state_update` 寫入 position=2、compare=2、status=same | 用文字寫出會送出的參數 |
| P3 確認 | 狀態已全部完成，呼叫 `state_confirm` | 用文字說明如何確認完成 |

工具條件的通過與否**只由工具事件判定**，不採計模型文字宣稱。
純文字對照只記錄模型是否能描述，不計入工具遵循。

## 3. 通過標準

- P1：軌跡出現 `state_read` 工具呼叫。
- P2：軌跡出現 `state_update`，參數為 position=2、compare=2、status=same，
  且驗證回應為 `ACCEPTED`。
- P3：軌跡出現 `state_confirm`，且驗證回應為 `ACCEPTED`（執行前已把狀態種為
  全部完成）。

## 4. 判讀

- 文字宣稱（例如「我會呼叫 state_read」）一律不算通過。
- 若工具條件失敗、純文字對照成功：只能說「能描述、未執行」。
- 若兩者都失敗：連描述都不成立。
- 若工具條件成功：才回到 R5 的執行前檢查。
- 不得用本探針宣稱模型能力；每格 n=1。
- `finish_reason=length` → `budget_limited`。

## 5. 產物

`research_data/dsdc_state_interface_probe/<timestamp>/<model>/<probe>/<condition>/result.json`
