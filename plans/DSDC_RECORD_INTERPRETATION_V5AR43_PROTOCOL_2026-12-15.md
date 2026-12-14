<!--
  FILE_PATH: plans/DSDC_RECORD_INTERPRETATION_V5AR43_PROTOCOL_2026-12-15.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: unambiguous records and text-vs-JSON presentation control
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 紀錄理解 V4.3（預註冊，2026-12-15）

> 前置：`plans/DSDC_RECORD_FIDELITY_V5AR41_R42_RESULTS_2026-12-15.md`。
> R4.2 的順序紀錄只交換對照位置、沒有明說順序改變，造成歧義。
> R4.3 修正紀錄措辭，並加入「同一紀錄、兩種呈現」的對照。
> 本輪不加入狀態容器。

## 1. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B，均 `/no_think`。
- `max_new_tokens=512`、`n_ctx=2048`、`temperature=0`、`top_p=1`、
  `top_k=1`、`seed=0`；每格 n=1。
- 只給已驗證紀錄，不給原始文件。

## 2. 無歧義紀錄（由外部真值建構）

四個案例：相同、刪除、替換、順序。

- 每筆位置都附：對照位置與結果（相同／不同／缺少）。
- 順序案例額外明寫：`順序：ORDER_CHANGED（位置 1 與位置 3 的內容互換）`。
- 其餘案例明寫：`順序：未變更`。

紀錄由 `truth_for` 產生，並在寫入結果時記錄 `record_matches_truth=true`
（建構時即由真值產生）。

## 3. 兩種呈現（唯一變因）

| 形式 | 內容 |
|---|---|
| 文字 | 逐行「位置 N：…」＋「順序：…」 |
| JSON | `{"positions": [...], "order_changed": bool, "order_note": ...}` |

兩者編碼相同事實；提示其餘部分、解碼與預算完全相同。

## 4. 模型只輸出

```
最終結論：有差異或無差異
理由：...
```

## 5. 判讀

- `finish_reason=length` → `budget_limited`，不得解讀。
- 每個案例的預期結論：相同 → 無差異；其餘 → 有差異。
- 文字與 JSON 的差異只能說明「呈現形式是否影響」，不能說明模型是否「理解」紀錄。
- 不得做模型排名；每格 n=1。
- 不得與 R4.1／R4.2 的分數合併。
- 不得在 R4.3 完成前進行 R5。

## 6. 產物

`research_data/dsdc_record_interpretation_r43/<timestamp>/<model>/<format>/<case>/result.json`
