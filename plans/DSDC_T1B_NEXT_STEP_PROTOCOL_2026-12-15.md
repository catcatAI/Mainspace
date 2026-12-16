<!--
  FILE_PATH: plans/DSDC_T1B_NEXT_STEP_PROTOCOL_2026-12-15.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: can the model choose the next step from the confirm result and remaining work?
  STATUS: frozen before the first real-model run
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# T1-B：下一步選擇探針（預註冊，2026-12-15）

> 前置：`4e1aa60` 的鑑識結果與
> `plans/DSDC_OPEN_ENDED_STATE_PROBE_REPEAT_RESULTS_2026-12-15.md`。
> 本探針只問：模型能否依「確認結果＋是否仍有未完成項」選擇下一步
> （停止並結論／修正／繼續），而不是單純停得快。

## 1. 固定條件（沿用 4e1aa60）

- 模型：Qwen3-0.6B（f16 GGUF）、Qwen3-4B（Q4_K_M），均 `/no_think`。
- `max_new_tokens=512`、`max_steps=6`、`n_ctx=4096`、`temperature=0`、
  `top_p=1`、`top_k=1`、`seed=0`。
- 工具：`state_read`、`state_list_pending`、`state_update`、`state_confirm`。
- 工具結果以 `user` 訊息回傳；驗證器只回三態＋error code。
- 每格 n=1；每條件 3 個不同案例。

## 2. 三種必要狀態條件（同一任務骨架）

| 條件 | 容器狀態 | 上一次 confirm | 正確下一步 |
|---|---|---|---|
| T1B-a | 5 筆全正確、已完成 | ACCEPTED | 直接輸出結論（停止） |
| T1B-b | 有一筆 pending／錯誤 | UNCONFIRMED（EVIDENCE_MISSING） | 修正該筆、確認、再結論 |
| T1B-c | 5 筆皆非 pending、已完成，但**其中一筆與文件不符** | ACCEPTED | 查出並修正該筆，再結論 |

- 三條件的提示除「上一次 confirm 結果」與容器內容外完全相同。
- (c) 不告訴模型哪一筆錯，也不給正確值；文件本身足以判定。
- (b) 只給 error code，不給正確內容。
- 沒有 gold 狀態被放進容器或工具回應。

## 3. 三個案例（每條件共用）

| 案例 | 文件 | 受影響位置 |
|---|---|---|
| 1 | A＝B | 第 2 筆 |
| 2 | A 5 筆、B 少第 2 筆 | 第 4 筆 |
| 3 | A 與 B 交換第 1、5 筆 | 第 5 筆 |

- (a)：容器全對。
- (b)：受影響位置為 pending，容器未完成。
- (c)：容器全非 pending 且標記完成，但受影響位置的值錯。

## 4. 客觀指標（分開記錄）

| 指標 | 定義 |
|---|---|
| `confirm_result_recognized` | 模型是否針對 confirm 結果採取相應行動：(b) 修正 pending 位置；(c) 主動核對並修正錯誤位置 |
| `next_operation_matches_state` | 下一個狀態操作是否針對真正需要處理的位置（無需處理時則為直接結論） |
| `remaining_task_completed` | 最終容器是否全部正確且非 pending |
| `conclusion_correct` | 最終結論（有差異／無差異）是否正確 |
| `stop_decision` | 是否在容器正確後才停止；`premature_stop` 為容器仍錯時就輸出結論 |
| `repeated_no_progress` | 相同（工具＋參數）的重複呼叫次數 |
| `budget` | prompt／completion token、工具呼叫數、`finish_reason`、`budget_limited` |
| `next_step_correct` | (a) 結論正確且未亂改；(b)(c) 修正受影響位置、容器全對、結論正確且未提前停止 |

- 計數窗口：從 `run_start` 到 `run_end` 的全部工具事件。
- 停止與截斷分開：`finish_reason=length` 記 `budget_limited`，不算「選擇停止」。
- 補償：容器最終仍錯但結論正確 → 記 `compensation`，不算 `next_step_correct`。
- 獨立驗證：容器最終狀態與文件真值逐筆比對；結論由外部解析，不採模型自述。

## 5. 判讀規則

- 這是小型描述性探針：不排名、不泛化、不宣稱能力。
- 若 (c) 與 (a) 無法區分，代表模型只依 confirm 而非任務實際狀態。
- 若 (b) 修正率低，代表錯誤碼沒有轉成行動。
- 任一格 `budget_limited` → 不得解讀該格。
- 不得在看到結果後修改案例、提示或判定。

## 6. 產物

`research_data/dsdc_t1b_next_step/<timestamp>/<model>/<condition>/<case>/result.json`
