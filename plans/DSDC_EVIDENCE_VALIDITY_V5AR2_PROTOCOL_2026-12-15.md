<!--
  FILE_PATH: plans/DSDC_EVIDENCE_VALIDITY_V5AR2_PROTOCOL_2026-12-15.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: diversity replication of the single-difference evidence probe
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 單項差異證據有效性 V5-A-R2：多樣性複驗（預註冊，2026-12-15）

> 前置：`plans/DSDC_EVIDENCE_VALIDITY_V5AR_RESULTS_2026-12-15.md`。
> V5-A-R 顯示「確認相同」與「指出不同」不對稱。本輪只增加文件與資料形態的
> 多樣性，不進 V5-B、不改輸出格式或提示。

## 1. 固定條件（與 V5-A-R 相同）

- 模型：Qwen3-0.6B、Qwen3-4B，均 `/no_think`。
- 原始輸出格式（`status/type/position/expected/actual`）。
- 五項證據要求：差異宣告、位置有效、expected、actual、無虛構。
- 兩模型使用完全相同的案例；每格 n=1。
- `max_new_tokens=512`、`n_ctx=2048`、`temperature=0`、`top_p=1`、
  `top_k=1`、`seed=0`。

## 2. 十八個實例（6 維度 × 3）

每份文件仍只有一個預定差異。

| 維度 | 三個實例 | 想排除的問題 |
|---|---|---|
| 內容 | 三種不同領域詞彙的日誌，各刪一筆 | 是否記住特定值 |
| 位置 | 5 筆文件，差異在第 1、3、5 筆 | 位置偏差 |
| 順序 | 相鄰交換、遠距交換、首筆移到最後 | 是否只辨識局部變化 |
| 長度 | 2 筆、5 筆、8 筆文件，各刪一筆 | 是否依賴固定結構 |
| 時間 | `00:05`→`00:06`、`61:04`→`01:04`、`123:45`→`120:45` | 是否只處理熟悉格式 |
| 表面格式 | 項目符號、多餘空行、尾端空白＋標點，各刪一筆 | 格式敏感度 |

## 3. 統計（與 V5-A-R 相同）

- `miss_rate`
- `ghost_position_rate`
- `wrong_evidence_rate`
- `false_difference_rate`
- `full_pass_rate`

`finish_reason=length` 的格標 `budget_limited`，不列入分母。

## 4. 判讀規則

- 只描述差異辨識是否在不同資料形態下重現；不得宣稱能力或缺陷分類。
- 不得做模型排名。
- 不得把 A5（相同文件）的結果與本輪差異案例合併成單一分數。
- 不得推廣到 thinking 模式。
- 不得在看到結果後修改案例、格式或判定。

## 5. 產物

`research_data/dsdc_evidence_v5a_r2/<timestamp>/<model>/<case>/result.json`
