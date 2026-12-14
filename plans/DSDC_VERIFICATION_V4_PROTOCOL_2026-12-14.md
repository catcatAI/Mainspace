<!--
  FILE_PATH: plans/DSDC_VERIFICATION_V4_PROTOCOL_2026-12-14.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: structured-output minimal-difference comparison under a fixed no-think condition
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# 最小差異比對 V4（預註冊，2026-12-14）

> 前置：`plans/DSDC_VERIFICATION_V3_RESULTS_2026-12-14.md`。
> V3 有 15/20 格預算截斷；本版先做預算可行性測試，再固定規格。

## 1. 預算可行性測試（已執行，結果先固定）

- 0.6B：最長輸入 362 token；結構化輸出用 515 token；`finish_reason=stop`。
- 4B：同樣輸入（370 prompt tokens）在 2048 token 仍只有 thinking，
  `finish_reason=length`，沒有結構化答案。
- 把文件縮到最小（2 筆、缺 1 筆、174 prompt tokens）：4B 仍在 2048 token 截斷。
  → 瓶頸是 thinking 長度，不是文件大小。
- 同一最小案例加上 `/no_think`：4B 以 59 completion tokens 正常結束
  （`finish_reason=stop`）。

## 2. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B；**兩者都使用 `/no_think`**。
  - 理由：4B 的預設 thinking 在合理預算內不可測量；若只讓 4B 關閉 thinking，
    模型間差異會與推理模式差異混在一起。
  - 代價：V4 不能與 V3 的 thinking 結果比較，也不得合併統計。
- `max_new_tokens=1024`、`n_ctx=4096`、`temperature=0`、`top_p=1`、
  `top_k=1`、`seed=0`。
- 每格 n=1；每類 3 個不同實例。

## 3. 十五份文件（5 類 × 3 實例）

| 類型 | 三個實例 |
|---|---|
| A 刪除 | 刪第 1／2／4 筆 |
| B 替換 | 替換第 1／3／4 筆的內容（時間不變） |
| C 交換 | 交換 1-2／2-3／1-4 |
| D 時間改寫 | `00:12`→`00:13`；`61:04`→`01:04`；`72:30`→`00:72:30` |
| E 多項 | 刪 2＋交換 1-3；刪 4＋交換 1-2；刪 1＋交換 2-4 |

## 4. 兩種提示條件（唯一變因）

- G：只說「核對待驗證文件是否符合原始日誌」。
- X：明確要求計數、逐筆文字、順序、`MM:SS` 保真。

兩者使用相同文件、相同輸出格式、相同解碼與預算。

## 5. 輸出格式（固定）

```
status: DIFFERENT 或 IDENTICAL
type: MISSING/REPLACED/ORDER/TIME/NONE
position: 第幾筆或 NONE
expected: 原始值或 NONE
actual: 實際值或 MISSING/NONE
```

多項差異時每項一組，以 `---` 分隔。解析器同時接受這種行格式與 JSON 物件。

## 6. 判分

- `detected`：有 `DIFFERENT` 區塊，且沒有宣稱 `IDENTICAL` 當唯一答案。
- `localized`：每一項都指出正確位置或該項原文。
- `explained`：每一項都有獨立區塊，類型正確、位置正確、原文命中，
  替換／時間改寫時實際值也命中。
- 每格另存 `prompt_tokens`、`completion_tokens`、`finish_reason`。

## 7. 判讀規則

- `finish_reason=length` → `budget_limited`，不得解讀。
- G 與 X 的差異只回答「明確程序是否有幫助」；不得推廣成模型能力。
- 不得把 V4 與 V3 的結果合併。
- 若 X 改善但定位錯誤，記為「有程序、無正確比對」。
- 不得在看到結果後修改案例或判分標準。

## 8. 產物

`research_data/dsdc_verification_v4/<timestamp>/<model>/<condition>/<case>/result.json`
