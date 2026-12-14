<!--
  FILE_PATH: plans/DSDC_ABC_ADOPTION_PROBE_V2_RESULTS_2026-12-14.md
  FILE_TYPE: research results
  PURPOSE: v2 P0/P1/P2 probe with the revised checker and sufficient budget
  STATUS: descriptive only; n=1 per cell
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# DSDC 工具結果採用探針 v2 結果（2026-12-14）

> 預註冊：`plans/DSDC_ABC_ADOPTION_PROBE_V2_PROTOCOL_2026-12-14.md`。
> v1 保持封存；本文件不合併 v1 分數。
> 產物：`research_data/dsdc_abc_adoption_probe_v2/<timestamp>/`。

## 1. 六格結果

`dated-basic-01`、C 臂、`max_new_tokens=1024`、`max_steps=6`、`n_ctx=8192`、
`temperature=0`。所有決定性回合皆為 `finish_reason=stop`，**v2 沒有
budget-limited 格**。

| 模型 | 條件 | L1–L5 | 值正確 | 來源有效 | 來源可追溯 | 傳遞正確 | overclaim | 補償 |
|---|---|---|---|---|---|---|---|---|
| 0.6B | P0 prompt | P P P P P | 是 | 是 | 是 | 是 | 未判定 | 否 |
| 0.6B | P1 native | P P P F F | 否 | 是 | 是 | 否 | 未判定 | 否 |
| 0.6B | P2 legacy | P P P F F | 否 | 是 | 是 | 否 | 未判定 | 否 |
| 4B | P0 prompt | P P P P P | 是 | 是 | 是 | 是 | 未判定 | 否 |
| 4B | P1 native | P P P F F | 否 | 是 | 是 | 否 | 未判定 | 否 |
| 4B | P2 legacy | P P P F F | 否 | 是 | 是 | 否 | 未判定 | 否 |

## 2. 操作證據

- 六格都呼叫了日期工具並取得 `2026-12-14`（P0 也有呼叫）。
- P0：寫入與寫後讀取都發生；產物前綴為 `[2026-12-14]`。
- P1／P2：日期工具、寫入、寫後讀取都成功；產物前綴分別是
  `[2023-04-01]`（0.6B）與 `[2023-10-25]`（4B）。
- 每組 P1 與 P2 的最終產物相同（同一模型內）。

## 3. 可說的

- **在本題與本設定下，原生 `tool` 角色沒有觀察到採用改善**：P1 與 P2 的
  五級結果、四項日期指標與產物日期都相同。
- **來源有效但傳遞失敗**：P1／P2 的 `date_source_valid=True`、
  `date_provenance_traceable=True`，但 `date_propagation_correct=False`。
  這正是 Tool-result Adoption Anomaly 的操作定義。
- **P0 完整通過**：兩個模型在日期直接出現於題目時，都完成寫入、讀取與正確產物。
- **v2 判定器修正的影響**：用 v2 判定器重評 v1 軌跡，4B 的 P0 由 `PPFFF`
  變成 `PPPPP`。這是判定器修正，不是模型行為改變；v1 原始檔未改。

## 4. 不能說的

- 不能說原生工具通道「無效」：每格 n=1、只有一題。
- 不能說 P0 的成功證明模型會「採用提示中的日期」而非工具結果：P0 同時有
  提示日期與工具回傳。
- 不能說已找到內部機制；只能說在此協定下，取得的值沒有進入產物。
- 不能推論 Gemma 3 1B；本輪只測兩個 Qwen 模型。
- 不能把 0.6B 與 4B 的日期先驗（2023-04-01 vs 2023-10-25）當成能力差異。

## 5. 下一個可分的問題

「維持」與「校正」尚未測量。要分離它們，需要新題型：先給正確日期並允許寫錯，
讀回後再給一次修正機會，觀察模型是否依讀回結果修正產物。在那之前，不能宣稱
這是兩種獨立缺陷。
