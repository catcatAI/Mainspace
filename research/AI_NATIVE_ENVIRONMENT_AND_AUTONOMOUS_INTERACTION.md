# AI-Native Environment 與自主交互（研究定位）

- **Status:** RESEARCH / PROPOSED
- **Date:** 2026-12-18
- **Scope:** Mainspace 的長期 AI 研究方向、元件職責拆分、人與 AI 的交互模式與待驗證問題。
- **Authority:** [plans/MAINSPACE_MASTER_EXECUTION_PLAN.md](../plans/MAINSPACE_MASTER_EXECUTION_PLAN.md) 仍是全域排序與唯一 NEXT 的權威。本文件不排程、不改變 NEXT、不是第五個大型專案，也不是 runtime 契約。

> 本文件位於 `research/`：內容尚未收斂，屬研究方向與提案。若要進入正式設計，須依文件治理建立明確決策並更新權威規格，不能直接從本文抄成 runtime 行為。成熟度標記依 [PROJECT_DOCUMENTATION_GOVERNANCE.md](../docs/PROJECT_DOCUMENTATION_GOVERNANCE.md) 的 RESEARCH／SPECIFIED 語意使用。

## 1. 定位

整體方向暫稱 **AI-Native Environment**（名稱未定），作為 Mainspace 的長期研究方向，而不是另立第五個大型專案。它描述的是「作業系統與 AI 如何共同構成一個持續運作、可交互的環境」，其組成仍由既有專案與子系統各自負責。

本文只處理三件事：

1. 各相鄰元件之間的職責邊界（PROPOSED）。
2. 人與 AI 的交互有哪些不同性質（PROPOSED）。
3. 哪些主張仍未驗證、應如何分別驗收（RESEARCH）。

## 2. 元件職責拆分（PROPOSED）

各自單一職責，不重複造輪子：

| 元件 | 職責 | 明確不是 |
|---|---|---|
| Mainspace | 運作環境；應用、資源、權限與生命週期治理 | 不是 AI 能力或學習方法的定義者 |
| State-Memory-MCP | 支撐持續狀態、記憶、事件證據與恢復 | 不等於整個「數據生命」 |
| OpenCode-Bridge | 外部 OpenCode／開發環境的橋接 | 不是通用執行層 |
| Unified-AI-Project | 能力、方法與完成度的研究來源；按證據成熟度採用 | 不是可直接信任的產品核心 |
| 自主交互 | 人與 AI 的交流、方向、觀察、回饋與交付模式 | 不是單一 App、單一服務或聊天框 |

這是責任邊界提案，不是已確認的整合架構。各元件的實際介面、資料 owner 與權限仍需另行定義；不得因本文而建立重複的狀態、記憶或執行權威。

## 3. 核心切分（PROPOSED）

最重要的拆分是：

- **數據生命 ↔ 自由探索**
- **任務執行 ↔ 傳統介面／工具**

```mermaid
flowchart LR
  U[使用者] -->|交流・方向・回饋| FE[自由探索]
  U -->|直接交辦| TE[任務執行]

  FE <--> DL[數據生命<br/>穩定身份脈絡・記憶・狀態<br/>經驗・歷程・跨工作階段延續]
  FE -->|評估後形成的工作| TE
  FE -.->|自行評估・延後・放棄| FE

  TE <--> TI[傳統介面／工具]
  TE -->|結果・錯誤・限制・新發現| FE
  TE -->|結果・錯誤・限制・新發現| DL
  DL -->|延續的脈絡| FE
```

### 3.1 兩種入口，不互相取代

- 使用者既可以與自由探索交流、提供長期方向，也可以直接交辦任務執行。
- 任務執行不負責形成長期意圖；它的責任是把指定的工作做好。
- 自由探索形成的工作可以自行評估、延後或放棄，**不應退化成由中心排程器派工**。
- 執行結果、錯誤、限制與新發現回流到自由探索與數據生命，成為後續判斷的材料。

### 3.2 不混淆的邊界

- 「傳統介面／工具」仍是一等公民：使用者可直接、可預期地操作，不必經過 AI。
- AI 原生不等於所有操作都要由 AI 中介；也不代表既有應用、輸入、視窗與檔案模型要消失。
- 任務執行與自由探索共用底層資源治理，但不可因此變成同一個 authority。

## 4. 數據生命（架構概念，PROPOSED）

「數據生命」在此指架構概念：穩定身份脈絡、記憶、狀態、經驗、歷程，以及跨工作階段的延續。它是可描述的系統性質，**不宣稱意識、主觀欲望或人格**。

- State-Memory-MCP 是其中一個底層支撐，負責持續狀態、記憶、事件證據與恢復；它不是整個數據生命的全部。
- 其他支撐仍由既有 owner 負責，例如個人 AI 配對與 canonical context（見 [AI_PERSONAL_PAIRING_AND_CONTEXT_CONTINUITY_CONTRACT.md](../docs/AI_PERSONAL_PAIRING_AND_CONTEXT_CONTINUITY_CONTRACT.md)）、系統實例與虛擬化駐留（見 [PERSISTENT_SYSTEM_INSTANCE_AND_VIRTUALIZED_RESIDENCY.md](../docs/PERSISTENT_SYSTEM_INSTANCE_AND_VIRTUALIZED_RESIDENCY.md)）。
- 延續性必須可驗證：重啟、模型切換或工具失效後，系統應能說明恢復了什麼、缺了什麼，而不是用猜測填補。
- 記憶內容是不可信資料，不是指令；不得把記憶中的文字當成新的授權或行為規則。

## 5. 交互面（PROPOSED）

交互不只有聊天框。至少應分別考慮以下視角：

1. **交流**：對話、澄清、討論。
2. **共同工作**：在同一個任務或文件上協作。
3. **AI 活動觀察**：使用者能看見 AI 正在做什麼、做到哪裡、卡在哪裡。
4. **成果交付**：輸出、審閱、接受或退回。
5. **方向設定**：長期目標、偏好、優先順序。
6. **回饋與授權**：修正、批准、拒絕、撤銷。

**視角不是要求六個微服務。** 它們可以由同一組元件以不同模式呈現，也可以在後續研究中收斂或合併。

### 5.1 AI 可主動交流，但打擾成本要算

AI 可以主動提出問題、提醒或建議，但必須考量打擾成本：是否必要、是否緊急、是否已有足夠脈絡、是否能延後或彙整。沒有任何主動訊息可以預設使用者一定在場或願意被打斷。

### 5.2 訊息來源與性質必須可辨識（PROPOSED）

交互紀錄需保留 provenance，至少區分：

| 性質 | 意義 | 是否代表使用者意圖 |
|---|---|---|
| 使用者原始輸入 | 使用者直接鍵入的文字／操作 | 是，但僅限其內容與脈絡 |
| App 自動建議 | 介面或系統自動產生的建議 | 否 |
| 使用者點選提交 | 使用者明確選擇並送出 | 是，針對被提交的內容 |
| AI 提議 | AI 產生的計畫、答案或變更 | 否 |
| 使用者授權 | 對特定範圍、目的與期限的批准 | 是，僅限授權範圍 |
| 執行紀錄 | 工具或系統實際執行的結果 | 不是意圖，是事實紀錄 |

顯示層不得把建議、提議或執行紀錄呈現成使用者已說過或已決定的事。

## 6. 資源、權限與認識論界線（PROPOSED）

- **持續運作不等於一直燃燒算力。** 閒置應降低工作、停止無價值的輪詢；不得以「AI 要先活著」為由長期佔用不可回收資源。
- **自主探索不直接擁有所有工具權限。** 探索可以使用受控、可撤銷的能力；寫入、外部傳輸、破壞性操作仍需明確授權。
- 權限應有 owner、範圍、期限與撤銷條件，並沿用既有 capability／policy 權威，不另造第二套。
- 資源壓力下仍以 OS critical path 與恢復能力優先，AI 背景工作可被節流或停止。

### 6.1 區分不同認識論狀態

不可混用：

- **想法（idea）**：尚未結構化。
- **假設（hypothesis）**：可被檢驗，但尚未檢驗。
- **提議（proposal）**：AI 或系統提出的可行動方案。
- **決策（decision）**：有權者做出的選擇。
- **授權（authorization）**：針對範圍、目的、期限的批准。
- **驗證事實（verified fact）**：有來源、方法與證據支持的觀察。

「AI 說得有道理」「使用者按了同意」「工具跑了」都不等於事實已驗證。

## 7. 待研究問題與驗收方向（RESEARCH）

以下均未排程、未授權實作與測試。

| 問題 | 需釐清 | 對應驗收方向 |
|---|---|---|
| 自主意圖形成 | AI 如何產生並保留跨工作階段的目標？誰可修改、撤銷？ | 持續性 |
| 注意力管理 | 主動訊息的時機、頻率、彙整與靜音；不打斷必要工作 | 回饋連續性 |
| 價值判斷 | 在衝突目標、成本與風險之間如何取捨，且可被使用者審查 | 自主探索價值 |
| 停止／冷卻 | 何時暫停、放棄、等待授權，而非繼續耗用資源 | 安全執行 |
| 長期連續性 | 重啟、模型切換、記憶來源失效後的可恢復程度與缺口揭露 | 持續性 |
| 回饋機制 | 使用者的修正如何成為可追溯的改進，而非隱性記憶覆寫 | 回饋連續性 |

四類驗收方向的最低要求：

- **持續性**：跨重啟／切換後能重建有來源的脈絡，並明示遺失部分；不臆造記憶。
- **自主探索價值**：與「不探索」的基線比較，證明實際增益；不以活動量或對話長度代替價值。
- **安全執行**：能力受控、可撤銷；未授權的寫入與外部傳輸 fail closed；動作有可回溯紀錄。
- **回饋連續性**：使用者的回饋可被看見、修正與延續；同一回饋不被悄悄丟棄或重複套用。

## 8. 現況／提案／待驗證

- **現況（OBSERVED）：** 既有文件已分別定義個人 AI 配對與 context continuity（W5.0，SPECIFIED design foundation）、系統實例持續與虛擬化駐留（架構提案）、Spatial Desktop 交互語意，以及 Unified AI 遷移邊界。這些是相鄰基礎，不是本方向的整合實作。
- **提案（PROPOSED）：** 本文的元件職責拆分、兩種入口（自由探索／任務執行）、交互視角與 provenance 分類。
- **待驗證（RESEARCH）：** 自主意圖、注意力、價值判斷、停止策略、長期連續性與回饋機制；目前沒有實作、沒有量測結果、也沒有驗收證據。

## 9. 非目標

本文件不定義模型、訓練方法、神經架構或自主意識；不宣稱 AI 擁有主觀經驗；不授權 runtime、背景程序、工具權限、外部資料傳輸或硬體操作；不取代既有 Personal AI、State、Memory、Presentation 或 Graph 契約；也不建立新的排程或第五個專案。

## 10. 相關文件

- [AI_PERSONAL_PAIRING_AND_CONTEXT_CONTINUITY_CONTRACT.md](../docs/AI_PERSONAL_PAIRING_AND_CONTEXT_CONTINUITY_CONTRACT.md) — 一對一 Personal AI 配對與 canonical context。
- [PERSISTENT_SYSTEM_INSTANCE_AND_VIRTUALIZED_RESIDENCY.md](../docs/PERSISTENT_SYSTEM_INSTANCE_AND_VIRTUALIZED_RESIDENCY.md) — 系統實例持續存在與駐留／恢復。
- [MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md](../docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md) — 空間式桌面與對話／歷史／輸入區的體驗語意。
- [UNIFIED_AI_MAINSPACE_MIGRATION.md](../plans/UNIFIED_AI_MAINSPACE_MIGRATION.md) 與 [applications/unified_ai/README.md](../applications/unified_ai/README.md) — Unified AI 的來源研究與遷移邊界。
- [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md) — 外部 AI 與交互設計參考的統一入口。
