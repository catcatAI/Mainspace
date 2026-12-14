<!--
  FILE_PATH: plans/DSDC_E5B_RESULTS_2026-12-14.md
  FILE_TYPE: research results record
  PURPOSE: seal the v3 model reruns and the v1->v3 paired analysis
  STATUS: machine_audited / human_review_pending
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# DSDC E5-B 結果封存（2026-12-14）

> 狀態：**machine_audited / human_review_pending**。不是最終驗證結論。
> 條件：**同後端（llama.cpp 0.3.38）、不同精度**（0.6B F16 vs 4B Q4_K_M），不是純規模對照。
> 題庫：L3 Pilot v3（`research_data/dsdc_l3_cases_v3.jsonl`）；人工審查仍 pending。

## 1. 執行條件

| 項目 | 值 |
|---|---|
| 後端 | llama.cpp 0.3.38、CPU、8 threads、n_ctx 2048 |
| 解碼 | greedy、max_new_tokens 200 |
| 模型 | Qwen3-0.6B f16 GGUF（SHA-256 `fa63a602…`）；Qwen3-4B Q4_K_M GGUF（`7485fe6f…`） |
| 子集 | E-A 40 例、E-B 20 例（五類皆有） |
| 提示詞 | v3，與 v1 執行相同的模板；雜湊記錄於各報告 |

## 2. 產出（保留，不覆蓋）

- `research_data/dsdc_l3_e_v3_qwen06b.json`／`dsdc_l3_e_raw_v3_qwen06b.jsonl`
- `research_data/dsdc_l3_e_v3_qwen4b.json`／`dsdc_l3_e_raw_v3_qwen4b.jsonl`
- 舊版：`dsdc_l3_e_pilot*.json`、`dsdc_l3_e_raw*.jsonl`（v1）
- `v2` **沒有**模型執行；`v2 → v3` 的單獨影響無法由模型結果回答。

## 3. 逐案配對：需求分類（v1 → v3，40 例，全案例計分）

| 模型 | v1 | v3 | 對→對 | 對→錯 | 錯→對 | 錯→錯 |
|---|---:|---:|---:|---:|---:|---:|
| 0.6B | 0.200 | 0.150 | 6 | 2 | 0 | 32 |
| 4B | 0.750 | 0.675 | 27 | 3 | 0 | 10 |

- 4B：原本正確的 30 例中 **27 例維持正確**（保持率 90%），且沒有任何錯→對。
- 0.6B：原本正確的 8 例中 6 例維持正確。
- 此表對全部 40 例計分；評估器官方 `need_type_accuracy` 只計需要記憶的案例，分母不同。

## 4. 聚合指標（v1 → v3）

| 指標 | 0.6B | 4B |
|---|---|---|
| 任務完成率 | 0.0 → 0.0 | 0.1 → 0.1 |
| 答案正確率 | 0.125 → 0.125 | 0.125 → 0.125 |
| E-B 提及記憶 | 4 → 4 | 12 → 13 |
| E-B 明說不足 | 2 → 2 | 7 → 6 |

## 5. 修正後的結論（正式措辭）

> 在目前 40 例配對測試中，4B 有 27/30 個原本正確的分類案例，在移除已知分類洩漏後仍維持正確。這顯示其分類表現並非完全依賴已知標籤，但其他語義線索、案例結構線索與資料集偏差尚未排除。

不得寫成「已證明 4B 依靠語義理解」。

## 6. 仍然成立的限制

- 40 例 pilot 子集；同一模板的變體不是獨立任務家族。
- 不同精度／量化；差異不能全歸因於規模。
- F2（可接受答案過窄）未修，答案正確率與完成率仍是嚴格比對下的數字。
- 分類能力與任務完成率之間有明顯落差，對應假設 H-L3-1／H-L3-2，尚未證實。

## 7. 下一步（依使用者排序）

1. **F2 答案覆蓋修正**：獨立研究等價答案，建立不依賴單一字串的接受標準與測試；不回改 v3 舊評分。
2. E5-C 執行環境對照：暫緩。
3. metadata 對照（A 無 category／B 正確／C 錯誤／D 衝突）列為未來研究問題。
4. 人工審查與 Gemini 對照：等資料與評分標準穩定後再做。
