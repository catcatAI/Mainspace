<!--
  FILE_PATH: plans/DSDC_VERIFICATION_V4_RESULTS_2026-12-14.md
  FILE_TYPE: research results
  PURPOSE: structured-output minimal-difference comparison under /no_think
  STATUS: descriptive only; per-document n=1
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# 最小差異比對 V4 結果（2026-12-14）

> 預註冊：`plans/DSDC_VERIFICATION_V4_PROTOCOL_2026-12-14.md`。
> 產物：`research_data/dsdc_verification_v4/<timestamp>/`、
> 預算測試：`research_data/dsdc_budget_probe/<timestamp>/`。
> V4 使用 `/no_think`，**不可與 V3 的 thinking 結果合併**。

## 1. 預算可行性（先於正式執行）

- 0.6B：最長輸入 362 token；結構化輸出 515 token；`finish_reason=stop`。
- 4B 預設 thinking：最長輸入 370 prompt tokens，2048 token 仍只有 thinking；
  文件縮到 174 prompt tokens 仍截斷。**現行協定下不可測量。**
- 4B 加 `/no_think`：59 token 正常結束。
- V4 因此兩個模型都固定 `/no_think`，`max_new_tokens=1024`、`n_ctx=4096`。

## 2. 結果（只列非 budget-limited 格）

| 模型 | 條件 | 乾淨格 | detected | localized | explained | explained 但含幽靈區塊 |
|---|---|---|---|---|---|---|
| 0.6B | G | 15/15 | 15 | 8 | **0** | 0 |
| 0.6B | X | 14/15 | 14 | 8 | **0** | 0 |
| 4B | G | 14/15 | 10 | 7 | 3 | **3** |
| 4B | X | 11/15 | 4 | 3 | 2 | 1 |

`explained` 是預註冊的主要指標；「幽靈區塊」是後加的限定：模型輸出中沒有對應任何真實差異的區塊數。
原始 `summary.json` 保留，`summary_rescored.json` 是同一批輸出的重評，沒有重跑模型。

## 3. 可說的

- **沒有觀察到明確程序（X）改善**：0.6B 的 localized 在 G／X 都是 8，explained 都是 0；
  4B 的 explained 是 G 3、X 2，且 G 的 3 次全部伴隨幽靈區塊。
- **0.6B 幾乎總是「有偵測、無說明」**：它常把每一筆都列成 MISSING，甚至 `expected` 與
  `actual` 相同（例如都寫 `03:47`），自相矛盾。
- **4B 的 explained 成功率被高估**：唯一「成功」的 A-del-4 同時把三筆未變更的條目判成
  時間差異，並虛構第 5 筆。這不是乾淨的差異說明。
- **新的操作失敗型態**：模型會虛構超出文件長度的位置（第 5、6 筆），或把未變更的條目
  列為差異。
- 兩種模型在不同的地方失敗：0.6B 偏向過度回報，4B 偏向漏報（detected=False）。

## 4. 不能說的

- 不能說 X 比 G 差：乾淨格數與預算截斷數不同，n 太小。
- 不能說模型不具備比對能力：部分格確實指出正確位置或值。
- 不能把 V4 與 V3 合併：推理模式不同。
- 不能說 explained=True 就是正確完成：多數伴隨幽靈區塊。
- 不能推廣到其他文件或模型。

## 5. 下一輪若要繼續

1. 把「幽靈區塊數」升級為預註冊的主要指標之一，而不是後加限定。
2. 用更短的文件與更嚴格的輸出格式，降低 thinking 與格式負擔。
3. 若要比較 thinking／no-think，必須是同一份案例集上的獨立條件，不得混算。
4. 不擴大模型數量。
