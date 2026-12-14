<!--
  FILE_PATH: plans/DSDC_E5_IMPLEMENTATION_AUDIT.md
  FILE_TYPE: research audit
  PURPOSE: E5-A audit of the L3-E implementation (leakage, parsing, scoring, scripts, variants)
  STATUS: first pass; findings marked, old conclusions flagged, no silent recompute
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# DSDC E5-A：研究實作稽核（2026-12-14）

> 範圍：460 筆題庫、提示詞組裝、JSON 解析、評估器、模擬器、實驗腳本、案例變體。
> 原則：舊結果全部保留；發現錯誤時標記受影響的舊結論，不悄悄重算。

## 1. 已核實的發現

| ID | 嚴重度 | 發現 | 證據 |
|---|---|---|---|
| F1 | **高** | 場景文字洩漏需求類型：`scenario` 直接含 `STATE`／`EPISODE` 等代碼（「北區專案的STATE記憶案例…」） | 400/460 筆案例的 `scenario` 含 `need_type` 字串 |
| F2 | **高** | 可接受答案覆蓋太窄：多數案例 `acceptable == [answer]`，語義等價表達會被判錯 | L3-D2 實測誤拒率 0.75（3/4 合法改述） |
| F3 | 中 | 460 筆不是獨立任務：46 個模板 × 10 變體，變體共享任務結構 | `generation.template_group` |
| F4 | 中 | `need_type_accuracy` 只在需要記憶的案例上計分；PARAM 案例的類型命中不計入 | `dsdc_evaluator.summarize` 的分母 |
| F5 | 中 | 題庫仍 `pilot_only`、人工審查 `pending`；gold 是生成器初始值 | 每筆 `review.status` |
| F6 | 中 | 規模對照的量化不一致（0.6B f16 vs 4B Q4_K_M） | §7.10 |
| F7 | 低 | JSON 解析取第一個 `{` 到最後一個 `}`；多個物件或說明文字可能造成解析失敗 | `run_l3_e.extract_json` |
| F8 | 低 | 解析器接受 `"request_memory": "true"` 字串（評估器再轉 bool）；是刻意寬容，非模型錯誤 | `run_l3_e.coerce_submission` |

## 2. 通過的檢查

- **跨模型提示詞一致**：0.6B transformers、0.6B llama.cpp、4B llama.cpp 三次執行的 E-A／E-B 提示詞雜湊完全相同（`8260eed5…`／`89aa04b1…`）。
- 提示詞不含 `gold`、`acceptable`、`must_not`、`conditions.labels` 或預期操作（除 F1 的類型代碼）。
- 評估器對未知 case_id、部分覆蓋、非法欄位都會拒絕（L3-D1／D2 已測）。
- 模擬器為腳本化、非模型輸出，未冒充能力證據。

## 3. 受影響的舊結論（標記，不重算）

| 舊結論 | 影響 | 處理 |
|---|---|---|
| 需求分類 0.067（0.6B）／0.867（4B）可代表「分類能力」 | F1 讓模型可從場景文字直接讀到類型，數字被高估且不可解釋為推理 | **標記為受影響**；修 F1 後需重跑才有乾淨的分類分數 |
| 「答案正確率 0.125 持平」 | F2 同時壓低所有模型的答案分數（誤拒） | 保留，但註明是「嚴格比對下的分數」，不代表語義正確性 |
| 「後端不是行為差異來源」 | 只在同一批案例、同一提示、同一解碼條件下成立；不能外推到其他輸入、精度或模型（已修正 §7.10 措辭） | 已修正措辭，範圍限定 |

## 4. 修正順序（建議）

1. **F1**：移除 `scenario` 中的類型代碼，重新生成題庫（新檔名或新版本欄位），重跑 0.6B／4B 才有乾淨的分類分數。
2. **F2**：擴充 `acceptable`（或改用以 gold 為中心的語義評分），但不得放寬到讓錯答案通過。
3. **F6**：取得同一量化格式的模型檔，或明確把現有對照標為「規模與量化混合」。
4. **F3／F4／F5**：報告以模板組為單位、分母寫明、維持 pilot 標籤。
5. **F7**：解析器改為只取第一個完整 JSON 物件（括號配對），失敗照實記錄。

## 5. 本輪沒有做的事

沒有重新生成題庫、沒有重跑模型、沒有改評估器、沒有覆寫任何舊結果。

## 6. F1 修正狀態（同日）

- 已建立 **L3 Pilot v2**（`research_data/dsdc_l3_cases_v2.jsonl`）：場景中的類型代碼與中文類型詞全部移除；v1 未動。
- 驗收：類型代碼洩漏 400→0、中文類型詞 10→0、460 筆可解析、46 組 × 10、gold 一致性通過、人工審查仍 pending。報告：`research_data/dsdc_l3_v2_migration_report.json`。
- Gold 已移到遠端私有倉庫 `catcatAI/angela-l3-gold`（不在本地、不 clone）：以 `scripts/dsdc/fetch_l3_gold.py` 透過 API 在記憶體中讀取，磁碟上沒有 gold 副本。
- 尚未重跑 0.6B／4B（v2 的分類分數待重測）；F2 未動。
