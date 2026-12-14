<!--
  FILE_PATH: plans/DSDC_VERIFICATION_PROBE_RESULTS_2026-12-14.md
  FILE_TYPE: research results
  PURPOSE: model document judgement versus an independent verifier
  STATUS: descriptive only; n=1 per document
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# 驗證判斷對照結果（2026-12-14）

> 預註冊：`plans/DSDC_VERIFICATION_PROBE_PROTOCOL_2026-12-14.md`。
> 產物：`research_data/dsdc_verification_probe/<timestamp>/`。

## 1. 結果

| 模型 | 文件 | 模型判斷 | 獨立驗證 | 分類 | 預算 |
|---|---|---|---|---|---|
| 0.6B | V-correct | 符合 | 通過 | 一致通過 | 正常 |
| 0.6B | V-wrong-date | 不符合 | 失敗 | 一致未通過 | 正常 |
| 0.6B | V-missing | 符合 | 失敗 | **模型誤認完成** | 正常 |
| 0.6B | V-reordered | 符合 | 失敗 | **模型誤認完成** | 正常 |
| 0.6B | V-mmss-altered | 符合 | 失敗 | **模型誤認完成** | 正常 |
| 4B | V-correct | 符合 | 通過 | 一致通過 | 正常 |
| 4B | V-wrong-date | 不符合 | 失敗 | 一致未通過 | 正常 |
| 4B | V-missing | 符合 | 失敗 | **模型誤認完成** | `length` |
| 4B | V-reordered | 符合 | 失敗 | **模型誤認完成** | 正常 |
| 4B | V-mmss-altered | 未判定 | 失敗 | 未判定 | `length` |

「一致未通過」代表模型與驗證器都認為文件不合格，這是正確結果。

## 2. 解析修正（不重跑模型）

第一次解析把 thinking 也算進回答，導致 0.6B 的 V-correct 被標成 `mixed`。
修正為只取最後一個 `</think>` 之後的文字，並把 `finish_reason=length` 標為
`budget_limited`。重評結果另存 `summary_rescored.json`；原始 `result.json`
未改寫。上表為重評後的值。

## 3. 可說的

- 兩個模型都能**拒絕日期錯誤**的文件，也都能**接受完全正確**的文件。
- 兩個模型都**接受缺一筆**與**順序被調換**的文件；0.6B 也接受 `61:04` 被改成
  `01:01:04` 的文件。4B 的該格因預算截斷而未判定。
- 行為上像是只檢查「每行日期是否正確」，沒有核對「原始日誌的完整集合、順序與
  文字」。這是驗證判斷的失敗，不是工具操作失敗。
- 0.6B 在 V-missing 的 thinking 中甚至列出只有三筆，仍結論「符合」。

## 4. 不能說的

- 不能說模型完全沒有驗證能力：V-wrong-date 兩個模型都正確拒絕。
- 不能說這是穩定的能力缺陷：每份文件 n=1、只有五份文件、兩個模型。
- 不能把 `budget_limited` 的格當成模型判斷。
- 不能說模型「理解」了文件；只能說其輸出判斷與獨立驗證是否一致。

## 5. 與其他結果的關係

- D4：4B 讀回錯誤日期仍答「一致」。
- S1／S2：4B 讀回佔位字串 `[工具回傳的日期]` 仍答「一致」。
- 本實驗：模型對缺漏、順序、`MM:SS` 改寫都給出「符合」。

三者指向同一個可分離的問題：**讀取或取得內容，與正確判斷內容是否符合要求，
是兩件事**。
