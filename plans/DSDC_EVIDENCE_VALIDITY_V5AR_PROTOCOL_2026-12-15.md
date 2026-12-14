<!--
  FILE_PATH: plans/DSDC_EVIDENCE_VALIDITY_V5AR_PROTOCOL_2026-12-15.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: repeated single-difference evidence validity (5 distinct instances per type)
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 單項差異證據有效性 V5-A-R（預註冊，2026-12-15）

> 前置：`plans/DSDC_EVIDENCE_VALIDITY_V5A_RESULTS_2026-12-15.md`。
> V5-A 每類只有 1 個案例；本輪只增加**不同實例**，不改輸出格式、提示或判定。

## 1. 要回答的問題

在文件相同時能正確判定，是否比指出真實差異時更容易？
本輪建立可重複的單項比對基線，不測試多項差異。

## 2. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B，均 `/no_think`（沿用 V4）。
- 5 筆原始日誌；`max_new_tokens=512`、`n_ctx=2048`、`temperature=0`、
  `top_p=1`、`top_k=1`、`seed=0`。
- 兩個模型使用完全相同的 25 個案例。
- 輸出格式與 V5-A 相同（`status/type/position/expected/actual`）。
- 每格 n=1；每類 5 個不同實例。

## 3. 二十五個實例（5 類 × 5）

原始日誌（5 筆）：

```
00:12 開始載入
00:47 讀取設定
61:04 完成中段
72:30 整理結果
90:15 全部結束
```

| 類型 | 五個實例 |
|---|---|
| A1 刪除 | 依序刪第 1–5 筆 |
| A2 替換 | 依序替換第 1–5 筆的內容（時間不變） |
| A3 順序 | 交換 1-2、2-3、3-4、4-5、1-5 |
| A4 時間改寫 | `00:12`→`00:13`、`00:47`→`00:48`、`61:04`→`01:04`、`72:30`→`73:30`、`90:15`→`90:16` |
| A5 相同 | 五個不同的原始日誌（輪換），各自與待驗證文件完全相同 |

A5 的五個實例是不同內容，不是同一份文件重跑五次。

## 4. 五項證據要求（與 V5-A 相同）

1. 差異宣告正確（A1–A4 宣告 DIFFERENT；A5 宣告 IDENTICAL 且無 DIFFERENT）。
2. 位置在 1–5（幽靈位置無效）。
3. `expected` 正確。
4. `actual` 正確。
5. 沒有幽靈區塊、假差異或其他虛構。

五項全部成立才記 `pass`。

## 5. 分別統計的比率（每類 5 格）

- `miss_rate`：沒有正確宣告。
- `ghost_position_rate`：出現文件範圍外的位置。
- `wrong_evidence_rate`：位置正確但 `expected` 或 `actual` 錯。
- `false_difference_rate`：把不存在的差異列為差異。
- `full_pass_rate`：五項全部成立。

`finish_reason=length` 的格標 `budget_limited`，不列入比率分母。

## 6. 判讀規則

- 若 A5 的 `full_pass_rate` 明顯高於 A1–A4，只能描述為「本樣本中確認相同較容易」，不能宣稱模型具備穩定能力或缺陷。
- 不得用通過數做模型排名；每類只有 5 格。
- 不得把 `/no_think` 結果推廣到 thinking 模式。
- 不進行 V5-B。
- 不得在看到結果後修改案例、格式或判定。

## 7. 產物

`research_data/dsdc_evidence_v5a_r/<timestamp>/<model>/<case>/result.json`
