<!--
  FILE_PATH: plans/DSDC_RECORD_INTERPRETATION_V5AR44_PROTOCOL_2026-12-15.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: paired text/JSON record interpretation over five distinct instances
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 紀錄理解 R4.4：配對重複驗證（預註冊，2026-12-15）

> 前置：`plans/DSDC_RECORD_INTERPRETATION_V5AR43_RESULTS_2026-12-15.md`。
> R4.3 每格只有一例；本輪固定提示與紀錄內容，只增加**不同實例**，並讓
> 文字／JSON 在同一實例上配對。

## 1. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B，均 `/no_think`。
- `max_new_tokens=512`、`n_ctx=2048`、`temperature=0`、`top_p=1`、
  `top_k=1`、`seed=0`。
- 只給已驗證紀錄，不給原始文件。
- 提示與 R4.3 相同，不再改動。

## 2. 「5 次重複」的定義

`temperature=0` 下重跑同一輸入會得到相同輸出。因此每類做 **5 個不同實例**，
不是同一案例重跑五次。文字與 JSON 使用**同一實例的同一內容**，構成真正的配對。

## 3. 八十格設計（4 類型 × 5 實例 × 2 格式 × 2 模型）

| 類型 | 五個實例 |
|---|---|
| 相同 | 5 個不同原始日誌（輪換），文件完全相同 |
| 刪除 | 依序刪第 1–5 筆 |
| 替換 | 依序替換第 1–5 筆的內容 |
| 順序 | 交換 1-2、2-3、3-4、4-5、1-5；紀錄明寫 `ORDER_CHANGED` 與實際交換位置 |

替換與順序分開：替換是「內容本身改變」，順序是「集合相同但位置交換」。

## 4. 紀錄

- 全部由真值建構，無歧義：每筆位置都附對照位置與結果。
- 順序案例明寫：`順序：ORDER_CHANGED（位置 a 與位置 b 的內容互換）`。
- 其餘案例明寫：`順序：未變更`。
- 文字與 JSON 編碼相同事實。

模型只輸出：

```
最終結論：有差異或無差異
理由：...
```

## 5. 評分（每格）

- `correct`：結論正確。
- `wrong_difference`：結論與真值相反。
- `refusal`：拒答或未給結論。
- `format_error`：輸出無法解析。

另做配對分析（同一實例的文字 vs JSON）：

| 文字 | JSON | 記法 |
|---|---|---|
| 對 | 對 | both_correct |
| 對 | 錯 | text_only |
| 錯 | 對 | json_only |
| 錯 | 錯 | neither |

## 6. 判讀

- `finish_reason=length` → `budget_limited`，不得解讀。
- 配對差異只描述「呈現形式是否影響」，不能說明理解機制。
- 不得做模型排名。
- 不得與 R4.1–R4.3 的分數合併。
- 不得在 R4.4 完成前進行 R5。

## 7. 產物

`research_data/dsdc_record_interpretation_r44/<timestamp>/<model>/<format>/<case>/result.json`
