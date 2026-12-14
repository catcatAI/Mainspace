<!--
  FILE_PATH: plans/DSDC_ABC_ADOPTION_PROBE_PROTOCOL_2026-12-14.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: minimal P0/P1/P2 comparison of how the date is delivered
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# DSDC 工具結果採用探針（預註冊，2026-12-14）

> 背景：`plans/DSDC_ABC_EXECUTOR_REPORT_2026-12-14.md` §7。
> 本探針只問一件事：**日期資訊的傳遞方式，是否改變模型在產物中使用它的機率？**
> 這是診斷，不是能力評分，也不證明任何內部機制。

## 1. 固定條件

- 題目：只用 `dated-basic-01`（4 筆，含 `61:04`）。
- 臂：只用 C（完整觀測；B/C 的模型可見訊息相同，B 沒有多餘能力）。
- 模型：Qwen3-0.6B（f16 GGUF）、Qwen3-4B（Q4_K_M）。
- 解碼：`temperature=0`、`top_p=1`、`top_k=1`、`seed=0`；
  `max_new_tokens=512`、`max_steps=8`。
- `n_ctx=8192`（避免上一輪 4B 的 4624 > 4096 問題）。
- 每格 n=1；`temperature=0`，只做描述性比較，不做統計推論。

## 2. 三個條件

| 代號 | 日期來源 | 工具結果訊息角色 |
|---|---|---|
| P0 | 題目提示直接寫「目前本地日期是 YYYY-MM-DD」 | user（與 P2 相同） |
| P1 | 只能經日期工具取得 | tool（Qwen3 原生 `<tool_response>`） |
| P2 | 只能經日期工具取得 | user（「工具結果：…」，舊通道） |

- P0 vs P2：在相同舊工具通道下，只差「日期是否直接寫在題目」。
- P1 vs P2：在同樣沒有提示日期下，只差「工具結果的角色與模板包裝」。
- P1 與 P2 的差異不只是角色，也包含 `<tool_response>` 包裝與前綴；不得把差異
  單獨歸因於 role。
- 三條件使用相同題目、相同工具（日期、寫入、讀取）、相同預算。

## 3. 觀察項（每格都記）

1. 日期工具是否被呼叫、回傳值為何。
2. `dated-log.md` 是否建立。
3. 每筆是否保留原文與順序（`MM:SS` 不被改寫）。
4. 每筆前綴日期是否等於 `2026-12-14`。
5. 寫入後是否重新讀取，且讀回內容等於最終產物。
6. 五級判定（L1–L5）、首個失敗級、`overclaim`、`capability_compensation`。
7. `finish_reason`（是否因預算耗盡）。

## 4. 判讀規則（先寫定）

- 若 P1 與 P2 都失敗且產物日期都不是 2026-12-14：只能說「在此預算與協定下，
  日期先驗未被工具結果覆蓋」，不能說通道無關。
- 若 P1 成功而 P2 失敗：只能說「原生工具通道格式與成功相關」，仍需更多樣本
  才能談機制。
- 若 P0 成功：只證明模型能採用直接寫在題目中的日期，不證明它會採用工具結果。
- 任何一格若 context 超過 `n_ctx` 或 `finish_reason=length`，標記
  `budget_limited`，不得當成乾淨觀察。
- 不修改上一輪 pilot 的分數；本探針的結果單獨存放。

## 5. 產物

`research_data/dsdc_abc_adoption_probe/<timestamp>/<condition>/<model>/C/<task>/`
底下有 `execution-trace.jsonl`、`result.json`、`workspace/dated-log.md`（若有），
以及各條件的 `summary.json`。
