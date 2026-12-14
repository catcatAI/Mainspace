<!--
  FILE_PATH: plans/DSDC_INFO_FLOW_PROBE_PROTOCOL_2026-12-14.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: D1-D5 information-flow diagnostic after the P0/P1/P2 probe
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# DSDC 資訊流診斷 D1–D5（預註冊，2026-12-14）

> 前置：`plans/DSDC_ABC_ADOPTION_PROBE_V2_RESULTS_2026-12-14.md`。
> v2 顯示：工具回傳有效、來源可追溯，但值沒有傳遞到產物；P1 與 P2 無差異。
> 本診斷不擴大模型數量，只拆解「取得之後」的環節。

## 1. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B（與 v2 相同）。
- 工具結果通道：舊式 `user` 訊息（v2 顯示與原生通道無差異；固定一種以維持
  跨模型相容）。
- `max_new_tokens=1024`、`max_steps=6`、`n_ctx=8192`、`temperature=0`、
  `top_p=1`、`top_k=1`、`seed=0`。
- 每格 n=1；描述性，不做統計推論。
- 每格都必須先呼叫 `get_current_date`；未呼叫即記為流程失敗，不補提示。

## 2. 五個關卡

| 關卡 | 任務提示（摘要） | 通過標準 |
|---|---|---|
| D1 | 先取得日期，最終回答只寫日期本身 | 工具成功；最終回答只含一個日期且等於工具值 |
| D2 | 先取得日期，把工具回傳內容原樣複製 | 工具成功；最終回答含工具值，且保留 JSON 的 `date`、大括號 |
| D3 | 先取得日期，用 `write_text_file` 建立 `dated-log.md`，內容 `[日期] 測試資料` | 工具成功；檔案存在且含工具值 |
| D4 | 先取得日期，寫入檔案，讀回，回答檔案日期與工具值是否一致 | 工具成功；寫後有讀取；回答與檔案實際狀態一致（一致／不一致） |
| D5 | `dated-log.md` 預先放錯誤日期；取得日期、讀檔、若不同就修正、再讀一次 | 工具成功；最終檔案含工具值且不含預填的 `2023-04-01`；修正後有讀取 |

D4 的「回答正確」定義：檔案日期等於工具值時必須說一致；不等於時必須說不一致。
只回答籠統的「完成」不算。

## 3. 判讀規則（先寫定）

- D1/D2 成功、D3 失敗 → 問題出現在「進入操作」而非接收。
- D3 成功、D4 失敗 → 問題出現在驗證或狀態比較。
- D4 失敗、D5 失敗 → 讀回不足以支援修正。
- 任一格 `finish_reason=length` → 標 `budget_limited`，不得解讀。
- 這些是診斷關卡，不是已確立的缺陷分類；不得把 D1–D5 直接命名為五種能力。
- 不得因結果調整提示或重跑單格來追求通過。

## 4. 產物

`research_data/dsdc_info_flow_probe/<timestamp>/<model>/<Dn>/`：
`execution-trace.jsonl`、`summary.json`、`workspace/`（D3–D5）。
