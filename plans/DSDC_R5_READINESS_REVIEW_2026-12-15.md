<!--
  FILE_PATH: plans/DSDC_R5_READINESS_REVIEW_2026-12-15.md
  FILE_TYPE: readiness review
  PURPOSE: pre-execution check for R5 against the frozen specification
  STATUS: NOT READY to run the 48-cell pilot
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# R5 執行前檢查（2026-12-15）

> 規格：`plans/DSDC_R5_STATE_CONTAINER_SPEC_2026-12-15.md`。
> 本文件只做檢查，不執行 48 次 pilot。
> 判定：**不可執行**；runner、離線測試與上下文容量已通過，但兩個模型在 B/C
> 都沒有使用任何狀態工具，介入未被執行。

## 1. 檢查結果

| 項目 | 證據 | 狀態 |
|---|---|---|
| 驗證器只回三態＋error code、不洩漏答案 | `test_validator_returns_only_three_states_and_never_leaks_content` | **通過** |
| 容器位置／內容／狀態驗證 | `test_schema_mode_...`、`test_evidence_mode_...` | **通過** |
| 提示 A/B/C 只差工具段 | `test_arm_prompts_share_the_task_section...` | **通過** |
| 成本欄位分開記錄、避免重複計算 | `test_budget_record_keeps_cost_fields_separate` | **通過**（`tool_return_tokens` 不加入總量） |
| 驗證互動軌跡（三態＋下一動作） | `test_validation_log_records_response_and_next_action` | **通過** |
| `coverage_claimed` vs `coverage_valid` | `test_evidence_mode_accepts_truthful_updates_and_confirms` | **通過** |
| 回述前後快照整合進 runner | `R5Run.readback`、`compare_readback`、`test_readback_...` | **通過（離線）** |
| `compensation` 由完整軌跡判定 | `detect_compensation`、`test_correct_conclusion_with_wrong_state...` | **通過（離線）** |
| Runner 離線流程（scripted backend） | `tests/test_dsdc_r5_runner.py` | **通過** |
| 真實模型預算預檢（input＋generation ≤ `n_ctx`） | precheck：最大回合 1082/8192；512 時 4B B/C 截斷，1024 時不截斷 | **容量通過** |
| 真實軌跡的狀態工具使用 | 兩個模型的 B/C 都是 0 次 `state_read`／`state_update`／`state_confirm` | **失敗：介入未被執行** |
| 真實軌跡的 `compensation` 判定 | 沒有 validation event，無案例可驗證 | **無法驗證** |
| 48 次一次性 pilot | 前置未全部合格 | **未執行** |

測試：`python3 -m pytest tests/ -q -k dsdc` → **104 passed**。

## 2. 目前可說的

- 狀態層（容器、三態驗證器、不洩漏、提示一致性、成本欄位、驗證互動日誌）
  已由測試確認。
- A／B／C 的提示共用完全相同的前置任務文字，差異只在工具說明。
- 驗證器回應不含任何文件原文；錯誤只以 `POSITION_INVALID`、
  `CONTENT_MISMATCH`、`STATUS_MISMATCH`、`SCHEMA_INVALID`、`EVIDENCE_MISSING`
  表示。

## 3. 尚缺什麼

1. **狀態工具使用尚未成立**：在固定提示下，兩個模型的 B/C 都沒有呼叫任何狀態
   工具。1024 token 預算下已無截斷，所以這不是容量問題，也不是生成預算問題。
2. 因此驗證三態、回述快照與 `compensation` 都沒有真實軌跡可驗證。
3. **不建議再調提示**。若要用這些模型測 R5，必須先另案預註冊一個「介面遵循」
   探針，確認模型能用狀態工具；否則 R5 介入不可測。

在 1 成立之前，不得跑 48 次，也不得用本文件宣稱狀態容器有效或無效。

## 4. 本次預檢發現的執行器缺陷

- R5 提示漏了 `/no_think`，導致第一輪預檢其實在 thinking 模式下跑並被
  512 token 截斷。修正後 1024 預算不再截斷；`n_ctx` 始終充足。

## 5. 介面探針的補充（2026-12-15）

`plans/DSDC_STATE_INTERFACE_PROBE_RESULTS_2026-12-15.md` 顯示：在單一明確指令下，
兩個模型都成功呼叫 `state_read` 與 `state_confirm`（由工具事件確認）。
`state_update` 的參數則不完整（0.6B 缺 `position`、4B 用 `id`），但該提示沒有
列出參數 schema，無法判定。

因此：

- R5 的「介入未被執行」仍是事實，且 48 次 pilot 仍不得執行。
- 但不能說「模型無法使用狀態工具」；問題在於開放式流程沒有觸發使用，
  以及多欄位更新的參數協定尚未成立。

P2 重測（`plans/DSDC_STATE_INTERFACE_P2_RESULTS_2026-12-15.md`）：補齊參數 schema
後 4 格中 3 格完整通過；唯一失敗是 0.6B 的 `evidence` 簡繁混寫。因此明確指令下的
`state_update` 基本可用；**開放式自主操作仍未測**，R5 仍維持鎖定。

開放式操作探針（`plans/DSDC_OPEN_ENDED_STATE_PROBE_RESULTS_2026-12-15.md`）：
4 格全部 `partial`，沒有 `complete`。4B 在相同題完成了狀態且 `state_confirm`
成功，卻沒有輸出結論；刪除題則是 40 次更新、8 次接受、確認全被拒、狀態不完整。
自主流程尚未成立，R5 仍鎖定。

擴展探針（`plans/DSDC_OPEN_ENDED_STATE_PROBE_REPEAT_RESULTS_2026-12-15.md`）：
「狀態完整、無結論」在 4B 的相同題重現 2/3；確認成功後仍繼續呼叫工具
（8–36 次）。刪除題持續不完整；order-1 是「狀態不忠實、結論正確」的補償候選。
0.6B 六格都沒有組織出讀取／確認／結論。R5 仍鎖定。

## 4. 下一步

先實作 R5 runner 與其離線（scripted backend）測試，再重做本檢查。若檢查全部通過，
才一次性執行 48 次 pilot；不得在看到中途結果後調整條件。
