# Mainspace Spatial Desktop — 專項實作計畫

**狀態：** W4.10a-A1/B/C/D/E/F/G/H/I 個別 ACCEPTED；整合 semantic/specification gate ACCEPTED；W4.10a-GATE-REMEDIATION-01 ACCEPTED；無 Spatial runtime
**排序權威：** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
**正式設計：** docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-UX-002；R-UX-003；R-UX-004；R-UX-005；R-UX-006；R-AI-001（Conversation continuity）**。
- **階段對應：** W4.10a-A–I 與 remediation：A/B/C 查 Workspace/Conversation/Start；D/E 查 Focus/Input；F/G 查 App lifecycle/fallback；H/I 查 Accessibility/privacy/help；AI context continuity 以 W5.0 contract 為準。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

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
| ConversationHistory | Conversation service owns conversation records；NotificationService owns notification records | event/history records | 可搜尋、只讀歷程投影；不建立第二份 notification truth |
| ConversationComposer | OS Shell + service adapter | input/draft/attachments | 輸入、草稿、明確送出 |
| ApplicationSurface | WindowManager | app scene + window state | 受 OS 管理的應用呈現表面 |
| AppCapsule | Workspace Navigator | registry/runtime state | App 節點摘要、召回與工作區移動 |
| FocusPolicy / FocusAttentionController | OS Input/Focus policy（keyboard focus authority）；Presentation adapter（attention effects） | focus + policy + accessibility | 焦點仲裁由 OS policy 持有；顯著度、透明度與動態僅為下游呈現 |
| WorkspaceNavigator | OS Shell presentation owner | Workspace service、WindowManager、Registry/Graph immutable projections | Overview、分組、搜尋、移動、恢復 request surface |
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

**W4.10a-A1/B/C/D/E/F/G/H/I 個別 ACCEPTED；整合 semantic/specification gate ACCEPTED；原始 GR-01/02/03 blockers 已修補並通過 focused static re-review。W4.11-A contract/design 已放行；W4.11 runtime 仍受 G1/G2、typed schema 與獨立 scope review 約束。** SystemRail 常駐、SystemTray 獨立 OS surface；NotificationService 擁有 canonical notification state；Display/Workspace/Component logical spaces、safe-area/semantic-anchor 與 responsive profiles 已定義；主要組件 canonical owner matrix 已建立。數值 breakpoint、最終幾何、focus/input/IME、typed API/schema 細節仍 OPEN。證據見 `records/W4_10A_A1_COORDINATE_SYSTEM_SURFACE_OWNERSHIP_2026-12-06.md` 與 `docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md`。**H 已凍結 Conversation Timeline／Composer 契約**（`docs/SPATIAL_CONVERSATION_TIMELINE_CONTRACT.md`；12 invariants、18 scenarios；僅 SPECIFIED，非 runtime）。**I 已凍結 Spatial Start／Application Navigator 契約**（`docs/SPATIAL_START_NAVIGATOR_CONTRACT.md`；12 invariants、20 scenarios；僅 SPECIFIED，非 runtime）。**Gate review 原始結果 BLOCKED；本輪已將 H/I 逐項追溯補入 G，並新增 D/F 與 input routing combined scenarios；G 現在仍是 specification only。** G 原始 acceptance 已凍結 A–F 測試模型；remediation 已擴充為 A1/B/C/D/E/F/H/I traceability、29 個 G fault-injection scenarios、明確上游測試白名單與 A 級安全界線；不宣稱 Spatial runtime 已通過測試。F 已凍結資源優先級、既有 Presentation pipeline 對齊、LKG 與 privacy/consent freshness、故障降級與 generation-aware recovery。E 已凍結 semantic tree、非空間導航、assistive action ownership、content classification、分階段 consent、History/attachment redaction 與 revocation；不得先寫 WindowManager 或 UI runtime。

- A — Spatial composition spec：A0/A1 語意與責任契約 ACCEPTED；數值幾何仍 OPEN。
- B — State & focus contract：Ambient/Focus/Context/History/Overview/System-Recovery 狀態、正交 state dimensions、focus arbitration/restoration、overlay/modal 與 failure transitions；**ACCEPTED**。契約：`docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md`；驗收：`records/W4_10A_B_STATE_AND_FOCUS_CONTRACT_2026-12-06.md`。
- C — Component contracts：輸入輸出、owner、lifecycle、error/fallback、capability、dependency direction 與 owner conflict resolution；**ACCEPTED**。契約：`docs/SPATIAL_COMPONENT_CONTRACTS.md`；驗收：`records/W4_10A_C_COMPONENT_CONTRACTS_ACCEPTANCE_2026-12-06.md`。
- D — Visibility & motion policy：opacity、contrast、reduced motion/transparency、pinning、attention presentation 與 resource-pressure degradation；**ACCEPTED**。契約：`docs/SPATIAL_VISIBILITY_AND_MOTION_POLICY.md`；驗收：`records/W4_10A_D_VISIBILITY_AND_MOTION_POLICY_2026-12-06.md`。
- E — Accessibility & privacy：semantic tree、keyboard traversal、screen reader、history privacy、AI context consent；**ACCEPTED**。契約：`docs/SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md`；驗收：`records/W4_10A_E_ACCESSIBILITY_AND_PRIVACY_ACCEPTANCE_2026-12-06.md`。
- F — Resource & continuity：OS critical > Presentation continuity > apps；既有 P1–P6b/Theme pipeline 對齊、LKG freshness、bounded work、failure/degradation/recovery；**ACCEPTED**。契約：`docs/SPATIAL_RESOURCE_AND_CONTINUITY_CONTRACT.md`；驗收：`records/W4_10A_F_RESOURCE_AND_CONTINUITY_ACCEPTANCE_2026-12-06.md`。
- G — Test & acceptance model：18 項 shared invariants、29 個 G fault-injection scenarios、A1/B/C/D/E/F/H/I traceability（含 H/I per-invariant rows）、G0–G4 maturity 與 audited upstream test allowlist；**ACCEPTED（test specification only）**。契約：docs/SPATIAL_DESKTOP_TEST_AND_ACCEPTANCE_MODEL.md；驗收：records/W4_10A_G_TEST_AND_ACCEPTANCE_MODEL_2026-12-06.md。
- H — Conversation Timeline：canonical owner／跨來源排序、縱向時間序列、Timeline Rail、viewport fade、Composer 獨立生命週期、Enter/Shift+Enter/IME transaction、virtualization generation safety、privacy/accessibility/continuity；**ACCEPTED（semantic/design contract only）**。契約：`docs/SPATIAL_CONVERSATION_TIMELINE_CONTRACT.md`；驗收：`records/W4_10A_H_CONVERSATION_TIMELINE_ACCEPTANCE_2026-12-06.md`。
- I — Spatial Start / Application Navigator：**ACCEPTED（semantic/interaction contract only）**；凍結 X 雙軸／四分支映射、中心中性區、整軸景深、穩定 hit region、wheel routing、selection/activation/focus 分離、鍵盤／觸控／語意列表等價、Start Folder 與 SystemTray owner 隔離。契約：`docs/SPATIAL_START_NAVIGATOR_CONTRACT.md`；驗收：`records/W4_10A_I_SPATIAL_START_ACCEPTANCE_2026-12-06.md`；12 invariants、20 scenarios。

### W4.10a-A 稽核狀態（2026-12-06）

- L0–L5、X 雙軸核心語意、Start Folder 主體／平行頁籤、Folder → Conversation pending-attachment handoff、OS/App trust boundary：`SPECIFIED`。
- SystemRail/SystemTray 包含關係、responsive logical coordinate mapping、notification ownership、完整 component owner/lifecycle/schema、部分 focus/input/IME contract：`OPEN`。
- 本輪未確認硬性互斥規格（`CONFLICT`：none identified）；OPEN 不等於衝突已解決。
- W4.10a-A 整體狀態 `PARTIAL`，不放行 W4.11。A1 已 ACCEPTED；後續依 B/C/D/E/F/G/H/I 順序推進。
- 詳見 `records/W4_10A_A_SPATIAL_COMPOSITION_CONTRACT_AUDIT_2026-12-06.md`。

## 5.1 W4.10a Full Gate Review（歷史結果：BLOCKED；已進入 remediation）

本工作包已完成 A1/B/C/D/E/F/G/H/I 的整合一致性、依賴與成熟度稽核。原始 Gate 結果 BLOCKED（GR-01/02/03）；後續修補進度與 focused re-review 由 §5.2 追蹤。完整原始結果見 `docs/SPATIAL_DESKTOP_CROSS_CONTRACT_GATE_REVIEW.md` 與 `records/W4_10A_FULL_GATE_REVIEW_2026-12-06.md`。

1. Canonical owner matrix：逐一核對每個 mutable state 僅一個 owner；投影、service adapter、通知、Timeline、Composer、Start Folder、Spatial Start、SystemRail/SystemTray 不互相搶權。
2. Cross-contract traceability：A1–I 每個 invariant 都有上游來源、下游依賴、失效行為與 G/H/I 對應 scenario；處理重複、衝突與未覆蓋項。
3. Coordinate/focus/input routing：DisplayMapping generation、hit/render/semantic coherence、hover/focus/cursor/selection 正交、History/Composer/Folder/Spatial Start/Tray 事件路由無歧義。
4. Privacy/consent ordering：classification/redaction 先於 render/search/semantic/notification/diagnostics；附件 read、submit、AI context inclusion 分階段授權。
5. Resource/continuity：OS critical > Presentation continuity > apps；LKG、privacy freshness、bounded work、generation fencing 與 recovery 不互相矛盾。
6. Accessibility/degraded profiles：keyboard/touch/screen-reader/list/search 路徑完整；Reduced Motion/Transparency、High Contrast、constrained layout 不改語意。
7. Evidence maturity：逐項標記 SPECIFIED、UPSTREAM-VERIFIED、MODEL-TESTED、INTEGRATION-TESTED、PLATFORM-TESTED；不得把上游測試當 Spatial integration。
8. W4.11 release decision：列出尚未凍結的 numeric geometry、typed API/schema、runtime owner prerequisites 與風險；只有 gate 全部通過才提出 W4.11 release recommendation，不能由文件完成自動放行。

Gate 輸出已建立：整合 owner matrix、cross-contract traceability matrix、缺口／衝突 ledger、最小補件清單與 BLOCKED record。Remediation 已將 F 設為 global resource admission authority、D 限定為 Presentation-local quality policy；B §5.1/C §7.1/I §5.1 凍結單一 input routing transaction；G §6 增加 H/I 24 個 per-invariant rows 與 G-S27–G-S29；A1 §4.4 定義 atomic composition-generation transaction；新增 `docs/SPATIAL_CANONICAL_OWNER_MATRIX.md`。目前只剩 static audit/focused re-review。所有測試範圍仍受 A 級硬體保護；本 gate 僅靜態文件檢查，未執行 runtime/VM/kernel/hardware。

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
- docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md：W4.10a-A1 System surface、notification、logical coordinate、responsive 與 owner 契約。
- docs/PRESENTATION_SYSTEM_ARCHITECTURE.md：OS Presentation 架構與既有 runtime 邊界。
- docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md：OS/Presentation/App 優先權與 last-known-good 約束。
- W4.10a 尚未進入 runtime 實作；不代表完整桌面已存在。


## 5.2 W4.10a Gate Remediation（完成；ACCEPTED）

**W4.10a-GATE-REMEDIATION-01** 僅修補 full gate review 的整合缺口，不開始 runtime：

1. D/F precedence：F 是跨服務的全域 resource admission/priority authority；D 僅定義 Presentation 內部品質降級，不得覆蓋 F。更新 D §8 並在 F 明確引用。
2. Input routing：已在 B/C/I 凍結 modal/critical scope/preemption → current DisplayMapping generation validation → compatible pointer capture（pointer stream only）→ exact hit owner → owner-local scroll/gesture 的單一 transaction precedence；wheel 不由 capture 接管；neutral/outside-X 不 fall through，cancel/owner loss 有明確行為。
3. Traceability：已擴充 G §6 canonical matrix，逐項納入 H-INV-01–12 與 I-INV-01–12，記錄 upstream、downstream、failure oracle、G/H/I scenario IDs。
4. 已將 normalized state-domain owner matrix 提升為 `docs/SPATIAL_CANONICAL_OWNER_MATRIX.md`，明確拆開 view/projection state 與 source-service state。
5. 已在 A1 §4.4 定義 render/hit/semantic/focus projection 共用的 atomic generation-publication transaction envelope、OS Shell Composition Coordinator commit/rollback 邊界；typed wire schema 仍 OPEN。
6. 靜態驗收：owner uniqueness、invariant/scenario ID uniqueness、relative link integrity、唯一 NEXT、whitespace 與 `git diff --check`。

六項文件修補與 focused static re-review 已完成；驗收見 `records/W4_10A_GATE_REMEDIATION_ACCEPTANCE_2026-12-06.md`。W4.10a 整合 gate 以 SPECIFIED maturity ACCEPTED。唯一 NEXT 已移交 W4.11-A。A 級硬體保護不變。
