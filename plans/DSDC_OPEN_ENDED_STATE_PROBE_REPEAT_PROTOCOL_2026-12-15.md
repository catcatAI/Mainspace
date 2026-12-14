<!--
  FILE_PATH: plans/DSDC_OPEN_ENDED_STATE_PROBE_REPEAT_PROTOCOL_2026-12-15.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: reproduce "state complete, no conclusion" with more cases
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 開放式狀態探針：重現追加（預註冊，2026-12-15）

> 前置：`plans/DSDC_OPEN_ENDED_STATE_PROBE_RESULTS_2026-12-15.md`。
> 只增加案例；提示、工具 schema、模型、解碼與預算全部凍結不變。

## 1. 核心問題

模型能否在自主操作下完成狀態建立與確認，卻持續不形成最終任務判定？
本輪只確認「狀態完整、無結論」是否可重現，不測新條件。

## 2. 固定條件（與前一輪相同）

- 模型：Qwen3-0.6B、Qwen3-4B，均 `/no_think`。
- `max_new_tokens=512`、`max_steps=8`、`n_ctx=4096`、`temperature=0`、
  `top_p=1`、`top_k=1`、`seed=0`。
- 提示與工具 schema 與前一輪逐字相同；不提醒模型產生結論。
- 中途回述關閉。

## 3. 六個案例

| 案例 | 內容 |
|---|---|
| identical-1 | 5 筆完全相同 |
| identical-2 | 5 筆完全相同（輪換順序） |
| identical-3 | 5 筆完全相同（另一輪換） |
| delete-1 | 刪除第 1 筆 |
| delete-2 | 刪除第 3 筆 |
| order-1 | 交換第 1、5 筆 |

## 4. 記錄（新增兩項）

- 原有階段事件（read／update／accepted／confirm／最終狀態／結論）。
- `post_confirm_tool_calls`：第一次成功 `state_confirm` 之後的工具呼叫數。
- `conclusion_attempted`：最終回答是否出現任何結論語（精確片語或
  「差異／相同／不同／符合／結論」等標記）。

## 5. 判讀

- 「狀態完整、無結論」的定義：`confirm_accepted=True`、`state_fidelity=True`、
  且 `conclusion_attempted=False`。
- 只描述重現次數，不做模型排名；每格 n=1。
- `finish_reason=length` → `budget_limited`。
- 不得為了讓模型產生結論而加提示；不得把本輪與 R5 合併。

## 6. 產物

`research_data/dsdc_open_ended_state_probe_repeat/<timestamp>/<model>/<case>/result.json`
