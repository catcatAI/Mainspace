<!--
  FILE_PATH: plans/DSDC_STATE_INTERFACE_P2_RESULTS_2026-12-15.md
  FILE_TYPE: research results
  PURPOSE: fair state_update retest with the full schema
  STATUS: descriptive only; n=1 per instance
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# `state_update` 介面重測結果（2026-12-15）

> 預註冊：`plans/DSDC_STATE_INTERFACE_P2_PROTOCOL_2026-12-15.md`。
> 產物：`research_data/dsdc_state_interface_p2/20261215T043538/`。
> 每格 n=1、`/no_think`。崩潰的 `20261215T043508` 是開發紀錄，不列入結果。

## 1. 逐欄位結果

| 模型 | 位置 | 工具呼叫 | position | compare | status | evidence | 容器回應 | 通過 |
|---|---|---|---|---|---|---|---|---|
| 0.6B | 2 | 是 | 是 | 是 | 是 | 是 | ACCEPTED | **是** |
| 0.6B | 4 | 是 | 是 | 是 | 是 | **否** | ACCEPTED | 否 |
| 4B | 2 | 是 | 是 | 是 | 是 | 是 | ACCEPTED | **是** |
| 4B | 4 | 是 | 是 | 是 | 是 | 是 | ACCEPTED | **是** |

## 2. 唯一失敗的細節

0.6B 第 4 筆的 `evidence` 是 `72:30 整理结果`，原文是 `72:30 整理結果`。
只差一個簡體字（结果／結果）。依預註冊的精確比對判為未通過；
容器本身只檢查 evidence 非空，所以回應是 ACCEPTED。

## 3. 可說的

- **補齊 schema 後，`state_update` 基本可用**：4 格中 3 格所有欄位正確且被接受。
  上一輪 P2 的失敗主要是介面資訊不足，不是模型完全不會更新。
- 兩個模型都能提供整數 `position`、`compare`、合法 `status` 與非空 `evidence`，
  至少在一次以上。
- `state_fidelity=False` 是設計使然：每格只更新 1 筆，其餘 4 筆仍是 pending，
  不是更新失敗。
- evidence 欄位仍可能出現字面偏差（簡繁混寫）。

## 4. 不能說的

- 不能說模型已穩定遵循 `state_update`：每格 n=1，且 0.6B 有一次 evidence 失敗。
- 不能說 4B 比 0.6B 強：只有 4 格。
- 不能說開放式自主操作可用：本輪全是明確指令。
- 不能據此解鎖 R5 的 48 次 pilot；自主觸發仍未測。
- 不能與前一個介面探針的分數合併。

## 5. 下一步

若要再往前，應另案預註冊一個很小的**開放式操作探針**：只給任務需求，不指定要呼叫哪個工具，觀察模型是否自行讀取、更新與確認。通過後才回到 R5 的執行前檢查。
