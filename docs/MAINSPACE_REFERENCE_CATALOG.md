# Mainspace 統一參考目錄（Reference Catalog）

- **狀態：** ACTIVE INDEX / 持續整理
- **唯一用途：** 統一查找 Mainspace 外部參考來源、內部設計基線、可研究項目、取捨與研究狀態。
- **治理原則：** 本文件是「去哪裡找、值得看什麼、目前看到哪裡」的唯一入口；不複製各研究的完整證據、原始碼分析或驗收結果。
- **詳細證據：** 放在各來源的專項 review / record；研究結論回鏈至本目錄。
- **工作順序：** 以 plans/MAINSPACE_MASTER_EXECUTION_PLAN.md 為唯一全域排序權威。本目錄不另造平行排程。

> 看參考時先看本目錄。若只想知道有哪些來源與值得研究的方向，不需要先翻各計畫或 acceptance record。個別文件只在需要深入證據時才打開。

## 1. 使用規則

### 1.1 來源類型

| 類型 | 意義 |
|---|---|
| External project | 外部程式庫／專案；查原始碼、文件、測試與限制 |
| Product / platform | 已發布產品或平台；研究交互與工作流，以同任務實驗驗證 |
| Mainspace design baseline | Mainspace 自己的概念、規格與設計；是內部目標，不是外部參考或已實作功能 |
| Research / evidence | 對來源的專項審查；保存版本、觀察、缺陷與取捨理由 |
| User-originated design | 使用者提供的草圖、描述與需求；保留原意並轉成可驗證互動契約 |

### 1.2 成熟度

- **未盤點**：只登錄來源。
- **已定位**：已確認文件／模組位置，尚未完成審查。
- **初步閱讀**：已讀部分資料，不能代表完整稽核。
- **來源審查完成**：指定範圍有 source-based review；不等於功能驗證。
- **實驗驗證**：以明確任務、資料、版本及指標實際測試。
- **採納／改造／拒絕**：Mainspace 已作決策，需附理由與證據。
- **已納入規格**：決策已寫入 Mainspace 規格；不代表 Runtime 已實作。
- **已實作驗收**：必須有 acceptance record 與選定測試證據。

### 1.3 每項研究必答

1. 原始來源與固定版本／commit 是什麼？
2. 研究了哪些文件、模組、測試與執行路徑？
3. 解決什麼問題？前提、限制、失敗模式是什麼？
4. 哪些概念可採納、需改造、應拒絕？為什麼？
5. 對應 Mainspace 哪個 owner、應用、契約與計畫階段？
6. 如何用可重現測試／實驗證明有用且沒有引入新問題？
7. 哪些尚未看、哪些結論仍是假設？

禁止直接複製後再替它找理由。先確認根因、最小必要結構、依賴方向與最小安全切割，再決定是否吸收。

---

## 2. 治理與硬體研究基線

### R-GOV-001 — Governance, Host Safety and Dependency-Cycle Policy

- **文件：** [DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md](DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md)、[HOST_SAFE_DEVELOPMENT_PLAN_2026-12-05.md](../plans/HOST_SAFE_DEVELOPMENT_PLAN_2026-12-05.md)、[IMPLEMENTATION_DEPENDENCY_MAP.md](../plans/IMPLEMENTATION_DEPENDENCY_MAP.md)
- **成熟度：** Mainspace normative engineering policies / active constraints.
- **可參考：** 六類依賴、根因／最小 cycle core／最小安全切割、host risk tiers、測試邊界、callback/lock/resource/lifecycle safety。
- **適用階段：** 全部 W0–W8；尤其 scope review、跨 owner integration、測試選取、VM/hardware gate。
- **使用規則：** 每個階段都要檢查；遇到循環先找根因與最小切割，不得靠加 owner、回呼或第二套 Gate 隱藏循環。

### R-HW-001 — Hardware / Driver / Firmware Primary-Source Dossiers

- **計畫入口：** [MAINSPACE_HARDWARE_DRIVER_RESEARCH_PLAN.md](../plans/MAINSPACE_HARDWARE_DRIVER_RESEARCH_PLAN.md)
- **主計畫階段：** W6.1-R、W6.1，以及 W8.1–W8.6 的前置研究。
- **成熟度：** R1 Input generic upstream evidence baseline ACCEPTED；R2–R8 planned. 每種裝置的官方規格、上游 source、driver binding、Kconfig、module alias、firmware、build/runtime dependencies 必須以獨立版本化 dossier 登錄。
- **可參考：** source provenance、commit/version、SHA-256、license、driver/device compatibility 與六類依賴。
- **邊界：** 靜態研究不等於 driver 可用，不授權 build/install/load/run、device node/ioctl/sysfs write、firmware flashing 或真實硬體操作。

---

## 3. 外部程式庫與 AI 專案

### R-AI-001 — Unified-AI-Project

<badge>主要 AI 參考來源</badge>

- **本機位置：** /home/cxuo/文件/GitHub/Unified-AI-Project
- **上游：** [catcatAI/Unified-AI-Project](https://github.com/catcatAI/Unified-AI-Project)
- **已檢視版本：** 400b515b80480f5c1f44507a1d8311dd9f737b05（本機 HEAD；每輪研究前重新確認 HEAD 與工作樹）
- **成熟度：** 初步來源審查完成；不是完整 repository audit，也不代表整體功能已驗證。
- **詳細研究：** [W5_0_UNIFIED_AI_PROJECT_REFERENCE_REVIEW_2026-12-08.md](../records/W5_0_UNIFIED_AI_PROJECT_REFERENCE_REVIEW_2026-12-08.md)
- **Mainspace 對應：** W5 Personal AI、State Container、Memory/Context、Agent/Delegation、Model Adapter、Graph Application。

| 研究主題 | 來源位置 | 初步取捨 | Mainspace 對應 |
|---|---|---|---|
| 使用者身分與 persona | docs/03-technical-architecture/identity-and-workshop-persona.md | ADAPT request identity propagation；名稱/persona 不作 canonical identity | UserProfileRef、PersonalAIRef、PersonalPairRef |
| Stateful runtime | apps/backend/src/ai/core/stateful_runtime.py | ADAPT 狀態物件、revision guard；拒絕 session_id 單獨作 owner namespace | StateContainer、ConversationRef |
| 狀態完整性 | apps/backend/src/ai/core/core_state.py | ADAPT schema/version/hash/checksum/size bound；補足 owner/auth binding 與 crash-safe transaction | State schema、integrity、provenance |
| Memory context | apps/backend/src/ai/context/memory_context.py | REJECT 作 canonical durable store；JSON persistence 有 owner、atomicity、locking、integrity、budget 缺口 | PersonalContextAuthority |
| Agent / orchestration | apps/backend/src/ai/agents/ | 待分模組稽核：delegation、agent identity、tool authority、task lifecycle | AgentExecutionRef、Task/Workspace owner |
| Context storage | apps/backend/src/ai/context/storage/、apps/backend/context_storage/ | 待查實際呼叫路徑、隔離、retention、crash recovery | Context persistence / Storage Fabric |
| Chat/API ingress | apps/backend/src/api/routes/chat_routes.py、context_routes.py | 待追 authenticated identity 到 state/cache/tool/task | Conversation ingress、identity propagation |
| Multi-user limitation | docs/architecture/limitations.md | REJECT 單例與未隔離假設；文件明示多用戶並發隔離不支援 | 一對一 Personal Pair、multi-user isolation |

**已知反例／除錯重點**

- state_path_for() 只用 session_id 建路徑；同 session ID 跨使用者會碰撞。owner mismatch 檢查在 load/attach 後執行，不能視為隔離。
- MemoryContextManager.save_session() 將 manager 全部 memories 寫入 session 檔；load_session() 合併到既有 dictionary；路徑直接使用 session_id。缺少可見的 owner binding、schema/checksum、原子寫入、writer lock/version、payload cap。
- 專案自身文件明示 multi-user concurrent session isolation 不支援，部分 state/memory/session 為 global singleton。
- ContextVar 只能傳遞 request-local context，不是 authenticated identity authority、durable identity 或 access control。
- checkpoint checksum 只能證明內容完整性，不等於資料屬於正確使用者，也不等於記憶語意正確。

**後續研究**

1. Agent orchestration 的實際入口、並行模型、取消／重試／工具權限。
2. 所有 context storage backend 的實際使用者、檔案命名空間、讀寫鎖與 crash recovery。
3. WebSocket/background task/cache/vector index/log/tool session 的跨使用者隔離。
4. Model/provider 切換時，Personal Pair identity 與 context 是否真正連續。
5. 記憶擷取、遺忘、修正、來源可信度與衝突處理。
6. 依同一組任務建立 Mainspace 原生、外部 AI+VM、應用內建 AI 三方對照。

**不可直接採用：** global singleton、多用戶未隔離、session_id 作個人根身分、將 model state 等同 PersonalAI、將記憶物件當成已具備持久化與所有權保證。

### R-AI-002 — 應用內 AI / IDE Agent 產品基線

- **成熟度：** 官方產品能力基線已登錄；需按相同任務做實驗。
- **來源：**
  - [VS Code Agents overview](https://code.visualstudio.com/docs/agents/overview)
  - [VS Code Agents window](https://code.visualstudio.com/docs/agents/run/agents-window)
  - [VS Code agent tools](https://code.visualstudio.com/docs/agents/concepts/tools)
  - [GitHub Copilot in IDEs](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-in-ides)
  - [GitHub Copilot agent mode](https://docs.github.com/en/copilot/how-tos/copilot-in-your-ide/use-copilot-agents/use-agent-mode)
- **值得研究：** repo context、multi-file edit、terminal/test/debug loop、parallel agents、session continuity、local/container/SSH/cloud、approval/review、MCP/extensions/skills。
- **Mainspace 對應：** Graph-native App、IDE/Developer Workspace、AgentExecution、permission/ChangeSet/provenance。
- **取捨：** 保留 IDE 專業語意與工具鏈；OS 層共享 identity/resource/permission/revision/work state/event/ChangeSet/provenance。不能把「有 Agent」本身當成 Mainspace 優勢。
- **待驗證：** 同 repo、同 issue、同 model、同測試環境，比較完成率、人工介入、錯誤恢復、耗時、成本與可追溯性。

### R-AI-003 — Office / 協作應用內 Agent

- **來源：** [Google Workspace agentic capabilities](https://workspace.google.com/blog/product-announcements/less-switching-more-flow-5-new-agentic-capabilities-across-google-workspace-apps)
- **成熟度：** 官方功能公告基線；實際品質待任務實驗。
- **值得研究：** 跨文件／郵件／會議上下文、跨應用操作、審核與人機交接、共用工作狀態。
- **Mainspace 對應：** Document/Graph Text、Workspace、Personal Pair、Agent delegation、cross-app ChangeSet。
- **取捨：** 保留 Office 文件、試算表、郵件等 domain semantics，不把所有內容壓成一種通用對話資料。

### R-AI-004 — Creative / Design Agent

- **來源：**
  - [Adobe Firefly Creative Agent announcement](https://news.adobe.com/news/2026/11/adobe-firefly-expands)
  - [Figma AI design tools](https://www.figma.com/resource-library/ai-design-tools/)
- **成熟度：** 產品公告／官方資源基線；任務品質與可靠性待驗證。
- **值得研究：** 多步驟創作、畫布／圖層語意、素材引用、版本比較、局部重做、人工精修、生成與原始資產來源區分。
- **Mainspace 對應：** Ratio-native Drawing、Presentation Art Pipeline、Graph Text、resource package、ChangeSet/provenance。
- **取捨：** 不以通用 Agent 取代專業繪圖工具；研究如何讓 AI 理解比例尺、圖層、資源包與可逆編輯。

---

## 4. 交互與應用設計參考（Mainspace 內部設計基線）

本節將 Mainspace 自己提出的設計與外部產品分開。它們是未來應用設計的內部參考入口；成熟度以各文件標示為準。

### R-UX-001 — Graph Text Workbench

<badge>核心交互設計基線</badge>

- **文件：** [GRAPH_TEXT_ARCHITECTURE.md](GRAPH_TEXT_ARCHITECTURE.md)
- **計畫：** [MAINSPACE_GRAPH_TEXT_PLAN.md](../plans/MAINSPACE_GRAPH_TEXT_PLAN.md)
- **成熟度：** PROPOSAL / DESIGN BASELINE；schema 未凍結、未實作。
- **主要設計：** AI 與人類操作同一份 Graph Text；人類預設 Reading-first，逐步揭露結構。
- **可參考交互：** Reading / Outline / Graph / Compare / Provenance 五種視圖；路徑側欄、中央閱讀畫布、關係／來源檢視器、版本／變更列；分支入口與漸進揭露；AI ChangeSet 逐項接受／修改／拒絕；undo/redo；來源、revision、矛盾與 partial/truncated/unread 範圍可見。
- **可延伸到：** 文件、知識庫、設計稿、專案計畫、程式碼知識、AI 對話記憶檢視。
- **不可混淆：** Graph Text 是知識／文本圖，不是 Graph-native Application dependency graph；共用底層能力不代表共用 schema 或 trust model。

### R-UX-002 — Spatial Desktop / Persistent Workspace

- **文件：** [MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md](MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md)
- **計畫：** [MAINSPACE_SPATIAL_DESKTOP_PLAN.md](../plans/MAINSPACE_SPATIAL_DESKTOP_PLAN.md)
- **成熟度：** SPECIFIED 概念與互動語意；子契約已接受，整合與部分 Runtime 尚未完成。
- **可參考：** Workspace Canvas、System Rail、Context Dock、Conversation/History Surface、Application Surface、System Overlay；空間／注意力／工作三維分離；應用生命週期與視覺淡化分離。
- **可延伸到：** 全域桌面、應用切換、跨應用工作區、AI 對話作為持續入口。

### R-UX-003 — Conversation Timeline / Composer

- **文件：** [MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md](MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md) §3.4.1；[SPATIAL_CONVERSATION_TIMELINE_CONTRACT.md](SPATIAL_CONVERSATION_TIMELINE_CONTRACT.md)
- **成熟度：** 概念與語意契約已整理；Runtime 完成度以 Master Plan 為準。
- **可參考：** 對話縱向時間序列、歷史淡出邊界、獨立輸入區、IME、virtualization、scroll/focus 與 privacy/accessibility。
- **AI continuity 關係：** UI timeline 只是 Conversation projection；不可把目前畫面載入的訊息當成 PersonalAI canonical context。切換頁面、模型或視圖不得造成上下文根身分改變。

### R-UX-004 — Spatial Start / Two-Axis Navigator / Folder Handoff

- **文件：** [MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md](MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md) §§3.10–3.10.2；[SPATIAL_START_NAVIGATOR_CONTRACT.md](SPATIAL_START_NAVIGATOR_CONTRACT.md)
- **成熟度：** 互動語意已規格化；Runtime 依 Master Plan。
- **可參考：** X 型雙軸、四分支、命中軸整軸景深、沿作用軸滾輪瀏覽；Start Folder 主容器與並行頁籤；Folder → Conversation 拖放交接。
- **可延伸到：** 應用啟動、資料夾、工作入口、對話交接、上下文拖放。
- **注意：** 不可退化成一般 Dock 或單純垂直清單；資料夾與對話是並行工作脈絡，不應互相覆蓋。

### R-UX-005 — InteractionScene / Input Routing

- **Owner 文件：** [INTERACTION_SCENE_OWNER_ARCHITECTURE.md](INTERACTION_SCENE_OWNER_ARCHITECTURE.md)
- **Adapter 文件：** [INTERACTION_SCENE_ADAPTER_TRANSACTION_SCOPE.md](INTERACTION_SCENE_ADAPTER_TRANSACTION_SCOPE.md)
- **其他入口：** [INPUT_EVENT_CONTRACT.md](INPUT_EVENT_CONTRACT.md)、[INPUT_ROUTER_OWNER_ARCHITECTURE.md](INPUT_ROUTER_OWNER_ARCHITECTURE.md)
- **成熟度：** 有界 in-process owner / adapter 參考已驗收；不代表 OS input service、真實裝置、driver 或完整手勢支援。
- **可參考：** hit-test、semantic band/stack order、pointer capture、touch binding、mapping generation、fence、stale target rejection、preview/commit。
- **可延伸到：** 所有應用的指標、觸控、拖放、選取、焦點與跨視圖互動。
- **邊界：** InteractionScene 是輸入／命中測試權威，不可直接當成 Compositor 的 visual stack order 權威。

### R-UX-006 — Presentation System / Theme / Accessibility

- **核心入口：** [PRESENTATION_SYSTEM_ARCHITECTURE.md](PRESENTATION_SYSTEM_ARCHITECTURE.md)
- **Theme：** [THEME_DESIGN_TOKEN_CONTRACT.md](THEME_DESIGN_TOKEN_CONTRACT.md)
- **Accessibility/privacy：** [SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md](SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md)、[ACCESSIBILITY_READINESS_AND_GAPS.md](ACCESSIBILITY_READINESS_AND_GAPS.md)
- **成熟度：** 多個 CPU/in-process 子系統有界驗收；不能推論成 GPU、實體顯示、原生無障礙平台或 production 完整。
- **可參考：** semantic design tokens、focus/attention、motion、contrast、semantic tree、privacy disclosure、assistive action、announcement、資源壓力降級。
- **可延伸到：** 每個 Mainspace 應用的統一視覺語言、操作回饋、可及性與故障降級。

### R-APP-001 — Graph-native Application Model

- **文件：** [GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md](GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md)
- **成熟度：** Mainspace 應用模型與 Runtime 邊界規格；實作成熟度依各工作包驗收。
- **可參考：** Application identity/version、typed graph relations、ExecutionPlan、CAS catalog、lazy loading、Registry、Runtime lease、Supervisor 與 capability binding。
- **可延伸到：** Graph Text、IDE、Office、Drawing、AI、媒體與系統工具等應用的封裝、依賴、安裝／更新與執行生命週期。
- **邊界：** Graph-native Application dependency graph 與 Graph Text semantic knowledge graph 是不同 domain；不得共用未區分的 edge vocabulary、trust 或 lifecycle。

### R-UX-007 — Ratio-native Drawing / Creative Surface

- **設計／計畫入口：** [MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md](../plans/MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md)、[MAINSPACE_PRESENTATION_ART_PIPELINE_PLAN.md](../plans/MAINSPACE_PRESENTATION_ART_PIPELINE_PLAN.md)
- **成熟度：** 計畫／設計基線；以各工作包 acceptance 為準。
- **可參考：** 畫布以比例尺與相對比值定義，不以像素作唯一創作尺度；向量／圖層／資源包、可重用 UI 資源、比例關係與 AI 輔助編輯。
- **可延伸到：** Mainspace 繪圖工具、UI layout、icon/art pipeline、AI 設計助手。
- **注意：** 不等同一般小畫家；比較現有設計工具的 domain semantics、匯入匯出、資源管理與 AI 工作流。

---

## 5. 參考來源與 Mainspace 工作包對照

| Mainspace 領域 | 首要參考 | 主要驗證問題 |
|---|---|---|
| Personal AI / identity / continuity | R-AI-001 | 一對一配對、對話切換、模型切換、記憶隔離與連續性 |
| Agent / delegation | R-AI-001、R-AI-002 | agent 是否只是受限 worker；上下文、權限、撤銷、交接 |
| Graph Text / knowledge work | R-UX-001 | 人與 AI 是否操作同一份版本化資料；讀取覆蓋與寫入 provenance |
| Spatial Desktop / app navigation | R-UX-002、R-UX-004 | 空間、焦點、注意力、工作狀態是否正交 |
| Conversation / timeline | R-UX-003 | UI virtualization 不造成 context loss；切換後 identity/context 不變 |
| Input / drag-drop / touch | R-UX-005 | hit-test、visual order、focus、capture、accessibility 是否一致 |
| Governance / safety / dependency review | R-GOV-001 | 各階段先確認風險、六類依賴與循環最小切割 |
| Hardware / driver / firmware research | R-HW-001 | 來源版本、相容性、依賴、license 與安全界線可追溯 |
| Application packaging / lifecycle | R-APP-001 | 應用身份、依賴、版本、能力與生命週期是否可解析且可撤銷 |
| Drawing / creative | R-UX-007、R-AI-004 | 比例原生編輯、資源包、可逆 ChangeSet、專業工具互通 |
| IDE / Office / design integration | R-AI-002–004 | 保留專業語意並提供跨應用協作 |

---

## 6. 全域階段參考標記（開始階段前必讀）

| 主計畫階段 | 階段參考標記 | 使用時機／不可忽略事項 |
|---|---|---|
| W0 治理、安全、事實基線 | R-GOV-001 | 每階段共同治理、主機安全、測試邊界與依賴循環檢查 |
| W1 核心契約／所有權／同步 | R-GOV-001；R-APP-001（Graph/Registry）；R-UX-005（Input/interaction） | 只在對應 owner/identity/lock/input 工作包引用；不把 UI 參考硬套到 FS/Handle |
| W2 FS／Storage／Memory／Resource | R-GOV-001；R-APP-001（CAS/Graph）；R-AI-001（Memory/Context） | Memory/Context 工作包必須對照 AI 專案的隔離缺陷；Storage/Graph 工作包檢查 CAS/Registry |
| W3 Graph-native Runtime／App lifecycle | R-GOV-001；R-APP-001 | identity、ExecutionPlan、Registry、lease、Supervisor 與 capability 工作包必讀 |
| W4 Presentation／Audio／Input／Accessibility | R-GOV-001；按工作包使用 R-UX-002–007、R-AI-004 | Shell/Conversation/Start/Input/Accessibility/Drawing/Creative 各自讀取對應設計；不得用 hit-test 順序代替視覺排序 |
| W5 Unified AI | R-GOV-001；R-AI-001–004；R-UX-001、R-UX-003；R-APP-001 | W5.0 一對一 PersonalAI 配對先行；U0 除錯參考專案；後續 U1–U8 綁定 canonical pair/context identity |
| W6.1-R / W6 translation | R-GOV-001；R-HW-001 | R2–R8 研究依裝置分批；T1–T5 只取相應 ABI/driver/device dossier；研究不等於操作授權 |
| W7 系統整合／驗收／發布 | R-GOV-001；依整合內容回指 W1–W6 對應 R-* | 每個整合矩陣列出實際使用的來源 ID 與 owner；不新增泛化「全部參考」 |
| W8 專用硬體／Early OS | R-GOV-001；R-HW-001；依後端使用 R-UX-002、R-UX-005、R-UX-006 | 每個 device/backend 先完成版本化 primary-source dossier、獨立設備與核准 |

**階段執行規則：**
1. 開始工作包前，先讀主計畫該列參考欄及 Catalog 對應 ID；「必讀」來源需在 source review/acceptance record 記錄實際檢視檔案、模組與版本。
2. 「條件式」需寫明觸發條件；未觸發時記錄未使用原因，不可假稱已參考。
3. 收尾 record 記錄已查閱／未查閱／採納／改造／拒絕／待驗證，並附證據。
4. 參考不能替代 Mainspace 契約、原始碼檢查、測試或實驗；官方宣稱與任務結果分開。
5. 專項計畫內部分期亦須標註參考 ID；Catalog 是來源詳情入口，Master Plan 是唯一排序權威。
6. 已完成歷史階段的新增參考標記只供後續回歸／重開／整合時導航，不代表當時已查閱；不得回填成虛假的歷史研究證據。

---

## 7. 研究佇列與缺口

以下是研究目錄，不是另一份執行排程；先後順序由 Master Plan 決定。

### 5.1 Unified-AI-Project 待深入稽核

- [ ] Agent orchestration / collaboration / tool execution / cancellation。
- [ ] Context storage backend 與 chat route 的端到端 identity dataflow。
- [ ] Memory / vector store 的 ownership、provenance、retention、delete/correction。
- [ ] WebSocket、background task、cache、log、tool session 的 multi-user isolation。
- [ ] Model/provider switch 與 session resume 的實際路徑。
- [ ] 測試品質、失敗測試、mock 與真實 backend 的差異。

### 5.2 交互與應用設計待研究

- [ ] Graph Text 五種視圖的可用性原型與真實任務測試。
- [ ] Conversation timeline 的長對話定位、搜尋、摘要、分支、上下文狀態提示。
- [ ] Folder → Conversation 拖放時的來源保留、權限、資源交接與 undo。
- [ ] Spatial Start 在滑鼠、觸控、鍵盤、窄螢幕與輔助技術下的同等操作。
- [ ] 應用內 Agent 與 Mainspace agent 的責任分界、交接和衝突處理。
- [ ] Graph Text、IDE、Office、creative tools 的同任務比較。
- [ ] Ratio-native Drawing 與現有向量／點陣／UI design 工具的實驗比較。

### 5.3 外部來源缺口

- [ ] 其他 Graph-based text / knowledge editing tools（先定義比較任務，避免只收集產品名）。
- [ ] 對話記憶與長上下文 continuity 研究／產品（檢查失憶、截斷、摘要污染與模型切換）。
- [ ] 桌面空間導航、視窗管理、跨應用工作流及拖放語意。
- [ ] 專業繪圖、向量編輯、設計系統與 AI creative workflows。
- [ ] 多代理協作與單一 PersonalAI 對多個 AgentExecution 的隔離／授權模型。

新增來源前先確認它能補足哪個明確問題，不以堆積連結當作研究進度。

---

## 8. 決策與同步規則

1. **新增來源只在本目錄登錄一次**，給穩定 ID（R-AI-xxx、R-UX-xxx、R-APP-xxx 等），不要在多份文件各自維護參考清單。
2. 每個專項 record 開頭標註本目錄 ID，並回鏈本目錄。
3. 專項規格只描述 Mainspace 目標契約與決策，不複製整份外部來源目錄。
4. 來源版本、commit、路徑變動時，更新本目錄與對應研究 record；不要默默以新版本替代舊證據。
5. 來源自述、README 宣稱、示範畫面、測試通過、獨立實驗是不同證據等級，必須分開。
6. 所有候選採納均須經過除錯、依賴／循環分析、資料隔離與安全檢查、資源／生命週期分析及 Mainspace owner 對照。
7. 不直接搬運程式碼。先寫明「採納／改造／拒絕」，再以最小範圍原生實作與可反證驗收證明。
8. 本目錄只作研究導航與決策索引；Master Plan 是唯一工作排序權威，PROJECT_STATUS 是目前狀態快照，records 保存詳細證據。


### R-PLATFORM-001 — Python Standard-Library File Lock APIs

- **Official sources:** [Python 3.12 fcntl](https://docs.python.org/3.12/library/fcntl.html) and [Python 3.12 msvcrt](https://docs.python.org/3.12/library/msvcrt.html).
- **Maturity:** Official API documentation reviewed; not an implementation or filesystem-behavior verification.
- **Relevant behavior:** POSIX `fcntl.flock` supports exclusive and nonblocking flags; a failed nonblocking lock raises `OSError` (portable contention handling must account for EACCES/EAGAIN). Windows `msvcrt.locking` locks a byte range starting at the current file position; `LK_NBLCK` fails immediately if the region cannot be locked.
- **Mainspace use:** W7.10-D6.5.1 installation instance lock; use only the platform-appropriate standard-library API, seek to the documented byte offset before Windows locking, and fail closed on unsupported/error cases.
- **Limits:** API documentation does not prove lock semantics on every filesystem, SMB/NFS/network mounts, cloud-sync folders or every OS build. Verify Linux, Windows and macOS separately; current Linux host evidence cannot mark other platforms VERIFIED.
- **Decision/evidence:** `docs/D6_5_1_INSTALLATION_INSTANCE_LOCK_DECISION.md`; `records/W7_10_D6_5_1_INSTANCE_LOCK_SOURCE_REVIEW_2026-12-09.md`.
