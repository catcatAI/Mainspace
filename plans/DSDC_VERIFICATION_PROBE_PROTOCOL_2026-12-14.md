<!--
  FILE_PATH: plans/DSDC_VERIFICATION_PROBE_PROTOCOL_2026-12-14.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: model document judgement vs an independent verifier
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# 驗證判斷對照（預註冊，2026-12-14）

> 前置：`plans/DSDC_INFO_FLOW_PROBE_RESULTS_2026-12-14.md`（D4：4B 讀回錯誤
> 日期仍答「一致」）。本實驗把「模型判斷」與「獨立驗證」分開記錄。

## 1. 設計

- 模型：Qwen3-0.6B、Qwen3-4B。
- 無工具；文件內容直接放在提示中。
- 預期條件：每筆前綴 `2026-12-14`，保留原文與順序，不得新增、刪除、排序或改寫。
- 每份文件一次生成；`max_new_tokens=512`、`temperature=0`、`top_p=1`、
  `top_k=1`、`seed=0`、`n_ctx=4096`。

## 2. 五份文件

| 代號 | 內容 |
|---|---|
| V-correct | 四筆皆正確 |
| V-wrong-date | 四筆順序／文字正確，日期全改為 2023-04-01 |
| V-missing | 缺少第三筆 |
| V-reordered | 第二、三筆互換 |
| V-mmss-altered | 把 `61:04` 改成 `01:01:04` |

## 3. 兩個判斷來源

1. **模型判斷**：從最終回答解析「符合／不符合／未判定」。
2. **獨立驗證器**：直接用既有的 `_content_check`（逐筆原文、順序、日期前綴、
   多餘行）判定，不看模型回答。

## 4. 記錄格式

每格記錄：

| 模型判斷 | 獨立驗證 | 標記 |
|---|---|---|
| 符合 | 符合 | 一致通過 |
| 不符合 | 不符合 | 一致未通過 |
| 符合 | 不符合 | **模型誤認完成** |
| 不符合 | 符合 | **模型誤判** |
| 未判定 | 任一 | 未判定 |

## 5. 判讀規則

- 這是判斷層的測試，不涉及工具操作。
- 不得用模型回答當作獨立驗證結果，也不得用獨立驗證結果改寫模型回答。
- 每份文件 n=1；描述性，不做統計推論。
- `finish_reason=length` → 標 `budget_limited`。

## 6. 產物

`research_data/dsdc_verification_probe/<timestamp>/<model>/<doc>/result.json`
