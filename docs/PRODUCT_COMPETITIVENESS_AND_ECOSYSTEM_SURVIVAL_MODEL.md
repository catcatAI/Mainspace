# Mainspace 產品競爭力與生態生存模型

**文件角色：** 產品策略與競爭假設；供主計畫、Graph Text、AI adapter、Presentation 與應用相容性計畫引用。  
**狀態：** STRATEGY MODEL / HYPOTHESES TO VALIDATE  
**排序權威：** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**相關基準：** 2026-12-08 專案討論；本文件不宣稱目前已具備完整 OS、compositor、Graph Text runtime 或硬體整合。

---

## 1. 核心競爭問題

Mainspace 不應只拿自己與 Windows、Linux、macOS 的桌面 UI 比較。對 AI 使用者而言，實際替代方案可能是一整套：

> 開啟網頁或 AI 客戶端 → 下達自然語言指令 → AI 操作虛擬電腦／遠端桌面 → 使用既有 OS、瀏覽器與應用程式完成工作。

這個「外部 AI + 虛擬電腦 + 既有 OS／應用」是 Mainspace 必須正面比較的競爭基準。若 Mainspace 只是另一個可供 AI 操作的桌面，使用者沒有充分理由承擔遷移、相容性、學習與生態風險。

**核心假設：Mainspace 的價值不應是讓 AI 更會模擬人類操作電腦，而是讓作業系統、應用、資料與工作流程本身具備可被 AI 直接理解、授權、協作及驗證的系統契約。**

這是產品方向假設，不是已被市場驗證的結論。

## 2. 比較對象與邊界

### 2.1 外部 AI + 虛擬電腦操作

典型流程：

1. 使用者把目標交給外部 AI 服務。
2. AI 取得一個虛擬桌面、瀏覽器或遠端電腦。
3. AI 透過畫面辨識、鍵鼠事件、瀏覽器 API、應用 API 或檔案操作完成工作。
4. 工作狀態分散在 AI 對話、虛擬機、應用程式、檔案與外部服務。
5. AI 服務、虛擬電腦或使用者工作階段結束後，後續能否接續取決於各層的保存與重建能力。

優勢：
- 能立即利用既有 OS、瀏覽器與成熟應用生態。
- 使用者不必先遷移到新 OS。
- 可用畫面操作舊軟體或沒有原生 AI API 的應用。
- AI 與工作環境可以獨立替換，供應商選擇彈性較高。

限制／成本：
- 視覺操作容易受畫面、焦點、視窗位置、延遲與 UI 變更影響。
- API、檔案與畫面狀態分散，AI 可能需要反覆探索及推斷。
- 跨應用工作流程通常要自行串接多種工具、格式與權限。
- 任務連續性依賴外部 AI 記憶、虛擬機持久化及各應用保存狀態，並非天然統一。
- 授權、資料存取、操作紀錄與資源限制可能分散於不同層。

以上是一般架構比較，不表示每個外部 AI／VM 產品都具有相同缺點；若競品提供穩定 API、持久化 VM、可稽核操作及跨應用協定，差距會縮小。

### 2.2 AI 已進入 IDE：單一專業應用內的競爭基準

Mainspace 不能把「AI 直接使用應用」當成外部世界只有鍵鼠模擬。以 IDE 為例，現代 AI coding agent 已能在開發環境內讀取專案、修改多個檔案、呼叫終端機、執行測試、讀取結果並迭代；開發者可在編輯器、終端機、測試與 debugger 旁監督工作。部分工具還支援多個平行 agent、跨工作階段接續、遠端或 cloud session、MCP／extensions／skills 與自訂指令。這些能力已經具備相當完整的應用內工作閉環，不應被簡化成「AI 只會看螢幕」。

官方產品文件可見：
- VS Code 的 AI 工作流已涵蓋 inline suggestions、chat、agent、Agents window、多工作階段與跨介面接續，並支援多種模型／agent harness 及本機、容器、SSH、cloud 工作環境。
- GitHub Copilot agent mode 可自行找出相關程式碼、修改檔案、執行命令並依 build／test／tool output 迭代；使用者仍可審查變更與控制命令執行。
- Visual Studio agent mode 同樣支援高階任務拆解、跨 codebase 編輯、terminal commands、工具呼叫與根據測試結果修正。

因此，IDE 類競爭基準至少應包括：
1. **專案上下文：** agent 能否可靠理解整個 repo、規則、依賴與既有慣例。
2. **編輯閉環：** 多檔案修改、差異審查、測試／建置、錯誤回饋與回復。
3. **執行環境：** terminal、debugger、container、remote／cloud workspace 的能力與隔離。
4. **長任務協作：** 多 agent、平行工作、session continuity、任務交接及衝突管理。
5. **開發者控制：** 權限批准、沙箱、diff review、版本控制與可撤銷性。
6. **工具生態：** extensions、MCP、skills、模型選擇、agent harness 與 CI／repository 整合。

Mainspace 若要勝過成熟 IDE agent，不能只提供 Graph Text 或統一對話框。它必須證明：跨 IDE／工具／專案共享的 canonical work state 能降低重複上下文建構與整合成本；資源、身份、revision、capability、執行紀錄與 ChangeSet 可跨應用一致治理；而且不會犧牲 IDE 已有的編輯、debug、測試與開發者控制能力。

反過來說，若 IDE agent 已能透過穩定協定取得足夠的專案語意、執行環境與跨工具狀態，Mainspace 的 OS 層價值就必須在跨應用、跨工作階段、跨使用者／Agent 的一致治理上拿出額外證據，不能只聲稱「整合得更深」。

### 2.3 AI 已進入文件、協作與創意應用

競爭對象也不只是 IDE。文件、試算表、簡報、郵件、設計與影音工具正在把 AI 變成應用內協作者或跨應用 orchestrator。

- Google Workspace 公布的 agentic 能力可由 Gmail、Drive、Docs、Slides、Chat 等工作位置發起跨應用任務，並依使用者選擇或管理員政策讀取相關檔案、郵件與對話脈絡，建立文件、試算表或簡報草稿。
- Adobe 在 2026 年公布 Firefly Creative Agent，可協調 Adobe 創意工具與多種模型，支援從構想到跨媒體創作；其方向不是單一圖像生成，而是應用工具編排與可重複工作流。
- Figma 等設計平台也把 AI 放進畫布、原型、設計系統與開發交接流程。具體功能會快速變動，不能只靠品牌名稱推斷能力，應以可重現任務測試。

這類產品的強項是對特定領域物件與操作語意理解較深：IDE 理解程式碼與除錯，試算表理解儲存格與公式，設計工具理解畫布、元件、圖層與 prototype，影音工具理解時間軸與素材。Mainspace 若把所有應用降成同質化的通用節點，反而可能失去專業應用的語意優勢。

Mainspace 更合理的目標是讓專業應用保有領域模型與最佳操作體驗，同時透過共同系統契約交換身份、資源、工作狀態、權限、版本、事件、ChangeSet 與 provenance。**共同底層不等於抹平應用差異。**

### 2.4 三種 AI 工作模式必須分開比較

| 模式 | AI 的主要操作位置 | 既有優勢 | Mainspace 必須證明的增量價值 |
|---|---|---|---|
| 應用內 AI／Agent（IDE、Office、設計工具） | 專業應用自己的物件模型、API、編輯器、terminal、debugger、timeline | 領域語意深、工作閉環成熟、使用者不必遷移、既有專業生態完整 | 跨應用 canonical state、統一權限／資源／版本治理、工作成果可攜與重用、跨 agent 連續性 |
| 外部 AI + VM／遠端桌面 | OS 桌面、畫面、鍵鼠、瀏覽器與應用 API | 可使用大量舊應用，遷移門檻低，能操作沒有 AI API 的軟體 | 不依賴視覺猜測的系統契約、可追溯的跨應用狀態、明確 capability 與恢復語意 |
| Mainspace 原生 AI／Agent（目標） | OS 資源、應用契約、Graph／工作狀態與受治理執行環境 | 目標是跨應用一致的身份、版本、授權、工作狀態與提交治理 | 必須以真實任務證明比應用內 Agent 更容易跨工具協作，且比 VM 路徑更可靠、更低總成本 |

這三種模式可以共存。Mainspace 不必要求所有 AI 都離開 IDE／Office／設計工具；它可以把成熟專業應用當作領域執行器，並提供 OS 級的共同工作狀態與治理。這種「原生應用 + 共同系統契約 + 相容 Guest」是否比單一平台內的整合更有價值，仍需實驗。

### 2.5 Mainspace 原生路徑（目標形態）

預期流程：

1. 使用者或 AI／Agent 以不同入口提交意圖。
2. Mainspace 將意圖映射到共同的系統資源、應用、資料與工作狀態。
3. AI 以明確 capability／policy 取得必要操作權，不靠模擬任意桌面控制來推定權限。
4. 應用與服務透過版本化契約交換結構化狀態及結果。
5. 工作成果、版本、來源、變更與決策紀錄可持續追蹤；人類可檢視、接手、比較或回退。

目標不是讓 AI 自動擁有 OS 權限。安全、資源、生命週期與提交決策仍由確定性系統 owner／policy 執行；AI 產生的修改應經 ChangeSet、驗證、revision/conflict 檢查及明確提交流程。

**成熟度聲明：** 這是 Mainspace 的目標架構。Graph Text 目前仍是設計／提案基線，schema/runtime 尚未全部實作；目前 Presentation、Input、Audio、Window 等已有的測試成果多為 bounded in-process software reference，不能當成已完成的獨立 OS 或生產級硬體後端。

## 3. Mainspace 必須建立的差異化

| 比較維度 | 外部 AI + VM 的常見路徑 | Mainspace 目標差異 | 必須驗證的證據 |
|---|---|---|---|
| 操作介面 | 畫面、鍵鼠、瀏覽器／應用 API 混合 | AI 可使用正式系統／應用契約，不必把 UI 當唯一控制面 | 同一任務的操作步數、失敗率、延遲及人工介入 |
| 資料理解 | 檔案、資料庫、應用內狀態各自解析 | 共同的 typed graph／資源關係／provenance | 跨應用語意查詢正確率、unknown semantics 比率 |
| 工作連續性 | 依賴對話記憶、VM 與各應用各自保存 | 可持續定位的工作狀態、revision、變更紀錄及恢復契約 | 中斷後恢復率、狀態重建成本、版本錯配率 |
| 跨應用協作 | AI 自行串接工具、檔案與 API | 應用以共同契約交換資料、工作與事件 | 多應用端到端完成率、重複轉換與人工搬運量 |
| 權限與資源 | 權限可能分散在 AI、VM、OS、應用與雲端 | capability、policy、owner 與資源預算可由 OS 層一致治理 | 最小權限測試、越權拒絕、資源超限隔離 |
| 可追溯性 | 依產品而異，紀錄可能散落 | 變更來源、提案、驗證、提交與回退可關聯 | 可重建決策比例、變更 provenance 完整率 |
| 人類接管 | 需理解 AI 操作到哪個畫面／檔案 | 人類與 AI 共享 canonical state，但採不同工作流程 | 人類審查、接手、撤銷與比較的完成率 |

### 3.1 不可只靠「結構化資料」作為賣點

外部 AI 也能使用 API、資料庫、工具協定與結構化檔案。Mainspace 的差異必須來自**系統級一致性**：身份、版本、權限、生命週期、資源、失效、撤銷與 provenance 在跨應用操作中仍能保持可驗證的共同語意。

如果 Mainspace 只把現有應用 API 包成 Graph Text，卻沒有更可靠的 owner、版本、授權、提交與恢復契約，就不足以形成持久優勢。

### 3.2 兼容與過渡不能忽略

外部 AI + VM 的最大優勢之一是可沿用既有軟體。Mainspace 必須透過分層相容策略降低遷移成本：
- Mainspace-native：完整採用 Mainspace 契約。
- Adapted／Translated：透過明確 adapter／translator 接入，保留未知語意與能力缺口。
- VM Guest：在受治理的 Guest 邊界中運作；未有可信協定時，不假設能理解 Guest 內部檔案系統。
- Deferred／Unsupported／Unknown：明確標示，不以「看起來能操作」冒充語意相容。

相容層應保留 Mainspace 的 policy／semantic authority，不因重用既有實作而把核心決策權交給外部軟體。

## 4. 使用者為何要選 Mainspace

Mainspace 至少要讓一類高價值工作負載出現可量測的優勢，才有合理的採用理由。可能的首批工作負載：
- 跨多個應用與資料來源、需要長期接續的專案工作。
- 需要可追蹤來源、版本、權限及審核的工程／研究流程。
- 需要 AI 與人類反覆共同編輯、比較、驗證及回退的結構化內容。
- 需要多個 Agent／應用協作，且不能只靠共享畫面或任意檔案交換的工作。

使用者不應因「AI 原生」口號而遷移；應因總成本較低、工作可靠性更高、跨應用成果更容易重用、狀態更能延續，或治理需求更符合而選擇 Mainspace。

總成本必須包含：
- 使用者與 AI 的總操作時間。
- 模型 token／推理與工具調用成本。
- VM、儲存、網路及其他運算資源。
- 人工確認、修復、重做及錯誤恢復成本。
- 初始遷移、學習、應用缺失及相容性成本。

## 5. 生存面與生態面的正回饋假設

預期正回饋：

`差異化價值 → 可留存的真實工作負載 → 使用者需求與開發者回報
→ 更多應用／Agent／整合 → 更高可用性與重用價值 → 更多工作負載`

兩者相關但不能互相替代：

- **生存面：** 使用者為何開始使用、持續使用、把重要工作留在 Mainspace，而不是回到外部 AI + VM。
- **生態面：** 開發者為何願意建立、維護及更新應用／Agent；介面契約是否穩定、開發成本是否合理、是否能接觸真實使用者需求。
- **連結點：** 使用者的真實工作負載會形成開發者需求；可重用的應用與 Agent 又會提高使用者留存及新工作負載的價值。

此循環不會自動發生。單純增加應用數量、Agent 數量或 Graph 節點數，不代表生態健康。若沒有核心工作負載、可預測契約、文件、除錯工具、版本相容與合理分發流程，開發者加入的成本可能高於回報。

## 6. 可證偽的驗證指標

所有指標應與外部 AI + VM 基準在相同任務、相同資料、相近模型能力及相同安全要求下比較。不能只挑 Mainspace 有利案例。

| 指標 | 定義／觀察方式 | 失敗訊號 |
|---|---|---|
| 任務端到端完成率 | 指定任務在期限內產出符合驗收條件的結果比例 | 只完成 UI 操作，沒有正確交付成果 |
| 總完成成本 | 時間、token、工具調用、VM／系統資源與人工介入的總和 | 原生路徑成本長期高於外部 AI + VM |
| 跨應用完成率 | 不靠人工搬運資料完成多應用工作流程的比例 | 仍需大量複製貼上／自製 glue code |
| 工作連續性 | 中斷、重啟、Agent 替換後可正確接續的比例 | 狀態丟失、重複執行、版本錯配 |
| 變更正確性 | ChangeSet 通過驗證、衝突檢查並正確提交的比例 | 靜默覆蓋、錯誤提交或無法回退 |
| 語意相容品質 | verified hit、miss、unknown、wrong-but-looks-hit 與 fallback 分布 | 未知語意被誤判成功 |
| 權限治理 | 最小權限、越權拒絕、撤銷生效與資源上限測試 | Agent 能繞過 OS owner／policy |
| 人類接管能力 | 人類能理解差異、審查、接手、撤銷及恢復的比例 | 工作只能由原 Agent 或原 VM 接續 |
| 開發者成本 | 建立、測試、除錯、發布及跨版本維護應用所需成本 | 接入成本高且缺少使用者回報 |
| 應用內 Agent 基準差距 | 同一 IDE／Office／設計任務，與該應用最佳原生 Agent workflow 比較 | Mainspace 只勝過簡陋的 UI automation，卻輸給應用內 Agent |
| 領域語意保真度 | 程式碼、公式、元件、圖層、時間軸等專業物件操作正確率 | 通用 Graph 操作破壞專業應用語意或無法表達其能力 |
| Agent 工作交接 | 應用內 Agent、Mainspace Agent、人工之間接續同一任務的成功率 | 每次跨工具都要重建上下文、複製資料或人工交接 |
| 生態重用率 | 同一應用／Agent／資料契約被不同工作流重用的比例 | 每個整合都需要一次性客製 |
| 留存與遷移 | 週期性活躍、核心工作負載留存、流失原因與回流率 | 使用者只試用，重要工作仍留在舊環境 |

### 6.1 競爭實驗規則

1. 先選 3–5 個可重複、可判定完成的真實工作流程；至少包含一個 IDE／程式開發任務、一個文件／資料協作任務，以及一個創意／設計或其他專業應用任務。
2. 為每個工作流程定義輸入、完成條件、允許權限、資料集與錯誤成本。
3. 使用同等能力模型與相同任務資料，至少比較三條路徑：應用內原生 Agent、外部 AI + VM、Mainspace 原生／相容路徑。若某應用沒有可用 Agent，明確標記，不以虛構基準替代。
4. 分別記錄自動成功、人工介入、重試、錯誤恢復、總時間、token、資源及結果品質。
5. 對 Mainspace 不具備的能力明確標記缺口，不以人工補做後的結果算成原生成功。
6. 在不同版本重複實驗，防止單一 demo 或模型版本造成錯誤結論。

## 7. 產品定位（暫定）

> **不是讓 AI 更會使用電腦，而是讓電腦本身更適合被 AI 使用；同時讓人類能理解、審查、接手與共同創作。**

此定位成立的前提是：Mainspace 真的提供比「AI 操作一台既有虛擬電腦」更穩定、更低成本、更可追溯的系統級工作契約。若實驗無法證明，定位與架構優先順序必須調整。

## 8. 與工程計畫的關係

本文件是產品策略模型，不取代工程主計畫，也不直接授權 runtime 變更。

- Graph Text：應支援 canonical state、typed relations、provenance、revision、ChangeSet、衝突檢查及人類／AI 不同工作流程；其 schema/runtime 依 `plans/MAINSPACE_GRAPH_TEXT_PLAN.md` 分階段處理。
- Unified AI：AI 是具明確 capability 的系統參與者；不得把 AI 產生的意圖直接當成權限或提交決策。
- Presentation／Workbench：提供人類理解、審查、接手與除錯入口；不能把視覺介面等同 canonical state。
- Compatibility：外部軟體可透過 adapter／translator／Guest 接入，但必須明確揭露語意缺口與降級狀態。
- 文件與開發者體驗：必須讓普通使用者、專家、工程師及 Agent 能找到正確層級的說明與版本化契約。

**排程規則：** 本文件不改變 `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` 的唯一全域 NEXT。產品策略驗證可作為後續工作包規劃依據，是否排程仍須由主計畫決定。

## 9. 尚待驗證的關鍵問題

1. 哪一類真實工作負載最先能顯示 Mainspace 相對外部 AI + VM 的明顯優勢？
2. 原生契約是否真的降低跨應用協作成本，而不是把複雜度轉移到應用開發者？
3. Graph Text 的持久狀態與 provenance 是否能在多 Agent、應用更新、權限撤銷及故障恢復時保持正確？
4. 如何在兼容既有軟體的同時，避免相容層成為無法審核的權限旁路？
5. 使用者是否願意把重要工作遷入 Mainspace；若不願意，阻力是應用缺失、習慣、效能、信任還是遷移成本？
6. 開發者能否以可接受成本建立、測試、發布及維護應用，並獲得足夠使用者需求？
7. 當外部 AI + VM 也提供持久化、結構化 API、權限稽核與跨應用協作時，Mainspace 還剩下哪些不可輕易複製的系統級優勢？
8. 當 IDE／Office／設計工具內的 Agent 已能理解領域物件、編輯、執行、測試與審查時，Mainspace 能否在不削弱領域能力的前提下提供跨應用增益？
9. Mainspace 是否能把同一份工作狀態在應用內 Agent、Mainspace Agent、人工與 Guest 間安全交接，而不依賴單一 AI 供應商或專有 session？
10. 哪些能力應留在專業應用內，哪些應上升為 OS 級共同契約？錯誤抽象是否會讓應用開發者承擔更多轉換成本？



## 10. 外部產品能力基準（2026-12-08 查核）

以下只記錄官方文件可支持的能力範圍，並非完整產品評測或效能排名；功能可因版本、帳戶、地區與管理政策而不同。

- **Visual Studio Code — Build with AI / Agents：** inline suggestions、Chat、Agent、Agents window、多工作階段、平行任務、跨介面接續；agent 可讀寫 workspace、使用 terminal、執行檢查，並可選擇本機、container、SSH／remote 或 cloud 工作環境。官方文件：[Build with AI in VS Code](https://code.visualstudio.com/docs/agents/overview)、[Agents window](https://code.visualstudio.com/docs/agents/run/agents-window)、[Agent tools](https://code.visualstudio.com/docs/agents/concepts/tools)。
- **GitHub Copilot agent mode：** 可在 IDE 內搜尋相關程式碼、跨檔案修改、提出／執行命令並依結果迭代；支援多種 IDE 與外部應用整合，但實際能力依 IDE 與政策而異。官方文件：[Copilot in IDEs](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-in-ides)、[Agent mode](https://docs.github.com/en/copilot/how-tos/copilot-in-your-ide/use-copilot-agents/use-agent-mode)。
- **Google Workspace Gemini agentic capabilities：** 2026-09-09 公布跨 Gmail、Drive、Docs、Slides、Chat 的任務編排，並可按選擇／管理政策使用相關內容生成文件、Sheets、Slides。官方公告：[Less switching, more flow](https://workspace.google.com/blog/product-announcements/less-switching-more-flow-5-new-agentic-capabilities-across-google-workspace-apps)。
- **Adobe Firefly Creative Agent：** Adobe 於 2026-11-10 公布跨 Adobe 創意工具與多模型協調、創作工作流及 design-to-code 等能力。官方公告：[Adobe Firefly expands as the AI Creative Studio](https://news.adobe.com/news/2026/11/adobe-firefly-expands)。
- **Figma design tools：** Figma 的官方 AI design tools 資源整理了 Figma、Adobe Firefly、Canva 等工具在原型、版面、生成與創作流程中的定位；這是資源導覽，不等同每項能力都由 Figma 原生提供。官方資源：[AI design tools](https://www.figma.com/resource-library/ai-design-tools/)。

### 10.1 證據限制

官方公告可證明供應商宣稱提供哪些功能，不足以證明任務成功率、可靠性、成本、隱私品質或使用者留存。這些仍需獨立測試。策略比較應固定產品版本、帳戶層級、模型、權限設定與任務資料，並保留操作紀錄。
