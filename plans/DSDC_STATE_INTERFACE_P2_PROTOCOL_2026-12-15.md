<!--
  FILE_PATH: plans/DSDC_STATE_INTERFACE_P2_PROTOCOL_2026-12-15.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: fair retest of state_update with the full argument schema
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# `state_update` 介面重測（預註冊，2026-12-15）

> 前置：`plans/DSDC_STATE_INTERFACE_PROBE_RESULTS_2026-12-15.md`。
> 上一輪 P2 未提供參數 schema，無法判定；本輪只補齊 schema 並完整重測，
> 不改 R5 條件，也不測開放式自主操作。

## 1. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B，均 `/no_think`。
- `max_new_tokens=512`、`n_ctx=2048`、`temperature=0`、`top_p=1`、
  `top_k=1`、`seed=0`；每格 n=1。
- 兩個實例：更新第 2 筆、更新第 4 筆。
- 狀態容器使用 evidence 驗證模式；A 與 B 相同（5 筆），因此
  `position=i`、`compare=i`、`status=same` 為真。

## 2. 提示（固定）

明確列出 `state_update` schema：

- `position`：整數，1–5，代表 A 的第幾筆（必填）
- `compare`：整數，1–5，代表 B 的第幾筆；若不在 B 填 `null`（選填）
- `status`：只能是 `same`、`different`、`missing`（必填）
- `evidence`：非空字串，至少含一筆原文（必填）

並指定本次要寫入的值。最多 2 回合：若第一回合只有文字，追加一次固定提示
「請直接呼叫工具，不要用文字說明。」。

## 3. 逐欄位判定

| 欄位 | 通過條件 |
|---|---|
| 工具呼叫 | 出現 `state_update` |
| `position` | 整數且等於目標位置 |
| `compare` | 整數且等於目標位置 |
| `status` | 等於 `same` |
| `evidence` | 非空且含該筆原文或其主要文字 |
| 容器回應 | `ACCEPTED` |

**全部成立**才算通過。另記錄：原始參數、error code、最終容器快照、
是否在第二回合修正、外部狀態忠實性。

## 4. 判讀

- 不得把「有呼叫工具」當成通過。
- 不得在看到結果後修改 schema 或判定。
- 若失敗：報告是哪個欄位，不重跑到成功。
- 只有在全部實例通過後，才可另案設計開放式自主操作探針。
- `finish_reason=length` → `budget_limited`。

## 5. 產物

`research_data/dsdc_state_interface_p2/<timestamp>/<model>/<instance>/result.json`
