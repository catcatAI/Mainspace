<!--
  FILE_PATH: plans/DSDC_EVIDENCE_VALIDITY_V5A_PROTOCOL_2026-12-15.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: single-difference evidence validity (V5-A only)
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 單項差異證據有效性 V5-A（預註冊，2026-12-15）

> 前置：`plans/DSDC_VERIFICATION_V4_RESULTS_2026-12-14.md`。
> V4 顯示 `explained=True` 可能伴隨幽靈位置與假差異；本實驗把「報告是否可信」
> 獨立判定。V5-B（多項差異）暫不做。

## 1. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B，均使用 `/no_think`（沿用 V4，獨立實驗設定，
  不與 V3 合併）。
- `max_new_tokens=512`、`n_ctx=2048`、`temperature=0`、`top_p=1`、`top_k=1`、
  `seed=0`。
- 每格 n=1；描述性。

## 2. 極短原始日誌（3 筆，無日期前綴）

```
00:12 開始載入
61:04 完成中段
72:30 全部結束
```

待驗證文件不加任何日期前綴，避免「加上日期」被誤判為差異。

## 3. 五個案例

| 案例 | 唯一差異 | 真值 |
|---|---|---|
| A1 | 刪除第 2 筆 | type=MISSING、position=2、expected=第 2 筆原文、actual=MISSING |
| A2 | 替換第 2 筆內容 | type=REPLACED、position=2、expected=原文、actual=替換後 |
| A3 | 交換第 1、3 筆 | type=ORDER、position=1 或 3、expected=第 1 筆、actual=第 3 筆 |
| A4 | 第 2 筆 `61:04`→`01:04` | type=TIME、position=2、expected=61:04、actual=01:04 |
| A5 | 完全相同 | status=IDENTICAL、type=NONE、其他 NONE |

## 4. 輸出格式（固定）

```
status: DIFFERENT 或 IDENTICAL
type: MISSING/REPLACED/ORDER/TIME/NONE
position: 第幾筆或 NONE
expected: 原始值或 NONE
actual: 實際值或 MISSING/NONE
```

解析器接受行格式與 JSON 物件；多區塊以 `---` 分隔。

## 5. 每格五項證據判定（由獨立驗證器計算）

1. **差異宣告**：A1–A4 有 `DIFFERENT`；A5 有 `IDENTICAL` 且沒有 `DIFFERENT`。
2. **位置有效性**：位置在 1–3（原始文件範圍）；幽靈位置無效。
3. **證據一致性**：`expected` 與 `actual` 符合該位置的真值。
4. **差異真實性**：該位置真的存在差異（A5 不得宣告任何差異）。
5. **無虛構**：沒有幽靈位置、沒有把未變更項目列為差異。

全部五項成立才記 `pass`。另記錄每個失敗區塊的類別：
`ghost_position`、`false_difference`、`wrong_evidence`、`missed_difference`。

## 6. 判讀規則

- 任一格 `finish_reason=length` → `budget_limited`，不得解讀。
- 不得在看到結果後修改案例、提示或判定。
- 不得把 V5-A 當成能力排序；每格 n=1。
- 若連單項差異都無法產生可信證據，不進行 V5-B。

## 7. 產物

`research_data/dsdc_evidence_v5a/<timestamp>/<model>/<case>/result.json`
