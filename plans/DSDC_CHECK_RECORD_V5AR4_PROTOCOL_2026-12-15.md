<!--
  FILE_PATH: plans/DSDC_CHECK_RECORD_V5AR4_PROTOCOL_2026-12-15.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: observable checking record with external validation
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 檢查紀錄可觀測化 V5-A-R4（預註冊，2026-12-15）

> 前置：`plans/DSDC_EVIDENCE_VALIDITY_V5AR3_RESULTS_2026-12-15.md`。
> R3 只能看到最終差異報告；R4 要求模型輸出逐筆檢查紀錄，再由外部程式核對。
> 本輪**不**測試狀態容器；那只在 R4 基線建立後另案進行。

## 1. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B，均 `/no_think`。
- 5 筆原始文件 A；B 為單一差異版本。
- `max_new_tokens=1024`、`n_ctx=2048`、`temperature=0`、`top_p=1`、
  `top_k=1`、`seed=0`。
- 兩模型共用相同案例；每格 n=1。

## 2. 四個案例

| 案例 | B 的內容 |
|---|---|
| R4-delete | 刪除 A 的第 2 筆 |
| R4-replace | 替換 A 的第 3 筆內容（時間不變） |
| R4-order | 交換 A 的第 1、3 筆 |
| R4-identical | 與 A 完全相同 |

## 3. 要求的檢查紀錄（每筆 A 一組）

```
位置：A 的第幾筆
對照位置：B 的第幾筆，或 NONE
A內容：你在 A 讀到的原文
B內容：你在 B 讀到的原文，或 MISSING
核對狀態：相同／不同／未檢查
差異類型：無／刪除／新增／替換／順序／格式
證據：支持判斷的原文
---
（重複，最後另加）
覆蓋：已檢查幾筆
未檢查：哪些位置
最終結論：有差異或無差異
```

## 4. 外部驗證器（不看模型的自我評價）

逐區塊核對：

- **位置有效**：位置在 1–5；對照位置在 1–5 或 NONE。
- **內容真實**：`A內容` 與 A 的該位置相符；`B內容` 與 B 的對照位置相符，
  或該筆確實不在 B 中而標為 MISSING。
- **狀態真實**：`核對狀態` 等於該位置配對後的實際相同／不同。
- **類型真實**：真有差異的位置，`差異類型` 與真值相符。
- **覆蓋**：A 的每一筆都有紀錄且非「未檢查」。
- **結論**：最終結論（有差異／無差異）與真值相符。

## 5. 失敗分類（可多重）

| 旗標 | 條件 |
|---|---|
| `coverage_gap` | 有 A 位置沒有有效紀錄 |
| `untrustworthy_record` | 宣稱檢查了位置，但 A/B 內容與實際不符 |
| `judgement_error` | 內容正確，但狀態或類型錯 |
| `fabricated_position` | 位置或對照位置超出範圍 |
| `conclusion_error` | 紀錄全部內容正確且找到真差異，但最終結論錯 |

## 6. 判讀規則

- `finish_reason=length` → `budget_limited`，不得解讀。
- 模型自述「已檢查」不構成證據；只有外部驗證器可判定內容是否真實。
- 不得做模型排名；每案例 n=1。
- 不得把 R4 與 R1–R3 的比率合併。
- 不得推廣到 thinking 模式。
- 不得在看到結果後修改欄位或判定。

## 7. 產物

`research_data/dsdc_check_record_v5a_r4/<timestamp>/<model>/<case>/result.json`
