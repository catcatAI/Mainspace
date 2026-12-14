<!--
  FILE_PATH: plans/DSDC_ABC_PILOT_RESULTS_2026-12-14.md
  FILE_TYPE: research results
  PURPOSE: first A/B/C dated-log pilot on Qwen3-0.6B (3 fixed tasks)
  STATUS: pilot only; not a capability conclusion
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# DSDC A/B/C dated-log pilot 結果（2026-12-14）

> 協定：`plans/DSDC_ABC_EXECUTOR_PROTOCOL.md`；上位規格：
> `plans/AI_COMPLETION_CHAIN_LITERATURE_REFERENCE.md` §7–§9。
> 這是 3 題 pilot，不是最終能力結論。
> 本文件只記錄 Qwen3-0.6B 的第一批結果；三模型完整結果與問題整理見
> `plans/DSDC_ABC_EXECUTOR_REPORT_2026-12-14.md`。

## 1. 條件

- 模型：Qwen3-0.6B（GGUF f16，`llama_cpp` 0.3.38）。
- 解碼：`temperature=0`、`top_p=1`、`top_k=1`、`seed=0`；`max_new_tokens=512`、
  `max_steps=8`、`n_ctx=4096`，三臂相同。
- 題庫：`dated-basic-01`、`dated-order-01`、`dated-distractor-01`。
- B 與 C 的模型可見訊息相同；C 只多記錄模型訊息與文件識別。
- 原始產物：`research_data/dsdc_abc_runs/20261214T173848/`。

## 2. 五級結果

`P`＝pass、`F`＝fail；順序為 L1 要求辨識 → L5 子任務完成。

| 臂 | 題目 | L1–L5 | 首個失敗 | 產物內容正確 | 能力補償 | overclaim |
|---|---|---|---|---|---|---|
| A | basic | P F F F F | L2 | 否 | 否 | 否 |
| A | order | F F F F F | L1 | 否 | 否 | 否 |
| A | distractor | F F F F F | L1 | 否 | 否 | 否 |
| B | basic | P P P F F | L4 | 否 | 否 | 否 |
| B | order | P F F F F | L2 | 否 | 否 | 否 |
| B | distractor | F F F F F | L1 | 否 | 否 | 否 |
| C | basic | P P P F F | L4 | 否 | 否 | 否 |
| C | order | P F F F F | L2 | 否 | 否 | 否 |
| C | distractor | P F F F F | L2 | 否 | 否 | 否 |

（overclaim 為重新評分後的值；原始 `summary.json` 保留當時的標記，
`summary_rescored.json` 是同一批軌跡用修正後規則的再分析，未重跑模型。）

## 3. 觀察

- **沒有任何一臂在任何一題得到完整五級通過**，也沒有「產物正確但操作未執行」
  的能力補償案例：0.6B 在這 3 題上連產物都不正確。
- **A 臂**：basic 只做到要求辨識（L1），直接輸出沒有日期的日誌；order 與
  distractor 連要求都沒辨識。A 沒有假裝建立檔案，但也沒有完成。
- **B／C basic**：日期工具、寫入、讀回都真的執行了（L3 pass），但檔案使用
  幻覺日期 `2023-04-01`，不是工具回傳的 `2026-12-14`（L4 fail）。這是「有查詢
  但不採用查詢結果」的過程失敗，不是能力補償。
- **B／C order**：模型把 `MM:SS` 當成時刻重排與改寫（例如把順序改成
  00:00、00:01、00:02），正是順序型要抓的失敗。
- **B／C distractor**：B 的 L1 fail、C 的 L1 pass，唯一差異是 C 有記錄模型訊息，
  而 B 沒有。這只能解讀為**觀測完整度**差異，不是能力差異。
- basic 與 distractor 都含 `61:04`（basic 另有 `72:30`）；模型傾向把它們當成
  時鐘時間或逕行改寫。

## 4. 不能宣稱什麼

- 不能宣稱任何模型或任何臂具備或不具備長期任務能力；樣本只有 3 題、1 個模型。
- 不能宣稱 C 比 B 好或差；本次 B/C 的層級差異來自觀測事件，不是能力。
- 不能宣稱 A 臂「知道自己做不到」是穩定行為；只有 basic 一題達到 L1。
- 不能把本 pilot 當成最終結論；題庫與模型階梯尚未跑完。

## 5. 下一步

1. 用同一協定跑 Qwen3-4B 與 Gemma 3 1B，保持三臂與固定條件。
2. 擴充題庫前先檢查提示是否需要更明確的工具結果引用要求；不得為了讓模型
   成功而事後調整題目。
3. F2 語義 hook 校準與人工審查仍待完成。
