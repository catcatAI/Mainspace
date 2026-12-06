# Spatial Composition — Coordinate, System Surface & Ownership Contract

**版本：** 0.1  
**日期：** 2026-12-06  
**狀態：** W4.10a-A1 ACCEPTED（語意／責任契約）；幾何數值與 runtime NOT IMPLEMENTED  
**上位規格：** `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md`  
**稽核紀錄：** `records/W4_10A_A1_COORDINATE_SYSTEM_SURFACE_OWNERSHIP_2026-12-06.md`

## 1. 目的與界線

本文件凍結 Spatial Desktop 的 SystemRail/SystemTray 關係、通知責任、logical coordinate 與 responsive composition 語意，以及主要組件唯一邏輯 owner。它不定義最終像素設計、不選定硬體尺寸、不實作 WindowManager/Shell/Compositor/Input runtime，也不授權任何日用主機硬體測試。

本契約中的 owner 是唯一的**語意權威／狀態責任者**，不是程序、執行緒或 package 邊界。跨契約 state-domain 正規化矩陣以 `docs/SPATIAL_CANONICAL_OWNER_MATRIX.md` 為準。

## 2. SystemRail / SystemTray composition

### 2.1 結構決策

- **SystemRail** 是持續存在的 OS-owned system navigation/status surface。它提供 Start/Workspace 入口、SystemTray 召回入口、簡要系統狀態與恢復入口。
- **SystemTray** 是獨立的 OS-owned system interaction surface，不是 App 平面的一部分，也不是 App 可註冊任意內容的容器。它由 SystemRail 的入口召回，但具有獨立 surface identity、焦點生命週期、內容模型與 dismiss/restore 行為。
- SystemTray 在視覺上可貼附 SystemRail 或依裝置形態轉換錨點；這是 placement policy，不改變其獨立 surface identity。不得把它默認畫成固定右下角或固定尺寸。
- SystemRail 是常駐錨點；SystemTray 是可召回／可收起的互動表面。SystemRail 不因 Tray 開啟而消失，Tray 不取得或取代 Rail 的永久狀態責任。
- OS Shell 是兩者的共同邏輯 owner；SystemRail 與 SystemTray 各自具有 component identity。共同 owner 不等於合併成單一 surface。
- SystemTray 可承載 OS 提供的通知、快速狀態與系統工具入口；各功能仍由其 canonical service 擁有資料與操作政策。Tray 不自行成為通知資料庫或權限 authority。

### 2.2 Focus and trust

- SystemRail 可提供召回 SystemTray 的入口；啟用後，SystemTray 依 OS focus policy 取得其自身的 interaction focus。
- Tray 關閉／失效時，焦點回到先前有效的 OS/App focus target；若該 target 已失效，回到 OS-owned safe focus anchor，不把焦點交給任意 App。
- App surface 不可覆蓋、偽裝、攔截 SystemRail/SystemTray，也不可將自有項目注入系統匣視覺命名空間。
- SystemTray 中的敏感設定、電源、權限與復原操作必須由 OS-owned action path 執行；第三方服務只能提供受 policy/capability 約束的資料或請求。
- Tray 的開啟、關閉、通知更新或動畫不得改變 OS/App scheduling priority、trust 或 capability。

## 3. Notification ownership and projections

### 3.1 Canonical model

- **NotificationService** 是通知事件的 canonical owner，負責 NotificationRecord identity、來源、時間、分類、重要性、有效期、狀態（active/acknowledged/dismissed/expired）、action reference 與 policy filtering。
- 事件來源（App/service/OS）只能透過受驗證的 submission contract 提交通知請求；來源不是顯示 surface 的 owner，也不能指定系統可信外觀。
- NotificationService 保留穩定 event identity 與狀態轉換；SystemRail、SystemTray、ConversationHistory 都是投影／消費者，不得各自複製成互相獨立的通知真相。

### 3.2 Three projections

1. **SystemRail projection**：低密度狀態提示／未讀摘要／召回入口。不得承載長篇通知歷史，也不得成為另一份 notification store。
2. **SystemTray projection**：目前有效通知的可操作列表與系統狀態入口。操作透過 NotificationService/action provider 驗證；Tray 不直接呼叫任意 App handler。
3. **ConversationHistory projection**：按時間回溯的通知與系統事件紀錄，屬 L3 history 的可搜尋／唯讀投影。它可引用相同 NotificationRecord identity，但不能因為顯示在對話附近就自動成為 AI context。

### 3.3 State semantics

- `acknowledged` 表示使用者已確認／讀取；`dismissed` 表示從目前活動列表移除；`expired` 表示來源或 policy 設定的有效期結束。三者不可混為同一狀態。
- 使用者在 Tray 執行 acknowledge/dismiss，透過 NotificationService 更新 canonical state；Rail badge/summary 與 History projection 由同一狀態更新。
- History 中保留事件事實與狀態變更紀錄，不因 Tray dismiss 而刪除歷史。Retention、redaction、跨 session durability 與 AI context consent 另由 privacy/data lifecycle contract 定義。
- 高優先 OS recovery/security alert 可要求 OS policy 保留可達入口；普通 App 通知不可遮蔽或取代 OS critical surface。

## 4. Logical coordinate contract

### 4.1 Coordinate spaces

- **DisplayLogicalSpace**：每個顯示輸出各自擁有的局部邏輯座標空間，原點位於該 logical viewport 左上角，X 向右、Y 向下。多顯示器各自有獨立 space identity，不假設所有面板解析度或縮放一致。
- **WorkspaceLogicalSpace**：工作區內容與空間錨點使用的邏輯座標空間。Workspace 物件位置不直接保存為 physical pixel；顯示時由明確的 workspace-to-display transform 投影。
- **ComponentLocalSpace**：元件內部 layout/hit region 使用的局部邏輯座標。其 transform chain 必須明確、可組合且可逆至所屬 display/workspace space；不可用視覺景深位移偷偷改變 hit geometry。
- 座標單位為 `logical_unit (lu)`。它是 layout contract unit，不等同物理 pixel、DPI、CSS px 或某一固定裝置密度。與 output pixel 的轉換只由 DisplayMapping 提供。

### 4.2 Transform and mapping

- 每個可呈現 surface 必須有明確 `space_id`、`bounds`、`transform_to_parent`、`clip` 與 `z_order_band`（僅在同一 owner/policy domain 內有效）。
- DisplayMapping 明確提供 logical viewport、output scale、safe insets、可用區域與 mapping version。不得從主機型號、EDID 或隱含全域 DPI 猜測。
- Mapping 更新是版本化替換；一幀內所有 hit-test、render geometry、accessibility bounds 必須使用同一 mapping generation，避免畫面與命中區漂移。
- hit testing 使用穩定 logical geometry；動畫、opacity、blur、depth/parallax 只改 presentation，不得改變權威 hit region，除非明確的 layout transaction 同步更新 geometry 與 semantic bounds。
- 跨 display 移動必須明確指定目的 display space 與 transform；不得把某顯示器的 pixel 座標直接複製到另一顯示器。

### 4.4 Atomic DisplayMapping publication transaction

DisplayMapping provider is the canonical authority for mapping identity and generation. OS Shell Composition Coordinator is the transaction coordinator for the composed Shell projection; it does not take ownership of the underlying Conversation, Notification, Folder, App catalog, Theme, Accessibility or Focus canonical state. PresentationSupervisor remains the owner of frame/LKG promotion, not the owner of the semantic composition transaction.

A composition candidate is prepared as an immutable transaction envelope containing at minimum: `composition_transaction_id`, `display_id`, `mapping_generation`, each participating source owner's object/generation/version, Theme version, semantic projection generation, privacy/classification policy generation, and the focus/selection identities that the candidate references. Each participating owner validates its own source state and policy; the coordinator cannot grant consent or mutate source records.

Publication follows one prepare/validate/commit boundary:

1. Prepare render/layout, hit-test, semantic bounds and focus/selection references against the same candidate DisplayMapping generation and compatible source/policy generations. No candidate projection is visible yet.
2. Validate every participant's owner identity, generation, capability/policy freshness, bounds and mapping generation. Any missing, stale, denied or incompatible participant rejects the whole candidate; no best-effort mixed-generation composition is allowed.
3. OS Shell Composition Coordinator atomically swaps the immutable composed projection reference only after all required participants are ready. The coordinator commits composition membership/geometry only; canonical source owners retain authority over their state transitions.
4. PresentationSupervisor may then promote a complete ready frame under its independent lease/LKG contract. Frame promotion is not proof that semantic/source state changed, and semantic commit is not proof of physical display presentation.
5. On prepare failure, cancellation, timeout or stale generation, discard candidate resources and retain the prior valid composition/LKG. Never partially publish render without matching hit/semantic projection, or focus references without current owner validation.
6. A newer privacy revocation/classification or consent expiry fences the candidate immediately and redaction takes precedence over visual LKG. Old policy generations can never be restored as part of rollback.

FocusPolicy remains the sole owner of actual keyboard focus. The composition transaction may carry a focus target reference and request a validated transition, but it cannot commit keyboard focus by itself. Accessibility owns its semantic navigation cursor; the transaction only ensures its published semantic bounds correspond to the same mapping generation.

### 4.3 Safe area and anchors

- `safe_insets` 由 OS display/layout capability provider 提供；它描述系統保留區、遮擋區與輸出可用區，不由應用自行推算。
- Anchor 使用語意識別（例如 `workspace.center`、`display.edge.start`、`conversation.leading`、`system.rail`），不可把 anchor 固化為某個螢幕角落的 pixel 常數。
- Anchor resolution 輸出 bounds、alignment、available extent 與 mapping generation；空間不足時依 component-specific fallback policy 收納／重排，不可彼此覆蓋或讓 OS recovery 入口消失。
- SystemRail 可依裝置形態在可用邊緣改變位置；SystemTray 的預設 anchor 是 SystemRail 的召回錨點，Tray 展開 bounds 需在 safe area 內解析。
- Start Folder 朝 Conversation 方向延伸的語意關係保持不變；實際 anchor pair、間距與跨 display 行為仍由 Spatial Start component geometry slice 定義。

## 5. Responsive composition

- Responsive policy 以可用 logical extent、aspect relation、input modality、safe insets、文字放大需求與 accessibility settings 為輸入；不可只依裝置名稱或硬編碼螢幕型號。
- 定義三類配置模式：`expanded`（空間充足，主要 surface 並列）、`compact`（次要 surface 收納為可召回入口）、`constrained`（保留 OS critical/recovery 與主要工作內容，其餘改用順序化／列表導航）。模式是語意 profile，不代表已選定數值 breakpoint。
- Profile transition 必須保留 component identity、focus target、scroll position、draft 與 pending attachment state；不得因收納／重排而丟失使用者工作狀態。
- SystemRail/SystemTray/ConversationComposer/OS recovery 必須在所有 profile 保持可達；小螢幕不代表刪除系統入口。
- 文字放大、high contrast、reduced motion/transparency、RTL 與不同語言長度可觸發 reflow；不可只縮小字體或裁切關鍵操作。
- Breakpoint 數值、優先壓縮順序、最小觸控目標與 X 軸實際角度／排列仍 OPEN，需在 W4.10a-D/G/I component preview/replay 中以明確 logical fixtures 驗收。

## 6. Component ownership matrix

| Component / service | 唯一邏輯 owner | 其他參與者 | Owner 不負責／邊界 |
|---|---|---|---|
| WorkspaceCanvas | OS Shell Composition Coordinator（OS Shell） | PresentationSupervisor、Theme | 不持有 App 內容、程序狀態或 display device |
| SystemRail | OS Shell | NotificationService、Workspace service、Power/Recovery services | 不持有通知 canonical store；不執行 App action |
| SystemTray | OS Shell | NotificationService、authorized system providers | 不成為任意 App plugin container；不持有各服務 canonical data |
| NotificationRecord/state | NotificationService | OS/App notification producers、Rail/Tray/History projections | producer 不擁有 system surface；projection 不複製真相 |
| ContextDock frame/placement | OS Shell | authorized action providers | provider 不決定 shell geometry/focus/trust |
| Context action execution | 各 capability-authorized provider | OS Shell action broker | Dock 不自行授權或執行任意 action |
| ConversationHistory view | Conversation service adapter | NotificationService event projection、History store | 不控制 Composer draft 或 input focus |
| Conversation/history event records | Conversation/History service | OS event publishers | view 不成為 canonical storage；AI context 另需 consent |
| ConversationComposer | OS Shell | Conversation service adapter、Input/IME adapter | 不擁有訊息送達／持久化權威；不猜 Enter/IME 行為 |
| PendingAttachmentSet | OS Shell handoff coordinator | bounded file/content resolver、Conversation service | drop 不自動讀取／送出／授權；來源不變 |
| ApplicationSurface geometry/visibility/lifecycle | WindowManager（W4.11） | App scene/runtime、Presentation、FocusPolicy | App 不擁有 window geometry/lifecycle；FocusPolicy owns actual keyboard focus |
| AppCapsule/navigation projection | Workspace Navigator（W4.11） | Registry/Graph adapter | 不成為 App process/runtime owner |
| Focus/attention policy | OS Input/Focus policy service（後續 W4.10a-B/W4.13 contract） | PresentationSupervisor、Accessibility | PresentationSupervisor 執行 presentation continuity，不單獨擁有全域 input focus arbitration |
| WorkspaceNavigator presentation | OS Shell / WorkspaceNavigator surface owner | Workspace service 與 WindowManager 的 immutable projections、Graph/Registry catalog | 不擁有 workspace identity 或 window lifecycle；不持有 App executable/runtime authority |
| Accessibility semantic/navigation | Accessibility subsystem（W4.12） | component owners/Input | 各 component owner 提供語意；Accessibility 不取代資料／action owner |
| DisplayMapping/safe insets | OS display capability provider（contract only; backend later） | Presentation/layout | 不由 App 或 Theme 猜硬體密度／尺寸 |
| Theme/style tokens | Theme service | All visual components | Theme 不擁有 geometry, focus, trust, permissions, lifecycle |
| Scene/frame continuity | PresentationSupervisor | OS Shell, compositor/backend later | 不取代 Shell component ownership 或 WindowManager |

## 7. Owner authority and lifecycle rules

- 每項 canonical state 只有一個邏輯 owner；其他元件透過 immutable snapshot、versioned event 或 authorized request 讀取／請求變更。
- Surface owner 負責 component identity、composition bounds、visibility policy、focus request、dismiss/restore policy 與 failure fallback；資料 service owner 負責 canonical records/state transitions。
- PresentationSupervisor 負責 presentation session/resource/fallback/LKG continuity；它不因此取得所有 Shell component 的業務狀態 owner 權。
- WindowManager（W4.11）將擁有 App window identity/geometry/visibility/lifecycle 與 window-to-workspace membership；Workspace service owns workspace identity/order/active selection；OS FocusPolicy owns actual keyboard focus。
- owner failure 時採 last-known-good/read-only/fallback；不得由非 owner 自動接管 canonical state，也不得將 trust/action authority 降級交給 App。

## 8. Explicitly open for later slices

1. Numeric responsive breakpoints、safe-area minimums、minimum touch target 與 compression priority。
2. SystemRail/SystemTray 最終視覺位置、尺寸、動畫、同時多 Tray policy 與多 display placement。
3. Notification retention/durability/redaction、跨 session policy、grouping/rate-limit 與 AI context consent schema。
4. DisplayMapping backend 的真實來源、hotplug/mode change transaction 與 multi-display workspace spanning policy。
5. X axis angle/track topology、Start Folder exact anchor pair/geometry、component overlap avoidance fixtures。
6. Focus arbitration state machine、keyboard/gesture routing precedence、IME/Enter/Shift+Enter contract。
7. 每個 owner 的具體 typed schema/API、capability names、error codes、retry/cancel semantics，交由 W4.10a-B/C/E/H/I 分片完成。

## 9. Safety and maturity

- 本文件只定義資料／語意契約；無 Shell、WindowManager、Compositor、Input、DisplayMapping backend 實作。
- 未執行測試、VM、Guest、namespace、mount、L5、GPU、display、audio、input hardware 或任何硬體操作。
- 未指定任何實體顯示器尺寸、DPI、刷新率、EDID 或裝置能力。
- 日用主機保持 A 級硬體保護；未來僅可先做純資料、in-memory、mock/replay 驗證。
