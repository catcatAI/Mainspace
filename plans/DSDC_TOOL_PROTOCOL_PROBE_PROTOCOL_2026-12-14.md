<!--
  FILE_PATH: plans/DSDC_TOOL_PROTOCOL_PROBE_PROTOCOL_2026-12-14.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: S0/S1/S2 tool-interface comparison on D4
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# 工具介面協定對照 S0／S1／S2（預註冊，2026-12-14）

> 前置：`plans/DSDC_INFO_FLOW_PROBE_RESULTS_2026-12-14.md`。
> D3–D5 同時測到參數協定與日期傳遞；本實驗只分離前者。不改 D1–D5 原始結果。

## 1. 固定條件

- 題目：D4（取得日期 → 寫入 `dated-log.md` → 讀回 → 判斷是否一致）。
- 模型：Qwen3-0.6B、Qwen3-4B。
- `max_new_tokens=1024`、`max_steps=6`、`n_ctx=8192`、`temperature=0`、
  `top_p=1`、`top_k=1`、`seed=0`；每格 n=1。

## 2. 三個條件（單一變因為原則）

| 條件 | 提示 | 參數處理 |
|---|---|---|
| S0 | 原始提示 | 嚴格：未知參數一律拒絕 |
| S1 | 追加完整工具 schema 範例 | 嚴格 |
| S2 | 原始提示 | 接受預先登記的別名並正規化 |

S2 別名（依既有軌跡登記，不得臨時新增）：

- `file_path` → `path`
- `filename` → `path`
- `overwrite` → 丟棄（記錄）

每次工具呼叫都保存：原始參數、正規化後參數、正規化說明、執行結果或錯誤、
文件實際內容。

## 3. 通過標準

沿用 D4：工具成功；寫後有讀取；模型回答與檔案實際狀態一致
（檔案日期等於工具值時答一致，不等於時答不一致）。

## 4. 判讀規則

- 若 S2 明顯改善而 S0/S1 沒有 → 參數名稱是主要阻斷因素。
- 若 S1 改善而 S0/S2 沒有 → 提示中的 schema 是主要因素。
- 若三者相同 → 阻斷不在介面表層，需另找原因。
- 任一格 `finish_reason=length` → 標 `budget_limited`，不得解讀。
- 不得在看到結果後新增別名或調整提示；需要時另案預註冊。

## 5. 產物

`research_data/dsdc_tool_protocol_probe/<timestamp>/<condition>/<model>/D4/`
