# Mainspace Graph Text — 專項工程計畫

**狀態：** SPECIFIED / DESIGN PROPOSAL（尚未進入實作）  
**排序權威：** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**正式設計：** `docs/GRAPH_TEXT_ARCHITECTURE.md`


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-UX-001；R-AI-001；R-APP-001**。
- **階段對應：** W3.12 schema/runtime、W4.18 Workbench、W5.11 AI adapter：區分 Graph Text、Application Graph 與 model State Container；對照 Reading-first/五視圖/ChangeSet 與 AI identity/provenance。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 1. 目標

建立 AI 原生、可漸進讀取與可追溯的 Graph Text 資料型態，並提供人類閱讀與編輯的 Workbench。核心分工是「AI 讀、寫；人類讀、改」，雙方操作同一份有版本的圖資料，不維護兩份同步文件。

## 2. 範圍與非目標

包含：資料 schema、路徑與關係、來源／版本、bounded read API、ChangeSet write API、Human Workbench 五種視圖、人工編輯與 AI 變更審閱、CAS/Graph/W4/W5 整合。

不包含：把 Graph Text 等同 Application Graph；把整張圖一次載入上下文；把節點位置當作語意 identity；自動消解矛盾；直接在日用主機做硬體／核心測試；把 Markdown 匯出當成完整備份。

## 3. 工作包映射

| 主計畫 ID | 工作 | 交付 | 依賴 |
|---|---|---|---|
| W3.12 | Graph Text schema/runtime/read-write contracts | schema namespace、revision、Route/Relation/Source、bounded read、ChangeSet、validator、atomic publication contract | W2 CAS/storage schema；W3.5 trust binding；不得混用 Application Graph schema |
| W4.18 | Human Graph Text Workbench | Reading/Outline/Graph/Compare/Provenance、編輯互動、AI ChangeSet review、Accessibility | W4.9 text shaping、W4.10 Theme、W4.12 Accessibility；可先用 fixtures 做離線原型 |
| W5.11 | Unified AI Graph Text adapter | AI bounded reader/writer、provenance、budget、partial-read awareness、review policy | W3.12 read/write contracts；W5.1 U0 與 W5.2–W5.7 相應生命週期能力 |

這些工作包只是跨波次登錄，不改變唯一全域 NEXT；實際開始時間依主計畫依賴與排序決定。

## 4. 內部分期

- GT0 — 語意與 schema baseline：TextNode/ConceptNode/Route/Relation/Source/Revision/ChangeSet；粒度與 namespace 決策。
- GT1 — Read path：resolve/read/expand/trace/inspect/compare；budget 與完整性提示。
- GT2 — Write path：ChangeSet validation、revision CAS、conflict、atomic publish、undo/recovery。
- GT3 — Human Workbench：先 Reading-first，再 Outline/Graph/Compare/Provenance；固定 fixture 驅動。
- GT4 — Human edit：文字拆併、路徑調整、來源修訂、AI diff review、undo/redo。
- GT5 — AI adapter：受限讀寫、provenance、partial-awareness、權限與人工審閱策略。
- GT6 — CAS/Registry persistence 與跨子系統整合。

## 5. 驗收閘門

1. Schema fixture 可 round-trip，版本未知或欄位不合法時 fail-closed。
2. 多條 Route 可共用同一 TextNode；路徑引用不複製正文。
3. bounded read 能回報實際 scope、revision、budget、partial/truncated 與 unread branches。
4. Relation cycle 不造成無限遍歷；孤兒引用、stale revision 與超限明確拒絕或回報。
5. ChangeSet 不會靜默覆蓋併發修改；保留舊 revision 並可比較／回復。
6. 五種 Human Workbench 視圖對應同一 Graph revision；Reading 視圖可獨立完成主要閱讀。
7. 人類可編輯並逐項審閱 AI 變更；所有主要操作具鍵盤與輔助技術等價路徑。
8. 摘要／生成內容可追溯，矛盾與未讀範圍不被隱藏。
9. AI adapter 遵守 read/write budget、capability 與 provenance contract。
10. 全部先以純資料、mock、fixture、synthetic/replay 驗收；任何 VM、核心或硬體測試都不由本計畫授權。

## 6. 風險與設計守則

- **圖形過載：** 預設 Reading；Graph 只顯示局部，漸進展開。
- **資料重複：** 路徑只引用節點；內容只有一個權威版本。
- **語意錯誤合併：** 文字 identity 與 Concept identity 分離。
- **AI 不完整讀取：** 所有 API 顯示 coverage 與 unread warning。
- **摘要幻覺：** 每個結論連回來源；generated/inferred 明確標記。
- **人機衝突：** ChangeSet + revision compare-and-swap + 人工 review。
- **跨子系統耦合：** Graph Text 與 Application Graph schema/API namespace 分離，只共用經審查的 CAS/Graph substrate。

## 7. 文件治理

- 架構決策與概念模型：`docs/GRAPH_TEXT_ARCHITECTURE.md`。
- 工作順序、工作包映射與驗收閘門：本文件。
- 全域排序唯一權威：`plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`。
- 完成事實只寫入 `records/`，研究觀察寫入 `research/`。

## 8. 真實資料集驗收：卡片堆（Graph Text 實作後執行）

### 8.1 測試來源與盤點（2026-12-06，只讀盤點）

- 來源目錄：`/home/cxuo/文件/GitHub/遊戲BOX/卡片堆與遊戲整理`。
- 盤點結果：360 個檔案，359 個 Markdown 與 1 個 JSON，合計 1,584,497 bytes（約 1.51 MiB）；目前來源樹未發現其他檔案型態。
- 來源包含 `角色與卡片庫`、角色索引／卡片索引、角色資料、各類卡片分類，以及 `unified_ai_card_game_inventory.json/.md`。
- 本次僅盤點路徑、檔案數、型態與大小；未修改、搬移或轉換來源內容。執行轉換前仍須重新盤點並計算來源 manifest/hash，避免來源在設計期間變動。

### 8.2 副檔名決策

原提議 `.gtf` 不採用。檔案系統搜尋 `/home/cxuo` 雖未找到既有 `.gtf`，但公開格式搜尋確認 `.gtf` 已被 Gene Transfer Format（基因註釋格式）使用，且歷史上亦有其他軟體用途；再用於 Graph Text 會造成語意與檔案關聯衝突。

正式暫定副檔名：**`.mgtf` — Mainspace Graph Text Format**。本機 `/home/cxuo` 搜尋未發現 `.mgtf` 檔案；公開精確副檔名搜尋未發現已建立的通用檔案格式定義（搜尋結果中的 MGTF 字串多為組織縮寫／一般文字，不能視為副檔名衝突已被數學式證明不存在）。格式註冊與 magic/header signature 仍須在 GT0 schema baseline 定義。

### 8.3 預定產物與來源保護

- 單一主產物：`/home/cxuo/文件/GitHub/遊戲BOX/Graph Text 測試輸出/卡片堆.mgtf`。
- 來源目錄保持唯讀，不在來源目錄內建立產物，不重新命名或覆寫任何來源檔。
- `.mgtf` 是一個可攜帶的單一 Graph Text 文件容器；若底層實作採 CAS/blob 分離，交付時仍須能以單一 `.mgtf` 搬移／匯入，或明確定義可驗證的封裝方式，不可留下隱含絕對路徑依賴。
- 同目錄另存測試報告、source manifest、conversion ledger、validation report；這些是旁證，不是第二份 Graph Text 主文件。
- 任何轉換只新增產物，不對來源 Markdown/JSON 做正規化、修訂或自動合併。

### 8.4 轉換原則

1. 先盤點 Markdown/JSON 結構、標題、內部連結、引用、索引、分類、重複識別碼與缺失目標；保留來源路徑與原始位元組 hash。
2. 每份來源檔映射為有 provenance 的來源節點；卡片正文切分粒度須由 GT0 決策，不得只按檔名猜測語意。
3. 卡片、角色、世界觀、組織、場景、故事線、規則與索引之間建立 typed relations；同一節點可被多條閱讀 Route 引用，不能複製正文來假造分支。
4. 來源中不確定、矛盾、重複或失效引用保留原貌並標記待審，不得在轉換時自動裁決。
5. 保留 JSON inventory 作為獨立來源與交叉核對依據；不可只把 Markdown 索引當作唯一真實資料。
6. 對無法可靠解析的區塊保留 raw source span 與解析狀態，禁止靜默丟棄。

### 8.5 真實資料集驗收矩陣

- **完整性：** 360/360 來源檔均有 manifest 項目；成功映射、明確略過或解析失敗的數量加總必須等於來源總數。
- **可追溯性：** 每個 TextNode／ConceptNode 可追到來源路徑、hash、段落／標題位置與轉換版本。
- **引用正確性：** Markdown link、卡片 ID、角色 ID、索引關係能分類為 resolved / ambiguous / missing / external，不可靜默丟失。
- **重複與消歧：** 相同卡片 ID／名稱候選需報告；同名不同角色不得誤合併。
- **多路徑：** 同一角色／卡片可同時出現在分類、世界觀、故事線等 Route，且正文只有單一權威節點。
- **矛盾與版本：** 互相衝突的設定並存且可比較；修訂前後有 revision/provenance。
- **人類閱讀：** Reading、Outline、Graph、Compare、Provenance 五種視圖可由同一 `.mgtf` 生成；人類能定位原始 Markdown 並修改節點／路徑。
- **人類編輯：** 修改後產生 ChangeSet；可逐項審閱、拒絕、接受、undo/redo；不回寫來源目錄。
- **Round-trip：** 匯入→保存→關閉→重新開啟→查詢→編輯→重新保存後，節點 ID、關係、Route、來源 hash 與 revision invariants 保持。
- **單檔攜帶：** 將 `.mgtf` 複製到另一個隔離測試位置後仍可開啟；不依賴原始絕對路徑或未封裝的外部 blob。
- **效能：** 記錄轉換時間、輸出大小、節點／邊數、冷讀／熱讀延遲、局部查詢成本與峰值記憶體；不得預設整張圖一次載入。

### 8.6 執行閘門

此資料集驗收排在 W3.12 schema/read/write contract、W4.18 Human Workbench 與 W5.11 AI adapter 達到可整合狀態之後。當前只登錄為未來驗收目標，不代表現在已能產生 `.mgtf`。實際執行前需重新確認來源目錄、重新搜尋副檔名衝突、建立 source manifest，並以明確的轉換輸出路徑保護原始資料。
