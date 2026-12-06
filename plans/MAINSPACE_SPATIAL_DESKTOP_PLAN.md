# Mainspace Spatial Desktop — 專項實作計畫

**狀態：** W4.10a-A PARTIAL（語意組成基線已接受；座標／System surface／owner 尚 OPEN）；唯一下一切片 W4.10a-A1 Coordinate, System Surface & Ownership Resolution；非 runtime 實作
**排序權威：** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
**正式設計：** docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md

## 1. 目標

把使用者提出的「背景、對話紀錄／輸入、透明度漸變、應用最小化、開始入口、系統資訊」收斂成 Mainspace OS 的空間式桌面 shell。桌面是持續存在的工作空間；應用是可召喚、移動、收納與恢復的工作節點；系統狀態與恢復入口始終由 OS 持有。

本計畫是 W4 Presentation 的產品體驗與系統組件工作，不是單一 app 的 UI 改版，也不是把生成圖直接轉成桌面。

## 2. 非目標

- 不實作或宣稱真實 GPU/DRM/KMS/Wayland 顯示後端。
- 不接觸日用主機顯示、音訊或輸入硬體。
- 不把透明度、視覺焦點當作程序排程優先權或權限。
- 不把 App 最小化等同於 suspend/terminate。
- 不將概念圖作為正式資產或像素級驗收基準。
- 不在 W4.10a 偷渡完整 WindowManager、compositor 或 AI assistant runtime。

## 3. 組件與 owner

| 組件 | 主要 owner | 輸入 | 輸出／責任 |
|---|---|---|---|
| WorkspaceCanvas | OS Shell / PresentationSupervisor | Workspace + Theme | 背景與空間錨點；last-known-good fallback |
| SystemRail | OS Shell | system status / policy | 開始、工作區、狀態、快速設定、恢復入口 |
| ContextDock | OS Shell + authorized providers | selection/context + capabilities | 可驗證的上下文操作 |
| ConversationHistory | Conversation service adapter | event/history records | 可搜尋、只讀歷程 |
| ConversationComposer | OS Shell + service adapter | input/draft/attachments | 輸入、草稿、明確送出 |
| ApplicationSurface | WindowManager | app scene + window state | 受 OS 管理的應用呈現表面 |
| AppCapsule | Workspace Navigator | registry/runtime state | App 節點摘要、召回與工作區移動 |
| FocusAttentionController | PresentationSupervisor | focus + policy + accessibility | 顯著度、透明度、焦點與動態政策 |
| WorkspaceNavigator | WindowManager / Graph adapter | workspace/app/window graph | Overview、分組、搜尋、移動、恢復 |
| AccessibilityInputAdapter | Accessibility + Input | semantic tree + normalized events | 可替代導航與輸入 |
| ThemeArtMotionSound | Theme / Asset / Animation / Audio | tokens + licensed assets + policy | 視覺、動態與聲音表達 |

組件表是邏輯責任，不要求一個組件等於一個程序或 package。模組切分必須等契約與依賴審核完成。

## 4. 全域排序與依賴

1. W4.9 P6b：scene clipping、decoder boundary、async asset loading、fallback、font shaping、color interface。
2. W4.10：Theme / Design Tokens / typography / motion / visual style。
3. W4.10a：Spatial Desktop Shell Contract（本計畫）；定義區域、組件、狀態機、owner、輸入、焦點、隱私、無障礙與降級。
4. W4.11：WindowManager / Workspace / focus / minimize / restore。
5. W4.12：Accessibility semantic tree/navigation。
6. W4.13：Input normalized events/device identity/replay。
7. W4.14：Audio engine fake stream/clock/buffer/recovery。
8. W4.15/W4.16：真實顯示與音訊／輸入 device backend，另行風險審查與批准；不作為 W4.17 離線設計工作的必要前置。
9. W4.17：依 W4.9–W4.14 的穩定契約完成 Art Direction、組件狀態美術、Motion/Sound、正式資產與本地化；不依賴真實硬體後端。

W4.10a 不取代 W4.11–W4.14；它先凍結跨組件體驗契約。W4.17 提供正式素材工作流，但不得反過來決定 OS 權限與生命週期。

## 5. W4.10a 交付切片

**W4.10a-A 已完成第一輪靜態稽核，但整體 PARTIAL，不放行 W4.11。** 已凍結 L0–L5、X 雙軸、Start Folder、拖放交接與 OS/App trust 的語意不變式；SystemRail/SystemTray 關係、notification ownership、responsive coordinate mapping、部分 component owner/lifecycle 仍 OPEN。逐項證據見 `records/W4_10A_A_SPATIAL_COMPOSITION_CONTRACT_AUDIT_2026-12-06.md`。**目前唯一 NEXT：W4.10a-A1 — Coordinate, System Surface & Ownership Resolution。** 不得先寫 WindowManager 或 UI runtime。

- A — Spatial composition spec：PARTIAL；語意基線已接受，A1 補齊座標、System surface 與 owner resolution。
- B — State & focus contract：Ambient/Focus/Context/History/Overview/System-Recovery 狀態與轉換（A1 後）。
- C — Component contracts：輸入輸出、owner、lifecycle、error/fallback、capability。
- D — Visibility & motion policy：opacity、contrast、reduced motion、pinning、focus semantics。
- E — Accessibility & privacy：semantic tree、keyboard traversal、screen reader、history privacy、AI context consent。
- F — Resource & continuity：OS critical > Presentation continuity > apps；last-known-good、fallback、bounded work、quality degradation。
- G — Test & acceptance model：純記憶體、mock/replay、state transition、fault injection、contrast/semantic assertions。
- H — Conversation Timeline：縱向時間序列、Timeline Rail、viewport fade boundary、歷史／輸入分離、Enter/IME input contract。
- I — Spatial Start / Application Navigator：以 X 字符兩筆斜向筆劃構成兩條獨立應用導覽軸；每軸上、下分支都是同一軸的指標感應區。指標進入任一分支即使整軸前景浮起、另一軸下沉；交叉中心與軸外為同深度中性狀態。滾輪沿指標選定軸瀏覽，另含穩定命中區、獨立 System Tray、鍵盤／觸控等價路徑。

### W4.10a-A 稽核狀態（2026-12-06）

- L0–L5、X 雙軸核心語意、Start Folder 主體／平行頁籤、Folder → Conversation pending-attachment handoff、OS/App trust boundary：`SPECIFIED`。
- SystemRail/SystemTray 包含關係、responsive logical coordinate mapping、notification ownership、完整 component owner/lifecycle/schema、部分 focus/input/IME contract：`OPEN`。
- 本輪未確認硬性互斥規格（`CONFLICT`：none identified）；OPEN 不等於衝突已解決。
- W4.10a-A 整體狀態 `PARTIAL`，不放行 W4.11。下一步唯一切片為 W4.10a-A1 Coordinate, System Surface & Ownership Resolution。
- 詳見 `records/W4_10A_A_SPATIAL_COMPOSITION_CONTRACT_AUDIT_2026-12-06.md`。

## 6. 驗收標準

- 所有組件都有明確 owner、schema、lifecycle、capability 與 fallback。
- OS-owned SystemRail/SystemOverlay 不可被 App 覆蓋或仿冒。
- 應用故障不得清除整個 workspace；last-known-good state 可保持。
- minimize/hide/suspend/terminate 是不同狀態與命令。
- opacity/focus 不得更改 scheduling priority、trust 或 authorization。
- 每個淡化狀態仍可辨識、可達、可召回，並符合對比規範。
- keyboard/screen-reader navigation 不依賴視覺空間位置。
- History 與 Composer 分離；敏感內容不得無授權注入 AI context。
- 資源壓力時先降級裝飾與高成本效果，保留系統狀態、輸入與恢復。
- 所有測試使用純資料、記憶體模型、mock/replay；不得碰日用主機硬體。
- Conversation Timeline 的訊息順序、作者識別與時間標記穩定；捲動淡出只改變 viewport 呈現，不刪除或重排歷史。
- Conversation Composer 固定／可召回且與歷史捲動解耦；Enter、Shift+Enter、IME 與送出規則有明確契約。
- Spatial Start 的兩條軸對應 X 字符的兩筆斜向筆劃；每軸的上、下分支命中同一軸，四個分支不是四條軸。
- 指標在交叉中心或兩軸感應區外時兩軸同深度；進入任一分支時整條所屬軸前景浮起、另一軸下沉；移至另一軸任一分支時平順交換。
- 景深變化不改變穩定命中區、邏輯座標或應用排列；非作用軸持續可見且可命中；景深不是第三條 Z 導覽軸。
- 滾輪沿指標目前命中的作用軸瀏覽；中性區不隱含選定軸。軸內方向、邊界行為與鍵盤／觸控替代操作有明確契約。
- Spatial Start 的應用平面與 System Tray 在 owner、焦點、層級和權限上分離。
- Start Folder 從 X 中心附近錨定並朝對話方向展開；FolderBody 與 FolderParallelTab 為同一容器的主體／並行頁籤，不能誤建成折彎軸或第三導覽軸。
- FolderContentViewport 的捲動只由資料夾內容焦點／命中區接收；不得攔截 ConversationHistory 或 Spatial Start 的滾輪路由。
- 資料夾內容不因空間上鄰近對話而自動成為 AI 上下文；內容分享需明確選取／授權。
- Folder → Conversation 拖放預設為 copy/reference semantics；加入待提交區不等於送出，來源檔案保持不變。
- 單檔／多檔拖放、取消、逐項移除、來源失效、權限撤銷與解析失敗均有明確狀態；拖放整個資料夾不得默認遞迴讀取全部子項。
- Composer drop target 不攔截 FolderContentViewport、ConversationHistory 或 Spatial Start 的其他輸入；鍵盤、觸控、輔助技術具有等價交接路徑。
- Presentation UI 不直接讀取任意檔案內容；讀取與解析由受控服務執行並受資源預算限制。
- 二維導覽可由鍵盤、觸控、搜尋與語意列表完成，不依賴滑鼠滾輪或視覺座標。

## 7. 風險

- 空間自由度過高造成位置不可預測：以 SystemRail、Focus contract、Overview 與鍵盤命令提供固定錨點。
- 透明度導致不可讀：重要內容不允許長期低 alpha；提供 reduced-transparency/high-contrast。
- 視覺節奏干擾：動畫可取消、縮短或完全關閉。
- App 狀態與顯示狀態耦合：WindowManager 將 presentation state 與 runtime lifecycle 分開。
- OS UI 被 App 仿冒：可信系統 surface 由 OS shell 持有，權限提示使用明確 trust marker。
- 生成圖被誤當成正式設計：prompt、概念圖、正式 token、資產 manifest 分開管理。

## 8. 證據與成熟度

- 使用者草圖：提供設計方向，不是完整規格。
- `plans/MAINSPACE_PRESENTATION_ART_PIPELINE_PLAN.md`：W4.17 美術方向、元件狀態、動態／聲音、資產與本地化交付計畫。
- 概念圖：視覺討論產物，不是正式資產。
- docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md：本體驗的第一版設計規格與可重用提示詞。
- docs/PRESENTATION_SYSTEM_ARCHITECTURE.md：OS Presentation 架構與既有 runtime 邊界。
- docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md：OS/Presentation/App 優先權與 last-known-good 約束。
- W4.10a 尚未進入 runtime 實作；不代表完整桌面已存在。
