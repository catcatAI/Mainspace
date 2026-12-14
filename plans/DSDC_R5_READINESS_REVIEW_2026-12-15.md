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
> 判定：**尚未達到可執行狀態**；狀態層已驗證，runner 整合尚未實作。

## 1. 檢查結果

| 項目 | 證據 | 狀態 |
|---|---|---|
| 驗證器只回三態＋error code、不洩漏答案 | `test_validator_returns_only_three_states_and_never_leaks_content` | **通過** |
| 容器位置／內容／狀態驗證 | `test_schema_mode_...`、`test_evidence_mode_...` | **通過** |
| 提示 A/B/C 只差工具段 | `test_arm_prompts_share_the_task_section...` | **通過** |
| 成本欄位分開記錄 | `test_budget_record_keeps_cost_fields_separate` | **通過** |
| 驗證互動軌跡（三態＋下一動作） | `test_validation_log_records_response_and_next_action` | **通過** |
| `coverage_claimed` vs `coverage_valid` | `test_evidence_mode_accepts_truthful_updates_and_confirms` | **通過** |
| 回述前後快照整合進 runner | 容器有 `snapshot()`，但 runner 尚未實作 | **待完成** |
| `compensation` 由完整軌跡判定 | 需要 runner 與最終狀態 | **待完成** |
| `n_ctx` 預算實測（input＋generation） | 需要 runner 量測 | **待完成** |
| 48 次一次性 pilot | 前置未全部合格前不得執行 | **未執行** |

測試：`python3 -m pytest tests/ -q -k dsdc` → **99 passed**。

## 2. 目前可說的

- 狀態層（容器、三態驗證器、不洩漏、提示一致性、成本欄位、驗證互動日誌）
  已由測試確認。
- A／B／C 的提示共用完全相同的前置任務文字，差異只在工具說明。
- 驗證器回應不含任何文件原文；錯誤只以 `POSITION_INVALID`、
  `CONTENT_MISMATCH`、`STATUS_MISMATCH`、`SCHEMA_INVALID`、`EVIDENCE_MISSING`
  表示。

## 3. 尚缺什麼

1. **R5 runner**：把 `TaskState`、`ValidationLog`、模型迴圈與中途回述整合；
   目前只有狀態層，沒有執行迴圈。
2. **回述快照比較**：`snapshot_before_readback`／`readback_text`／
   `snapshot_after_readback` 的外部比較與分類。
3. **`compensation` 判定**：需要完整軌跡（重讀、重算、修正）才能判定。
4. **預算實測**：最長輸入＋生成是否小於 `n_ctx`。

在 1–4 完成並通過之前，不得跑 48 次，也不得用本文件宣稱狀態容器有效或無效。

## 4. 下一步

先實作 R5 runner 與其離線（scripted backend）測試，再重做本檢查。若檢查全部通過，
才一次性執行 48 次 pilot；不得在看到中途結果後調整條件。
