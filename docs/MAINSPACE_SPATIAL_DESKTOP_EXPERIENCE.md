# Mainspace Spatial Desktop — 空間式桌面與工作空間體驗

**狀態：** SPECIFIED（概念與互動語意）；W4.10a-A1/B/C/D/E/F/G/H/I 個別語意／責任／驗收契約 ACCEPTED；整合 semantic/specification gate ACCEPTED；唯一 NEXT W4.11-A；Spatial Start/Timeline/Composer/IME runtime 尚未實作
**版本：** 0.6
**來源：** 使用者提供的兩張手繪示意圖：① 對話紀錄的縱向時間序列、淡出邊界與獨立輸入區；② 開始列的 X 字符雙斜筆劃應用導覽、指標命中四個分支選擇整軸景深、滾輪沿作用軸瀏覽與獨立系統匣；後續補充的 Start Folder 主容器與並行頁籤，以及 Folder → Conversation 的拖放交接路徑。生成概念圖只作視覺討論參考。
**所屬：** Mainspace Presentation System（OS 一級子系統）

> 本文件描述可實作的 OS 桌面體驗，不是某張桌布或單一 App 的 UI。生成概念圖不得直接當成正式桌面、背景圖、圖示、資產或實際版面規格。

## 1. 設計命題

**桌面是可持續存在的工作空間，不是視窗容器；應用是空間中的工作節點，系統控制是穩定且不可被應用取代的 OS 層。**

草圖最值得保留的不是底部那條線，而是以下關係：

- 大面積留白與背景場景，讓工作空間具有安定、低干擾的基底。
- 對話紀錄與輸入是可持續的互動入口，不必被綁定在某一個應用視窗內。
- 次要資訊可降低視覺權重，但不可因透明度降低而失去可讀性、焦點或可操作性。
- 應用可最小化、停靠、收納或重新召喚；它們不是桌面的主人。
- 開始入口與系統狀態屬於 OS shell，不得被一般應用覆蓋或偽裝。

這是一種「空間 + 語意層 + 工作節點」模型，不是把傳統工作列改成透明，也不是取消所有視窗。使用者後續草圖進一步明確指出：對話本身有縱向時間軸與邊界淡出；開始／應用導覽則由 X 字符的兩筆斜向筆劃構成兩條軸。滑鼠指標命中任一軸的上／下分支時，整條軸浮起、另一軸下沉；交叉中心與軸外是同深度中性狀態，滾輪沿目前命中的軸瀏覽。這兩者是不同的導航模型，不應被合併成一般 Dock 或單純的垂直捲動清單。

## 2. 核心體驗模型

### 2.1 三個互相獨立的維度

1. **空間（Where）**：目前工作區、場景、背景、區域錨點與可用工作面。
2. **注意力（What matters now）**：焦點、上下文、通知、對話、次要資訊的顯著度。
3. **工作（What is running）**：應用節點、文件、工具、服務與其生命週期。

切換工作區不等於終止應用；淡化資訊不等於降低程序優先權；最小化應用也不等於釋放其所有狀態。

### 2.2 畫面區域與層級

| 層 | 組件 | 作用 | 權限與生命週期 |
|---|---|---|---|
| L0 | Workspace Canvas | 背景、工作區識別、低干擾環境與空間錨點 | OS shell 持有；應用不得清除 |
| L1 | Persistent System Rail | 開始／工作區入口、時間、連線、電源、系統狀態與恢復入口 | OS-owned，固定可預期；可依裝置形態改變邊緣位置 |
| L2 | Context Dock | 目前選取物、下一步建議、搜尋／命令入口、上下文操作 | OS shell 提供框架；內容可由有權限的服務供應 |
| L3 | Conversation & History Surface | 對話紀錄、輸入、任務歷程、通知與可回溯事件 | 可收合／展開；歷史與輸入為不同子組件 |
| L4 | Application Surfaces | 視窗、卡片、工具、文件、媒體與互動內容 | 應用擁有內容；OS 擁有幾何、焦點、層級、資源與生命週期政策 |
| L5 | System Overlay | 權限確認、緊急狀態、系統設定、故障與恢復 UI | OS-owned，最高呈現權限；不可由應用仿冒 |

這些是語意層，不要求所有畫面都固定使用底部列。桌機、平板、觸控、超寬螢幕與小視窗可選擇側邊、底部、浮動或自動收納配置，但 OS 系統狀態和恢復入口必須有穩定位置與可預期召回方式。

#### 2.2.1 Composition contract audit disposition（2026-12-06）

本規格的語意組成基線已完成第一輪靜態稽核，但**不是完整幾何／座標規格，也不是 runtime 實作**。以下不變式可作為後續工作基線：

- L0–L5 是語意責任分區，不代表固定像素位置或固定 Z-order。
- OS-owned SystemRail/SystemOverlay 不可由 App 覆蓋、仿冒或清除；App 擁有內容，OS 擁有表面幾何、焦點、層級、資源與 lifecycle policy。
- 空間、注意力與工作生命週期正交；淡化／焦點／最小化不能改變權限、信任或程序優先權。
- X 導覽是兩條斜向軸、四個分支 hit regions；整軸切換景深，交叉中心／軸外中性，景深不是第三導航軸。
- Start Folder 是 X 中心附近、朝對話方向延伸的內容容器；FolderBody 與 FolderParallelTab 是同一 folder component 的主體／平行識別結構。
- Folder → Conversation drop 只加入待提交附件；來源不變，明確提交／授權前不得交給 AI/service。
- History、Folder viewport、Spatial Start 的輸入路由不可互相誤攔截；空間位置不是唯一導航方式。

以下仍為 `OPEN`，不得由原型圖或實作者自行猜定：SystemRail 與 SystemTray 的包含／鄰接關係、通知入口與通知歷史的責任分工、裝置無關 logical coordinate 與 responsive mapping、X 軸幾何／軌道拓撲、元件唯一 owner/lifecycle/schema、focus arbitration 與 IME/input contract。

本段記錄最初 A0/A1 邊界稽核時的歷史狀態：當時 W4.10a-A 為 PARTIAL。其後 A1–I 與整合 semantic gate 已 ACCEPTED；W4.11-A 僅放行 WindowManager/Workspace canonical contract/design，runtime 仍需 G1/G2 與獨立 scope review。逐項歷史證據見 `records/W4_10A_A_SPATIAL_COMPOSITION_CONTRACT_AUDIT_2026-12-06.md`。

### 2.2.2 System surfaces and coordinate ownership（W4.10a-A1）

- SystemRail 是常駐 OS-owned system navigation/status surface；SystemTray 是獨立 OS-owned interaction surface，由 Rail 入口召回，具有獨立 surface identity、focus lifecycle 與內容模型。兩者由 OS Shell 共同管理，但不是同一 surface，也不是 App 平面的一部分。
- NotificationService 擁有 canonical notification records/state；SystemRail 顯示摘要／召回入口，SystemTray 顯示目前有效且可操作通知，ConversationHistory 顯示可回溯歷史投影。三者不可建立互相獨立的通知真相。
- Spatial composition 使用 DisplayLogicalSpace、WorkspaceLogicalSpace、ComponentLocalSpace 與 `logical_unit (lu)`；不直接以 physical pixel 作為跨元件權威座標。DisplayMapping、safe insets 與 transform 必須明確且版本化；render/hit-test/semantic bounds 使用同一 mapping generation。
- Responsive composition 依可用 logical extent、input modality、safe insets、文字放大與 accessibility settings 決定 expanded/compact/constrained 語意 profile；profile 轉換保留 focus、scroll、draft 與 pending attachments。
- OS Shell 擁有 WorkspaceCanvas/SystemRail/SystemTray/ContextDock/Composer surface composition；NotificationService 擁有通知資料；PresentationSupervisor 擁有呈現連續性與 LKG，不因此成為全部 Shell state 或全域 input focus 的 owner。完整 owner matrix 與 OPEN 數值項目見 `docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md`。

本節凍結語意／責任，不凍結數值 breakpoint、最終像素幾何、multi-display spanning policy、focus state machine、IME 或 runtime。

### 2.3.1 State & Focus contract（W4.10a-B）

- Workspace mode（ambient/focus/context/history/overview）、OS overlay、keyboard focus、pointer hover/capture、accessibility cursor、visual attention 與 App lifecycle 是正交狀態，不可混成單一 enum。`system_recovery` 是 OS critical overlay/policy state。
- 全系統只有一個 active keyboard focus owner。Hover、X 軸景深、透明度與視覺顯著度不會自動取得或竊取 keyboard focus。
- 使用者明確開啟 SystemTray 時，Tray 取得自身 interaction focus；關閉時恢復有效的前一 focus target，否則回 OS safe focus anchor。Blocking OS recovery 可依 policy preempt；非阻斷通知不得無故中斷文字輸入。
- Focus restoration 使用 identity/generation-scoped token，並非 capability；target 失效時 fail closed 到 OS safe anchor。
- App stall/crash 不得清除 Shell、SystemRail、Recovery 或其他 App 狀態；PresentationSupervisor 保持 LKG/continuity，但不因此成為全域 focus owner。
- 精確鍵位、IME composition、Enter/Shift+Enter、gesture precedence、數值 timeout 與 focus runtime 留待 C/D/E/H/I/W4.12/W4.13。

Spatial Start / Application Navigator 的正式語意契約：`docs/SPATIAL_START_NAVIGATOR_CONTRACT.md`；H 的 Conversation Timeline 契約：`docs/SPATIAL_CONVERSATION_TIMELINE_CONTRACT.md`。

正式契約與驗收：`docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md`、`records/W4_10A_B_STATE_AND_FOCUS_CONTRACT_2026-12-06.md`。本節是語意規格，不代表已存在 focus/input runtime。

## 2.3 主要互動狀態

- **Ambient / Home**：以工作區為主，應用表面退場；保留系統狀態與快速召喚入口。
- **Focus**：一個主要工作表面取得視覺焦點；其他表面降低顯著度但仍可被辨識與切換。
- **Context**：選取物件／文字／節點後，Context Dock 顯示對應操作；不得自行取得未授權資料。
- **History**：展開對話、通知、任務與操作歷程；紀錄檢視與輸入編輯分離。
- **Overview**：顯示工作區與執行中應用節點，允許移動、分組、切換和召回。
- **System / Recovery**：OS 狀態、權限或故障 UI；不依賴普通 App 或 AI 程序存活。

狀態切換必須可由鍵盤、指標、觸控與輔助技術完成；動畫不是唯一狀態訊號。

## 3. 組件拆分與責任

### 3.1 WorkspaceCanvas
顯示工作區背景、語意錨點、場景層與低干擾環境；不直接持有 App 內容，不負責系統狀態列或程序管理。靜態背景優先，動態背景是可降級的低優先級內容。背景失效時使用 OS 內建中性 fallback，不清空桌面。

### 3.2 SystemRail
開始／工作區切換、系統狀態、通知入口、快速設定、電源與恢復入口。由 PresentationSupervisor / OS shell 持有。任何 App 不得覆蓋、攔截或仿冒可信系統狀態；敏感動作必須由 OS-owned surface 呈現。資源壓力下優先保留可讀文字、狀態與恢復操作。

### 3.3 ContextDock
依選取物件與當前工作狀態提供操作，不是一個永久塞滿快捷鍵的工具列。每個 action 都需要來源、權限、適用對象、失效條件與可撤銷性描述。無上下文時顯示中性搜尋／命令入口，不憑空推斷或自動執行高影響操作。

### 3.3.1 Conversational System Help entry（W4.10b requirement seed）

Conversation 不只可用來操作 AI，也可作為 Mainspace 的自然語言說明入口。使用者可直接詢問「這個功能怎麼用／為什麼不可用／有哪些限制」，assistant 依問題按需檢索 canonical system documentation，再依 Ordinary User、Expert 或 Engineer 的資訊深度解釋，並附文件版本、精確章節與成熟度。這是文件檢索／說明能力，不是把整套說明書寫進 system prompt，也不是新增第三條 Spatial Start 軸。

System prompt 負責檢索規則、引用格式、成熟度辨識與禁止猜測；文件服務按需提供相關段落。此入口不得因使用者詢問系統功能而自動讀取個人檔案、附件、診斷資料、host telemetry 或整段歷史，也不授予 AI context consent。無權限、無來源、版本不符或檢索失敗時必須明確告知，不可把 SPECIFIED 說成已實作。三層說明深度與 User Guide／Expert Operations Guide／Engineering Manual 的完整契約歸 W4.10b；目前僅為需求種子，無 retrieval runtime。

### 3.4 ConversationSurface
拆為 ConversationHistory（只讀／可搜尋的事件與對話紀錄）、ConversationComposer（輸入、草稿、附件與送出控制）、ConversationSessionAdapter（連接 AI 或其他服務；不是桌面本身）。歷史與輸入不能只用一個透明度容器混在一起；需要清楚的焦點、捲動、保留與隱私政策。

#### 3.4.1 Conversation Timeline / Fade Boundary（由使用者草圖新增）
- ConversationHistory 是沿單一縱向時間方向排列的訊息序列；時間順序不可因視覺重排而混淆。
- 左側時間標記軌（Timeline Rail）可使用連續線段、斷點、短節點與狀態符號，表達訊息群組、時間間隔或事件狀態；每種符號必須有語意，不可只作裝飾。
- 歷史內容接近可視區邊界時，可依捲動方向逐步淡出／淡入，形成連續的內容進出感。淡出是 viewport presentation effect，不可刪除歷史資料、改變訊息順序或使仍在操作的內容突然失焦。
- Fade Boundary 必須有可設定的距離／曲線／最小對比；鍵盤焦點、螢幕閱讀器目前項目、選取文字與正在編輯內容不得被 alpha 隱藏。Reduced Transparency 時改用裁切、遮罩或明確分隔線。
- 使用者與 AI 的訊息可有不同的作者識別（例如名稱／小型識別符號），但不可只靠顏色辨別。AI 標記可作為訊息群組起點或視覺錨點；具體圖形仍待 Theme/Art token 化。
- ConversationComposer 是固定或可召回的獨立輸入區，不隨歷史訊息一起捲走。輸入區的送出、換行、快捷鍵與 IME 行為需另訂 Input contract；不可從草圖中的 Enter 箭頭猜定 Enter 必然送出。
- History scroll 與 Composer editing 是兩個獨立焦點／輸入狀態；滑鼠滾輪在歷史區內只控制歷史時間軸；只有指標位於 Spatial Start 的軸分支命中區時，滾輪才沿該作用軸瀏覽。兩個區域的滾輪事件必須由命中區與焦點 owner 明確路由，不得跨區誤觸。

W4.10a-H 已將上述體驗收斂為正式語意契約：`docs/SPATIAL_CONVERSATION_TIMELINE_CONTRACT.md`。Timeline 是唯讀 composite projection，Conversation/History service 與 NotificationService 保持各自 canonical ownership；跨來源合併使用穩定排序與 tie-break，但不宣稱跨 owner 的全域因果順序。Fade 僅作用於 viewport；scroll anchor、keyboard focus、accessibility cursor、selection/caret 分離。Composer 具有獨立生命週期；IME composition 優先於 Enter，IME commit 不等於 submit，Shift+Enter 在一般編輯狀態插入換行，送出必須是明確且經 owner acknowledgement 的請求。Virtualized cell recycling 不得改變歷史資料，並以 source/projection generation 防止 stale completion 與敏感內容殘留。隱私 redaction 先於 render/search/semantic/notification/diagnostic fan-out。驗收僅為 semantic/design contract，不代表 Timeline、Composer、IME、search 或 virtualization runtime 已存在。

### 3.5 ApplicationSurface / AppCapsule
AppCapsule 是應用節點的摘要入口：名稱、狀態、工作區、未完成任務、資源提示與召回操作。ApplicationSurface 是真正互動內容；可視窗化、分割、浮動、沉浸或暫時收納。最小化只改變呈現狀態，不自動等於 suspend、terminate 或釋放資料。應用故障時只替換其受限區域，不能連帶清除整個桌面。

### 3.6 Focus & Attention Controller
控制焦點、顯著度、遮罩、模糊、透明度、動態與通知節奏。顯著度是呈現屬性，不是程序優先權、信任等級或權限。不得僅以低透明度表示不可操作；非焦點表面仍須提供清楚的可達性提示。使用者可鎖定重要資訊，避免系統自動淡出。

### 3.7 Overview / Workspace Navigator
展示工作區、AppCapsule、視窗與工作關係；支援搜尋、分組、跨工作區移動、恢復與歷史回溯。圖形化關係不能成為唯一導航方式；提供列表、鍵盤順序與語意樹。

### 3.8 Accessibility & Input Adapter
所有組件暴露角色、名稱、狀態、操作與焦點順序。支援高對比、放大、鍵盤導航、螢幕閱讀器、字幕、減少動態與減少透明效果；提供觸控目標尺寸、手寫／語音的明確啟用狀態。降低透明度時，對比與文字可讀性必須經過計算或檢查；不能單純將 alpha 乘低。

### 3.9 Theme / Art / Motion / Sound
ThemeTokens 控制色彩、字體、間距、材質、層級與狀態樣式。Art assets 以 AssetManifest/CAS/hash/license provenance 管理。Motion 使用可取消、可暫停、可恢復的 AnimationSpec；Reduced Motion 可改為即時或簡短狀態切換。Sound cues 由 AudioPolicy 管理；不可用聲音作為唯一通知，亦不可讓裝飾音效搶占系統提示。生成概念圖與正式資產分開管理；正式資產需獨立審核、授權、版本、尺寸、替代文字與 fallback。

### 3.10 Spatial Start / Two-Axis Application Navigator（由使用者草圖新增）
這不是傳統開始選單或一維 Dock，而是 OS-owned 的二維應用導覽平面。
- 兩個導覽軸由視覺上的「X」字符兩筆斜向筆劃構成；它們不是傳統水平／垂直十字座標的替代畫法，而是兩條各自承載應用瀏覽方向的空間軌道。每一筆都對應一個獨立的應用導覽維度。
- 作用軸由滑鼠指標位置直接決定，不需要額外的軸切換按鈕或修飾鍵。X 字符的兩筆斜向軸各有上、下兩個分支感應區；指標進入任一分支，該分支所屬的整條軸即成為作用軸並向前浮起，另一整條軸向後下沉。四個分支是兩條軸的四個命中區，不是四條軸。
- 預設狀態：指標未命中任一軸分支時，兩軸保持同一景深層級。交叉中心設為中性區，指標位於交叉點時兩軸同深度，避免兩軸同時被判定為作用軸。指標離開軸分支／導覽區後亦回到中性預設狀態。
- 軸向切換是指標由一條軸的任一分支移至另一條軸的任一分支；作用軸前景浮起、另一軸下沉，並以平順、可中斷且可停用的 motion transition 交換景深角色。軸線視覺浮沉不得改變其穩定命中區、邏輯座標或應用排列，避免指標因視覺位移而反覆進出 hover 區域。
- 滑鼠滾輪沿指標目前命中的作用軸瀏覽；指標位於交叉中心或中性區時沒有作用軸，不應偷偷沿任一軸移動。軸內方向、滾輪自然方向偏好及邊界行為仍需在互動原型中決定。指標命中區只在 Spatial Start 導覽平面內有效，不得攔截 ConversationHistory 或其他元件的滾輪事件。
- 這個景深是指標位置所選導覽焦點的視覺編碼，不是第三條 Z 導覽軸，也不代表非作用中的軸被停用或其應用不可見。非作用軸仍需可辨識，且可透過指標移入其任一分支直接啟用。
- 兩筆軸線的實際角度、應用排列拓撲、是否循環、邊界行為、縮放與焦點移動仍待互動原型決定；X 的兩筆斜線關係已確定，但不代表幾何比例與應用軌道細節已定稿。
- 應用 A/B/D 與圖標 A–E 的線段關係應視為「應用區域／軌道與圖標錨點」的概念提示；需在互動原型中確認圖標是入口、分組標籤、軌道節點，或應用視窗的縮略表示。
- System Tray 是獨立 OS 區域，與二維應用平面分層；應用不能把自己的圖標或通知偽裝成系統匣項目。開始入口、系統匣和應用導覽需有獨立的 owner、焦點與生命週期。
- 小螢幕／觸控裝置需提供可用的替代導覽（平移、方向鍵、搜尋／語意列表），不能只依賴精細滾輪操作。
- 二維空間必須有列表／搜尋／鍵盤導覽的等價入口，避免空間位置成為唯一可發現性機制。


#### 3.10.1 Start Folder / Parallel Folder Tab（使用者後續補充）
這是 Spatial Start 的資料夾容器表現，不是第三條導覽軸，也不是另一個開始選單。

- **起點與方向**：資料夾容器從 X 導覽中心附近取得入口錨點，沿使用者所指的對話介面方向展開；主要容器是橫向延伸的長形內容槽，概念上近似 `<===>`。此符號只表達方向與長形容器，不是最終外框或圖示造型。
- **資料夾識別**：在主容器旁增加一條與主容器平行的延伸／頁籤結構，借用傳統資料夾「主體 + 並行頁籤」的辨識方式。使用者所說的左上方向，表示這條並行結構朝 X 選單左上分支一側延伸／對齊；不是把主容器本身折彎，也不是把它變成新的導覽軸。
- **空間關係**：主容器承載資料夾內容；並行頁籤／側脊提供資料夾身分、入口或層級提示。兩者在視覺上應能分辨，但屬於同一個資料夾組件與同一個容器生命週期。資料夾展開／收合不得改變 X 雙軸的作用軸判定、四分支 hit-area、滾輪路由或兩軸景深規則。
- **與 X 導覽的關係**：資料夾的入口位置可由 X 的左上分支提供空間暗示，但資料夾內部瀏覽是容器內容導覽，不應被誤認為 X 的第三軸。若資料夾開啟後需要捲動，滾輪應由資料夾內容區的焦點／命中區接收；游標位於 X 軸分支時才由 Spatial Start 接收。
- **與對話區的關係**：容器朝對話方向延伸只代表空間佈局關係，不代表資料夾內容自動成為對話上下文。任何檔案、節點或內容交給 Conversation/AI，仍須由使用者明確選取或授權，並保留來源與 capability 檢查。
- **視覺與動態**：主容器與並行頁籤可共享材質、描邊與景深語彙；hover/focus/open/closed 狀態需分開。頁籤的視覺突出不可遮住容器內容、命中區或其他 OS 系統入口。Reduced Motion 時以穩定位置、輪廓與狀態標記表達，不依賴滑入動畫。
- **目前尚未定稿**：主容器究竟是向對話區伸展的橫向槽、是否跨越／貼近對話表面、並行頁籤的精確位於上側或左上側、厚度、端點造型、資料夾內部排列與多層資料夾的視覺規則，均需 component preview 與互動原型決定；不得從文字草圖自行假定尺寸或最終幾何。

**組件拆分**：`StartFolderAnchor`（X 中心附近的入口錨點）、`FolderBody`（主要內容容器）、`FolderParallelTab`（與主容器並行的傳統資料夾識別結構）、`FolderContentViewport`（內容顯示／捲動區）、`FolderFocusController`（焦點與輸入路由）。它們是邏輯子組件，不預設一個程序或 package 對應一個元件。


#### 3.10.2 Folder → Conversation Drag-and-Drop Handoff（使用者易用性補充）
Start Folder 應能直接把內容交接到 ConversationComposer；使用者不必先把檔案開成獨立視窗，再透過另一個檔案選擇器尋找一次。這是 OS Shell 的跨組件內容交接，不是資料夾直接控制 AI，也不是拖放即自動送出。

**主要操作路徑**：
1. 使用者從 `開始 → 資料夾` 開啟／展開 Start Folder，找到一個或多個檔案。
2. 將檔案拖向 ConversationComposer；Composer 顯示明確的可接收狀態與落點提示。
3. 放開後，檔案以待提交附件項目加入 Composer；不自動送出、不自動執行、不因鄰近對話而授權 AI 讀取。
4. 使用者可檢查附件、移除、補充或取消；只有明確送出／授權後，ConversationSessionAdapter 才把附件交給 AI/service。

**拖放交接語意**：
- 拖放是「加入待提交區」；不是 move、rename、delete，也不改變來源檔案位置。預設採 copy/reference semantics，來源保持不變。
- 一次可拖放多個檔案。拖放整個資料夾時，先加入資料夾項目或顯示「以資料夾作為附件」的明確選項；不得默認遞迴展開全部子項、讀取隱藏項目或追蹤外部連結。
- 若採資料夾引用，需保留穩定來源識別、當下版本／快照語意與可見的內容範圍；不能把動態變動的整個資料夾無提示地當成已固定附件。
- 放下時只建立待處理附件引用／metadata；實際讀取、解碼、索引、OCR 或內容擷取由具權限的服務按需執行，遵守大小、數量、時間、記憶體與格式限制。
- Composer 顯示檔名、類型、大小（可取得時）、來源、處理狀態與錯誤；支援逐項移除、全部取消與重試。原始檔案不可因附件移除而刪除。
- 不支援或無法解析的格式仍需保留可見附件項目與明確原因；不可靜默丟棄或偽裝成成功解析。
- 若檔案已消失、權限撤銷、來源版本改變或讀取失敗，附件項目進入明確 stale/denied/failed 狀態，送出前重新驗證；不可默默換成同名新檔案。
- 跨 capability boundary 時由 OS-owned handoff service 驗證來源讀取權、目標 Composer 接收權與使用者授權；不能只靠拖放事件或 UI 信任。

**拖放命中與可達性**：
- Composer 的整個有效接收區具有穩定 hit target；拖曳時顯示接受／拒絕／部分接受狀態，並有文字或圖示提示，不只改變顏色。
- 拖曳進入 Composer 不得改變 ConversationHistory 捲動位置、X 雙軸作用軸或資料夾內容排序。
- 拖放不是唯一途徑：鍵盤需支援「加入至對話」命令、選取後加入；觸控需支援選取後「分享至對話」或明確的拖曳手勢；輔助技術可透過語意操作完成同一交接。
- 拖曳中斷、Esc 取消、放在無效區、Composer 關閉或目標失效時，來源保持原狀，待提交區不得留下幽靈附件。
- 拖放到其他 App／服務時沿用同一套 OS handoff policy，但每個接收端獨立宣告可接收類型、權限與副作用；不得把對話附件規則硬編碼成全系統唯一拖放語意。

**邏輯組件補充**：`FolderDragSource`（來源項目與可拖曳能力）、`ContentHandoffController`（來源／目標協商、權限與取消）、`ComposerDropTarget`（穩定接收區與接受狀態）、`PendingAttachmentList`（待提交附件、來源與狀態）。這些是責任邊界，不代表新增程序或直接操作硬體。

**驗收標準**：
- 單檔、多檔拖放可加入待提交區；來源檔案保持不變。
- 放下不等於送出；只有明確使用者提交／授權才交給 AI/service。
- 拖放整個資料夾不會未經確認遞迴讀取全部內容。
- 附件可逐項移除、取消、重試；移除附件不刪來源。
- 來源消失、權限撤銷、版本變更、格式不支援及讀取失敗均有可見狀態，且不靜默替換同名檔案。
- Composer drop target 不攔截 History、Folder viewport 或 Spatial Start 的非目標輸入；拖放中斷不留下幽靈狀態。
- 鍵盤、觸控與輔助技術具有等價的內容交接路徑。
- 權限、附件讀取與內容解析由受控 service 執行；Presentation UI 不直接讀取任意檔案內容。


### 3.11 Component ownership and lifecycle contract（W4.10a-C）

所有組件以唯一 canonical owner 管理 mutable state；其他 surface 只讀 immutable/versioned projection 或送出經 owner 驗證的 request。具體 owner、inputs/outputs、lifecycle、error/fallback/cancel/retry、capability 與依賴方向以 `docs/SPATIAL_COMPONENT_CONTRACTS.md` 為準。

- OS Shell 擁有 WorkspaceCanvas、SystemRail/SystemTray、SpatialStart、StartFolder、ContextDock 等系統表面；NotificationService 擁有通知 canonical records。
- ConversationHistory 是只讀投影；Conversation service 擁有已提交訊息；Composer draft/pending attachment 與提交後訊息分離。拖放只建立待提交 reference，不等於讀取、送出或 AI context consent。
- WindowManager（W4.11）擁有 App window identity/geometry/visibility/lifecycle 與 window-to-workspace membership；Workspace service owns workspace identity/order/active selection；OS FocusPolicy owns actual keyboard focus。AppCapsule/Overview 是 projection 與 request surface，不擁有 App process/runtime。
- OS Input/Focus Policy service 擁有實際 keyboard focus 仲裁；Presentation attention adapter 只消費 focus decision。PresentationSupervisor 只負責 presentation LKG/continuity，不是 global focus owner。
- Theme/Asset/Motion/Sound 只提供受限呈現輸入，不授予權限、不改變程序優先級或 authoritative hit geometry。
- 所有跨組件操作需帶版本化 contract、owner/target identity、generation、capability context、bounded budget 與明確 outcome；stale target 不可按同名物件替代。

本契約已凍結邏輯責任，不代表 API、IPC、序列化 schema 或 runtime 已存在。

## 4. 視覺語言與透明度規則

- 大面積留白是可用空間，不是必須填滿的空白。
- 使用少量穩定的 OS 錨點，其他工具按上下文出現。
- 背景可以有低對比色域、柔和漸層或抽象形體，但不得妨礙文字辨識與窗口邊界。
- 透明度只用於層級與退場過渡；重要資訊不得長期半透明。
- 重要資訊優先使用位置、字重、圖示、邊框和語意標籤，而不是單靠顏色。
- 低階裝置／資源壓力時依序取消模糊、視差、裝飾動畫、高解析資產與背景動態；保留系統狀態、輸入、焦點與恢復入口。
- 不使用過度玻璃化造成文字對比不足、GPU 負擔或邊界不清。

## 5. 操作感受、優點與風險

### 預期優點
- 工作空間更連續，應用不再等於一堆互相遮蔽的視窗。
- 對話、歷史與任務上下文可跨應用存在，不必綁定單一 AI App。
- 以空間、焦點和語意組織資訊，降低工具列與視窗框架的視覺噪音。
- App 可被收納成工作節點，適合多任務與圖譜式應用模型。
- OS shell 可以獨立維持狀態與恢復 UI，與應用故障隔離。

### 主要缺點與風險
- 空間隱喻若缺乏穩定規則，會讓使用者不知道功能藏在哪裡。
- 自動淡化可能被誤解為內容消失，亦可能降低對比與可讀性。
- 浮動面板／情境操作容易擠壓可用畫面，或造成焦點跳動。
- 只靠圖形空間會傷害鍵盤、螢幕閱讀器與低視力使用者。
- 動態背景、模糊、透明合成可能增加 CPU/GPU/記憶體與功耗。
- 將 AI 對話做成常駐入口可能引發隱私、誤觸、上下文洩漏與注意力干擾。
- 若把「最小化」誤作程序暫停，可能破壞應用狀態與任務連續性。

### 必須採取的防護
- 使用者可固定／取消固定重要區域，關閉自動淡化。
- 每個可淡化表面有明確最小對比與最短可讀時間。
- 系統入口、焦點與返回路徑穩定且可預期。
- Context action 採明確觸發，不以預測取代確認。
- 每個狀態都有非動畫、非顏色的可辨識替代方式。
- 應用生命週期與視覺呈現狀態分離。
- 資源壓力下先降級裝飾，不犧牲輸入、狀態與恢復能力。

## Accessibility & Privacy policy alignment (W4.10a-E)

The normative semantic-node, non-spatial navigation, assistive action, privacy classification, staged consent, redaction and revocation rules are defined in `docs/SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md`. Semantic trees are projections, not data owners; screen-reader access follows the same authorization/redaction rules as visual presentation. Folder drop, content read, AI-context inclusion and submission remain separate user-authorized stages. This experience document expresses product intent; the E contract is the cross-component policy authority.

## Visibility & Motion policy alignment (W4.10a-D)

The normative visibility, opacity/contrast, attention, motion, Reduced Motion/Transparency, pinning and resource-pressure degradation rules are defined in `docs/SPATIAL_VISIBILITY_AND_MOTION_POLICY.md`. In particular, Spatial Start depth changes remain presentation-only with stable hit regions; Conversation Timeline fade remains viewport-only; essential OS/system status remains perceivable; and motion/effects degrade before presentation continuity or recovery paths. This experience document provides product intent; the D contract is the cross-component policy authority.

## 6. 與 Mainspace OS 架構的關係

- **Presentation API**：提交語意化 Scene/Widget/Semantic Tree，不交付不可理解的整張 bitmap。
- **Window & Workspace**：擁有視窗、工作區、焦點、幾何、層級與呈現生命週期。
- **SceneGraph / Compositor**：負責裁切、變換、透明度、合成與幀預算。
- **PresentationSupervisor**：保留 last-known-good scene/frame、OS-owned fallback 與最低呈現資源。
- **Resource Priority Arbiter**：OS critical path > Presentation continuity > ordinary applications；裝飾性呈現最低。
- **Graph Runtime**：App、Window、Workspace、Scene、Theme、Asset、Audio、Input profile 可成為 typed nodes；描述性關係不得自動成為 executable dependency。
- **CAS / Asset Pipeline**：正式素材使用 hash、manifest、授權與來源；生成概念圖不能跳過資產審核。
- **Unified AI**：可以提交語意化呈現請求與上下文建議，但無權直接操作 compositor、焦點、顯示／音訊硬體或 OS-owned surface。
- **Security / Capability**：系統 rail、權限確認與恢復 UI 由 OS shell 持有；App 不能偽造可信系統狀態。

## 7. 分階段實作順序與驗收

1. **W4.9 P6b**：先完成 scene clipping、decoder boundary、async asset loading、fallback、font shaping 與 color interface。
2. **W4.10 Theme / Design Tokens**：凍結視覺 token、狀態色、字體、層級、間距、motion 與透明度規則。
3. **W4.10a Spatial Desktop Shell Contract**：凍結上述畫面層級、組件責任、狀態機、輸入／焦點、隱私、無障礙、資源降級與錯誤恢復。
4. **W4.11 Window Manager / Workspace**：實作工作區、視窗幾何、焦點、最小化／召回、狀態保存與恢復；不連接真實顯示裝置。
5. **W4.12 Accessibility**：讓所有 shell 元件具有語意樹與可替代導航。
6. **W4.13 Input**：標準化事件、裝置身份、重播與焦點導航。
7. **W4.14 Audio**：接入 mock stream/clock/latency/recovery；系統提示音遵循 OS policy。
8. **W4.17 Art/Asset Pipeline**：正式主題、圖示、插畫、角色、音效、動畫與本地化資產流程。
9. **W4.15/W4.16 Device Backends**：只有在獨立風險審查與核准環境才可進入真實顯示／音訊裝置。

W4.10a 的驗收標準：
- [ ] 所有組件具有唯一責任、owner、資料契約與生命週期。
- [ ] App 無法覆蓋 OS SystemRail/SystemOverlay 或清除桌面。
- [ ] 最小化／收納與 suspend/terminate 明確分離。
- [ ] Focus/opacity 不改變程序優先權、權限或安全等級。
- [ ] 所有淡化狀態有對比、可讀性、鎖定與可召回規則。
- [ ] 所有功能可由鍵盤與語意樹到達；動畫不是唯一提示。
- [ ] OS_CRITICAL 時保留系統狀態、輸入恢復與 last-known-good。
- [ ] 壓力下按既定順序降級；無無界動畫、解碼或背景工作。
- [ ] App crash/stall 只影響其 surface，不清空 shell。
- [ ] 以純記憶體／mock/replay 測試驗收；不接 GPU、DRM/KMS、音訊裝置或真實輸入硬體。

## 8. 可重用概念圖生成提示詞

### 8.1 主提示詞（可直接重用）

```text
Create a high-fidelity concept illustration of a next-generation operating-system desktop called Mainspace. This is an OS shell and spatial workspace, NOT a website, NOT a single application window, and NOT a generic mobile app dashboard.

Visual direction: calm, spacious, precise, quietly futuristic, minimal but functional. Use a warm off-white or very light neutral canvas, restrained blue-gray accents, subtle layered translucency, soft gradients, crisp typography, generous negative space, and a few restrained abstract spatial forms. Avoid visual clutter and excessive glassmorphism.

Composition:
- A large persistent workspace canvas occupies most of the screen and remains visually quiet.
- A small, stable OS-owned system rail sits along an edge, with a clear Start/Workspace entry and compact system status/recovery affordances.
- A contextual dock presents actions for the currently selected object; it should feel contextual, not like a crowded permanent toolbar.
- A conversation/history surface is anchored near an edge and can visually separate read-only history from the input composer.
- Running applications appear as a small number of recoverable app capsules or restrained surfaces, not a wall of overlapping windows.
- Use visual hierarchy, spacing, and subtle opacity transitions to communicate focus. Keep all essential text and controls fully legible.
- The overall design should suggest that the desktop is a persistent spatial workspace, while applications are movable, minimizable work nodes and the OS retains control of system state.

Show one coherent desktop state with a clear focal point, a visible but unobtrusive system layer, and enough empty canvas to breathe. Use believable component proportions and alignment. The result should look like a plausible operating-system product design, not a poster or abstract wallpaper.
```

### 8.2 對話時間軸組件提示詞

```text
Create a precise UI component preview for an operating-system conversation surface, based on a vertical conversation timeline sketch. Do not turn it into a generic chat app. Show a narrow blue timeline rail on the left with meaningful continuous segments, gaps, dots and event markers. Messages are arranged chronologically from top to bottom, with distinct but restrained author markers for the human and the AI. At the viewport edge, older/newer message content gradually fades through a controlled fade boundary as the history is scrolled; show the fade as a viewport effect, not deletion. Keep the composer as a separate, stable bottom input region divided from history by a thin rule, with a larger AI identity mark beside it. Use a clean light background, ample whitespace, restrained pale-blue accents and legible dark text. Show component boundaries and focus state. Do not invent send-key behavior or add conventional chat bubbles unless required by the sketch.
```

### 8.3 開始列／二維應用導覽組件提示詞

```text
Create a precise operating-system Start / Application Navigator component preview based on a hand-drawn two-axis spatial navigation sketch. This is NOT a conventional Start menu, NOT a one-dimensional taskbar, and NOT a grid of app icons. Show two diagonal navigation strokes crossing as the two strokes of a large X; each stroke is an independent application browsing axis, not a conventional horizontal/vertical grid. Place a small number of application icons and application regions along both strokes. The pointer position selects the active axis directly. Each of the two diagonal strokes has an upper and lower hover segment; hovering any one of the four arms activates its parent stroke as a whole. The crossing center is a neutral zone: when the pointer is there, or outside both axis hit regions, both strokes have equal depth. Hovering either arm of one stroke raises that entire stroke toward the viewer and recesses the other stroke; moving to either arm of the other stroke smoothly swaps their depth roles. The four arms are hit regions belonging to two axes, not four axes. Keep hit regions stable while the visual strokes move in depth. This is a focus-depth cue, not a third Z navigation axis. Show a mouse-wheel hint that scrolling follows the pointer-selected active stroke; in the neutral center there is no selected axis. At the bottom, show a separate OS-owned System Tray band, visually and structurally distinct from the application plane. Use a clean light background, restrained blue-gray accents, crisp geometry, ample whitespace and legible labels. The result should look like a novel spatial OS navigation component, not a futuristic dashboard.
```

### 8.4 Start Folder / Parallel Tab 組件提示詞

```text
Create a precise component preview of the Mainspace OS Start Folder attached spatially to the X-shaped Start / Application Navigator. The folder begins near the X crossing and extends toward the conversation surface as a long horizontal container (a directional elongated body, not a conventional popup window). Add a second, narrow folder-tab / parallel strip alongside the main body, using the familiar traditional-folder idea of a body plus a parallel tab. The tab/parallel strip should relate to the upper-left branch side of the X navigator; it is an identifying parallel structure, NOT a bend in the main container and NOT a third navigation axis. Clearly distinguish FolderBody from FolderParallelTab while keeping them one logical folder component. Suggest a content viewport inside the body without inventing a complex file manager UI. Preserve the X navigator's two-axis depth behavior and keep the folder separate from the OS System Tray. Show the folder as an operating-system spatial component, not a desktop wallpaper or a generic file-manager application. Use restrained geometry, generous whitespace, clear edges, legible labels and a calm Mainspace visual language. Treat exact dimensions and final geometry as exploratory, not canonical.
```

### 8.5 排除條件

```text
Do not depict: a browser page, website navigation header, phone status bar, generic SaaS dashboard, full-screen chat app, crowded icon grid, overlapping window pile, giant centered Start menu, unreadable microtext, fake terminal output, excessive blur, low-contrast translucent text, decorative controls with no apparent function, or an application pretending to be the operating system.
Do not make the generated image itself the implementation specification or production asset.
```

### 8.6 變體控制詞

- desktop workstation：增加多視窗、精確對齊與鍵鼠效率。
- touch-first tablet：增大觸控目標、改用可召回側邊 dock。
- ambient home workspace：增加留白，降低常駐資訊密度。
- focus mode：一個主要 App surface，其餘表面有明確但仍可辨識的退場層級。
- system recovery mode：強調 OS-owned 狀態、錯誤資訊、輸入與恢復入口。
- reduced motion and high contrast：使用不依賴動畫／透明度的層級與狀態呈現。

## 9. 概念圖與正式產品的界線

- 概念圖只用來討論構圖、層級、氛圍與組件關係。
- 不得直接作為預設桌布、正式 UI screenshot、icon atlas、asset manifest 或 compositor 測試基準。
- 正式資產需重新設計或逐項審核，進入 Asset Pipeline，記錄來源、授權、hash、替代文字、尺寸、色彩空間與版本。
- 實際 UI 必須由 Scene/Widget/Semantic Tree + ThemeTokens + AssetManifest + renderer 組合產生。
- 本設計目前沒有真實 WindowManager、完整 shell、compositor、GPU、DRM/KMS 或裝置整合；任何圖像都不代表這些能力已存在。


## Resource & Continuity policy alignment (W4.10a-F)

Spatial Desktop consumes the existing Presentation resource and continuity authorities; it does not create a second arbiter, scheduler, LKG owner, asset coordinator or rasterizer. The cross-component contract is `SPATIAL_RESOURCE_AND_CONTINUITY_CONTRACT.md`. It defines protected OS/Presentation logical floors, bounded work and cancellation, independent freshness checks for frame/Theme/asset/semantic/display/privacy/consent state, privacy-first redaction when a visual LKG becomes unauthorized, provider failure isolation, ordered degradation and generation-aware atomic recovery. Numeric platform budgets and runtime enforcement remain OPEN; this is a semantic policy, not a compositor or hardware guarantee.


## Test and acceptance model (W4.10a-G)

A–F contracts are mapped to deterministic invariants, fault-injection scenarios, G0–G4 evidence maturity and an audited upstream regression allowlist in SPATIAL_DESKTOP_TEST_AND_ACCEPTANCE_MODEL.md. Existing Presentation/Theme tests are upstream component evidence only, not Spatial Desktop integration acceptance. Spatial runtime does not yet exist; no executable Spatial conformance is claimed.
