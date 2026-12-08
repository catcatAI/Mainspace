# Mainspace Presentation — Art Direction & Asset Pipeline Plan

**工作包：** W4.17  
**狀態：** SPECIFIED / NOT STARTED  
**排序權威：** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**架構依據：** `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md`  
**空間桌面設計依據：** `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md`


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-AI-004；R-UX-002；R-UX-003；R-UX-006；R-UX-007**。
- **階段對應：** A–G：A/C/D 查 Spatial/Conversation/Motion；B/F 查 Theme/Accessibility；E/G 查 Creative Agent、資源包、比例繪圖與 provenance。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 1. 目標與範圍

建立 Mainspace OS 一級 Presentation 的正式美術與資產工作流。它不是「替現有 UI 畫幾張圖」，而是把 OS 視覺語言、元件狀態、動態、聲音、字體、圖示、插畫、角色、桌面環境與本地化，轉成可版本化、可授權審核、可替換、可降級的資產系統。

涵蓋：
- Art Direction：整體視覺識別、空間氛圍、構圖、材質與視覺層級。
- Design System：色彩、字體、排版、間距、圖示語法、元件形態、狀態表達與密度尺度。
- Component Art：各 OS shell 組件的 default/hover/focus/pressed/selected/disabled/loading/error/warning/recovery 狀態。
- Motion Direction：轉場、景深、淡入淡出、焦點移交、時間軸進出、取消與 Reduced Motion 替代。
- Sound Direction：系統提示、操作回饋、環境聲、角色／語音與媒體聲音的層級、音量、節奏及可替代回饋。
- Asset Pipeline：向量、點陣、字體、材質、模型、動畫、音訊、字幕、替代文字、授權、版本、hash、CAS 與 fallback。
- **Theme Packs／Resource Packages**：Theme Packs 與 System UI 視覺集合應採用 W4.19 定義的 Native Resource Package／PackageRef 作為共同封裝與直接調用方向，不另造互不相容的第二套資源包目錄。W4.17 定義美術／Theme／本地化資產內容與治理；W4.19 定義比例原生繪圖文件、package entry 與 UI round-trip。兩者共同依賴既有 Graph/CAS/Registry、Asset Pipeline 與 Storage Fabric；傳統路徑保留作 bootstrap、legacy import 與 fallback。
- Localization：文字擴張、字形覆蓋、字體 fallback、RTL/垂直排版需求、音訊／字幕變體與文化中性檢查。

## 2. 非目標與硬邊界

- 不把生成概念圖直接用作桌布、正式 icon、UI atlas、字體、角色或驗收像素基準。
- 不在 W4.17 實作真實 GPU/DRM/KMS、顯示、音訊或輸入硬體後端。
- 不讓 Art Direction 決定 OS 權限、程序優先權、視窗生命週期或安全信任狀態。
- 不把角色／吉祥物或 AI 表情視為 OS 必備常駐元素；它們是可選主題資產，須能關閉及替換。
- 不以裝飾動畫、音效、透明度或色彩作為唯一狀態／警告訊號。
- 不在設計 token 尚未穩定時大量產出無法相容的資產。

## 3. 設計來源與必須納入的 Mainspace 視覺語彙

### 3.1 Conversation Timeline
- 對話歷史沿縱向時間順序排列；Timeline Rail 的線段、斷點、節點與狀態標記必須有穩定語意。
- viewport 邊界淡出是內容進出視野的呈現效果，不是刪除、折疊或弱化資料本身。
- Composer 與 History 分離；作者識別不能只靠顏色。焦點、選取、編輯、螢幕閱讀器目前項目不得被淡出遮蔽。
- Motion spec 定義 fade distance、curve、minimum contrast、scroll direction 與 Reduced Transparency 替代；數值須由原型與可讀性測試決定，不可從概念圖猜測。

### 3.2 Spatial Start / X-axis Navigator
- 兩條導覽軸由 X 字符的兩筆斜向筆劃構成；每條軸的上、下分支是同一軸的兩個指標命中區，四個分支不是四條軸。
- 指標命中任一分支時，整條所屬軸前景浮起，另一軸景深下沉；指標在交叉中心或兩軸感應區外時，兩軸同深度。
- 作用軸景深只表達目前導覽焦點，不是第三條 Z 軸，不改變軸線邏輯座標、應用位置或命中區。切換時命中幾何穩定，避免 hover feedback loop。
- 滾輪沿目前指標命中的作用軸瀏覽；交叉中心中性區沒有隱含作用軸。鍵盤、觸控、搜尋與語意列表須有等價導覽。
- System Tray 是獨立 OS-owned 區域，不與應用導覽平面混成一條 Dock。
- Start Folder 是從 X 中心附近錨定、朝對話方向延伸的長形主容器；旁側增加與主容器平行的資料夾頁籤／側脊，呼應傳統資料夾的 body + parallel tab。此並行結構朝 X 左上分支側對齊，不是主容器彎折，也不是第三條導覽軸。
- Start Folder 的美術組件需拆成入口錨點、FolderBody、FolderParallelTab、FolderContentViewport 與焦點／輸入控制；資料夾捲動不可與 X 軸滾輪或 Conversation Timeline 搶事件。精確幾何須由 component preview 與 prototype 決定。
- Folder → Conversation 拖放時，FolderDragSource、ContentHandoffController、ComposerDropTarget 與 PendingAttachmentList 需有 idle/dragging/accept/reject/pending/failed/cancelled 等可辨識狀態；視覺提示不得只依賴顏色，且不可把 drop 誤示成已送出。

### 3.3 整體視覺方向

保留目前討論的低干擾、留白、精確幾何、清晰文字、克制色彩與具有意義的空間層級。避免把 Mainspace 做成泛用霓虹科技面板、玻璃儀表板或傳統桌面換皮。概念圖只用於討論構圖與感受，正式視覺語言必須由 token、component spec 與可測試狀態重新建立。

## 4. 組件資產拆分

| 組件／資產群 | 必須交付 | 依賴／限制 |
|---|---|---|
| OS Shell / SystemRail | 狀態圖示、系統層級、警告／恢復樣式、密度與邊緣配置 | OS-owned trust marker 不可由 App 仿冒 |
| WorkspaceCanvas | 靜態環境、可選動態背景、低成本 fallback | 背景最低優先，不得影響文字與 last-known-good |
| Conversation Timeline | Timeline Rail glyphs、作者標記、fade/motion tokens、focus/selection states | 淡出不得遮蔽焦點或語意狀態 |
| Spatial Start | X 雙軸幾何、四分支 hit-area overlay spec、raised/recessed depth tokens、軸內節點／圖標 | 視覺位移與 hit geometry 分離 |
| Start Folder | X 中心入口錨點、FolderBody、FolderParallelTab、內容 viewport、焦點狀態與並行頁籤材質 | 主體 + 平行頁籤；不可視為折彎軸／第三軸；滾輪與 AI context 權限獨立 |
| Content Handoff | FolderDragSource、ComposerDropTarget、PendingAttachmentList、接受／拒絕／取消／失效狀態提示 | drop 只加入待提交區；來源不變；明確提交才交給 AI/service；非拖放輸入等價 |
| System Tray | 獨立系統圖標語法、通知與狀態變體 | 與 App icon namespace/owner 分離 |
| ContextDock / AppCapsule | 選取、執行、待命、錯誤、更新、收納與召回狀態 | 呈現狀態不可冒充 runtime lifecycle |
| Typography / Iconography | 字級階層、字重、字形覆蓋、圖標網格與描邊規則 | 需測試多語言、縮放與高對比 |
| Motion Library | transition/easing/depth/fade/focus handoff、取消與 reduced-motion variants | bounded duration/work；不可改變命中幾何 |
| Sound Library | 系統提示、操作回饋、環境聲、語音提示的分類與變體 | OS critical priority、mute/captions alternatives |
| Theme Packs | token set、asset references、preview、fallback、version compatibility | 使用者可切換／回退，不改核心語意 |

## 5. 全域依賴與正確排序

W4.17 是主計畫中的正式美術／資產工作包，依賴並消費前序契約，不另立平行路線：

1. W4.9 P6b：asset decoder boundary、async loading、fallback、font shaping、color interface。
2. W4.10：Theme / Design Tokens / typography / motion / visual style 的基礎契約。
3. W4.10a：Spatial Desktop Shell Contract，凍結組件 owner、狀態、焦點、命中區、可讀性與降級語意。
4. W4.11–W4.14：Window/Workspace、Accessibility、Input、Audio 的介面契約；可先用 fake/mock/replay 完成。
5. W4.15–W4.16：真實 Device Backend 另有獨立核准；W4.17 不以真實硬體為前提。
6. W4.17：依已凍結契約製作 Art Direction、正式元件資產、Motion/Sound library、主題包與本地化資產流程。

W4.17 內部可先做不依賴未完成 runtime 的設計研究、token 草案、離線素材規範與資產 metadata；正式資產批次產出須等 token/schema/使用狀態穩定。不得把 W4.17 的設計工作誤當成 W4.10 Theme 或 W4.10a Shell Contract 已完成。

## 6. 交付切片與驗收

### A — Art Direction Brief
交付：視覺原則、參考板、色彩／材質／光影方向、留白與資訊密度、禁止方向、桌面形態變體。
驗收：可解釋每種視覺選擇的功能目的；不是只靠「未來感」形容詞；不同組件仍屬同一 OS 視覺語言。

### B — Design Tokens & Component State Art
交付：色彩角色、typography scale、spacing、shape、stroke、depth/elevation、opacity、focus ring、icon grammar 與元件狀態表。
驗收：所有必要狀態有 token；高對比／縮放／Reduced Transparency 有替代；狀態不只靠顏色。

### C — Spatial Component Visual/Motion Specs
交付：Conversation Timeline、X 雙軸 Spatial Start、Start Folder（主容器 + 並行頁籤）、Folder → Conversation 拖放交接與待提交附件狀態、System Tray、ContextDock、AppCapsule 的分層示意、狀態圖、命中區圖與動態 storyboard。
驗收：X 軸四分支歸屬兩軸正確；中性區兩軸同深度；指標命中作用軸浮起、另一軸下沉；hit geometry 不隨景深動畫移動；Start Folder 明確呈現主容器與平行頁籤，並非折彎軸或第三軸；拖放狀態能區分可接收、拒絕、待提交與取消，且 drop 不等於送出；對話 fade 不刪資料且不隱藏焦點。

### D — Motion & Sound Direction
交付：motion vocabulary、easing/duration 範圍、取消／中斷規則、Reduced Motion 版本；音效分類、優先權、音量與字幕／視覺替代。
驗收：無動畫也能辨識狀態；無聲音也能收到重要訊息；裝飾聲不壓過 OS critical alert；動態工作有界限。

### E — Asset Production & Metadata
交付：向量／點陣／字體／材質／模型／動畫／音訊資產，AssetManifest、creator/source/license/review、hash、尺寸、色彩空間、locale、alt text、fallback。
驗收：每項正式資產可追溯、可驗 hash、授權狀態明確；未核准資產不能進入預設正式主題；失敗時有 fallback。

### F — Theme Packs & Localization
交付：至少一組一致的預設 theme tokens/assets、可替換變體、語言／字體／字幕／文字擴張測試資料。
驗收：切換與回退不破壞語意或應用狀態；缺字／缺資產時有可預期 fallback；長字串與多語言不溢出關鍵控制。

### G — Offline Preview & Release Gate
交付：靜態組件圖、狀態 storyboard、資產 catalog、授權清單、測試報告與變更紀錄。
驗收：preview 由真實 Scene/Theme/Asset schema 組合；概念圖與正式資產分離；不接顯示／音訊硬體；無未審核授權與缺失 provenance。

## 7. 資產生命週期與信任

1. Brief / request：記錄用途、owner、目標組件、狀態、尺寸／格式、locale、替代文字與 fallback。
2. Concept exploration：可用生成圖或手繪參考探索構圖；必須標記 `CONCEPT_ONLY`，不可直接進正式 theme。
3. Art review：人工檢查一致性、可讀性、文化風險、無障礙、可辨識性與 OS trust boundary。
4. Production asset：重新繪製／編輯／重製為正式規格，確認來源與授權。
5. Manifest & CAS：建立 AssetManifest，記錄 hash、尺寸、MIME、色彩空間、creator/source/license/review、alt text、locale、fallback。
6. Validation：schema、hash、尺寸、容量、對比、字體覆蓋、字幕／音訊替代、資源預算檢查。
7. Version & release：資產版本不可變；Theme pack 指向固定 hash；可回退到上一個已核准版本。
8. Deprecation：保留 provenance 與替代映射，不靜默破壞舊 scene/theme。

生成來源本身不等於授權結論；license review status 必須明確，不能由模型或檔案格式自動判定法律可用性。

## 8. 安全、資源與品質閘門

- Asset bytes、解碼後尺寸、總快取、動畫長度／幀數、音訊 voices／buffer、載入併發與 preview work 均需 bounded。
- 壓力降級順序：高成本即時效果／背景動態 → 模糊／視差 → 高解析裝飾資產 → 非必要音效；保留 OS 狀態、輸入、焦點、字幕／替代回饋與 last-known-good。
- 不可信資產只作資料；不得因 manifest relation 自動進入 executable dependency closure。
- 字體、圖片、模型、動畫、音訊解碼器需隔離／限額設計；W4.17 不自行宣稱 decoder sandbox 已完成。
- 無障礙驗收包含高對比、Reduced Motion、Reduced Transparency、縮放、鍵盤／語意導航、字幕與無聲替代。
- 正式 theme pack 需要來源、授權、hash、版本、相容性與 fallback 完整記錄。

## 9. 證據與成熟度

- `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md`：Presentation/Art/Asset/Theme/Animation/Audio 架構與現有實作邊界。
- `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md`：使用者草圖與具體空間組件互動規格。
- `records/PRESENTATION_P5_ASSET_SCHEMA_CAS_LICENSE_2026-12-05.md`：目前 AssetManifest/CAS/license provenance 軟體參考證據。
- `runtime/assets.py`：目前 loader/schema 實作；不代表完整解碼器、設計系統或正式資產庫。
- W4.17 本計畫目前為 SPECIFIED / NOT STARTED；尚無正式 Art Direction、完整元件美術庫、Motion/Sound library 或 release theme pack。
