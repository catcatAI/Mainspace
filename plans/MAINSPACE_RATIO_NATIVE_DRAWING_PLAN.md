# Mainspace 比例原生繪圖系統計畫
**Ratio-Native Drawing & Geometry Workbench**

- 文件版本：0.7
- 日期：2026-12-07
- 狀態：DESIGN PROPOSAL / NOT IMPLEMENTED
- 全域工作包：W4.19（已登錄主計畫；不改變目前唯一 NEXT）
- 上位依賴：W4.8 CPU Geometry Rasterizer、W4.9 P6b rendering/asset pipeline、W4.10 Theme、W4.10a spatial coordinate/ownership contract、W4.11 WindowManager/Workspace、W4.12 Accessibility、W4.13 Input
- 範圍：軟體資料模型、編輯器體驗、向量幾何、比例座標、文件格式、轉譯與匯入匯出規格；不授權 GPU/DRM/實體顯示器或硬體操作

---


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-UX-007；R-AI-004；R-UX-006；R-UX-001（條件式：Graph Text metadata）**。
- **階段對應：** W4.19.0–W4.19.10：比例座標/StrokeObject/Group/Modifier 以 Mainspace 契約為準；比較 Creative Agent、Theme/Accessibility 與 Graph Text provenance，不直接搬入像素畫布模型。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 1. 核心定位

Mainspace 不應只是再做一個以像素為中心的 Paint/小畫家複製品。這項工具的核心差異是：

> **畫布與作品幾何以比例、比值、關係和語意錨點作為原生資料；像素、logical unit、螢幕座標與列印尺寸都是依使用情境產生的投影，不是作品的本體。**

一般點陣畫布通常先指定像素寬高，再在固定像素網格上記錄像素或筆刷結果。Mainspace 的比例原生文件則先定義畫布的比例框架與幾何關係，再由渲染目標決定何時、以何種精度投影成 logical unit 或 output pixel。

這不是禁止像素存在。像素仍是螢幕輸出、列印、縮圖、快取、貼圖、匯出檔與匯入點陣素材的必要表示；但它們是衍生表示或來源素材，不應反過來成為向量作品的唯一真相。

## 2. 先釐清三種不同的「比例」

不得把以下三者混成單一 scale：

1. **畫布長寬比（Canvas Aspect Ratio）**：例如 1:1、4:3、16:9、3:4。決定畫布的形狀，不決定輸出解析度。
2. **作品幾何比例（Document-relative Geometry）**：物件的位置、尺寸、線寬、間距、控制點等，相對於畫布框架或指定錨點的有理數比例。
3. **顯示／輸出映射（Render Mapping）**：把文件比例投影到某個 DisplayLogicalSpace、輸出像素尺寸、列印尺寸或其他目標。它是有版本的衍生映射，不寫回原生幾何。

例如建立 1:1 畫布，不是建立 1024×1024 或 4096×4096 像素，而是建立一個正方形比例框架。使用者之後可在螢幕、視窗或匯出目標上選擇不同解析度；這些改變不應改變作品文件的幾何真相。

## 3. 比例座標模型

### 3.1 CanvasFrame

每份文件至少包含：

- document identity、schema version、revision；
- canvas identity、aspect ratio（正整數或約分有理數）；
- coordinate convention（原點、軸方向、錨點與比例基準）；
- artboard bounds（以無單位比例表達）；
- 可選的語意參考線、中心線、邊界、網格、出血區與安全區；
- object identity、group membership 與獨立 display-order identity；Layer/Composition Scope 為可選的合成容器，不是物件存在或排序的唯一依據。

畫布比例與輸出像素尺寸分離。文件可定義一個或多個 artboard；每個 artboard 都有自己的比例框架與 identity。

### 3.2 有理數而非浮點數作為 canonical value

原生比例值優先使用精確有理數（numerator/denominator，分母為正，儲存時約分），或等價的精確整數比例。不得把每次拖曳或縮放都反覆換算成浮點像素再寫回，避免累積誤差。

- 1/12 就是精確的 1/12，不是近似小數。
- 轉譯器可以在投影階段使用定點或浮點計算，但 canonical document 不因投影而被覆寫。
- 序列化需設定分子、分母、座標範圍、物件數、路徑節點數等上限，防止惡意或失控的超大數值。

### 3.3 座標與錨點必須有語意

每個位置都需明確指出相對基準，不能只存一個含糊的 x=2/3：

- canvas.center、canvas.top_left、canvas.bottom_right；
- object.center、object.top_left、object.baseline；
- guide identity、另一個 object 的 anchor；
- 可選的 parent/group local anchor。

座標表達至少包含 anchor、axis、ratio、ratio_basis。ratio_basis 可為 full extent、half extent、指定 anchor distance 或另一個物件的尺寸／間距。這讓 2/3 有明確意義，不會因讀者猜測它是整個畫布寬度、半寬或剩餘空間而產生不同位置。

建議以畫布中心作為方便的對稱參考原點，X 正向向右、Y 正向向下；但文件仍要明確記錄座標慣例，並支援左上角或物件錨點等編輯語意。負值與超出畫布範圍的物件可以存在，裁切由 artboard/viewport policy 決定。

### 3.4 使用者例子的建議語意

對 1:1 畫布上的方塊，可表達為：

- 位置錨點：canvas.center；
- X 偏移：+2/3，明確指定以畫布半寬為基準；
- Y 偏移：+3/4，明確指定以畫布半高為基準；
- 寬度：1/12 畫布全寬；
- 高度：2/5 畫布全高。

這只是建議的一種無歧義編碼。UI 可直接顯示使用者熟悉的「相對畫布中心 X=2/3、Y=3/4；寬=1/12、高=2/5」，但必須顯示或可檢視其比例基準。位置可以超出畫布，系統不應偷偷把值 clamp 到邊界。

### 3.5 幾何度量與非等比例畫布

一個常見陷阱：若 X、Y 各自依畫布寬高獨立縮放，圓形在 16:9 畫布上可能被錯誤拉成橢圓。

因此要分開：

- Canvas-normalized axes：位置、寬高、相對間距、畫布邊界等；
- Geometric metric：圓半徑、正圓、等長、角度、垂直、等距等真正幾何約束；
- Render transform：將上述幾何映射到輸出目標，必須保留宣告的幾何約束。

正圓必須在目標幾何度量中保持正圓；只有使用者明確建立橢圓，才會在語意上成為橢圓。不可把畫布 X/Y 的獨立比例正規化誤用為幾何度量。

### 3.6 互動輸入的精度與比例量化

滑鼠、觸控筆、觸控板等實際輸入仍會先由 OS Input 與 DisplayMapping 提供某個顯示空間中的座標；這不代表文件要保存該像素或 logical coordinate。編輯器應在輸入事件進入文件交易時，使用當前一致的 mapping generation 將輸入位置反投影到文件比例座標，之後只以文件比例更新物件。

- 使用者手動輸入 1/12、2/5 等值時，保留精確有理數。
- 自由拖曳產生的連續位置通常不是簡單分數；需依文件精度設定明確的有理數量化策略（最大分母、定點精度或可設定精度），不可假裝感測器提供了數學上的無限精度。
- Grid/snap/constraint 可優先產生簡單比例，但吸附必須可見、可暫時停用，不能暗中改變使用者意圖。
- 一次互動只從當前輸入 mapping 投影到 canonical ratio；後續縮放、移動、匯出都從 canonical ratio 重新計算，禁止反覆 pixel → ratio → pixel → ratio 累積誤差。
- 若需保留手寫筆壓力、時間或原始輸入軌跡，作為 provenance/input trace 附加資料保存；它不取代最終比例幾何，也不得把敏感輸入資料默認送入 AI context。

## 4. 原生物件模型

第一波以向量幾何為主：

- Point / Anchor；
- Line / Polyline / Bezier Path；
- Rectangle / Square / Rounded Rectangle；
- Triangle / Polygon；
- Circle / Ellipse / Arc；
- Group / Transform / Constraint；
- Guide / Grid / Measurement；
- Artboard / Clip Region / optional Composition Scope。

物件保存幾何參數、比例錨點、約束、樣式、層級、identity、revision 與來源資訊。控制點與路徑節點都以比例幾何保存，不以螢幕像素記錄。

### 4.1 線條與筆畫：每一筆都是可編輯物件

筆劃不是畫布上的一次性像素污染，而是文件物件圖中的一級物件（StrokeObject）。每筆具有穩定 identity、revision、來源、唯一 ownership 與 group membership（Layer 僅為可選 Composition Scope）、繪製順序、幾何路徑、樣式與 modifier stack。選取一筆後可獨立修改路徑、控制點、寬度、筆刷、壓力曲線、透明度、混合方式與效果；修改只產生新 revision/ChangeSet，Undo/Redo 可回到先前狀態。

StrokeObject 至少分離以下資料：

- **中心路徑（Path Geometry）**：比例座標的點列、Bezier 控制點、時間順序、錨點與幾何約束；不以 raster pixel 為本體。
- **輸入證據（Input Trace）**：可選的壓力、傾斜、速度、時間戳與裝置來源；與最終路徑分離，可依隱私策略裁切或不保存。
- **筆刷描述（Brush Definition）**：筆刷資產/版本、筆尖形狀、寬度 basis、間距、旋轉、壓力映射、紋理與 stamp 規則。
- **外觀樣式（Stroke Style）**：顏色、opacity、blend mode、line cap/join、填充/描邊等。
- **非破壞性修飾（Modifier Stack）**：平滑、簡化、擴散、柔化、銳化、邊緣強化、紋理等有序操作；保留原始輸入與每個 modifier 的參數、版本、啟用狀態。

「擴散性」與「鋒銳度」不應只做成單一全域濾鏡。它們是可組合、可定位的外觀／筆刷算子，可分別套用在單筆、選取集合、圖層或整份文件。每個算子要定義作用域、順序、單位/basis、邊界處理、混合方式、可逆性、資源上限與版本。擴散可以是筆尖沉積/濕邊/模糊半徑/色料擴散等不同模型；鋒銳度可以是路徑轉角保持、筆尖邊緣硬度、遮罩邊界銳化或 raster 後處理，這些語意不能混為同一參數。UI 應讓使用者辨識正在調整的是幾何、筆刷沉積還是渲染後處理。

modifier 預設非破壞性：原始 StrokeObject 不被覆寫，輸出由原始資料 + 有序 modifier stack 重算。若做 flatten/bake，必須建立明確的新衍生物件或資產，保留來源鏈與可回復入口；不能靜默丟失可編輯性。Modifier stack 的快取鍵綁定 stroke/group/composition-scope revision、brush asset version、modifier version、render target 與 renderer version。

### 4.2 文字與排版物件

文字物件保存文字內容、字體資產引用、字級比例、行距、字距、基線錨點、文字框比例與排版約束。實際字形 rasterization 只發生在渲染時。字體缺失、替代字體、字型版本差異必須有明確 fallback 與可揭露的版面差異，不可靜默改寫幾何。

### 4.3 點陣素材與混合文件

攝影、掃描、匯入 PNG/JPEG 等素材本身仍有像素資料；它們作為 immutable/版本化 asset payload 引用。素材在畫布中的位置、尺寸、旋轉、裁切窗口、遮罩、透明度與Composition Scope 關係仍與比例幾何分離。

混合文件可包含向量與點陣資產，但要清楚區分：
- 原生比例向量資料；
- 外部或內嵌點陣來源資產；
- 快取／預覽／縮圖等可重建衍生資料；
- 最終 raster export。

不得聲稱點陣照片本身可無損變成比例向量。

### 4.4 語意物件與 AI 可檢視性

文件的物件圖要同時提供幾何語意與渲染觀測，讓 AI 不必只從一張扁平圖片猜測作品結構：

- **結構層（Document/Scene Graph）**：可讀取 artboard、layer、group、primitive、StrokeObject、文字、點陣資產、錨點、約束、遮罩、z-order、identity/revision 與 provenance。
- **幾何層（Geometry Introspection）**：可查詢邊界框、中心、尺寸比例、路徑節點、相交/包含/相切/平行/垂直/對齊關係、約束狀態與求解結果；查詢必須綁定一致 document revision。
- **外觀層（Style/Modifier Introspection）**：可讀取筆刷定義、modifier stack、擴散/銳利等參數、色彩/透明度/混合方式與其作用域。
- **渲染觀測層（Rendered Observation）**：可取得指定 RenderTarget、renderer version、document revision 下的預覽/局部 raster、邊界/遮罩與差異影像。AI 必須能把結構預期與實際渲染結果對照，而非把物件存在當成畫面正確的證明。

AI 可因此回答「建立了哪些物件、每筆屬於哪個群組／集合、顯示排序如何、比例與約束是否正確、某筆套用了什麼效果」；若要判斷「看起來是否好看、是否重疊、邊緣是否過度模糊、畫面是否符合意圖」，還需分析對應 revision 的渲染觀測。兩種證據必須分開呈現並能追溯。

AI 編輯一律輸出具來源、目標 revision、操作意圖、變更物件清單與驗證結果的 ChangeSet proposal。使用者或政策層核准前，不直接覆寫作品。AI 的語意標籤/物件分類是可修訂的推論，不可偽裝成幾何事實；對點陣素材的語意理解也不得冒充原生向量結構。若物件結構與像素觀測衝突，標示不一致並要求重新渲染/分析，不自行猜測。

### 4.5 物件中心式構成（Object-Centric Composition）

**核心決策：物件是文件中的基本存在單位；群組是組織與共同操作單位；顯示優先級是獨立的合成排序關係。傳統 Layer 不再是存放所有物件、決定唯一排序、效果與可見性的單一權威容器。** Layer 可以保留為一種可選的 Composition Scope／使用者檢視方式，但不應成為物件 identity、幾何或排序的必要父層。

這不是把所有概念塞進一棵樹。建議文件模型分離下列關係：

1. **Object Registry（物件登錄）**：每個 Object 有穩定 identity、type、revision、geometry、style、provenance 與明確生命週期。物件不因改群組、改排序或改效果而換 identity。
2. **Ownership / Containment Tree（唯一所有權／包含樹）**：每個可包含物件只有一個 canonical owner/parent（Artboard、Group 或文件根）；用來決定生命週期、刪除、複製、序列化與局部座標繼承。禁止多重父節點與循環。
3. **Group Graph（群組組織）**：Group 可巢狀，提供共同選取、移動、縮放、鎖定、可見性繼承及可選的隔離合成。群組成員關係不自動決定跨群組的全域顯示順序。
4. **Display Order（顯示排序）**：在明確的 Composition Context（例如 Artboard 或隔離合成範圍）內，為可渲染物件建立穩定、可版本化的排序關係。它可以跨 Group 交錯；同一 Group 的子物件也可與其他 Group 的物件交錯。排序變更是獨立 ChangeSet，不改變 ownership/group membership。
5. **Visibility / Isolation（可見性／隔離）**：物件與群組有自己的 visibility/locked 狀態；有效可見性由自身狀態、祖先群組與檢視隔離條件合成。隱藏不等於刪除，也不應改變幾何或 display order。
6. **Effect Association（效果關聯）**：modifier 可直接附著於 Stroke/Object，也可透過明確 selector/reference scope 作用於物件集合、群組、Composition Scope 或輸出階段。效果關聯不改變物件所有權。
7. **Collections / Tags（集合／標籤）**：同一物件可同時出現在多個非排他集合，例如「人物 A」「五官」「待銳化」「草稿檢查」。這些是可查詢的引用／索引，不是第二份所有權，也不複製物件。

### 顯示排序不等於群組順序

不能只為每個 Group 指派一個 z-index，再把整個群組當成不可拆分的塊。這會無法表達人物 A 的手臂在人物 B 前面、但人物 A 的身體在人物 B 後面的交錯遮擋。Display Order 應允許跨群組排序；若 Group 設定為 isolated compositing，才將其子樹先合成成一個 compositing unit，再以該單位參與外層排序。這是明確的合成語意，不是群組的預設行為。

排序資料應避免依賴可能碰撞的浮點 z 值。可採穩定序列 token／可重排 order key，或以具確定性 tie-break 的有向先後關係表示；具體編碼留待 W4.19.0/1 決定。必須定義同一 composition context 的排序一致性、局部重排、跨 context 移動、複製貼上、undo/redo 與併發衝突規則。若使用者建立互相矛盾的先後約束，必須回報循環與衝突，不可任意猜測排序。

### Group 的語意邊界

Group 預設是邏輯組織與共同操作單位，不等同於 Layer，也不必然建立新的 raster buffer。Group 可選擇：

- **普通群組**：共同選取／變換；子物件仍參與外層 display order。
- **隔離合成群組（Isolated Composition Group）**：子物件先在獨立合成上下文中完成 opacity/blend/mask/effects，再以單一合成結果參與外層排序。
- **剪裁／遮罩群組**：明確宣告 clip/mask source 與作用對象；不以隱含父子順序猜測。

若同一物件需同時屬於多個語意分類，使用 Collection/Tag/Reference，不建立多重 ownership parent。若要跨群組共享一個物件，應引用同一 identity；若要複製出獨立版本，則明確建立新 identity 與 provenance。

### 傳統 Layer 的保留方式

Layer 不必立即從使用者介面消失。可將其重新定位為一種可選的 Composition Scope／工作視圖，例如「背景」「角色」「前景」；它可以提供整批顯示、鎖定、opacity、blend mode、mask、clip 與批次效果，但這些能力應建立在明確的 scope 與 composition semantics 上。使用者也可切換成物件樹、群組樹、集合清單或排序視圖。這讓熟悉傳統圖層的人仍可使用熟悉的操作方式，又不把底層文件結構限制在單一圖層樹。

### 4.6 效果作用範圍與合成順序

Modifier 可依作用階段與目標範圍區分：單筆幾何、單筆筆刷沉積、物件外觀、Group 子樹、Composition Scope 合成結果、Artboard 或最終輸出。Layer/Composition Scope 可以持有 opacity、blend mode、mask、clip 與 compositing policy，但它不是唯一可套用效果的單位。效果 selector 必須解析到明確 object identities 與 revision，並記錄作用時的 scope snapshot 或動態查詢語意。

相同名稱的效果若作用於不同階段，必須使用不同 typed operator 或明確 stage 欄位，避免「擴散」到底是筆刷沉積、向量邊緣還是整個合成結果模糊的歧義。modifier 版本與參數參與 cache identity；昂貴效果採 tile/region bounds、工作量預檢、可取消與 bounded cache。資源壓力下可降低預覽品質，但不可把低品質預覽當成正式文件資料或回寫 canonical geometry。

渲染順序必須 deterministic，且可由同一份 document revision + composition context 重現。排序、群組隔離合成與效果 scope 的快取必須分開版本化，避免只改顯示順序就錯誤重用舊合成結果。


### 4.7 可編輯性與像素觀測的雙向驗證

每個 render observation 記錄來源 document revision、RenderTarget、mapping generation、renderer version、asset/brush versions 與 modifier stack identity。AI 或使用者可比較：

1. 幾何預期（比例、錨點、尺寸、約束）。
2. 語意結構（物件種類、群組、合成範圍、遮罩、排序與關係）。
3. 實際 raster observation（像素邊界、覆蓋、顏色、模糊/銳化效果與局部差異）。

這可讓系統定位錯誤來源：幾何資料本身錯、modifier 語意/順序錯、renderer 投影錯，或只是視覺品質不符合意圖。單純像素相似度不足以證明幾何正確；單純物件清單也不足以證明視覺結果正確。


## 5. 使用體驗與工具設計

### 5.1 建立畫布

建立文件時先選比例與用途，而非先填像素：

- 正方形、橫向、直向、全景等常用比例；
- 自訂 n:m 或有理數；
- 可選多 artboard；
- 選擇基準錨點與網格顯示方式；
- 可選輸出預設，但輸出預設不得改變文件幾何。

### 5.2 編輯模式

同一個物件可有兩種互補操作：

1. **直接操作**：拖曳、拉伸、旋轉、節點編輯、對齊、吸附、約束。
2. **比例檢視／精確輸入**：顯示位置、尺寸、間距、角度、線寬、半徑的精確比值。

直接操作不應迫使用戶手算分數；系統在互動過程中更新精確比例，並提供可理解的比例讀值。使用者可以切換顯示為分數、簡化比值、百分比或小數，但 canonical value 保持精確。

### 5.3 中心與參考關係

中心線、對稱軸、等距、對齊、等比例縮放、相切、平行、垂直、等長等應是可命名的幾何約束，而非只靠像素吸附碰巧對齊。約束可選固定、軟性建議或可解除的關係；解算失敗必須可見，不能靜默扭曲其他物件。

### 5.4 導覽與多視圖

Zoom/pan 只改變 view transform，不改文件座標。可同時開啟多個檢視、不同 artboard、比例檢視與輸出預覽。多視圖共用同一份 canonical document revision，不得各自持有不同真相。

### 5.5 Mainspace 的系統整合

- 以獨立 App/Workbench 身份進入 WindowManager/Workspace。
- 輸入走 W4.13 正規化事件、FocusPolicy 與 Accessibility contract；不直接讀取裝置或繞過 OS input。
- 選取、命中測試與無障礙語意必須引用同一幾何 revision 和 mapping generation。
- 使用 Theme token，但 Theme 不得改寫作品幾何。
- 作品可以被 Graph Text、Conversation、AI 工具引用為具版本的文件／資產；AI 修改必須以可審核 ChangeSet 提議，不得直接覆寫使用者作品。
- Undo/Redo、版本分支、差異比較、來源追蹤與自動儲存均以文件 revision/transaction 管理。

### 5.6 系統 UI 與比例原生視覺資源閉環

比例原生繪圖系統不只供使用者繪畫，也應成為 Mainspace 系統 UI、圖示、裝飾、視覺狀態素材與應用程式外觀資源的原生製作／維護環境。但必須區分「UI 的行為結構」與「UI 的視覺外觀」：

- **行為與語意仍由程式／UI component 定義**：按鈕的啟用狀態、焦點、命中區、無障礙角色、鍵盤操作、資料綁定、動畫狀態與事件處理不能烘焙成圖片。
- **外觀由比例原生文件提供**：圖示、邊框、面板裝飾、背景圖樣、可伸縮框架、狀態插圖與複合視覺可作為具 identity/revision 的原生繪圖資產。UI component 在執行時引用這些資產，依 Theme token、狀態、尺寸與 RenderTarget 組合。
- **比例是資產的 canonical geometry**：同一資產可投影到不同視窗尺寸、顯示映射、縮放與輸出解析度；不得把某個 DPI／像素尺寸的點陣輸出當成唯一原稿。需要點陣照片或材質時，仍以版本化 raster asset 引用。

採用「程式建立最小可用核心 → 繪圖系統接管視覺資產 → 以繪圖資產構成 UI → UI 回饋至繪圖系統繼續編輯」的閉環：

1. **Bootstrap（程式建置）**：第一版比例文件模型、幾何核心、renderer、最小編輯器與基本 UI 必須由程式實作，使用簡單且可驗證的 primitive 資源；不得讓繪圖系統啟動時依賴尚未存在的自身。
2. **Code-generated seed assets（程式種子資產）**：程式可精確生成格線、圖示初稿、控制框架、預設圖形、測試圖與大量重複素材；生成結果應轉成標準比例原生文件／資產，而不是只能存在於程式碼中的一次性繪圖。
3. **Native visual authoring（繪圖系統精修）**：設計者或 AI 在繪圖系統中檢視、調整、分組、改比例、建立 variants，保留來源與 ChangeSet。程式生成的初稿與人工繪製資產使用同一文件模型。
4. **UI composition（應用至 UI）**：UI component 以穩定資產 ID／版本或明確資產 selector 引用外觀資產；將語意元件、layout、互動狀態與比例視覺分開組合。不同狀態可引用不同 variant，或由 component 動態疊加狀態標記。
5. **Round-trip maintenance（回流維護）**：從 UI 預覽可追溯到原生資產並開啟編輯；修改先產生新 revision／ChangeSet，經驗證與核准後更新資產引用。舊版本仍可重現，不能因設計師修改而讓已發佈 UI 無聲漂移。

這個閉環要有兩條可並行的資產路徑：

- **Code → native asset → drawing editor → UI**：適合精確、規則、可大量生成的素材，之後由人或 AI 精修。
- **Drawing editor → native asset → UI → drawing editor**：適合視覺探索、手繪與反覆設計；同一資產始終可回到原生文件編輯。

系統啟動／救援 UI 必須保留不依賴完整繪圖編輯器的最小 fallback（例如程式定義的基本形狀與文字）；繪圖資產載入失敗、版本不相容或 renderer 尚未啟動時，仍能操作、診斷與修復。UI 外觀資產不得承載安全政策、權限或互動邏輯。

驗收至少包括：資產 identity/version 可追溯；程式生成與人工編輯 round-trip 不丟失語意；同一資產跨 RenderTarget 比例一致；UI 行為／無障礙語意不依賴 raster；資產載入失敗有 fallback；編輯後的 ChangeSet 可預覽、比較、核准、回滾；已發佈 UI 可固定 asset revision，避免未核准修改改變執行中介面。

## 6. Rendering：只在需要時換算

核心 pipeline：

1. 讀取不可變或一致 revision 的比例原生文件。
2. 取得目標 DisplayMapping/RenderTarget 的尺寸、scale、safe area、color profile 等版本化資訊。
3. 建立暫時 render transform，解析比例與幾何約束。
4. 產生向量繪製命令或 raster output。
5. 以 tile/cache/preview 等衍生資料支援互動；快取 key 必須綁定 document revision、render target、mapping generation、資產版本與 renderer version。
6. 輸出完成後丟棄或保留可重建快取；不得把 output pixel coordinates 寫回 canonical document。

不同目標可同時產生不同解析度輸出，但都從同一份比例文件投影。輸出尺寸、DPI、像素寬高只屬於 RenderTarget/ExportProfile。

## 7. 文件格式與保存

建議採版本化、可讀、可驗證的 Graph-friendly document model：

- Manifest：文件 identity、schema、revision、artboard、比例、單位慣例；
- Object graph：物件 identity、型別、幾何、錨點、約束、樣式、唯一 ownership；另存 group membership、display order、visibility、effect associations 與 collection references；
- Asset references：CAS/content hash、來源、授權、媒體型別；
- ChangeSet：原子新增／修改／刪除／重排；
- Provenance：作者、工具、來源、時間、生成或匯入方式；
- Derived data：預覽、縮圖、raster cache（可丟棄且可重建）。

保存原生比例與有理數，不保存「當前螢幕上的像素座標」作為文件主資料。匯出 PNG/JPEG/PDF/SVG 等時，明確選擇 render target 與輸出設定；若格式自身有向量能力，保留能無損映射的向量語意，否則按要求 rasterize。

### 7.1 雙軌保存：傳統交換格式與原生資源包

繪圖系統除了傳統單一文件／交換格式（例如 SVG、PDF、PNG、JPEG 等）外，必須提供**原生資源包（Native Resource Package）**作為正式保存／交付形式。資源包用於把一個完整的設計單位封裝起來，例如一套 System UI、Theme、圖示集、元件外觀、狀態 variants、字體與其必要依賴；使用者不應為了保存或安裝一套 UI 而被迫手動管理大量互相分離的圖片檔。

資源包是邏輯上的單一資源入口與交付單位，不代表內部所有資料都必須物理合併成單一 blob，也不取消內部資產的獨立 identity。其最低結構應包括：

- **Package Manifest**：package identity、package version、schema version、名稱／用途／作者／授權、相容性範圍、入口點、預設 variants、依賴與衝突宣告。
- **Resource/Asset Index**：包內繪圖文件、向量／點陣素材、字體、Theme tokens、元件外觀、狀態 variants 等的穩定 ID、revision、content hash、媒體型別與語意標籤。
- **Dependency Graph**：包內引用與外部依賴的明確版本／hash 約束；可選資源與必要資源需區分，避免載入一個圖示就意外啟動整個不相關子系統。
- **Entry/Composition**：例如 System UI package 可提供 Theme entry、System Shell component set、Icon set 等具名入口；系統選用的是包／入口／版本，而不是一長串手工路徑。
- **Provenance & Integrity**：來源、授權、簽章或信任狀態、雜湊驗證、建立工具版本與發布紀錄。

Mainspace 系統與應用必須能**直接引用及載入資源包**，例如透過穩定的 PackageRef（package identity + pinned version/hash + entry selector）取得指定入口，再由包內索引解析所需資產。API 不應要求呼叫者先把包解開成一堆普通路徑，再逐一傳入圖片檔。包內資產仍能單獨被編輯、重用、追蹤與快取；包版本固定後，其解析結果必須可重現。

### 7.3 資源包版本、設計版本與可調參數

**版本號描述一套可辨識的設計方案及其系統相容性，不描述每一次視覺微調。** 不應因為改了一個顏色、圓角、線寬、圖示尺寸或透明度，就複製並發布一個新的整包版本。這些屬於資源包內可調參數、Theme tokens、使用者偏好或單一資產修訂。

建議把以下層次分開：

1. **Package Design Version（資源包設計版本）**：代表一套完整的美術設計語言、物件組合、版面／元件規則與預設配置。當整體設計方向、主要視覺語言或資源組織發生有意義的改版時才升版。
2. **System Compatibility Range（系統相容範圍）**：描述可搭配的 Mainspace UI component/schema、Theme token schema、renderer/asset feature 等版本。系統介面或資產契約改變時，應明確更新相容性資訊；不必把每次 OS patch 都當作美術設計大版本。
3. **Package Release / Build Revision（發布修訂）**：用於修正封裝、manifest、依賴、授權資料、資產錯誤或相容性宣告等發布層變更。具體採 SemVer、release channel 或其他編碼，待版本政策工作包決定；不得把數字規則誤解成所有像素級修改都要發版。
4. **Asset Revision（單一資產修訂）**：某個圖示、面板、按鈕外觀或向量文件被重新繪製時，該資產 identity 保持穩定、revision/hash 更新，並記錄 ChangeSet、來源與差異。只有當此變更構成整套設計方案的正式更新，或影響相容性／依賴契約時，才需要連動發布新 package version。
5. **Parameters / User Overrides（參數與使用者覆寫）**：顏色、強調色、尺寸、間距、圓角、線寬、透明度、陰影、模糊、字級、圖示比例、面板高度等，若屬可安全調整的設計自由度，應以有型別、有範圍、有單位／比例基準的參數表示。使用者覆寫獨立保存，不修改原始資源包，也不產生新的 package version。

參數不能只是任意字串或無限制數值。每個參數需定義 stable key、型別、預設值、合法範圍／枚舉、單位或 ratio basis、適用的元件／資產／狀態、相依條件、是否可被使用者覆寫，以及不支援時的 fallback。參數組合必須經過可讀性、對比度、最小命中區、無障礙與版面溢位驗證；不得因為使用者把顏色調成背景同色或把控制項縮到不可操作，而讓系統 UI 失效。AI 可提出參數調整 ChangeSet，但不能越過核准與驗證。

### 7.4 一個資源包涵蓋整套桌面外觀與多個入口

一個資源包可以通包提供一套完整桌面／System UI 體驗，而不是限定為單一圖片、單一 UI 元件或單一 Theme selector。其內可同時包含多個具名子集與入口，例如：

- Desktop Shell：桌面面板、開始選單、工作區總覽、通知與 shell surface 外觀；
- Application Controls：視窗內按鈕、選單、輸入框、清單等應用程式控制項外觀；
- Window Decoration：標題列、視窗邊框與控制按鈕；
- Icon Set：系統、應用程式、資料夾與狀態圖示；
- Pointer Set：滑鼠／觸控指標；
- Typography：字體引用、字級階層與排版 tokens；
- Backgrounds / Surface Materials：桌布、背景、面板材質與裝飾；
- Component States：normal、hover、pressed、focused、disabled、selected、warning 等視覺狀態；
- Theme Parameters：色彩角色、尺寸、間距、圓角、陰影、透明度、縮放與密度等參數；
- Presets / Profiles：例如 Light、Dark、High Contrast、Compact、Touch-friendly 等經驗證的整套參數組合。

因此使用者可在「系統設定 → 佈景主題」選擇一個資源包，套用其預設完整外觀；也可以進入細項，只替換 Icons、Pointer、Desktop Shell 或 Application Controls，或修改參數。整包是完整的供應與版本邊界，不代表所有子項目必須鎖死為不可拆換。每個入口要宣告是否 required、optional、independently selectable、可否被其他包覆寫，以及缺失時採何種 fallback。

**Linux Mint Cinnamon 作為參考案例時需精確理解其邊界：** Themes 設定將 Applications（舊稱 Controls）、Icons、Mouse Pointer、Desktop 等部分分開選擇；其中 Desktop 是 Cinnamon shell 的面板、選單等外觀，不等同於所有桌面設定或桌布。現有主題來源也不保證每個套件都包含全部組件，有些只提供 Desktop theme。Mainspace 可以在一個 Native Resource Package 中把這些原本分開的主題組件、字體、桌布與狀態資產整合成一套完整方案，同時保留各入口獨立選用的能力。這是 Mainspace 的整合能力，不應誤稱 Linux Mint 現有每個 Desktop theme 本身就已包含全部資產。

資源包套用應有兩種層次：
- **Apply Package Profile**：套用包所宣告且通過驗證的完整預設組合，並記錄 package identity/version/hash、profile identity 與參數快照。
- **Customize Components**：在不修改來源包的前提下，建立使用者層 override／組合設定；每個覆寫都指向原始 package/asset revision，並可 reset、compare、export、rollback。

同一個 package 可以提供多個 profile；profile 是參數與入口選擇的具名組合，不是另一份複製的資產包。不同資源包亦可在使用者明確選擇時混搭組件，但必須顯示依賴、衝突、缺少資產與 fallback，不得暗中拼出不可重現的組合。

### 7.3 雙階段資源啟動：Traditional Bootstrap → Native Resource Package

System UI 的資源載入採雙階段路徑，避免繪圖系統或資源包管理器依賴自己尚未啟動的資產形成循環依賴。

**Stage 0 — Hardware / Firmware / Bootloader / Early OS（Traditional Bootstrap）**
- 韌體、Bootloader、核心與早期使用者空間，只使用可由傳統檔案／目錄路徑或編譯期內建 primitive 取得的必要資源。
- 顯示初始化、早期診斷、解鎖／修復所需的最小 UI，不得依賴 Native Resource Package resolver、完整 Theme service 或繪圖編輯器。
- 傳統資源與程式定義的 primitive 必須能獨立完成最小可操作、可診斷的啟動介面。

**Stage 1 — Software Service Bring-up（Package Runtime Ready）**
- 核心服務、儲存、檔案系統、資源索引與必要的渲染／字體／主題基礎服務就緒後，才啟動 Native Resource Package resolver。
- Resolver 載入 package manifest/index，驗證 package identity、pinned version/hash、schema、System Compatibility Range、dependency graph、entry selectors、資產完整性與信任／授權政策。
- 解析 profile 與 Theme Parameters，預先載入必要的 critical assets；非必要資產可 lazy-load，但不得讓首屏或基本操作依賴未驗證資產。

**Stage 2 — Candidate UI Package Preparation**
- 從明確設定的 PackageRef 取得 System UI resource package，建立完整 candidate resource view。
- 驗證必需 entry、字體與圖示 fallback、元件 state variants、參數範圍、對比／可讀性、最小命中區與版面邊界。
- Candidate 必須在背景準備，不可覆寫目前正在使用的 Bootstrap UI 或部分替換已發布資源。

**Stage 3 — Post-Boot Atomic Resource Switch**
- 僅在 resolver、renderer、required assets 與 candidate profile 全部就緒後，於明確 reload/transaction boundary 原子切換 System UI 的 visual resource provider。
- 切換只改變視覺資源解析來源；視窗管理、焦點、輸入、無障礙語意、命中區域、權限與元件行為仍由程式及其 canonical owners 控制，不得把互動語意烘焙進單張圖片。
- 記錄實際生效 PackageRef、package version/hash、profile、resolved parameter snapshot 與 fallback 狀態，確保可診斷及可重現。

**Stage 4 — Runtime Fallback / Recovery**
- 傳統路徑與程式定義 primitive 持續保留為 bootstrap、recovery、safe mode、package corruption、resolver failure 與相容性失敗時的可用路徑，不因正常 UI 已切換至資源包而卸載到無法救援。
- 驗證或切換失敗時，保留上一個有效 PackageRef/Profile；若無有效版本，原子回退至 Traditional Bootstrap UI。不得停留在新舊資產混合的半切換狀態。
- Package service 不可成為啟動自身所需的循環依賴；修復 UI 不得要求完整繪圖系統已正常運作。

**載入路徑摘要：** Hardware/Firmware Boot → Traditional Bootstrap UI → Core Software Services → Package Resolver/Validation → Candidate System UI Package → Atomic Post-Boot Switch → Package-backed normal UI；Traditional Bootstrap path remains available for recovery and rollback.

### 7.2 傳統路徑與 PackageRef 的分工

兩套資源入口並存，但不是兩套互相競爭的權威：

- **Traditional Path（傳統路徑）**：保留檔案／目錄與既有路徑解析，服務開機 bootstrap、救援／安全模式、舊資源相容、外部匯入匯出與最小 fallback。它確保資源包服務或新 resolver 尚未可用時，系統仍能啟動、診斷及修復。傳統路徑不得被突然移除，也不得因新包格式未成熟而阻斷系統啟動。
- **Package Path（原生包路徑）**：新功能與正式系統 UI／Theme／資產集合優先採 PackageRef，解決零散路徑、重複檔案、版本漂移、依賴不透明與安裝／更新繁瑣問題。系統可以把整個資源包作為一級資源調用。
- **Deterministic Resolution（確定性解析）**：呼叫端明確指定 PackageRef 時，resolver 必須依固定 package version/hash 與 entry selector 解析，不得靜默退回同名但不同版本的路徑資源。僅在明確宣告的 legacy/fallback policy 下，才可依傳統路徑查找；解析結果需揭露實際來源與 fallback 原因，避免隱性 shadowing。
- **No forced extraction（不強迫解包）**：資源包可由系統直接讀取；實作可以按需讀取、快取或在受控暫存區展開，但物理解包不是呼叫者的前置責任，也不改變 PackageRef 的穩定身份。
- **Atomic publication（原子發布）**：新包先完成 manifest/schema/依賴/hash/授權/信任驗證，再以原子方式發布新版本；更新不得讓正在使用的 UI 遇到半套資源。運行中的 UI 固定 PackageRef 版本，切換版本需明確 transaction／reload boundary，並保留 rollback。
- **Safe fallback（安全降級）**：資源包缺失、損毀、不相容或 resolver 不可用時，系統 UI 回退至程式定義的最小傳統路徑資源；不得將包內未驗證資產當成 OS trust marker、權限狀態或安全政策的權威。

本計畫不預先指定檔案副檔名、壓縮演算法、單檔容器布局或實體儲存位置。這些須在 W4.19.0／W4.19.7 與 W4.17 Asset Pipeline、W4.9 Graph/CAS/Registry 及 Storage Fabric 的既有契約完成格式／生命週期／授權盤點後再定；避免另造一套與 Graph/CAS、Registry、CAS lease／GC 或既有 Theme Pack 概念互相衝突的平行資源資料庫。

## 8. 驗證與品質門檻

### 8.1 幾何正確性

- 有理數約分、序列化 round-trip、負值、零值與上限。
- 不同畫布比例下位置／尺寸／錨點保持預期關係。
- 正圓、等長、角度、平行／垂直等約束在不同 RenderTarget 不漂移。
- 超出 artboard 的物件、裁切、旋轉、群組巢狀 transform。
- zoom/pan 不改 canonical geometry。
- 同一文件輸出到不同解析度後，反向讀取文件仍得到相同 canonical geometry。

### 8.2 交易與失敗

- 多物件變更原子提交；失敗不留半套圖形。
- Undo/Redo、撤銷分支、重播、衝突、revision mismatch。
- 資產缺失、字體缺失、renderer 版本變更、cache stale。
- 超大分子分母、極深群組、超多節點、超大畫布比例與惡意文件 fail closed。
- ownership 唯一性、群組循環拒絕、多集合引用、跨群組顯示排序、排序衝突與 isolated compositing 邊界。
- 群組重排不應意外改變子物件 identity；display order 變更不應改變 ownership；隱藏不等於刪除。
- 自動儲存中斷、匯出失敗、取消與重試。

### 8.3 易用性

- 不熟悉比例的使用者仍能直接畫圖。
- 精確比例輸入可被專家使用，普通使用者不必理解內部格式。
- 位置與尺寸的基準可讀、可檢查、可修改。
- 選取、對齊、吸附、約束衝突與超界狀態有清楚視覺回饋。
- 無障礙鍵盤操作、語意樹、放大、對比、局部化及觸控目標符合 OS 規範。

## 9. 分階段工作包（W4.19）

以下是此專項的內部順序，不另立全域 NEXT：

| Slice | 內容 | 放行條件 |
|---|---|---|
| W4.19.0 | 靜態需求／座標語意／數學模型／邊界審查 | 定義 aspect、coordinate basis、metric、anchor、rational limits；列出歧義與反例 |
| W4.19.1 | 比例原生文件 schema 與 immutable geometry contracts | round-trip、schema evolution、bounds、identity、精確有理數測試 |
| W4.19.2 | 2D primitive、StrokeObject 與 constraint geometry model | point/line/path/rect/triangle/polygon/circle/ellipse/group/stroke；無像素 canonical state；每筆有 identity/revision/geometry/style/provenance；ownership 與 display order 分離 |
| W4.19.3 | RenderTarget mapping 與 CPU vector raster bridge | 只在輸出時換算；多 aspect/多解析度一致性；沿用 W4.8/W4.9，不改 compositor |
| W4.19.4 | 編輯器互動與比例 inspector | 直接拖畫 + 精確比例輸入；物件/筆劃選取編輯；undo/redo；mapping generation 一致 |
| W4.19.5 | Object-centric Group/Composition Scope/Asset/Text/Brush/Modifier | per-stroke/per-group/per-composition-scope modifier；獨立 visibility、display order、collections 與 isolated compositing；擴散/鋒銳 typed operators；資產版本與授權 |
| W4.19.6 | AI semantic introspection and visual verification | object/group/ownership/order/effect relationship queries + revision-bound raster observations；AI ChangeSet proposal、結構/渲染雙重驗證 |
| W4.19.7 | Native document persistence、ChangeSet、history/provenance、Native Resource Package | 原子保存、衝突、回復、版本差異、AI review、完整 stroke/modifier provenance、Package Manifest/Index/Dependency Graph、PackageRef、原子發布與回滾 |
| W4.19.8 | Import/Export 與相容性驗證 | SVG/PDF/PNG 等映射、精度揭露、round-trip 與 raster fallback |
| W4.19.9 | Mainspace App/Window/Input/Accessibility 整合 | OS owners 正規整合；不直連硬體；多顯示映射與無障礙驗收 |
| W4.19.9a | System UI 比例視覺資產管線與 round-trip 整合 | 程式 bootstrap/fallback、PackageRef 直接調用完整 UI resource package、原生資產引用、UI 語意與外觀分離、revision pinning、編輯回流與核准驗證 |
| W4.19.10 | 最終整合與成熟度審查 | 端到端矩陣、效能／記憶體／安全界線、已知限制與版本化文件 |

## 10. 明確不做的事

- 不把一般小畫家 UI、固定像素畫布和 bitmap brush engine 當成核心設計。
- 不將螢幕解析度、DPI 或視窗大小寫回作品座標。
- 不以浮點像素作為唯一 canonical geometry。
- 不承諾任意匯入點陣圖片可無損向量化。
- 不讓 Theme、DisplayMapping、WindowManager、Input、Renderer 互相越權修改文件幾何。
- 不在此計畫中實作真實 GPU、DRM/KMS、顯示器或觸控硬體。
- 不把 W4.19 提升為目前 NEXT；所有排序以主計畫為準。

## 11. 尚待 W4.19.0 決策的問題

1. 使用者輸入的 2/3 預設以畫布全寬、半寬還是錨點距離為基準？本計畫建議 UI 以「中心偏移／半軸」呈現，但 schema 必須明確標示。
2. 圓形幾何度量如何跨不同畫布 aspect ratio 保持正圓？必須以 metric contract 解決，不可由畫布 normalized X/Y 猜測。
3. 線寬、筆刷尺寸、文字大小應預設相對短邊、長邊、面積等效尺度，還是提供多種 basis？
4. 畫布是否支援多 artboard、非矩形邊界、出血區與安全區？
5. 手繪路徑的壓力／速度資料保留多少原始訊號，簡化後如何追溯？
6. 原生文件／資源包格式如何在可讀性、Graph identity、CAS 資產與緊湊儲存間取得平衡？PackageRef 的 schema、manifest canonicalization、簽章／信任模型、依賴鎖定、lazy loading、原子發布與 rollback 如何對齊既有 Graph/CAS/Registry／Theme Pack？實體容器與副檔名待盤點後決定。
10. Display Order 採穩定 order token、fractional indexing 還是先後約束圖？如何處理大量重排、併發插入、衝突與 deterministic tie-break？
11. 哪些 Group 需要 isolated compositing？opacity/blend/mask/clip 的預設語意如何避免與普通邏輯群組混淆？
12. Collections/Tags 是靜態引用清單還是可版本化查詢？刪除、複製、跨文件引用與 AI selector 如何保持安全？
7. 擴散、柔化、鋒銳等效果需分成哪些 brush-deposition、vector-geometry 與 post-raster typed operators？其預設單位、順序、邊界處理與資源上限為何？
8. AI 可讀取哪些文件語意與渲染觀測？如何限制敏感筆跡/輸入 provenance、外部素材與使用者內容進入 AI context，並確保觀測綁定 exact document/render revision？
9. AI 的 ChangeSet 需要哪些驗證等級（幾何約束、視覺差異、資產授權、使用者確認）？哪些操作可自動建議、哪些必須明確核准？

**設計結論：** Mainspace 繪圖應以比例原生幾何文件與可編輯物件圖為中心；畫布比例是文件框架，圖形/筆劃比例是 canonical geometry，像素是 render target 的衍生觀測。每筆可獨立編輯、效果可分層且非破壞性，AI 同時檢視結構/幾何與對應 revision 的渲染觀測，再以可審核 ChangeSet 修改。這些真相必須在 schema、API、UI、儲存與渲染 pipeline 中嚴格分離。

