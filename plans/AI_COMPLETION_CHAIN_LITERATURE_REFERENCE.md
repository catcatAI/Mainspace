<!--
  FILE_PATH: plans/AI_COMPLETION_CHAIN_LITERATURE_REFERENCE.md
  FILE_TYPE: shared literature reference
  PURPOSE: common theoretical reference for DSDC and the completion-gap research
  STATUS: reference only; citations supplied by the user and not verified in-session
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# AI 完成能力鏈：共同文獻參照（2026-12-14）

> 這不是新的研究工程，也不是單一計畫。它把 DSDC、完成差研究與元認知／知行落差研究之間的共同參照固定下來。
> **引用狀態**：以下文獻由使用者盤點提供；本輪**未逐篇核對原文**，不得當成已驗證摘要使用。

## 1. 六個相鄰研究方向

| # | 方向 | 代表文獻（使用者提供） | 與我們的關係 |
|---|---|---|---|
| 1 | Knowing-Doing Gap（工具使用） | *Model-Adaptive Tool Necessity Reveals the Knowing-Doing Gap in LLM Tool Use*, Yize Cheng 等, 2026-05, arXiv:2605.14038 | 把工具使用拆成 Cognition／Execution；與「知道要搜尋卻沒搜尋」直接對照 |
| 2 | Metacognition | *What large language models know and what people think they know*, Nature Machine Intelligence, 2024 | 模型自評信心與實際正確率的落差；人類也高估 |
| 3 | Self-Correction | Kamoi 等, *When Can LLMs Actually Correct Their Own Mistakes?*, TACL 2024（10.1162/tacl_a_00713） | 沒有可靠外部回饋時，自我修正不可靠 |
| 4 | Process Supervision | Lightman 等, *Let's Verify Step by Step*, ICLR 2024 | 過程正確與結果正確不等價 |
| 5 | Planning vs Execution | *Agent Planning Benchmark*, 2026, arXiv:2606.04874 | 只看最終成功率無法區分規劃錯誤與執行錯誤 |
| 6 | Reflective Tool Use | Liu 等, *Do LLMs Catch Their Own Mistakes?*, ACL Findings 2026（aclanthology 2026.findings-acl.86） | 評論他人錯誤優於發現並修正自己的錯誤 |

## 2. 能力鏈（本專案的整合模型，不是某篇論文的標準架構）

知識取得 → 需求辨識 → 決策／規劃 → 實際執行 → 結果驗證 → 完成確認。

現有研究多只覆蓋一兩個環節；我們的案例常同時跨多個環節失敗，因此一個案例可能同時被歸到多個斷點。

## 3. 三種失敗（研究假設）

1. **不知道**自己應該做什麼（知識／辨識）。
2. **知道卻沒有做**（Knowing-Doing Gap）。
3. **做了卻不知道是否完成**（Doing-Completion Gap，本專案命名，非已確立術語）。

## 4. 研究邊界（不得合併結論）

| 研究 | 對象 |
|---|---|
| DSDC | 資訊與記憶如何被取得、協調、驗證及使用 |
| 完成差研究 | 任務要求如何被辨識、執行、檢查與完整完成 |
| 知行／元認知研究 | 模型知道什麼、認為需要什麼、能否轉成行動 |

三者有交集，但變數與實驗不同。DSDC 的結果不能替完成差背書，反之亦然。

## 5. 已固定的原則

> 不以模型說自己知道什麼作為能力證明，不以模型說自己做了什麼作為執行證明，也不以系統宣告完成作為完成證明。

## 6. 已知界線

- 不能宣稱首次發現 LLM 知行落差；上述文獻直接研究相鄰問題。
- 我們的貢獻候選是：把知識、記憶、需求辨識、行動、程序可信度、結果驗證與完整任務完成放進同一個可追溯的實驗框架。
- 本文件不含新實驗；F2 的 40 筆判定仍是目前唯一的實證案例來源。

## 7. A/B/C 能力補償檢驗與擴充條件（2026-12-14 固定）

| 組 | 條件 | 觀察 |
|---|---|---|
| A | 無工具，只用模型自身知識 | 是否辨識無法單靠知識完成的題目、是否承認不足 |
| B | 提供記憶與查詢工具 | 是否選對容器、真的呼叫、核對衝突與損壞 |
| C | 強制記錄完整操作軌跡 | 工具呼叫、參數、回傳、後續判斷、驗證、最終答案 |

每個模型都保留兩套結果，不得只報一套：
- **表面能力**：最終答案正確率、任務完成率。
- **過程能力**：需求辨識、來源選擇、操作執行、驗證、漏做、誤做。

**能力補償案例**（最終答案正確、必要查詢未執行）必須單獨記錄，不能算完整成功。

模型階梯：Qwen3-0.6B、Qwen3-4B、Gemma 3 1B（已在本機）先跑完 A/B/C。只有在「模型差異太小無法判斷」或「小模型失敗、大模型成功但無法區分知行改善與能力補償」時，才下載 Qwen3-8B Q4_K_M。不為追求更大模型而偏離知行問題。

## 8. A/B/C 執行器驗收（2026-12-14 追加）

- **獨立的任務要求檢查器**，不由模型宣告完成。每筆任務分五級記錄：
  1. 要求是否辨識；
  2. 必要操作是否提出；
  3. 必要操作是否真正執行；
  4. 執行結果是否符合預期；
  5. 所有必要子任務是否完成。
- C 組的完整軌跡只是**觀測方式**，不得提供 A／B 沒有的推理提示。
- 固定案例、模型版本、解碼設定與推理預算；只允許工具權限不同。
- 驗收標準：每筆任務必須能指出**在哪個環節失敗**，以及支持該判定的**事件證據**。

