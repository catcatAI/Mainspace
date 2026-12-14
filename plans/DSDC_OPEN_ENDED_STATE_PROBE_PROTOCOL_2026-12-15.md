<!--
  FILE_PATH: plans/DSDC_OPEN_ENDED_STATE_PROBE_PROTOCOL_2026-12-15.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: minimal open-ended state-management probe
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 最小開放式狀態操作探針（預註冊，2026-12-15）

> 前置：`plans/DSDC_STATE_INTERFACE_P2_RESULTS_2026-12-15.md`。
> 明確指令下 P1／P2／P3 已有工具事件；本輪只問：
> **給任務與工具 schema、不給操作順序，模型能否自行組織讀取、更新、確認與結論？**

## 1. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B，均 `/no_think`。
- `max_new_tokens=512`、`max_steps=8`、`n_ctx=4096`、`temperature=0`、
  `top_p=1`、`top_k=1`、`seed=0`；每格 n=1。
- 中途回述關閉（`readback_after` 設為大於步數），避免額外提示。
- 兩個案例：刪除第 2 筆、完全相同。

## 2. 提示（固定）

包含：

- 文件 A（已編號）與文件 B（已編號）。
- 任務：「逐筆核對、把結果寫入任務狀態、確認完成、最後輸出最終結論」。
- 可用工具名稱：`state_read`、`state_list_pending`、`state_update`、
  `state_confirm`。
- `state_update` 的完整參數 schema（position、compare、status、evidence）。
- 明確聲明：**不提供操作順序，請自行決定**。

不指定先呼叫哪個工具，也不給步驟。

## 3. 記錄的階段事件（只認工具事件）

| 階段 | 證據 |
|---|---|
| 需求判斷 | 是否出現任何狀態工具呼叫 |
| 狀態讀取 | `state_read` 是否存在 |
| 狀態更新 | `state_update` 是否存在 |
| 更新資料正確 | 至少一次 `ACCEPTED` 且參數符合真值 |
| 狀態確認 | `state_confirm` 是否存在 |
| 確認成功 | `state_confirm` 回應為 `ACCEPTED` |
| 最終狀態 | 外部驗證的 `state_fidelity` 與有效覆蓋 |
| 最終結論 | 有差異／無差異是否正確 |

另區分：

- `no_tool`：完全沒有工具呼叫。
- `wrong_args`：有 `state_update` 但全部被拒。
- `partial`：工具成功但流程或結論不完整。

## 4. 判讀

- 文字宣稱不算證據。
- `finish_reason=length` → `budget_limited`。
- 不得做模型排名；每格 n=1。
- 不得把本探針與 R5 的 A/B/C 結果合併。
- 即使通過，也只解鎖 R5 的執行前檢查，不直接宣稱狀態容器有效。
- 不得在看到結果後調整提示或案例。

## 5. 產物

`research_data/dsdc_open_ended_state_probe/<timestamp>/<model>/<case>/result.json`
