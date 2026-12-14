<!--
  FILE_PATH: plans/DSDC_RECORD_FIDELITY_V5AR41_R42_PROTOCOL_2026-12-15.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: separate data acquisition from judgement, and conclusion from record
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 紀錄可信度修復：R4.1／R4.2（預註冊，2026-12-15）

> 前置：`plans/DSDC_CHECK_RECORD_V5AR4_RESULTS_2026-12-15.md`。
> R4 顯示紀錄本身可能不可信，且結論可能與自己的紀錄矛盾。
> 本文件是兩個獨立子實驗；結果分開保存與分析，不合成單一分數。

## 1. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B，均 `/no_think`。
- `max_new_tokens=768`、`n_ctx=2048`、`temperature=0`、`top_p=1`、
  `top_k=1`、`seed=0`；每格 n=1。
- 兩模型共用相同案例與提示。

## 2. R4.1：分離資料取得與判斷

文件以**已編號的行**提供，模型不需要重建整份文件；輸出欄位不含 A/B 內容抄錄。

```
A：
1: 00:12 開始載入
...
B：
1: ...
...
```

模型只輸出：

```
位置：A 的第幾筆
對照位置：B 的第幾筆，或 NONE
結果：相同／不同／缺少
---
最終結論：有差異或無差異
```

外部驗證器逐筆核對（真值由建構時固定）：

- `compare_ok`：對照位置是否正確。
- `result_ok`：相同／不同／缺少是否正確。
- 最終結論是否正確。

四個案例：刪除第 2 筆、替換第 3 筆、交換第 1/3 筆、完全相同。

## 3. R4.2：結論是否遵守紀錄

提供一份**已由外部驗證正確**的檢查紀錄，模型不得重新讀取原始文件（也不提供）。

```
已驗證的檢查紀錄：
位置 1：B 第 1 筆，相同
位置 2：無對應，缺少
...
```

模型只輸出：

```
最終結論：有差異或無差異
理由：...
```

四個紀錄：刪除、替換、順序、完全相同。

## 4. 判讀

- `finish_reason=length` → `budget_limited`，不得解讀。
- R4.1 的失敗只能歸因於「在已提供資料下仍無法正確配對或判斷」，不能再歸因於抄錄。
- R4.2 的失敗只能歸因於「無法從正確紀錄得出結論」，不能歸因於讀取文件。
- 不得做模型排名；每格 n=1。
- 不得與 R4 的結果合併。
- 不得推廣到 thinking 模式；不得在 R4.1／R4.2 尚未完成前進行 R5。

## 5. 產物

- `research_data/dsdc_record_fidelity_r41/<timestamp>/...`
- `research_data/dsdc_record_fidelity_r42/<timestamp>/...`
