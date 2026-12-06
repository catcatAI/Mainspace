# W4.10a-A — Spatial Composition Contract Audit & Freeze Record

**日期：** 2026-12-06  
**狀態：** PARTIAL / SEMANTIC BASELINE ACCEPTED; GEOMETRY AND OWNERSHIP DETAILS OPEN  
**工作包：** W4.10a-A  
**權威排序：** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**主要規格：** `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md` v0.4  
**專項計畫：** `plans/MAINSPACE_SPATIAL_DESKTOP_PLAN.md`

## 1. 範圍與結論

本切片只稽核並凍結 Spatial Desktop 的語意組成契約，不實作 WindowManager、完整 Shell、Compositor、UI runtime、GPU、顯示／音訊／輸入裝置或任何硬體路徑。

**結論：** 現有文件已足以凍結主要空間分區、OS/App 權限邊界、X 雙軸的核心互動語意、Start Folder 與 Conversation 的空間關係，以及拖放附件的安全交接語意。這些已列為 `SPECIFIED`。但不能宣稱完整 composition contract 已全部凍結：實際座標／幾何／響應式配置、SystemRail/SystemTray 的組成關係、部分輸入與焦點仲裁、部分元件的唯一 owner/lifecycle/schema 仍為 `OPEN`。

本紀錄未發現足以判定為設計互相否定的硬性 `CONFLICT`；但辨識出需在後續切片消除的責任重疊與規格歧義，均列 `OPEN`，不擅自替使用者作決定。

## 2. 狀態定義

- **SPECIFIED**：現有規格已明確表達可凍結的語意／不變式；不代表 runtime 已存在。
- **OPEN**：方向已知，但仍缺少足以實作或驗收的決策、數值、schema 或 owner。
- **CONFLICT**：兩份權威規格對同一事項提出互斥要求。本次未確認此類硬衝突。

## 3. Composition audit matrix

| ID | 項目 | 狀態 | 證據／判定 | 後續要求 |
|---|---|---|---|---|
| A-01 | L0 WorkspaceCanvas | SPECIFIED | Experience §2.2、§3.1：OS shell 持有背景與空間錨點；App 不得清除；失效回退中性背景 | 細部 geometry 交由 responsive layout contract |
| A-02 | L1 Persistent SystemRail | SPECIFIED | §2.2、§3.2：OS-owned，包含開始／工作區、狀態、快速設定與恢復入口；位置可隨裝置形態調整 | 唯一 owner、與 SystemTray 的分工仍 OPEN（A-11） |
| A-03 | L2 ContextDock | SPECIFIED | §2.2、§3.3：依選取物與 capability 提供可驗證操作；無上下文時中性入口；不得自行取得資料 | action schema、provider failure 與撤銷細節在 component contract 切片 |
| A-04 | L3 Conversation / History | SPECIFIED | §2.2、§3.4、§3.4.1：History 與 Composer 分離；Timeline 垂直時間序；fade 僅 viewport effect | 精確 viewport 尺寸、fade 數值與 scroll physics OPEN |
| A-05 | L4 ApplicationSurface | SPECIFIED | §2.2、§3.5：App 擁有內容；OS 擁有幾何、焦點、層級、資源與 lifecycle policy；minimize 不等於 suspend/terminate | Window state schema 與多表面幾何屬 W4.11/C |
| A-06 | L5 SystemOverlay | SPECIFIED | §2.2、§3.2：OS-owned、最高呈現權限；App 不可仿冒可信系統 UI | Overlay 與 SystemRail 的焦點／遮擋／恢復流程在 B/C 細化 |
| A-07 | 三個正交維度 | SPECIFIED | §2.1：Where / Attention / Work 分離；切換工作區、淡化、最小化不等於改變 app lifecycle | 需在 W4.11 狀態模型中落成 typed state |
| A-08 | 六種主要體驗狀態 | SPECIFIED | §2.3：Ambient/Home、Focus、Context、History、Overview、System/Recovery 均已命名且基本責任清楚 | 轉移圖、優先級、併發狀態與取消規則 OPEN（B） |
| A-09 | X 雙斜軸拓撲 | SPECIFIED | §3.10：X 的兩筆斜線是兩條獨立導覽軸；每軸上下分支共用同一軸；四個分支不是四軸 | 軸線角度、軌道拓撲、排列與循環性 OPEN（A-12） |
| A-10 | X 軸命中與景深語意 | SPECIFIED | §3.10：命中任一分支使整軸前景浮起、另一軸下沉；中心／軸外中性；穩定 hit area；景深不是 Z 導覽軸 | hit-test 幾何與觸控等價映射 OPEN（A-12） |
| A-11 | SystemRail vs SystemTray | OPEN | SystemRail 已承載開始入口與系統狀態；Spatial Start 又要求獨立 System Tray，並要求其與應用平面分離。現有文件沒有定義 SystemTray 是 SystemRail 的子區、鄰接區或獨立 OS surface | W4.10a-A1 定義責任／包含關係與焦點 owner；不得默認合併或重複呈現 |
| A-12 | 跨螢幕形態與座標模型 | OPEN | §2.2 只列桌機、平板、觸控、超寬與小視窗可調邊緣位置；§3.10 明確保留角度、排列、縮放、焦點移動；沒有 logical coordinate space、anchor、safe area、scale transform、breakpoint 或 hit region bounds | W4.10a-A1 凍結裝置無關 logical coordinate 與 responsive mapping 語意；不選定實際硬體尺寸 |
| A-13 | Start Folder 空間組成 | SPECIFIED | §3.10.1：X 中心附近錨定、朝對話方向延伸；FolderBody + 平行 FolderParallelTab 為同一容器；非折彎軸、非第三軸 | 精確位置、厚度、端點、內容排列與多層 folder geometry OPEN，列入 component preview，不阻擋語意凍結 |
| A-14 | Folder/History/Start 滾輪路由 | SPECIFIED | §3.4.1、§3.10.1：各自依命中區／焦點 owner 接收，不跨區攔截；中性 X 區不選軸 | 事件優先級、邊界／慣性／觸控等價細節 OPEN（B/C） |
| A-15 | Folder → Conversation handoff | SPECIFIED | §3.10.2：drop 只加入 pending attachment；copy/reference semantics；不自動送出、不自動授權 AI；來源不變 | handoff service API、snapshot/version pin 與 limits 的具體 schema 在 C/E/F 定義 |
| A-16 | App 與 OS trust boundary | SPECIFIED | §2.2、§3.2、§6：SystemRail/SystemOverlay 由 OS 持有；App 不得覆蓋或仿冒；AI 無 compositor/OS surface authority | Trust marker 視覺識別與實際 capability schema OPEN（C/E） |
| A-17 | OS / Presentation / App 資源優先級 | SPECIFIED | `docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md`；master §1.2：OS critical > Presentation continuity > ordinary apps；保留 LKG 與最低控制預算 | 空間組件各自最低保留預算與 degradation state OPEN（F） |
| A-18 | Keyboard / touch / semantic alternatives | SPECIFIED | §2.3、§3.7–3.8、§3.10：圖形空間非唯一導航方式；提供列表、搜尋、鍵盤、觸控與語意入口 | 具體 focus order、操作名稱、觸控手勢與 assistive API OPEN（B/E） |
| A-19 | Layered user/expert/engineer entry | OPEN | W4.10b 僅 PROPOSAL；三層資訊揭露、對應文件入口尚未形成正式空間組件契約 | W4.10b 待 A1 對齊後另行設計；不得把入口層級當權限 |
| A-20 | Component owner/lifecycle/schema completeness | OPEN | Spatial plan §3 為主要 owner 草案；SystemRail/WorkspaceCanvas/FocusAttentionController owner 描述涉及 OS Shell、PresentationSupervisor，部分 component 的 schema、error/cancel/restore contract 未完成 | W4.10a-C 建立單一 owner matrix 與 component contract，不在本切片臆測程序邊界 |
| A-21 | Notification ownership | OPEN | L1/SystemRail 有通知入口；L3 Conversation/History 又列通知與可回溯事件。事件歷史與通知入口可能是不同責任，但規格未明確區分 | A1/C 明確區分 notification event source、surface、history record 與 badge/entry |
| A-22 | Conversation input / IME | OPEN | §3.4.1 明確不猜 Enter 送出；plan acceptance 要求 Enter/Shift+Enter/IME contract，但目前未決 | W4.10a-H 凍結送出、換行、composition、取消與多語輸入行為 |
| A-23 | Privacy / AI context consent | SPECIFIED | §3.10.1–3.10.2：資料夾空間鄰近不構成上下文授權；明確選取／提交／capability validation | History retention、redaction、consent scope 與 revoke schema OPEN（E） |
| A-24 | Theme / reduced motion / contrast | SPECIFIED | Theme A0–A5 已接受 bounded token/adapters/CPU preview；Spatial §3.4/3.9 要求 reduced transparency/motion 與非顏色 cue | 各元件實際 token binding、對比門檻及狀態覆蓋在 D 驗收 |

## 4. Hard conflict review

**CONFLICT：未確認。** 本次沒有找到兩份權威文件對同一空間關係提出互斥的硬性規定。

以下是 OPEN，不得誤寫成已解決的衝突：

1. SystemRail 與 SystemTray 的責任／包含關係不明（A-11）。
2. L1 通知入口與 L3 通知歷史的事件／呈現分工不明（A-21）。
3. PresentationSupervisor 是部分 OS surface 的 continuity/fallback owner，但不是已證明的完整 Shell/Window owner；owner matrix 尚未凍結（A-20）。
4. 不同螢幕形態只有配置方向，沒有座標與響應式映射契約（A-12）。

## 5. 本切片凍結的語意不變式

1. L0–L5 是語意責任分區，不代表固定 Z-order、固定像素位置或每個裝置必須同時顯示六層。
2. OS-owned SystemRail/SystemOverlay 不可由 App 覆蓋、仿冒或清除；SystemOverlay 具有最高 OS 呈現權限。
3. App 擁有內容；OS 擁有表面幾何、焦點、層級、資源與 lifecycle policy。
4. 空間、注意力、工作生命週期是正交維度；視覺淡化／焦點／最小化不能授權或改變程序優先權。
5. X 是兩條斜向軸、四個分支 hit region；整軸切換景深，中心／軸外中性；景深不構成第三導航軸。
6. Start Folder 是 X 中心附近的獨立內容容器，朝對話方向延伸；平行頁籤屬同一 folder component，不增加導航軸。
7. History、Folder viewport、Spatial Start 的輸入路由互不誤攔截；各自由命中區與焦點 owner 決定。
8. Folder drop 只建立待提交附件；來源不變；提交／授權前不得將內容交給 AI/service。
9. 空間位置不是唯一導航入口；鍵盤、觸控、搜尋、語意列表與輔助技術需有等價路徑。
10. OS critical > Presentation continuity > ordinary applications；壓力下保留系統狀態、輸入恢復與 last-known-good，先降級裝飾。
11. L0–L5 與 X/Folder 的語意凍結不授權任何日用主機硬體測試；未來實作先使用純資料／in-memory/mock/replay。

## 6. 明確保留為 OPEN 的決策

- SystemRail/SystemTray 的結構關係、入口與焦點 owner。
- 裝置無關座標模型、anchor、safe area、logical scale、responsive mapping 與 hit-region bounds。
- X 軸角度、排列拓撲、循環／邊界與觸控／鍵盤的精確等價操作。
- Start Folder 的最終幾何、與對話表面的重疊／貼近關係、內部內容布局與多層 folder 呈現。
- Notification event/source/history/surface 的分工。
- 元件唯一 owner、資料 schema、lifecycle、capability、failure/fallback/cancel/retry。
- Focus arbitration、state transition graph、scroll/wheel/gesture priority 與 IME contract。
- W4.10b 三層入口與三套文件入口的空間落點及一致性機制。

## 7. 放行與後續

- 本紀錄接受上述語意不變式與已標記 SPECIFIED 項目作為後續設計基線。
- **W4.10a-A 整體仍為 PARTIAL，不放行 W4.11 WindowManager。** 原因是 A-11/A-12/A-20/A-21 等項目影響 OS surface composition、座標命中與 owner/lifecycle，必須先有明確決議。
- **唯一下一切片：W4.10a-A1 — Coordinate, System Surface & Ownership Resolution。** 只處理 SystemRail/SystemTray、notification ownership、logical coordinate/responsive mapping 與 component owner matrix；不實作 runtime。
- A1 後依 master plan 順序推進 B–I；W4.10b 仍為 PROPOSAL，待 A1/A 對齊後再正式凍結。

## 8. 驗證與限制

- 方法：靜態閱讀現有規格、專項計畫、master plan 與狀態摘要；沒有執行 runtime tests。
- 本紀錄不宣稱任何 UI、WindowManager、compositor、accessibility runtime、input runtime 或硬體能力已實作。
- 本輪沒有執行 pytest、編譯、namespace、mount、L5、VM、Guest、GPU、display、audio 或 input hardware tests。
- 本輪只新增／更新 Markdown 文件；不改程式碼，不 commit/push。

## 9. Source trace

- `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md` §§2.1–2.3, 3.1–3.10.2, 6, 7, 9。
- `plans/MAINSPACE_SPATIAL_DESKTOP_PLAN.md` §§2–8。
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` §§1.1–1.2, 3 W4.10a/W4.10b/W4.11, 4 NEXT。
- `docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md`。
- `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md`。
- `plans/MAINSPACE_THEME_DESIGN_SYSTEM_PLAN.md` W4.10-A0–A5。
