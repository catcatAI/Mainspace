<!--
  FILE_PATH: plans/DSDC_EVIDENCE_VALIDITY_V5AR3_PROTOCOL_2026-12-15.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: targeted re-check of surface-format, order/position and same/different asymmetry
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 單項差異證據有效性 V5-A-R3：針對性複驗（預註冊，2026-12-15）

> 前置：`plans/DSDC_EVIDENCE_VALIDITY_V5AR2_RESULTS_2026-12-15.md`。
> V5-A-R2 顯示 0.6B 跨形態重現 0/18，4B 依維度變化（位置 3/3、順序與表面格式
> 各 1/3）。本輪只釐清這兩個線索；不進 V5-B。

## 1. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B，均 `/no_think`。
- 原始輸出格式與五項證據要求不變。
- `max_new_tokens=512`、`n_ctx=2048`、`temperature=0`、`top_p=1`、
  `top_k=1`、`seed=0`；每格 n=1。
- 兩個模型使用完全相同的 18 個案例。

## 2. 提示唯一新增句（全部 18 格相同）

> 註：空白行、項目符號（-）、尾端空白或標點只是呈現方式，不算資料差異。

除此之外提示與 V5-A-R2 相同。此句是為了讓「格式變動」與「資料差異」的
真值無歧義，不是給模型的推理提示。

## 3. 三個子實驗（各 6 格）

### R3-1 表面格式（3 種格式 × 相同／差異）

格式：多餘空行、項目符號、尾端空白＋標點。

- 相同版：內容完全不變，只改呈現方式 → 真值為「無差異」。
- 差異版：同一格式下刪除第 3 筆 → 真值為 MISSING、位置 3。

目的：區分「把格式變動誤認為資料差異」與「格式變動下仍能找到真差異」。

### R3-2 順序與位置分離（3 + 3）

- 順序-only：集合完全相同，只交換（相鄰、遠距、首筆移到最後）。
  真值類型 ORDER；不得報 MISSING／REPLACED。
- 位置替換：集合改變（替換第 1、3、4 筆），順序其餘不變。
  真值類型 REPLACED；不得只報 ORDER。

### R3-3 相同／差異配對（3 種形態 × 2）

形態：5 筆純文字、8 筆純文字、3 筆項目符號。每種準備完全相同版與刪除最後一筆版。
目的：在成對案例上同時測「確認相同」與「提出差異」。

## 4. 統計

- 各組（`surface-same`、`surface-diff`、`order-only`、`replace-real`、
  `paired-same`、`paired-diff`）分別計算：
  漏報率、幽靈位置率、錯誤證據率、假差異率、完整通過率。
- R3-2 另記類型混淆：
  - 順序-only 中出現 ORDER 的次數，以及出現 MISSING／REPLACED 的次數。
  - 位置替換中出現 REPLACED 的次數，以及出現 ORDER 的次數。
- `finish_reason=length` 標 `budget_limited`，不列入分母。

## 5. 判讀規則

- 只描述現象是否在不同形態下重現；不得宣稱能力或缺陷分類。
- 不得做模型排名（每組 3 格）。
- 不得把本輪與 V5-A-R／R2 的通過率直接合併。
- 不得推廣到 thinking 模式。
- 不得在看到結果後修改案例、提示或判定。

## 6. 產物

`research_data/dsdc_evidence_v5a_r3/<timestamp>/<model>/<case>/result.json`
