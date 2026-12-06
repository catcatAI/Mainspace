# Spatial Desktop — Component Contracts

**版本：** 0.1  
**日期：** 2026-12-06  
**狀態：** W4.10a-C ACCEPTED（語意／資料責任／生命週期邊界）；具體 API/schema encoding/runtime NOT IMPLEMENTED  
**上位規格：** `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md`  
**前置契約：** W4.10a-A1 `docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md`；W4.10a-B `docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md`

## 1. Purpose and acceptance boundary

本契約把 Spatial Desktop 的邏輯組件逐一映射到唯一 canonical owner；跨契約 state-domain 權威矩陣見 `docs/SPATIAL_CANONICAL_OWNER_MATRIX.md`。定義輸入／輸出類別、狀態權威、生命週期、錯誤／取消／重試／fallback 與 capability boundary，並建立跨組件依賴方向。這是 W4.11 WindowManager、W4.12 Accessibility、W4.13 Input 與後續 Shell runtime 的共同介面前置。

`ACCEPTED` 僅代表語意責任邊界凍結。這不是可直接 import/call 的 Python API、序列化 schema、IPC protocol、程序切分或 runtime 實作；具體欄位型別、wire encoding、error numeric code、capability identifier 與 resource quota 必須在對應 runtime slice 再版本化。

## 2. Shared contract envelope

所有跨組件請求／事件／snapshot 至少須能表達下列語意欄位；實際 schema 可依資料類型精簡，但不得丟失適用的 identity/version/authority：

| Field | Meaning | Rule |
|---|---|---|
| `contract_id`, `contract_version` | 契約識別與版本 | 不相容變更升 major；未知 major fail closed |
| `request_id` / `event_id` | 請求／事件去重與追溯 | 重試不得造成重複副作用；event identity 穩定 |
| `source_owner`, `target_owner` | 呼叫方與目標 owner | 不能由 UI 字串或 App 自報身分建立信任 |
| `object_id`, `generation` | 目標 identity 與生命週期世代 | generation mismatch → stale，不得以同名物件替代 |
| `workspace_id`, `surface_id`, `space_id` | 空間／surface 範圍 | 僅在該契約適用時存在；跨 display 必須攜帶 mapping generation |
| `capability_context` | 已驗證權限上下文／授權引用 | reference only；不得把 UI state 或 restoration token 當 capability |
| `deadline` / `budget` | 時限與 bounded work/resource | 必須有上限；不可接受無界遞迴／解碼／通知 fan-out |
| `payload_ref` / immutable payload | 資料內容或穩定引用 | 優先傳 immutable/versioned refs；避免跨邊界複製任意大 payload |
| `result_state`, `error_class` | 明確成功／部分成功／拒絕／失效結果 | 不可把拒絕、pending 或 fallback 偽裝成成功 |

Owner 產生 canonical state transition；consumer 只能讀 immutable snapshot、訂閱 versioned event 或送出 request。任何 request 都必須由 owner 重新驗證 identity、generation、capability、deadline 與目前狀態。

## 3. Canonical component owner matrix

### 3.1 OS shell and spatial surfaces

| Component | Canonical owner | Inputs | Outputs / owned state | Lifecycle |
|---|---|---|---|---|
| WorkspaceCanvas | OS Shell composition owner | Workspace identity, Theme snapshot, DisplayMapping, scene readiness | Background/anchor composition; neutral fallback selection; no App content authority | Create per workspace/display composition; update by immutable generation; dispose only after replacement/LKG handoff |
| SystemRail | OS Shell system-surface owner | OS status snapshots, navigation requests, NotificationService summary, recovery availability | Persistent system navigation/status surface and stable recovery entry | OS session lifetime; remains available while Tray opens/closes; recover from LKG |
| SystemTray | OS Shell system-surface owner (distinct surface identity) | Explicit user invocation, system status snapshots, NotificationService projection, authorized system actions | Tray presentation state, scoped interaction requests, dismiss/restore transition | Open → active → dismissing → closed; close restores valid focus token; OS recovery may preempt |
| SpatialStart | OS Shell / Workspace Navigator | App/workspace graph projections, user pointer/keyboard/touch navigation, DisplayMapping | X two-axis navigation projection, selected axis and selected node identity | Open/close independent of App lifecycle; mapping generation replacement re-resolves anchors |
| StartFolder | OS Shell folder/navigation owner | Folder node ref, content listing snapshot, selection, handoff request | Folder identity, viewport/parallel-tab presentation, selected item refs | Closed → opening → open → closing; content refresh is versioned; stale folder ref remains visible as stale, not rebound by name |
| ContextDock | OS Shell contextual-action owner; providers own action implementations | Selection identity/version, context snapshot, provider declarations, capability decision | Eligible action list and explicit action request | Appears/disappears without mandatory focus steal; action request revalidates selection/version/capability |
| ConversationHistory | Conversation history service owns records; Shell owns viewport | Immutable conversation/event records, search query, viewport position, NotificationService event refs | Read-only timeline projection, search results, timeline viewport state | Attach/detach view without changing records; history source unavailable → stale/read-only cached projection if valid |
| ConversationComposer | OS Shell composer owner for draft/UI; Conversation service owns submitted messages | User text/edit operations, draft snapshot, pending attachments, IME/input events | Draft state, validation state, explicit submit request; no delivery authority | Empty/editing/ready/submitting/accepted/rejected; draft preserved across History/Overview mode transitions |
| AppCapsule | OS Shell / WorkspaceNavigator projection owner | Registry/Graph App definition + AppInstance snapshots, WindowManager window snapshots | App summary/navigation projection and explicit recall/move requests | Projection tracks source generation; never owns process/runtime or executable |
| ApplicationSurface | WindowManager (W4.11) | App scene, window/workspace state, FocusPolicy decision, DisplayMapping | App surface geometry/visibility/lifecycle projection plus focus-decision reference | Window lifecycle and presentation visibility are separate; App runtime suspended/terminated states remain with App runtime owner; App cannot mutate OS shell surfaces |
| Overview / WorkspaceNavigator | OS Shell owns navigation/overview presentation; Workspace service owns workspace identity/active selection; WindowManager owns window records/membership | Immutable workspace/App/window projections, search and move requests | Overview projection and validated navigation/move requests | Open/close preserves underlying workspace and App state; failed projection returns to prior mode |

### 3.2 Cross-cutting services and adapters

| Component | Canonical owner | Inputs | Outputs / owned state | Lifecycle |
|---|---|---|---|---|
| NotificationService | OS notification service | Authenticated notification submissions, source identity, policy, user acknowledge/dismiss | Canonical NotificationRecord and status transitions; versioned events | Active/acknowledged/dismissed/expired; retention/redaction/durability remain privacy contract |
| ConversationSessionAdapter | Conversation service / session runtime | Explicit submit request, authorized attachment refs, session identity | Message delivery/result events and service status; not desktop geometry/focus | Session-bound; disconnect yields explicit unavailable/retryable result; idempotency key prevents duplicate submit |
| PendingAttachmentSet | OS Shell handoff coordinator owns pending UI refs; resolver owns content access | Folder selection/drop, source refs, target Composer identity, user authorization | Pending/ready/stale/denied/failed attachment entries; submit-ready immutable refs | Add/remove/cancel/resolve/retry/commit; removing entry never deletes source; target loss cancels pending handoff |
| ContentHandoffController | OS-owned handoff policy service | Source owner/ref, target owner/type, explicit user gesture/command, capability context | Accept/reject/partial result; pending attachment references; audit event | Begin → negotiating → accepted/rejected/partial → committed/cancelled/expired; owner loss cancels |
| FolderContentViewport | StartFolder owner | Immutable folder listing snapshot, viewport and scroll input | Visible item projection and viewport cursor | View attach/detach; scroll does not mutate folder data or route to other surfaces |
| FolderFocusController | OS FocusPolicy service; StartFolder supplies focusable targets | Stable target identities, pointer/keyboard/touch events, focus requests | Validated focus transition request and restoration metadata | Scope enters/exits with Folder surface; no independent global focus authority |
| FocusPolicy / FocusAttentionController | OS Input/Focus policy service owns keyboard focus; Presentation adapter owns attention effects | Validated focus requests, overlay policy, accessibility state, Theme motion tokens | Focus decisions/restoration tokens; separate attention/presentation directives | OS session lifetime; focus policy survives App failure; presentation effects may degrade independently |
| AccessibilityInputAdapter | W4.12 Accessibility owns semantic navigation; W4.13 Input owns normalized physical/logical events | Component semantic snapshots, normalized events, user assistive preferences | Semantic navigation/action requests; announcements routed to output policy | Attach/detach per semantic tree generation; never becomes data/action owner |
| DisplayMapping | OS display capability provider (backend later) | Explicit display capability snapshot, safe insets, mapping request | Versioned logical↔output mapping, semantic anchor resolution | Generation replace on mode/hotplug; all render/hit/accessibility geometry in one frame share generation |
| Theme / Art / Motion / Sound | Theme service owns token snapshots; Asset service owns manifests/provenance; Animation/Audio policy owns playback | Theme snapshot, asset refs, motion/audio policy, component semantic state | Immutable token/style refs, prepared asset refs, optional bounded motion/sound cues | Versioned snapshot/resource leases; LKG/fallback; no focus/permission/lifecycle authority |
| PresentationSupervisor | Presentation subsystem | OS scene candidates, resource decisions, asset readiness, frame deadlines | LKG scene/frame, bounded presentation admission/fallback and continuity diagnostics | OS session lifetime; App stall cannot clear LKG; no canonical shell state or global focus ownership |

### 3.3 Ownership corrections and conflict resolution

Static cross-document review found two ownership ambiguities; they are resolved here rather than left as competing authorities:

1. Earlier plan wording grouped `FocusAttentionController` under `PresentationSupervisor`. W4.10a-B establishes that PresentationSupervisor is not the global focus owner. **Resolution:** OS Input/Focus policy service is the sole keyboard-focus authority; presentation attention/opacity/motion is a downstream adapter. PresentationSupervisor owns LKG/continuity only.
2. `ConversationHistory` is described as a Conversation service adapter, while NotificationService owns notification records. **Resolution:** Conversation/history service owns conversation messages and event-log persistence; NotificationService owns notification canonical records. ConversationHistory is a read-only projection that may reference notification event IDs; it cannot rewrite notification state or create a second notification truth.

No other hard contradiction was found in the reviewed A1/B/experience/plan owner descriptions. Missing schemas or unimplemented owners are OPEN, not implicitly resolved.

## 4. Lifecycle contract

### 4.1 Common lifecycle vocabulary

- `uninitialized` → `preparing` → `active` → `degraded` → `closing` → `closed`；非同步準備可進入 `failed`，恢復可由 `degraded`/`failed` 重新準備，但必須建立新 generation。
- Surface 可另有 `hidden` / `visible` / `minimized`，但這些是 presentation states，不等同 service shutdown、process suspend 或 termination。
- Data records 使用各自 domain state，不套用 surface lifecycle；例如 NotificationRecord 的 acknowledged/dismissed/expired 不等於 Tray surface close。
- 所有 owner transition 都需明確 generation；舊 generation 的 event/request 在 replacement 後拒絕或標 stale。

### 4.2 Creation and teardown ordering

1. Resolve owner and immutable dependencies; validate contract version, capability and bounded resource budget.
2. Prepare candidate state/resources without mutating active LKG or canonical records.
3. Validate candidate identity/generation and publish atomically through its canonical owner.
4. Consumers subscribe/read the new immutable snapshot; presentation may lag but must not mix generations.
5. On close, stop new admission, cancel outstanding requests, release capture/focus references, detach projections, then release owned leases/resources.
6. Canonical data deletion/retention is a separate explicit service operation; closing a view never deletes history, notification or source files.

### 4.3 Ownership and dependency invariants

- Exactly one canonical owner per mutable state domain; projections/adapters are read-only except explicit owner-validated commands.
- UI components never directly call another component's private mutable state. They send typed request or subscribe to immutable/versioned output.
- Owner-to-consumer dependency direction only; no circular ownership, no callback that executes arbitrary consumer code while holding owner locks.
- Surface owner may own layout/visibility/focus request intent; FocusPolicy owns actual keyboard focus; WindowManager owns App window identity/geometry/visibility/lifecycle and window-to-workspace membership; Workspace service owns workspace identity/order/active selection; PresentationSupervisor owns LKG/continuity.
- Theme/Art/Motion/Sound are presentation inputs only; none can grant permission, change App lifecycle, move authoritative hit geometry without layout transaction, or alter scheduler priority.

## 5. Error, fallback, cancellation and retry contract

All public component interactions return an explicit outcome. Minimum semantic classes:

| Error class | Meaning | Required behavior | Retry rule |
|---|---|---|---|
| `invalid_request` | Missing/invalid field or impossible transition | Reject before side effects; preserve current state | Only after caller corrects request |
| `unsupported_version` | Contract major/feature unsupported | Fail closed; preserve LKG/current state | Requires compatible caller/provider |
| `denied` | Capability/policy/user authorization absent | No side effect; expose safe reason | Only after new authorization/policy |
| `not_found` / `stale_generation` | Target absent or identity generation changed | Never bind by name/path; invalidate stale refs | Re-resolve via canonical owner and user intent |
| `busy` / `backpressure` | Bounded capacity unavailable | Keep current stable state; do not partially publish | Bounded retry/backoff or explicit user retry |
| `timeout` | Deadline exceeded | Cancel outstanding work; mark uncertain external operation explicitly | Retry only with idempotency key or status reconciliation |
| `cancelled` | User/OS/owner cancelled operation | Release temporary refs/capture; no ghost state | New explicit request |
| `partial` | Some items accepted, others rejected | Report per-item outcomes; preserve rejected items visibly | Retry rejected subset only |
| `unavailable` | Owner/provider/service disconnected | Use valid LKG/read-only fallback; never invent success | Reconnect/re-resolve; bounded attempts |
| `corrupt` / `integrity_failure` | Snapshot/ref/record integrity invalid | Quarantine candidate; do not replace LKG/canonical data | Requires new valid source; no blind retry |
| `internal_failure` | Unexpected owner failure | Isolate component; retain unrelated OS surfaces and data | Restart only with new generation after owner recovery |

**Fallback hierarchy:** valid current owner snapshot → last-known-good immutable projection → OS-owned neutral/read-only fallback → explicit unavailable state. A consumer must not assume ownership takeover when provider fails. OS critical/recovery surfaces must retain a safe entry path independent of ordinary App and AI availability.

**Cancellation:** every asynchronous operation has an owner, request identity, bounded lifetime and cancellation path. Cancellation is idempotent; completion racing with cancellation must be generation-checked before publication.

**Retry:** retry does not duplicate side effects. Mutating requests require idempotency identity and owner-side status reconciliation. No unbounded automatic retries.

## 6. Capability and trust boundary

Capability categories (names are semantic categories, not final identifiers):

- `surface.compose` — submit semantic composition request to OS Shell; cannot create trusted OS surface.
- `surface.focus.request` — request focus; FocusPolicy may deny/preempt.
- `notification.submit` — submit a notification request under source identity and rate/policy limits; does not set trust styling or mutate canonical record directly.
- `notification.acknowledge` / `notification.dismiss` — user-authorized actions mediated by NotificationService.
- `workspace.navigate` / `workspace.move` — request navigation/move through WindowManager owner; does not grant App runtime control.
- `content.reference` — reference a selected source object; does not imply content read.
- `content.read` — separately authorize bounded read through controlled resolver/service.
- `conversation.attach` — add authorized references to a specific Composer pending set; does not submit.
- `conversation.submit` — explicit user-authorized submission to ConversationSessionAdapter.
- `accessibility.navigate` / `accessibility.activate` — semantic navigation/action request; target owner revalidates action and capability.
- `theme.consume` / `asset.consume` / `audio.request` — consume bounded presentation resources under their respective service policies; no system authority.

Rules:

1. App identity, node identity, display name, visual position, hover, focus, drag gesture and Theme metadata are not capabilities.
2. SystemRail/SystemTray/SystemRecovery identity and trusted rendering are OS-owned; Apps cannot register into or overlay their trust namespace.
3. Folder drop creates a reference/attachment candidate only. Content read, recursive directory enumeration, AI context injection and submission each require separate scope/authorization.
4. ContextDock actions are provider-declared, owner-validated and rechecked at execution; a displayed button is not proof of authority.
5. Focus restoration tokens, notification event IDs and workspace navigation tokens are not permission grants.

## 7. Canonical data-flow and dependency direction

| Flow | Authority path | Forbidden shortcut |
|---|---|---|
| System status | OS status providers → immutable status snapshot → SystemRail/SystemTray projections | App writes SystemRail state |
| Notification | App/OS source → authenticated NotificationService submission → canonical record/event → Rail/Tray/History projections | Tray or History maintains competing notification database |
| Context action | selection snapshot → ContextDock provider list → user request → provider owner/capability revalidation → result event | UI invokes arbitrary handler from label or stale selection |
| Conversation | Composer draft → explicit submit request → ConversationSessionAdapter → Conversation service → immutable message/event → History projection | History writes message; drop auto-submits |
| Folder handoff | Folder item ref → ContentHandoffController → source/target/capability checks → PendingAttachmentSet → explicit Composer submit | UI reads arbitrary file; recursive folder read; move/delete source |
| Focus | component focus request → OS FocusPolicy arbitration → focus snapshot/event → presentation attention adapter | hover/opacity/PresentationSupervisor claims keyboard focus |
| App navigation | Graph/Registry projection → WorkspaceNavigator request → WindowManager owner → AppCapsule/Surface projection | AppCapsule owns process or mutates window lifecycle |
| Display geometry | display capability provider → versioned DisplayMapping → layout/hit/semantic geometry in same generation | App/Theme guesses DPI or one component uses stale mapping |
| Theme/assets | Theme/Asset services → immutable token/manifest refs → component adapter → SceneGraph/PresentationSupervisor | Theme changes authority, geometry hit region or App priority |

Dependency direction is acyclic at the authority level: services/owners publish immutable state; surfaces consume and issue requests; Presentation renders projections; Input/Accessibility normalize/route intent but do not become data owners.

### 7.1 Shared input-routing transaction and component-local ownership

The global event-routing precedence is defined once in `docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md` §5.1 (B). C component contracts are subordinate owner-local policies, not alternate global routers:

- OS InputRouter owns event normalization, OS modal/critical scope checks, DisplayMapping-generation validation, capture validation and exact-hit owner selection.
- A component receives an event only after it is selected as the exact owner (or validated capture owner). It may consume, reject or complete the event according to its own local policy; it may not forward an unconsumed event to an unrelated surface.
- `FolderContentViewport` owns scroll position only while it is the exact hit owner. ConversationHistory owns its own viewport scroll only while hit. SpatialStart owns axis wheel navigation only while exactly one current-generation axis region is hit. ComposerDropTarget receives drag/drop only through a valid captured/targeted interaction transaction.
- Spatial Start center/outside-X, ambiguous hit, stale mapping, invalid capture, owner loss and modal exclusion resolve to no component target; they never fall through to History/Folder/Composer.
- Pointer capture is an interaction lease for a specific pointer stream and owner generation. It does not own wheel events, global focus, or unrelated gestures. OS modal/critical preemption or owner/mapping invalidation cancels it and clears transient drag state.
- Gesture recognition must respect OS-reserved gestures and active capture. Gesture cancellation/owner loss is idempotent and cannot leave a ghost drag/drop or scroll transaction.

This contract does not choose physical key bindings, wheel sign, touch thresholds or device gesture mappings; those remain W4.13 profile/runtime details. It does freeze the cross-component precedence and no-fallthrough behavior.

## 8. Explicit OPEN items for later slices

1. Concrete language-level and wire schemas, exact field types, canonical serialization and compatibility negotiation.
2. Final capability IDs, issuer/subject binding, revocation propagation and audit retention.
3. Numeric quotas: max notifications, pending attachments, attachment bytes/count, folder listing page size, event fan-out, action provider count, retry/backoff and deadlines.
4. Durable storage, crash recovery, cross-session retention/redaction and encryption policy for notification/history/drafts.
5. Exact App window lifecycle and Workspace service identity/active-selection implementation (W4.11).
6. Exact semantic tree, focus traversal and announcement output contract (W4.12).
7. Exact normalized event/device/replay contract and gesture precedence (W4.13).
8. Exact Composer/IME commit/cancel/restore and Enter/Shift+Enter behavior (W4.10a-H/W4.13).
9. Exact Spatial Start geometry, axis scroll direction, touch equivalence and folder hit-region fixtures (W4.10a-I).
10. Theme/Art/Motion/Sound asset selection, audio policy integration and final art direction (W4.10a-D/W4.17/W4.14).
11. Component package/process boundaries; this contract defines logical owners only.

## 9. Safety, validation and maturity

- Documentation-only semantic contract. No runtime/source implementation changed.
- No pytest, py_compile, VM, Guest, namespace, mount, L5, GPU, display, audio, input hardware, real filesystem content read or device access performed.
- Future C-derived tests must start with pure in-memory immutable snapshots, synthetic requests/events and fake owners; explicit test node/file allowlist only. Do not run broad pytest discovery or tests with `tmp_path` unless separately reviewed and authorized.
- Daily host remains A-grade protected. No commit/push.
- W4.10a-C ACCEPTED does not release W4.11; D/E/F/G/H/I remain required to close W4.10a.
