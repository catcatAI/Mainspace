# Spatial Desktop — State & Focus Contract

**版本：** 0.1  
**日期：** 2026-12-06  
**狀態：** W4.10a-B ACCEPTED（狀態／焦點語意）；輸入 runtime、IME 與數值策略 NOT IMPLEMENTED  
**上位規格：** `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md`  
**前置契約：** `docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md`（W4.10a-A1）

## 1. Purpose and boundary

本契約凍結空間桌面的狀態維度、主要體驗模式、OS overlay 仲裁、焦點權威與狀態轉換不變式。它是 W4.11 WindowManager、W4.12 Accessibility、W4.13 Input 的共同語意前置。

本文件不實作 WindowManager、global input router、IME、keyboard shortcut、pointer device、accessibility runtime 或 UI。具體 key binding、gesture mapping、IME Enter/Shift+Enter 行為、timeout 與動畫時長仍由 W4.10a-C/D/E/H/I 及 W4.12/W4.13 細化。

## 2. State is orthogonal, not one giant enum

桌面狀態不得以單一 enum 混合工作模式、焦點、通知、overlay 與應用生命週期。Canonical state 由下列正交維度組成：

1. **Workspace mode**：`ambient`、`focus`、`context`、`history`、`overview`，一次一個主要模式。
2. **OS overlay stack**：零至多個由 OS policy 管理的系統表面；每個 overlay 有獨立 identity、owner、modal scope 與 dismiss/restore policy。
3. **Keyboard focus target**：每個有效 input scope 至多一個可接收鍵盤／文字輸入的 target；全域仲裁只允許一個 active keyboard focus owner。
4. **Pointer state**：hover target 與 pointer capture 分離；hover 不等於 keyboard focus。Capture 僅在有效 pointer interaction transaction 期間存在。
5. **Accessibility navigation state**：semantic navigation cursor 與 keyboard focus 可以協作，但不能假設兩者永遠是同一個 target。
6. **Attention/visibility state**：prominence、opacity、motion、pinned/quiet presentation 是呈現屬性，不是 focus、permission 或 process priority。
7. **Application lifecycle state**：running/hidden/minimized/suspended/terminated 由 WindowManager/runtime 契約管理，不由 workspace mode 推導。

`system_recovery` 不是普通 workspace mode，而是 OS-owned critical overlay/policy state，可在任何 workspace mode 上出現。它不得被 App 關閉、覆蓋或降級。

## 3. Workspace modes

| Mode | Meaning | Entry / exit semantics | Must preserve |
|---|---|---|---|
| `ambient` | 工作區為主，沒有單一 App 被指定為主要視覺工作焦點 | 初始／返回基底；使用者召喚工作或選取物件可離開 | workspace identity、system rail、drafts、app state |
| `focus` | 一個主要工作 surface 被凸顯 | 使用者明確選取／召回 surface；切換 target 不終止其他 App | 非作用 surface 可見／可召回；原 focus history 可恢復 |
| `context` | 對目前選取物顯示 contextual actions | selection 與 capability 驗證成功後進入；selection 清除或取消後返回前一 mode | 原 keyboard focus 除非使用者明確啟動 Dock action；selection identity/version |
| `history` | Conversation/notification/event history 以回溯檢視為主 | 使用者明確開啟；關閉返回進入前 mode 與可恢復 viewport | Composer draft、pending attachments、history cursor/scroll |
| `overview` | 顯示 workspace/app nodes 的導航與管理投影 | 使用者明確召喚；選取 node 返回相應 workspace/focus | App runtime state、各 workspace identity、focus restoration token |

模式切換不得隱含 minimize/suspend/terminate、資料分享、AI context consent、capability grant 或排程優先權變更。`context` 可作為主要 mode，但 ContextDock 也可在其他 mode 以非模態、無焦點竊取方式顯示提示；兩者不可混為一談。

## 4. Focus ownership model

### 4.1 Focus classes

- **Keyboard focus**：接收鍵盤、文字與一般 focus-scoped command 的唯一 active target。
- **Pointer hover**：指標目前命中的穩定 logical hit region；只影響 hover presentation 與 Spatial Start 軸選擇，不取得 keyboard focus。
- **Pointer capture**：一次拖曳／按住操作期間由已驗證的 interaction owner 暫時持有；不得跨越 owner destruction、cancel 或 OS preemption。
- **Accessibility cursor**：在 semantic tree 中移動的導航位置；執行 action 時必須經目標 owner/capability 驗證。
- **Visual attention**：焦點以外的顯著度排序；不能假裝成 focus。

### 4.2 Single active keyboard focus and scoped modal focus

- 全系統同一時刻只有一個 active keyboard focus owner；該 owner 可是 OS system surface、Composer 或 App surface。
- 非模態 overlay 不自動搶走 keyboard focus；它可 announce、顯示提示並提供明確啟動入口。
- 使用者明確啟動 SystemTray 時，Tray 取得其獨立 surface 的 keyboard focus；關閉時依 restoration token 返回先前仍有效的 target，否則返回 OS-owned safe focus anchor。
- OS critical security/recovery overlay 可依 policy 強制取得 focus；若只是非阻斷警告，則不得無故打斷文字輸入。是否阻斷由 alert severity/action contract 決定，不由動畫或顏色決定。
- Modal overlay 的 focus scope 限於該 overlay 與其明確授權的子項；背景 target 不得收到鍵盤／action event。Modal 關閉、取消或失效後，恢復先前有效 target；若失效則回 safe anchor。
- 一般 App 不可建立 OS-global modal、偽造 OS focus ownership，或攔截 SystemRail/SystemTray/SystemOverlay。App modal 僅能限制於自身授權 surface scope。

### 4.3 Focus request arbitration

Focus request 只有在以下條件全部成立時才可提交：target 存在且可見／可召回、owner 仍有效、surface 未被更高優先 OS modal 遮蔽、target 可接受該類輸入、capability/policy 允許。否則拒絕並保留目前有效 focus。

仲裁順序：

1. OS critical recovery/security modal（僅在 policy 指定為 blocking 時）。
2. 使用者明確啟動的 OS-owned modal surface（例如 SystemTray 的互動內容）。
3. 使用者明確選取的 ConversationComposer 或 App surface。
4. OS navigation/control surface 的明確 focus request。
5. 自動／預測性 focus request 一律不得覆蓋有效使用者 focus；未來若允許，只能在 target 已失效或使用者明確設定的情境下作為 fallback。

這是仲裁語意，不是 thread scheduler、CPU priority 或 presentation z-order。

### 4.4 Focus restoration token

每次會暫時改變 focus scope 的 OS overlay/模式轉換，保存 bounded restoration token：`previous_target_id`、`owner_id`、`workspace_id`、`surface_generation`、`focus_scope_id`。恢復時必須重新驗證 target identity/generation/visibility/permission；不得只憑相同名稱或舊座標恢復。Target 已消失、被撤權或 generation 過期時，使用 OS safe focus anchor。Token 是短期導航狀態，不是 capability 或存取憑證。

## 5. Input routing invariants

- Keyboard/text events 送往 active keyboard focus target；不以 pointer hover、透明度、視覺景深或最近一次 render order 猜測。
- Pointer hit testing 使用 A1 同一 DisplayMapping generation 的穩定 logical geometry；depth/parallax/opacity 不得暗中移動 hit region。
- Pointer capture 在 pointer-up、cancel、owner loss、target invalidation 或 OS critical preemption 時結束；取消必須清除暫存 drag state，不得留下幽靈 drop。
- Spatial Start 的四個分支仍只選兩條軸；hover 軸選擇不自動把 keyboard focus 從目前 Composer/App 移走。明確啟動某個導覽節點後才轉移 keyboard focus。
- FolderContentViewport、ConversationHistory、Spatial Start 與 ComposerDropTarget 依各自 hit region/interaction transaction 接收事件；非目標區不得攔截。事件路由 precedence 由本節定義為共同仲裁契約，C/I 細化各 owner 的 local policy，不得另創全域順序。

#### 5.1 Ordered pointer / wheel / gesture routing transaction

Every spatial pointer, wheel or gesture event is resolved by one OS InputRouter transaction; component-local policies run only after one target owner has been selected. The order is:

1. **OS scope and preemption:** apply OS critical/recovery policy and the topmost active OS modal scope first. A blocking scope rejects events outside its permitted descendants. OS preemption cancels any incompatible pointer capture before routing continues.
2. **Mapping freshness:** validate the event's DisplayMapping identity/generation against the currently published mapping. A stale, unknown or mixed-generation event is rejected/deferred to the safe neutral state; never hit-test using a newer transform against old event coordinates.
3. **Existing pointer capture:** for a pointer stream that already has capture, route only to that capture owner if owner identity/generation is current, capture scope is allowed by the active modal, and the mapping transaction is compatible. Capture may receive move/up outside its original hit region; it does not grant wheel ownership. Invalid capture is cancelled and its transient state cleared.
4. **Exact hit owner:** without a valid capture, hit-test the current event against stable logical hit regions from the validated mapping generation. Resolve exactly one canonical interaction owner. Ambiguous overlap is rejected to neutral/no target; visual depth, render order, opacity and nearest-neighbor guessing cannot break ties.
5. **Owner-local policy:** deliver the event only to that owner. The owner may interpret wheel/gesture as local scroll/navigation if its contract permits. A target that declines/does not consume the event does not cause fallthrough to an unrelated surface.
6. **Neutral/no-target behavior:** if no exact owner exists (including Spatial Start center/outside-X), do not route to History, Folder, Composer or another surface by fallback. Explicit user navigation/accessibility commands use their own semantic command route, not pointer hit fallthrough.

Wheel events are not inherited by pointer capture. A wheel event is routed by current modal scope, current mapping and exact hit owner, then the selected owner's local wheel policy. Gesture recognition must first respect OS gesture reservations and active capture; cancellation, owner loss, mapping replacement or modal preemption ends the gesture and clears transient state idempotently. Keyboard/text events remain routed to the active keyboard-focus target under §4 and are not hit-tested by pointer position.
- IME composition 是輸入 transaction；focus change、overlay activation、mode change 不得靜默提交半成品文字。具體 commit/cancel/restore policy 留待 W4.10a-H/W4.13。
- Escape、Enter、Tab、方向鍵等按鍵的具體綁定不在本切片猜定；OS modal dismissal、Composer submission 與 IME composition 必須在 H/C/W4.13 協調後凍結。

## 6. Transitions and failure behavior

所有 transition 先驗證目標與 owner，再原子更新 mode/focus/overlay references；呈現更新可延後，但不可先顯示成功再補授權。

| Event | Required transition | Failure/fallback |
|---|---|---|
| User selects App surface | `focus` mode + validated App keyboard focus | 保留原 focus；顯示可理解拒絕原因 |
| User opens SystemTray | Push Tray overlay/scope；focus Tray | Tray 無法建立則保留 Rail focus/anchor，不影響 workspace |
| User dismisses Tray | Pop overlay；restore valid focus token | Token invalid → OS safe focus anchor |
| User selects object | Update selection; ContextDock may appear non-modally | Provider/capability failure → no action; selection remains or clears by owner policy |
| User opens History | `history` mode; preserve Composer draft/attachments | History view failure → return prior mode; canonical records unchanged |
| User opens Overview | `overview` mode; preserve per-workspace state | Overview failure → prior mode; no App lifecycle change |
| OS blocking recovery event | OS critical overlay preempts focus according to policy | retain LKG and safe recovery path; App cannot dismiss |
| Focus target disappears | invalidate focus and restoration tokens referencing its generation | nearest valid OS safe anchor; never focus arbitrary App |
| App stalls/crashes | isolate its surface; clear only invalid focus/capture references | preserve shell, other Apps, system state and LKG |
| Display mapping generation changes | re-resolve semantic anchors and hit geometry atomically | retain last valid composition; never mix mapping generations |

## 7. Visibility, attention and lifecycle separation

- Focus mode may increase visual prominence, but prominence does not create keyboard focus unless a validated focus transition occurs.
- A surface can be visually prominent without keyboard focus (e.g. passive notification); a surface can retain keyboard focus while visually subdued only if it remains perceivable and operable.
- `opacity`, blur, depth, animation, pinning and reduced-motion variants cannot change focus ownership, authorization, trust, app lifecycle or scheduler priority.
- Hidden/minimized surfaces are not keyboard focus targets. Restoring a minimized surface is an explicit WindowManager transition; it does not imply process resume/launch semantics beyond its lifecycle contract.
- App crash/stall cannot clear WorkspaceCanvas, SystemRail, SystemTray safe entry, OS recovery surface or other App state. PresentationSupervisor remains continuity/LKG owner, not global focus owner.
- OS critical > Presentation continuity > ordinary Apps remains the global resource priority. Under pressure, preserve active OS focus/recovery and minimum input responsiveness before decorative motion or background App work.

## 8. Accessibility and privacy invariants

- Every focusable/activatable surface exposes stable semantic identity and state; visual coordinates are not the sole navigation model.
- Keyboard focus, accessibility cursor, selection and hover have distinct semantic states; state announcements must not rely on color or animation alone.
- A modal focus scope must expose its boundary and an accessible exit/recovery route when dismissal is allowed. Blocking OS recovery remains reachable and cannot be hidden by App content.
- Opening History does not grant AI context consent. Folder selection, focus, hover, proximity or drag preview do not grant content-read permission.
- Focus restoration tokens and navigation state contain identifiers only; they must not embed file contents, notification payloads or capability grants.

## 9. Explicitly OPEN for C/D/E/H/I and downstream work

1. Concrete component typed schemas, action APIs, error codes, cancellation/retry and owner lifecycle details (C).
2. Opacity/contrast thresholds, pinning, reduced-transparency/motion and attention priority presentation (D).
3. Semantic tree structure, keyboard traversal order, screen-reader announcements and privacy/retention/redaction/consent schema (E).
4. Conversation Composer Enter/Shift+Enter/IME composition commit/cancel/restore and History viewport behavior (H + W4.13).
5. Spatial Start X-axis geometry, scroll/wheel/gesture precedence, keyboard/touch equivalence and Folder focus transitions (I).
6. Numeric timing, debounce, animation duration, focus timeout and device-specific behavior (D/G/I/W4.13).
7. WindowManager's concrete App window identity/geometry/visibility/lifecycle implementation (W4.11); actual keyboard-focus arbitration remains OS FocusPolicy-owned. Accessibility runtime (W4.12), Input runtime/device identity/replay (W4.13).

## 10. Safety and maturity

- This is a documentation-only semantic contract; no runtime or source code was changed by this work package.
- No pytest, py_compile, VM, Guest, namespace, mount, L5, GPU, display, audio, input hardware or filesystem integration tests are authorized or performed.
- Future validation must begin with pure in-memory state transition models and synthetic/replay events; daily host hardware remains protected under A-grade boundary.
- ACCEPTED means state/focus semantics are frozen, not that focus arbitration or desktop UI exists.
