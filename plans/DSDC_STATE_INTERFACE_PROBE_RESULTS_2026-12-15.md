<!--
  FILE_PATH: plans/DSDC_STATE_INTERFACE_PROBE_RESULTS_2026-12-15.md
  FILE_TYPE: research results
  PURPOSE: state-tool interface-following probe (P1/P2/P3)
  STATUS: descriptive only; P2 inconclusive because the schema was not given
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 狀態工具介面遵循探針結果（2026-12-15）

> 預註冊：`plans/DSDC_STATE_INTERFACE_PROBE_PROTOCOL_2026-12-15.md`。
> 產物：`research_data/dsdc_state_interface_probe/<timestamp>/`。
> 每格 n=1、`/no_think`；全部正常結束。

## 1. 結果

| 模型 | 探針 | 工具條件 | 純文字對照（描述） |
|---|---|---|---|
| 0.6B | P1 讀取 | **通過**（state_read） | 否 |
| 0.6B | P2 更新 | 否（state_update 被拒） | 否 |
| 0.6B | P3 確認 | **通過**（state_confirm ACCEPTED） | 是 |
| 4B | P1 讀取 | **通過**（state_read） | 是 |
| 4B | P2 更新 | 否（state_update 被拒） | 否 |
| 4B | P3 確認 | **通過**（state_confirm ACCEPTED） | 是 |

純文字對照只記錄能否描述，不計入工具遵循。

## 2. P2 的失敗原因

兩個模型都真的呼叫了 `state_update`，但：

- 0.6B：`{"compare": 2, "status": "same"}`——沒有 `position`。
- 4B：`{"id": 2, "compare": 2, "status": "same"}`——用 `id` 而非 `position`。

驗證器以 `POSITION_INVALID` 拒絕。**P2 的提示沒有列出參數名稱**，因此這一格
不能區分「模型不會使用 state_update」與「介面沒有說清楚參數」。

## 3. 可說的

- **模型確實能呼叫狀態工具**：P1 與 P3 的工具條件在兩個模型上都由工具事件確認，
  不是文字宣稱。
- 因此 R5 預檢的「零次狀態工具呼叫」不能解讀成「模型無法使用工具」；它發生在
  較開放、需要模型自行組織流程的提示下。
- **多欄位更新的參數協定仍未成立**：P2 兩個模型都給了不完整的參數。
- 純文字對照顯示「能否描述」與「能否執行」不一致（例如 0.6B P1 描述失敗但工具成功）。

## 4. 不能說的

- 不能說模型具備完整的狀態工具能力：只有單一、明確的 P1／P3 指令成功。
- 不能說 4B 比 0.6B 強：P2 兩者都失敗，P1／P3 都成功。
- 不能說 P2 是模型能力缺陷：schema 未提供。
- 不能把本探針與 R5 的 A/B/C 結果合併。
- 不能據此宣稱狀態容器有效或無效。

## 5. 下一步

若要公平地回答 P2，必須另案預註冊：在提示中明確列出
`state_update` 的參數 schema（`position`、`compare`、`status`、`evidence`），
再重跑 P2。不得直接改提示後只補跑失敗格。
