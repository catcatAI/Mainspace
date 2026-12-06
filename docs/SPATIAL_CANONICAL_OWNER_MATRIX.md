# Spatial Desktop — Canonical State-Domain Owner Matrix

**Work package:** W4.10a-GATE-REMEDIATION-01  
**Date:** 2026-12-06  
**Status:** SPECIFIED — canonical semantic ownership reference; no runtime/package boundaries implied  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**Related contracts:** A1/B/C/D/E/F/G/H/I; `docs/SPATIAL_DESKTOP_CROSS_CONTRACT_GATE_REVIEW.md`

## 1. Governing rules

1. Every mutable canonical state domain has exactly one logical owner. A UI surface, projection, adapter, cache or notification subscriber is not a second owner.
2. Surface/composition state and source-service state are separate domains. The surface owner controls its viewport/placement/interaction intent; the source owner controls records, permissions, delivery and canonical transitions.
3. InputRouter selects an event target; it does not own the target's state. FocusPolicy owns keyboard focus. Accessibility owns semantic navigation. PresentationSupervisor owns frame/LKG continuity. These authorities are not interchangeable.
4. A request is not a state transition. The target owner revalidates identity, generation, capability and policy and acknowledges the result.
5. This matrix defines logical ownership only, not process/package/thread boundaries or implemented runtime.

## 2. Canonical owner matrix

| Mutable state domain | Canonical owner | Read/request participants | Boundary and failure behavior |
|---|---|---|---|
| WorkspaceCanvas composition membership and Shell surface placement | OS Shell Composition Coordinator | PresentationSupervisor, Theme, DisplayMapping, surface owners | Owns composed projection/placement only; not source records, frame LKG or global focus |
| SystemRail/SystemTray surface identity, placement, visibility and lifecycle | OS Shell | NotificationService and OS status/recovery providers | Two distinct surface identities; Tray projection does not own service data |
| Notification records and notification transitions | NotificationService | Rail, Tray, ConversationHistory projections | Projection actions route to NotificationService; no duplicate notification store |
| Conversation messages and canonical per-conversation order | Conversation/History service | Timeline, Composer submit adapter | Timeline is read-only; only service acknowledgement establishes accepted/delivered state |
| ConversationHistory viewport, scroll anchor and local projection state | OS Shell History surface controller | Conversation/History service, NotificationService | Cannot mutate source records, notification state or Composer draft |
| ConversationComposer draft, editing, selection and IME composition | OS Shell Composer owner | Input/IME adapter, Conversation service adapter | Owns draft/UI only; IME and submit acknowledgement remain separate |
| Message creation, durable submit and delivery state | Conversation service/session owner | Composer via authorized submit adapter | Immutable request, idempotency and owner acknowledgement; UI cannot claim delivery |
| PendingAttachmentSet UI references and per-item handoff stage | OS Shell handoff coordinator | ContentHandoffController, bounded resolver | Reference does not imply content read, recursive traversal, submit or AI consent |
| Attachment bytes/metadata read and extraction | Controlled content resolver/service under policy | Handoff coordinator, authorized Conversation service | Separate `content.read` authorization; bounded and source-generation checked |
| Spatial Start surface, axis state, navigation cursor and local selection | OS Shell / SpatialStart controller | Registry/Graph/Workspace immutable projections, InputRouter | No app catalog, executable, process or WindowManager lifecycle ownership |
| Application definition/catalog identity and generation | ApplicationRegistry / Graph Registry | Spatial Start, AppCapsule, WindowManager | Stable owner+ID+version/hash; not a live AppInstance or WindowRef |
| Workspace identity, lifecycle, ordering and active-workspace selection | Workspace service (W4.11 contract owner; runtime not yet located) | WindowManager, Spatial Start, Shell Overview | Stable WorkspaceRef; WindowManager cannot create/rename/reorder canonical workspaces |
| App window identity, geometry, visibility, lifecycle and window-to-workspace membership | WindowManager (W4.11; contract accepted, runtime not released) | Spatial Start/AppCapsule request adapters, Workspace service | No competing owner; App cannot mutate window state directly; actual keyboard focus remains FocusPolicy-owned |
| StartFolder identity, content navigation and viewport | OS Shell folder/navigation owner | FolderContentViewport, catalog/content providers | Folder scroll is local; opening does not authorize content reads |
| Keyboard focus arbitration and restoration | OS Input/Focus Policy | Shell surfaces, App surfaces, Accessibility | Single active keyboard focus owner; restoration token is not capability |
| Pointer capture lease and normalized input routing | OS InputRouter (W4.13 runtime; semantic contract B/C) | Surface owners, Input device adapter | Capture is stream+owner+generation scoped; no wheel ownership; modal preemption cancels |
| Accessibility semantic tree/navigation cursor | Accessibility subsystem (W4.12) | Component owners, InputRouter | Immutable semantic projection; actions revalidated by target owner |
| DisplayMapping identity/generation and safe insets | OS display capability provider | Shell composition coordinator, layout, hit-test, semantic projection | One mapping generation per published composition; backend not implemented |
| Theme token snapshots and asset provenance | Theme service / Asset service | Components, Presentation | Presentation-only; no authority/focus/geometry/priority ownership |
| Scene/frame LKG and presentation continuity | PresentationSupervisor | Shell, compositor/backend later | No Shell business state or global keyboard-focus ownership |
| Global resource admission/priority and protected budgets | Existing Resource Priority / Resource Decision services | Presentation, Apps and OS services | One global arbiter; D is a subordinate Presentation-local quality policy |

## 3. Atomic composition-generation transaction

The OS display capability provider owns DisplayMapping generation. OS Shell Composition Coordinator coordinates one immutable composition candidate. It owns neither source records nor global focus. PresentationSupervisor independently owns frame/LKG promotion. Workspace service owns workspace identity/active selection; WindowManager owns window membership only.

A candidate carries a transaction ID and references to one compatible generation set: DisplayMapping, source owner objects, Theme/assets, semantic projection, privacy/classification policy and referenced focus/selection identities. All participants validate their own state. The coordinator publishes the composed projection atomically only after render/layout, hit bounds, semantic bounds and referenced state agree on the same mapping generation. Any stale, denied, cancelled or incompatible participant rejects the whole candidate; old valid composition remains. PresentationSupervisor may then promote a complete frame, but that does not prove semantic state transition or physical display continuity. Privacy revocation/expiry fences candidates and redacts before LKG; rollback can never restore older policy.

## 4. Input event routing authority

The OS InputRouter follows B §5.1 in this exact order: (1) OS critical/modal scope and preemption; (2) DisplayMapping event-generation validation; (3) compatible existing pointer capture for its pointer stream only; (4) exact current-generation hit owner if no valid capture; (5) that owner's local wheel/gesture policy; (6) no-target/neutral drop with no cross-surface fallthrough. Keyboard/text events route separately to FocusPolicy's active keyboard target. Wheel is never inherited by pointer capture. Owner loss, mapping replacement or modal preemption cancels incompatible capture/gesture state idempotently.

## 5. Change control

Any future mutable-state domain or owner reassignment must update this matrix and the affected contracts in the same work slice, add invariant/scenario traceability, and pass owner-uniqueness review. An implementation module name or UI surface name does not establish ownership.
