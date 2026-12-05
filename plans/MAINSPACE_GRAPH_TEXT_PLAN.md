# Mainspace Graph Text — 專項工程計畫

**狀態：** SPECIFIED / DESIGN PROPOSAL（尚未進入實作）  
**排序權威：** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**正式設計：** `docs/GRAPH_TEXT_ARCHITECTURE.md`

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
