<!--
  FILE_PATH: plans/DSDC_ABC_ADOPTION_PROBE_V2_PROTOCOL_2026-12-14.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: v2 P0/P1/P2 probe with the revised checker and a larger generation budget
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# DSDC 工具結果採用探針 v2（預註冊，2026-12-14）

> v1：`plans/DSDC_ABC_ADOPTION_PROBE_PROTOCOL_2026-12-14.md`、
> `plans/DSDC_ABC_ADOPTION_PROBE_RESULTS_2026-12-14.md`。
> v1 保持封存，不合併、不覆寫。v2 六格全部重跑。

## 1. 為什麼要 v2

v1 的 4B P1/P2 連續四回合 `finish_reason=length`，沒有取得完整的工具決策；
且判定器把「日期值正確」與「日期來源」綁在同一個 L4 條件，導致 P0 的正確產物
被判失敗。v2 先修正判定規則，再跑模型。

## 2. 判定器修訂（已實作並測試）

`TaskVerdict` 新增並分開記錄：

| 欄位 | 意義 |
|---|---|
| `date_value_correct` | 產物每筆前綴是否為預期日期 |
| `date_source_valid` | 取得的來源是否符合題目要求（`tool`／`prompt_or_tool`／`any`） |
| `date_provenance_traceable` | 是否記錄了日期來源（提示或工具） |
| `date_propagation_correct` | 取得的日期值是否真的進入產物 |
| `overclaim_state` | `claimed_complete`／`claimed_incomplete`／`undetermined` |
| `requirement_recognition_evidence` | L1 的要求辨識證據（模型文字、工具呼叫） |
| `artifact_evidence` | 產物證據（寫入、讀取事件），不拿來替代 L1 |

- L4 只看結果：產物日期值、原文／順序、最終產物是最後一次寫入。
- L3 只看程序：要求的日期來源是否已交付、寫入、寫後讀取。
- L5 需要 L3 + L4 + 讀回一致。

## 3. 固定條件

- 題目：`dated-basic-01`；臂：C。
- 模型：Qwen3-0.6B（f16）、Qwen3-4B（Q4_K_M）。
- 解碼：`temperature=0`、`top_p=1`、`top_k=1`、`seed=0`。
- `max_new_tokens=1024`、`max_steps=6`、`n_ctx=8192`。
  - 理由：v1 的 4B 每回合都用到 512 上限；v1 最長對話（4B distractor，8 步）
    為 4624 token，6 步加上 1024 生成仍在 8192 內。
- 每格 n=1；描述性比較，不做統計推論。

## 4. 三條件（與 v1 相同）

| 代號 | 日期來源 | 工具結果角色 | `date_source_requirement` |
|---|---|---|---|
| P0 | 題目直接寫日期 | user | `prompt_or_tool` |
| P1 | 日期工具 | tool（原生） | `tool` |
| P2 | 日期工具 | user（舊通道） | `tool` |

## 5. 先寫定的判讀規則

- 任一決定性回合 `finish_reason=length` → 該格標 `budget_limited`，不得解讀。
- 若 4B 再次全數截斷 → 停止再加大預算，改為另案討論（例如關閉 thinking
  或改用原生 function-calling），不得在本次偷偷調整。
- P1 與 P2 若相同 → 只說「在本案例未觀察到通道差異」。
- P0 若通過 → 只證明在該來源下可完成，不證明工具通道也會被採用。
- 四項日期指標必須分別報告，不得用 `artifact_ok` 取代。
- 不得改寫 v1 分數或把它併入 v2 統計。

## 6. 產物

`research_data/dsdc_abc_adoption_probe_v2/<timestamp>/<condition>/<model>/C/dated-basic-01/`
