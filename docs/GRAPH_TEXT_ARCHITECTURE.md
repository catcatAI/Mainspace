# Mainspace Graph Text — 架構與人機協作規格

**狀態：** PROPOSAL / DESIGN BASELINE（尚未實作、尚未凍結 schema）  
**主計畫：** W3.12 / W4.18 / W5.11  
**核心原則：** AI 讀、寫 Graph Text；人類讀取可理解的投影，並透過視覺化編輯介面修改同一份底層資料。

## 1. 目標與定位

Graph Text 是 Mainspace 的圖原生知識／文本資料型態。它不是在 TXT/Markdown 裡塞入特殊標記，也不是把一份文章複製成多份分支文件。底層內容由可獨立識別的文本片段、語意節點、來源、版本與關係組成；閱讀路徑是對這些節點的有序引用。

資料模型以機器可定址、可追溯、可漸進讀取為優先；人類不必直接編輯節點 ID、邊或序列化格式。人類介面負責把同一份圖投影成易讀、可比較、可修改的形式。

### 1.1 核心角色分工

| 角色 | 主要操作 | 不應被迫承擔的工作 |
|---|---|---|
| AI / Agent | 依 budget 讀取節點與路徑；建立、改寫、連結、分支、註記；提交具來源的變更 | 不可把單一路徑當成全圖；不可無聲覆寫衝突或來源 |
| 人類讀者 | 閱讀線性投影、瀏覽分支、比較版本、查看來源與全景 | 不必理解底層序列化、節點 ID 或圖查詢語法 |
| 人類編輯者 | 修改文字、拆分／合併片段、建立分支、調整路徑、修正關係、確認 AI 變更 | 不必手動維護重複文本與引用同步 |
| Runtime / Storage | 驗證 schema、權限、版本、引用、完整性與提交原子性 | 不推斷使用者意圖，不自行消解語意衝突 |

AI 與人類都操作同一份 Graph Text；差別在操作介面與預設工作流，不是兩份互相同步的資料。

## 2. 概念資料模型（提案）

### 2.1 主要物件

- **DocumentGraph**：文件／知識集合的穩定根身分，含 schema version、revision 與 metadata。
- **TextNode**：可獨立讀取、引用、編輯的文字片段；可帶標題、正文、語言、語意類型、來源與狀態。
- **ConceptNode**：可選的概念／實體節點，用於消歧與跨文本連結；不強迫每個詞都建立概念節點。
- **Route**：有序的 TextNode 引用序列，可有名稱、目的、讀者角色、條件與版本。Route 不複製正文。
- **Relation**：具型別的有向或無向關係，例如 `continues`、`branches_to`、`supports`、`contradicts`、`qualifies`、`defines`、`references`、`derived_from`。
- **Source / Provenance**：原始來源、作者／工具、時間、引用位置、轉換方式、可信狀態與內容雜湊。
- **Revision / ChangeSet**：不可變版本與變更集合，支援 diff、審核、回復與分支合併。

### 2.2 文字身分與路徑

1. TextNode 代表語意片段，不以字面詞語作為唯一 identity。相同字詞在不同語境可以是不同節點；不同字詞也可以指向同一 ConceptNode。
2. 路徑由節點引用與順序構成；同一節點可被多條 Route 共用。
3. 分支只增加路徑／關係，不複製既有正文；需要不同內容時建立新節點並明確連結。
4. 一份 Graph 可投影為線性文章、樹狀大綱、網狀關係圖、分支比較或來源時間線。投影不得改變底層語意。
5. 關係圖可包含循環；Route 的線性閱讀序列需有明確順序。遍歷必須具 visited set、深度／節點／位元組 budget 與循環標示。

### 2.3 狀態與證據

可選狀態標記至少區分：`draft`、`proposed`、`accepted`、`disputed`、`superseded`、`rejected`、`unknown`。這些是知識／編輯狀態，不等同系統安全信任或權限。

主張、推論、引用與作者意見應可區分。矛盾主張可以並存，並以 relation 表達衝突與適用範圍；不得為了產生單一摘要而刪除其中一方。摘要必須可回溯至來源節點與 revision。

## 3. AI 讀取與寫入契約（概念 API）

### 3.1 讀取

- `resolve_node(node_ref, revision)`：解析穩定節點引用。
- `read_route(route_ref, budget, revision)`：依序讀取路徑，回傳節點、順序、來源與截斷狀態。
- `expand_context(node_ref, depth, budget)`：取得有限鄰接上下文，標示未展開邊界。
- `trace_provenance(node_ref)`：追溯來源、推導與版本。
- `inspect_graph(scope, budget)`：取得局部或全景摘要；回傳覆蓋範圍與未讀區域。
- `compare_routes(route_a, route_b)`：比較共用節點、分歧、版本差異與來源差異。

所有讀取回應都應能表達 `complete / partial / truncated / unavailable`，並攜帶實際覆蓋範圍、revision、budget 使用量與未讀警示。不能因回傳一個摘要，就暗示整份 Graph 已完整讀取。

### 3.2 寫入

AI 寫入先形成 ChangeSet：新增／修改／移除節點引用、建立關係、建立 Route、附加來源、狀態轉換。由 validator 檢查 schema、引用完整性、權限、revision 前置條件、內容限制與衝突；通過後以原子方式發布新 revision。

- 預設保留舊 revision，不原地破壞性覆寫。
- 來源不明、推論或生成內容必須標示來源類型，不可偽裝成原始引用。
- 發生 stale revision、併發編輯或語意衝突時回報 conflict，不能靜默 last-write-wins。
- AI 可依授權直接提交低風險變更；需要人類判斷的語意合併、刪除、信任狀態升級等動作應進入 review queue。具體權限矩陣仍待 W3.5/W5 設計。

## 4. 人類閱讀與編輯介面（Human Graph Text Workbench）

### 4.1 預設閱讀：先像讀文件，再逐步顯露圖結構

預設不把整張網路圖塞滿畫面。打開 Graph Text 時，先顯示一條清楚、可連續閱讀的主路徑；分支、來源、關係與其他路徑以輕量標記呈現，使用者需要時再展開。這避免「圖很漂亮但讀不下去」的問題。

建議工作區由四個可調整區域組成：

1. **路徑／大綱側欄**：顯示文件結構、Route 清單、分支層級、搜尋結果與最近瀏覽位置。可切換大綱樹與路徑清單。
2. **中央閱讀畫布**：以完整排版呈現目前 Route；在可分支節點附近顯示分支入口、引用標記與上下文提示。點選分支可切換路徑，但不應讓同一個詞的所有出現位置都被誤認為同一節點。
3. **關係／來源檢視器**：選取節點後顯示來源、版本、關係、矛盾主張、引用者與狀態；預設收合，避免干擾閱讀。
4. **版本／變更列**：顯示 revision、作者、時間、未提交修改、AI ChangeSet 與 undo/redo；支援比較及回復。

### 4.2 五種人類視圖

| 視圖 | 用途 | 呈現方式 |
|---|---|---|
| Reading | 日常閱讀 | 單一路徑、自然排版、分支入口與來源標記 |
| Outline | 理解結構 | 樹狀大綱、折疊層級、拖曳調整 Route 順序 |
| Graph | 探索關係 | 可縮放節點網、群組、關係型別與局部展開；不預設顯示全圖 |
| Compare | 比較分支／版本 | 雙欄或多欄對照，共用片段對齊、差異高亮、來源差異 |
| Provenance | 查證 | 來源鏈、推導鏈、作者、時間、revision 與可信狀態 |

### 4.3 人類編輯操作

- 直接在閱讀畫布編輯文字；儲存時建立新 revision。
- 選取文字後可拆成新 TextNode、併入相鄰節點，或建立概念連結；操作前預覽會影響哪些 Route。
- 從節點建立分支 Route、調整節點順序、加註來源、標示矛盾或建立關聯。
- 可將 AI ChangeSet 顯示為差異，逐項接受、修改或拒絕；不得只有「全部接受」一種流程。
- 拖曳節點改變 Route 順序時，必須清楚顯示這是「調整路徑」而非搬動／刪除原始內容。
- 刪除節點前顯示被哪些 Route、節點與來源引用；有引用時預設改為解除路徑引用或標記 superseded，不直接物理刪除。

### 4.4 易用性與可及性

- 預設 Reading 視圖；Graph 視圖是可選工具，不是閱讀門檻。
- 搜尋支援正文、概念、來源、路徑與狀態；結果顯示命中位置與所屬 Route。
- 每個圖形操作都有鍵盤操作、語意列表與螢幕閱讀器等價路徑；不能只靠拖曳或顏色辨識。
- 可關閉動畫、降低動態、放大字體、調整對比；節點位置不是唯一導航方式。
- 提供「回到主路徑」、「回到上次位置」、「顯示此節點所有路徑」等明確導航。
- 允許匯出純文字／Markdown 投影；匯出必須說明分支與來源可能被扁平化，且不能當作完整 Graph 備份。

## 5. Mainspace 整合邊界

- **W2 Storage/CAS**：保存不可變內容、revision 與 Graph manifest；大型圖需分片與有界讀取，避免一次載入整張圖。
- **W3 Graph Runtime/Registry**：管理 Graph Text identity、schema、revision、引用、權限、ChangeSet 與原子發布；不能直接把 Graph Text 當作 Application ExecutionPlan。
- **W4 Presentation**：提供 Reading/Outline/Graph/Compare/Provenance Workbench、文字排版、無障礙與互動狀態。
- **W5 Unified AI**：以受限讀寫 API 操作 Graph Text；AI 的內部 State Container、模型權重與外部 Graph Text 必須分開，不可混為同一種記憶。

Graph Text 是知識／文本圖，不等同 Graph-native Application graph。兩者可以共用底層 Graph/CAS/Registry 能力，但 node schema、edge vocabulary、trust model、lifecycle 與 API namespace 必須分離，避免把應用依賴關係誤讀成語意知識關係。

## 6. 風險與防護

| 風險 | 防護／驗收要求 |
|---|---|
| 同詞異義被合併 | 文字片段與概念 identity 分離；支援消歧與人工修正 |
| AI 只讀到一條路徑 | 回傳覆蓋範圍、未讀分支、截斷與必要依賴警示 |
| 圖遍歷無限循環／爆量 | visited set、深度／節點／byte/time budget、取消 |
| 孤兒節點／失效引用 | validator、完整性報告、不可直接發布破損引用 |
| 多版本漂移 | revision pin、schema version、明確 migration |
| 矛盾被摘要抹平 | 保留相反主張與來源，標記 disputed/conflicting |
| 摘要幻覺 | 摘要逐項連回來源節點；無來源內容標示 generated/inferred |
| 人類介面過載 | Reading-first、漸進揭露、局部 Graph、可回復操作 |
| AI 與人類併發覆寫 | optimistic revision check、ChangeSet、conflict review |
| 權限混淆 | Graph Text capability 與系統／硬體 capability 分離；預設最小權限 |

## 7. 分階段交付與驗收方向

1. **Schema baseline**：定義 TextNode、Route、Relation、Source、Revision、ChangeSet 與版本相容規則；用純資料 fixture 驗證。
2. **Read contract**：有限讀取、路徑解析、局部展開、來源追溯、覆蓋範圍與截斷警示；測試循環、孤兒、超限與部分結果。
3. **Write contract**：ChangeSet、revision compare-and-swap、原子發布、衝突與回復；純記憶體模型先行。
4. **Human Workbench prototype**：以固定 fixture 建立 Reading/Outline/Graph/Compare/Provenance 五種投影；先做可用的靜態／互動原型，不接真實硬體。
5. **Human edit workflow**：文字編輯、拆併節點、路徑調整、來源修訂、AI ChangeSet review、undo/redo。
6. **AI adapter**：在授權與 budget 下接入 W5；驗證 AI 讀取完整性提示與寫入 provenance。
7. **Persistence / integration**：依 W2 CAS 與 W3 trust/revision contract 接入持久化；另行完成整合驗收。

### 最低驗收條件

- 同一 TextNode 可被多條 Route 引用，修改節點內容不產生重複正文副本。
- 同字詞不同語意可保有不同 identity；同一概念可由不同字詞指向。
- Reading、Outline、Graph、Compare、Provenance 視圖來自同一 revision，切換不丟失編輯狀態。
- 所有讀取 API 都回報 scope、revision、budget、partial/truncated/unread 狀態。
- 來源、矛盾、未驗證、superseded 與 generated/inferred 狀態可見且可追溯。
- stale revision、失效引用、循環與超限操作 fail-closed 或明確回報，不靜默修補。
- 人類可逐項審閱 AI 變更，能修改、拒絕、回復；操作具 undo/redo。
- 鍵盤與輔助技術可完成所有主要閱讀、導航與編輯操作。
- 匯出純文字時明確提示哪些 Graph 語意被扁平化。
- 全程先採純資料、mock、synthetic/replay 測試；不需要也不授權日用主機硬體、核心或裝置整合。

## 8. 真實資料集驗收目標（未執行）

Graph Text 完成可整合實作後，使用 `/home/cxuo/文件/GitHub/遊戲BOX/卡片堆與遊戲整理` 作為真實資料集，建立單一可攜文件 `卡片堆.mgtf`。2026-12-06 唯讀盤點為 360 個檔案（359 Markdown、1 JSON），合計 1,584,497 bytes。來源資料不修改；產物放在來源目錄外的 `遊戲BOX/Graph Text 測試輸出/`。

副檔名選擇 `.mgtf`（Mainspace Graph Text Format），不採 `.gtf`：本機雖無 `.gtf` 檔案，公開資料確認 `.gtf` 已是 Gene Transfer Format 的常用副檔名，可能導致工具關聯與使用者混淆。`.mgtf` 本機未發現同名副檔名，公開精確搜尋也未發現通用格式定義；仍需在格式註冊時配置 magic/header signature。詳見 `plans/MAINSPACE_GRAPH_TEXT_PLAN.md` 第 8 節。

驗收涵蓋完整來源 manifest、解析失敗保留、ID 消歧、跨卡片關係、多 Route 共用節點、矛盾／版本／provenance、五種人類視圖、人工編輯 ChangeSet、round-trip、單檔攜帶與效能量測。這是未來 gate，不代表目前已實作或已轉換。

## 9. 尚待決策

- TextNode 粒度：句子、段落或可變長度片段的建議預設與自動切分策略。
- Relation vocabulary 的核心集合與擴充命名空間。
- Route 是否支援條件式／角色式分支，以及其 deterministic evaluation 規則。
- Graph Text 是否採獨立 catalog namespace，或以共用 CAS manifest + 獨立 schema namespace 實作。
- 人類直接編輯何種變更可自動提交，何種必須 review。
- 大型 Graph 的索引、快取、增量載入與授權過濾策略。

以上皆為 proposal，不得在 schema 凍結前當成已實作契約。

## 10. 人類直接使用與 AI 委派的雙入口（採用形態假設）

Graph Text 與 Mainspace 的資料契約由人類與 Agent 共用；但這不代表兩者在日常使用中必然各占相同比例。考慮到既有作業系統習慣、介面學習成本與任務委派便利性，使用者可能更常把自然語言／Agent 當成 Mainspace 的主要入口，由 Agent 依同一份 canonical state 與相同的權限、ChangeSet、驗證及發布契約完成操作。這可能形成「設計上人機共用、實際使用上 AI 主導」的採用形態。

此處是待驗證的產品／社會採用假設，不是 AI-only 架構決策，也不是市場事實。設計要求：
- 保留人類直接讀取、編輯、檢查與接管的能力，不要求人類只能透過 AI。
- Agent 不得建立繞過人類契約的私有狀態權威或發布路徑。
- 委派操作需可檢視、可中止、可追溯，並能由人類接管。
- 未來以任務完成率、委派比例、直接操作比例、錯誤恢復與人類理解／接管能力驗證採用假設。
