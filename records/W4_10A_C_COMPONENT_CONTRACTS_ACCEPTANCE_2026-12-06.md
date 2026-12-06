# W4.10a-C — Component Contracts Acceptance

**日期：** 2026-12-06  
**狀態：** ACCEPTED（語意責任／生命週期／錯誤／capability 邊界）；runtime NOT IMPLEMENTED  
**唯一主計畫：** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**契約：** `docs/SPATIAL_COMPONENT_CONTRACTS.md`  
**前置：** W4.10a-A1、W4.10a-B ACCEPTED

## 1. Scope

逐項凍結 Spatial Desktop 邏輯組件的 canonical owner、輸入／輸出、狀態責任、lifecycle、failure/fallback、cancel/retry 與 capability boundary；定義跨組件權威資料流與依賴方向。

## 2. Acceptance matrix

| Area | Result | Evidence / disposition |
|---|---|---|
| Shell surfaces (WorkspaceCanvas, SystemRail, SystemTray, SpatialStart, StartFolder, ContextDock) | ACCEPTED | 唯一 OS Shell owner、surface identity、request/projection 與 close/restore semantics 已列明 |
| Conversation (History, Composer, SessionAdapter, PendingAttachmentSet) | ACCEPTED | History read-only projection；Composer draft owner 與 submitted message owner 分離；drop ≠ read/submit/consent |
| App/workspace (AppCapsule, ApplicationSurface, Overview/WorkspaceNavigator) | ACCEPTED | WindowManager owns App window geometry/focus/lifecycle；Navigator/Capsule 是 projections/requestors |
| Cross-cutting (Notification, Handoff, FocusPolicy, Accessibility/Input, DisplayMapping, Theme/Asset/Audio, PresentationSupervisor) | ACCEPTED | 每項 canonical authority、輸入輸出、生命週期及不可越權責任已定義 |
| Common contract envelope | ACCEPTED | contract version、identity/generation、owner、capability context、budget、result/error semantics 已定義為必備語意 |
| Lifecycle | ACCEPTED | common lifecycle、generation replacement、prepare/publish/teardown ordering；surface state 與 data/process lifecycle 分離 |
| Error/fallback/cancel/retry | ACCEPTED | 11 類錯誤語意、fallback hierarchy、idempotent cancellation 與 bounded retry |
| Capability/trust | ACCEPTED | semantic capability categories 與 OS/App/content/conversation boundary；final IDs remain OPEN |
| Dependency graph | ACCEPTED | canonical owner → immutable projection/request → presentation；禁止競爭 owner 與 circular authority |

## 3. Ownership conflicts resolved

- FocusAttentionController 先前被籠統歸在 PresentationSupervisor；依 B 的 focus contract，已裁決由 OS Input/Focus Policy service 擁有 keyboard focus authority，presentation attention adapter 僅消費 focus decision；PresentationSupervisor 只擁有 LKG/continuity。
- ConversationHistory 是 Conversation service records 的只讀投影；NotificationService 仍是 notification canonical owner，History 不建立第二份通知真相。

## 4. Explicit OPEN (not silently accepted)

- Concrete Python/API/wire schemas and serialization.
- Final capability identifiers, issuer/subject binding and revocation protocol.
- Numeric resource quotas/deadlines/retry policy.
- Durable history/notification/draft retention, redaction and crash recovery.
- W4.11 WindowManager implementation; W4.12 Accessibility runtime; W4.13 Input/device/replay.
- W4.10a-H Composer/IME and W4.10a-I Spatial Start geometry/input details.
- Package/process boundaries and real IPC.

## 5. Validation and safety

- Cross-read A1, B, spatial experience, spatial plan, master plan, Presentation architecture and OS resource priority/continuity.
- Static owner and authority audit; two ambiguities explicitly resolved above.
- Documentation-only. No pytest/compile/runtime/VM/Guest/namespace/mount/L5/GPU/display/audio/input hardware/filesystem content read.
- `git diff --check` and Markdown relative-link validation executed after synchronization.
- No commit/push; preserve existing worktree changes.

## 6. Next

**唯一下一切片：W4.10a-D — Visibility & Motion Policy.** 凍結 focus/attention/opacity/contrast/reduced transparency/reduced motion/pinning 與壓力降級的呈現規則；不可改變 W4.10a-B 的 focus authority 或 OS resource priority。W4.11 remains NOT RELEASED.
