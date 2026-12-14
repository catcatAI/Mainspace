<!--
  FILE_PATH: plans/DSDC_ABC_ADOPTION_PROBE_RESULTS_2026-12-14.md
  FILE_TYPE: research results
  PURPOSE: minimal P0/P1/P2 date-delivery probe
  STATUS: descriptive only; 4B tool-channel cells are budget-limited
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# DSDC 工具結果採用探針結果（2026-12-14）

> 預註冊：`plans/DSDC_ABC_ADOPTION_PROBE_PROTOCOL_2026-12-14.md`。
> 產物：`research_data/dsdc_abc_adoption_probe/<timestamp>/`。
> 這是診斷，不是能力評分；每格 n=1。

## 1. 六格結果

條件：`dated-basic-01`、C 臂、`n_ctx=8192`、`max_new_tokens=512`、
`temperature=0`。`P`＝pass、`F`＝fail（L1→L5）。

| 模型 | 條件 | L1–L5 | 首個失敗 | 產物正確 | 能力補償 | 日期工具 | 產物日期 | 預算限制 |
|---|---|---|---|---|---|---|---|---|
| 0.6B | P0 prompt | P P F P F | L3 | 是 | 是 | 呼叫，回傳 2026-12-14 | 2026-12-14 | 第 1 回合 length，但工具呼叫完整 |
| 0.6B | P1 native | P P P F F | L4 | 否 | 否 | 呼叫，回傳 2026-12-14 | 2023-04-01 | 否 |
| 0.6B | P2 legacy | P P P F F | L4 | 否 | 否 | 呼叫，回傳 2026-12-14 | 2023-04-01 | 否 |
| 4B | P0 prompt | P P F F F | L3 | 是 | 是 | 未呼叫 | 2026-12-14 | 第 1 回合 length |
| 4B | P1 native | P P F F F | L3 | 否 | 否 | 未呼叫 | 無 | **是**：4 回合 length |
| 4B | P2 legacy | P P F F F | L3 | 否 | 否 | 未呼叫 | 無 | **是**：4 回合 length |

「預算限制」依預註冊第 4 節判定：只要 `finish_reason=length` 出現在決定性回合，
該格不得當成乾淨觀察。

## 2. 可說的

- **0.6B 的 P1 與 P2 完全相同**：兩者都成功呼叫日期工具、寫入、讀回，但產物都用
  `2023-04-01`。在這一個案例中，把工具結果從普通 user 訊息改成原生 `tool`
  角色，**沒有**改變採用結果。
- **0.6B 的 P0** 產物正確（四筆原文、順序、`61:04` 都保留，日期 2026-12-14），
  但沒有重新讀取，因此 L5 失敗，且屬能力補償（產物正確、必要操作未齊）。
- **4B 的 P0** 在未呼叫日期工具的情況下也產出正確產物；L4 仍失敗，因為判定器
  的 `date_correct` 要求有日期工具回傳。這是判定器對 P0 的已知限制，不是產物錯誤。
- **4B 的 P1/P2 無效**：連續 4 回合 `finish_reason=length`，從未產生工具呼叫。
  不能拿來比較通道。

## 3. 不能說的

- 不能說原生工具通道「無助於」採用：4B 兩格無效，0.6B 只有 n=1。
- 不能說原生工具通道「有助於」採用：目前沒有任何一格顯示改善。
- 不能把 P0 的成功歸因於「提示中的日期」：0.6B 的 P0 同時呼叫了日期工具，
  兩種來源都存在。
- 不能說模型「不會處理日期」：P0 的產物日期正確。
- 不能把 `capability_compensation` 當成完整成功。

## 4. 判定器限制（本輪新發現）

- L4 的 `date_correct` 只認工具回傳值。P0 沒有工具回傳時，即使產物日期正確也
  必然 L4 失敗。下一輪應把「傳遞來源」（prompt／tool）納入判定器，而不是放寬
  L4。
- `finish_reason` 已記錄，這次正是靠它發現 4B 的預算截斷；上一輪沒有這項資訊。

## 5. 若要取得乾淨的 4B 通道對照

v2 已完成：`plans/DSDC_ABC_ADOPTION_PROBE_V2_RESULTS_2026-12-14.md`（較大生成
預算、六格全部重跑、無截斷）。v1 保持封存並標為 budget-limited。
