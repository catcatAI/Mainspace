# Spatial Desktop — Resource & Continuity Contract

**Work package:** W4.10a-F  
**Status:** SPECIFIED — cross-component integration contract; documentation only  
**Depends on:** W4.10a-A1/B/C/D/E; Presentation P1–P6b; Theme A0–A5  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` remains the only global execution authority.

## 1. Purpose and boundary

This contract connects Spatial Desktop's component, state, visibility, accessibility and privacy policies to the existing Presentation resource and frame pipeline. It does **not** create a second resource arbiter, frame scheduler, asset coordinator, rasterizer, or PresentationSupervisor. Those responsibilities remain with the existing Presentation services and their contracts.

This document specifies cross-component obligations and failure behavior. It does not implement a compositor, WindowManager, scheduler, OS reservation, privacy broker, consent broker, assistive provider, audio engine, or device backend.

## 2. Existing authority map — reuse, do not duplicate

| Concern | Existing authority | Spatial Desktop integration rule |
|---|---|---|
| Pressure classification and hysteresis | `ResourcePriorityArbiter` / P1 | Consume the published pressure class; do not reinterpret host metrics or invent another pressure state machine |
| Multi-resource minimums, surplus and feasibility | `ResourceBudgetArbiter` / P4a | Request bounded service-class budgets; infeasible minimums fail closed and are never silently overcommitted |
| Synthetic metrics, ordered decisions and replay trace | P4b `ResourceDecisionPipeline` | Treat snapshots/traces as versioned decision evidence, not live kernel enforcement |
| Work deadlines, queue bounds, coalescing and cancellation | `FrameDeadlineScheduler` / P3 | Submit bounded work with owner, generation and deadline; stale work is rejected/coalesced by its owner |
| Frame LKG, app-local fallback and shell descriptors | `PresentationSupervisor` / P2 and P6b.6.4 | PresentationSupervisor remains the sole frame-continuity/LKG authority; Shell owns canonical system state |
| Asset identity, license, decode bounds and asynchronous leases | P5 and P6b.2–6b.6.5 | Reuse exact AssetKey/manifest identity, existing bounded coordinator and frame lease handoff |
| CPU reference rendering | P6a/P6b `SoftwareRasterizer` | A reference output only; not a display backend or proof of physical continuity |
| Theme tokens, state/motion semantics and version promotion | Theme A0–A5 | Theme supplies immutable versioned presentation inputs; it cannot grant priority, focus, trust or authority |
| Component identity, generation, lifecycle and owner validation | W4.10a-B/C | Consumers reject stale generations and route actions back to canonical owners |

The current Presentation P1–P6b work is a bounded software/reference pipeline. Synthetic budgets are not enforced CPU/RAM/I/O guarantees; in-memory LKG is not proof that a monitor remains lit during driver reset or link loss.

## 3. Normative service priority and protected floors

The global order is immutable:

1. **OS critical path** — integrity, scheduling/control plane, memory-safety forward progress, security enforcement, essential IPC and bounded failure handling.
2. **Presentation continuity** — minimum shell/status/recovery composition, input/focus recovery, compositor control and validated continuity state.
3. **Ordinary applications** — interactive and background app work, AI workloads, indexing, prefetch and optional media.

This is a service-class order, not a claim that every OS daemon outranks every frame. Only classified OS-critical work may use the emergency reserve. Deferrable OS maintenance cannot starve Presentation indefinitely. Foreground, hover, visual depth, pinning, App labels and Theme metadata never promote an App into a higher class.

The following are protected *logical obligations*, not fabricated numeric reservations:

- OS-owned SystemRail, SystemTray entry/recall, OS recovery/security surface descriptors and the minimum state needed to render or reach them.
- A validated system-owned neutral/static fallback and the currently valid Presentation LKG frame/state.
- Minimum input/focus recovery and a non-spatial semantic route to system navigation and recovery.
- Essential labels, focus indication, status severity, privacy redaction and the ability to inspect/cancel pending consent or attachment operations.
- Bounded queues, cancellation/control messages and enough recovery capacity to publish a new valid generation.

Numeric CPU, memory, bandwidth, queue and frame-time floors remain platform-profile measurements. If declared minimums are infeasible, the resource owner reports infeasibility and applies its fail-closed policy; it must not claim that all floors remain guaranteed.

## 4. Resource admission and bounded work

Every asynchronous presentation operation must identify its canonical owner, request ID, target identity/generation, resource class, bounded demand, deadline or lifetime, cancellation route and publication condition.

- Admission occurs before work enters a queue or decoder. Queues, retained snapshots, pending requests, decoded bytes, scene nodes, announcements and trace records remain bounded by their owning contracts.
- Coalesce replaceable updates by stable target identity and generation. Do not coalesce distinct user actions, consent decisions, security events or canonical history records.
- Cancellation is idempotent. A completion racing cancellation must pass owner/generation/policy validation before it can publish.
- Backpressure leaves the active LKG and canonical state unchanged; callers receive an explicit busy/backpressured/pending result and a bounded retry or user retry path.
- No arbitrary App callback, content resolver, asset decoder, AI provider or assistive provider runs synchronously on an OS-critical or frame-critical path, or while holding a global compositor/owner lock.
- Asset decode, text shaping, semantic projection, preview generation, indexing and optional announcements consume their own bounded budgets. A frame deadline does not authorize unbounded work to catch up.
- Resource budgets are requested/allocated through existing resource services. Spatial components may express class and bounded demand, but cannot allocate reserves, change scheduler priority or bypass the arbiter.

## 5. LKG and snapshot validity are multidimensional

A visually valid old frame is not automatically a valid current disclosure. Consumers must independently validate these dimensions before retaining, replaying or publishing a projection:

| Dimension | Required identity/version checks | If stale, missing or uncertain |
|---|---|---|
| Frame/scene | surface owner, scene identity, scene generation, frame sequence and exact resource leases | Keep only a still-valid LKG; otherwise publish OS neutral/unavailable fallback |
| Component state | canonical owner, object identity and generation | Reject stale component state; do not rebind by label/path |
| Theme/assets | exact Theme version, AssetManifest/AssetKey/hash/license and lease validity | Use approved bounded fallback; never silently reinterpret a changed asset |
| Display mapping | DisplayMapping generation shared by layout, hit-test and semantic bounds | Do not mix geometry generations; use safe static layout or unavailable state |
| Semantic projection | semantic snapshot version, owner/node generation, source-state version | Retain only while source and policy remain valid; otherwise publish unavailable landmark |
| Privacy/classification | current classification and redaction-policy version | Unknown or unavailable classification defaults to sensitive; redact before fan-out |
| Consent | exact source generation/version, target session, purpose, scope, operation, expiry and revocation state | Treat as not granted; block read/context/submit and expose review/cancel route |
| Focus/recovery | focus target identity/generation and current owner validation | Reject stale restore token; return to OS safe anchor |

**Privacy and authorization freshness outrank visual continuity.** A LKG frame containing sensitive content may remain visible only while its disclosure policy and authorization remain valid for the current context. On lock/shared-display transition, classification change, consent expiry/revocation, target-session change or policy uncertainty, redact/replace the affected content before any further visual, semantic, notification, history, diagnostic or audio fan-out. Do not preserve stale sensitive pixels merely to avoid a visual discontinuity.

A privacy-safe replacement may be visually less continuous; it must retain stable layout/identity where possible and expose a clear redacted/unavailable state. Never roll back a newer revocation or policy generation to an older LKG policy.

## 6. Failure matrix and recovery behavior

| Failure | Preserve | Degrade / isolate | Recovery gate |
|---|---|---|---|
| App stalls, crashes or exhausts its budget | OS Shell, SystemRail/Tray, recovery, other Apps and valid system frame | Freeze App submissions; retain its valid frame or replace only its region with bounded neutral/error surface | App owner returns under a new generation; validate before replacing its region |
| Frame scheduler/provider unavailable | Last valid frame and OS control/recovery state | Stop new noncritical frame work; static safe presentation | New scheduler generation and bounded queue state; reject old submissions |
| PresentationSupervisor/backend provider failure | Canonical OS state and independently owned recovery entry | Use OS-owned neutral/read-only fallback if available; report presentation unavailable rather than claiming a live frame | Rebuild from validated immutable snapshot and new backend generation; never trust stale App buffers |
| Theme/asset manifest/decode/license failure | Scene semantics, geometry, essential labels and existing valid LKG assets | Approved neutral/static asset fallback; omit failed optional decoration; preserve alt text and bounds | Exact manifest/hash/license and lease validation before promotion |
| Resource pressure / infeasible minimums | OS critical path, minimum Presentation control/input/recovery, redaction and consent cancellation | Apply ordered degradation; defer/reject app and optional work; report unmet floors honestly | Hysteretic RECOVERY with staged budget replenishment; no burst restart |
| Semantic/assistive provider loss | Canonical semantic state, keyboard route, OS landmarks and pending action status | Keep last semantic projection only if source/policy remain valid; otherwise publish unavailable landmark and keyboard route | Reconnect with fresh snapshot/generation and owner/capability revalidation; do not replay actions as completed |
| Consent/policy/classification broker loss | Redacted projection, pending references, cancel/remove/review affordance and OS recovery | Block content read, AI-context inclusion and submission; no cached consent fallback | Fresh policy/classification and explicit new consent where required |
| Input/focus provider loss | System-owned safe anchor and semantic/keyboard recovery route if available | Reject stale focus grants/restoration; preserve draft and selection state without claiming focus | Reconcile current owner/generation before restoring focus |
| Audio provider/sink loss | Visual status, semantic announcement state and critical visual alert | Drop optional sound/ambience; do not block system progress; never claim audible delivery | Reopen only through AudioPolicy/provider lifecycle with fresh generation; captions/text remain available |
| OS critical service failure | Independent minimal recovery descriptor and last validated safe state | Enter explicit recovery mode; shed ordinary apps and all optional presentation work | OS owner validates integrity and publishes a new recovery generation |

A fallback is not an ownership takeover. A consumer cannot fabricate canonical system status, consent, focus, semantic actions or App lifecycle because its provider failed.

## 7. Deterministic global resource-admission and degradation order

**This section is the global resource-class admission/dispatch authority.** It has precedence over component-local quality policies. In particular, W4.10a-D §8 is subordinate and may only reduce the cost/quality of Presentation work that remains admitted by this section; it cannot reorder global resource classes, reserve budgets or override an arbiter decision.

Degrade in this global order, subject to the resource owner and current safety/policy state:

1. Pause/cancel speculative App/background work, prefetch, indexing and optional AI work.
2. Stop decorative animation, ambient particles, parallax and non-semantic motion; apply Reduced Motion/static equivalents.
3. Disable blur, backdrop filters, shadows and expensive optional effects; use opaque/static equivalents.
4. Coalesce replaceable visual updates and drop stale transitions; preserve canonical event/history order.
5. Defer optional high-resolution asset decode and previews; use exact approved lower-resolution variants or neutral fallbacks.
6. Reduce optional announcement frequency with owner-classified coalescing; never suppress critical/action-required consent, security or recovery announcements. Preserve a textual/semantic equivalent if audio is unavailable.
7. Compact/reflow secondary surfaces while preserving identity, labels, focus/selection/draft/scroll and recall routes.
8. Throttle ordinary App frame production or replace only the failed App region; never clear the whole desktop.
9. Reduce noncritical Presentation refresh/quality only as allowed by the platform backend, retaining protected control/input/recovery minimums.

At every step preserve OS status and recovery, essential readable labels, stable hit/semantic mapping, current focus or safe restoration, privacy redaction, consent review/cancel and the valid critical frame/state. Do not change hit geometry mid-frame or silently discard a user's draft, pending attachment or canonical event.

D §8 refines only the Presentation-local work named at F steps 2, 3, 4, 5, 7 and 9. F-6 announcement coalescing and F-1/F-8 App admission/throttling retain their exact global positions. D cannot reorder, duplicate or bypass any F step.

## 8. Recovery, generations and atomic publication

Recovery is owner-driven, staged and hysteretic:

1. The failing owner stops admission and cancels or fences outstanding work.
2. The replacement prepares immutable candidate state/resources under a new generation without mutating active canonical state or LKG.
3. The owner validates identity, generation, schema/version, capability, policy, resource budget, exact asset leases and semantic/display mapping consistency.
4. All projections for one publish transaction refer to compatible source generations. A partial candidate is not exposed as a mixed-generation desktop.
5. The canonical owner atomically publishes the new state; PresentationSupervisor promotes a complete ready frame through its existing lease/LKG contract.
6. Old leases/references are released only after successful promotion and after no active projection needs them. Failed, stale, cancelled or backpressured candidates leave LKG untouched.
7. Optional quality returns gradually in reverse degradation order only after the resource owner reports stable capacity. Restore bounded batches; do not restart every App, decode, animation or announcement at once.

An OS policy/consent revocation is not rolled back with a visual or service snapshot. Recovery must re-evaluate current policy before content is revealed or an operation resumes.

## 9. Spatial component obligations

| Component | Minimum continuity obligation | Permitted degradation |
|---|---|---|
| WorkspaceCanvas | Stable workspace identity and neutral fallback | Static background; remove ambient effects |
| SystemRail | OS-owned status, navigation and recovery reachability | Static/compact layout; never auto-hide essential status |
| SystemTray | Independent identity, entry and safe focus return | Static open/close; retain actionable status or explicit unavailable state |
| ContextDock | Owner-validated action identity and return path | Collapse to named recall affordance; stale actions disabled |
| ConversationHistory | Canonical order, author/time identity and policy-safe content | Viewport simplification; redact stale/unauthorized payload without deleting history |
| ConversationComposer | Draft, IME/selection state, pending item identity and cancel/remove route | Static compact form; do not lose draft or auto-submit |
| PendingAttachmentSet | Per-item source generation, safe status and operation stage | Keep reference-only pending/denied placeholders; no implicit read or recursive traversal |
| SpatialStart | Two-axis semantics, stable hit areas and non-spatial route | Static equal-depth axes; non-active axis remains visible/available |
| StartFolder | Folder identity, content state and separation from Conversation | Compact listing/recall; no implicit handoff or content read |
| AppCapsule/ApplicationSurface | App identity and App-local failure boundary | Lower frame rate, static LKG or region-local fallback |
| Accessibility/semantic projection | Essential labels/actions, redaction and safe navigation | Reduce decorative semantics/optional announcements; preserve consent and recovery actions |
| Theme/Art/Motion/Sound | Versioned state cues and accessible alternatives | Neutral approved assets, static motion and visual/text cue when audio fails |
| OS recovery/security | Trusted OS ownership, safe entry and current policy | Minimal high-contrast static recovery; never App-owned or hidden |

## 10. User feedback and observability

- Report meaningful degradation as a concise OS-owned status with affected surface/service, user-visible consequence and available action. Do not expose raw internal resource counters as if they were precise hardware measurements.
- Coalesce repeated status updates by event identity and severity. Critical and action-required events cannot be replaced by decorative or lower-severity announcements.
- Visual, semantic and audio cues are complementary. Sound never becomes the sole indication of a failure, consent request or recovery state.
- Diagnostics contain bounded reason codes, owner/generation, pressure class and safe counters only. Redact source names, message bodies, attachment metadata and secrets before fan-out.
- Acknowledging a notification does not repair the failed service; dismissing a status projection does not cancel an underlying operation unless the canonical owner defines that action.

## 11. Acceptance checklist

- [ ] Spatial Desktop reuses P1/P2/P3/P4a/P4b/P5/P6a/P6b and Theme A0–A5 authorities; no duplicate arbiter/scheduler/LKG/asset coordinator/rasterizer is introduced.
- [ ] OS critical > Presentation continuity > ordinary Apps; only classified OS-critical work uses emergency reserve.
- [ ] Protected logical floors include OS-owned shell/recovery, input/focus recovery, valid LKG/fallback, essential semantics, privacy redaction and consent review/cancel.
- [ ] Numeric resource floors are platform-profile measurements; infeasible plans fail closed rather than inventing guarantees.
- [ ] All work is bounded, owner/generation-scoped, cancellable and admitted before queue/decode; backpressure preserves active LKG.
- [ ] Frame, Theme/asset, semantic, display mapping, privacy and consent freshness are validated independently.
- [ ] Privacy/authorization freshness outranks visual continuity; stale sensitive content is redacted before all fan-out.
- [ ] App/provider failures remain isolated; no App stall clears the OS desktop or other App surfaces.
- [ ] Semantic provider loss preserves a valid projection only while source/policy remain valid; otherwise keyboard/OS recovery remains.
- [ ] Consent/policy/classification uncertainty blocks read, AI inclusion and submit; cancel/remove/review remains reachable.
- [ ] Audio loss has visual and semantic alternatives; critical status is never audio-only.
- [ ] Degradation and staged recovery follow the ordered policies without changing authority, hit geometry, canonical history or user drafts.
- [ ] Candidate publication is atomic across compatible generations; stale/cancelled/partial candidates never replace LKG.
- [ ] Documentation makes no claim of real scheduler enforcement, kernel isolation, WCAG conformance, physical display continuity or hardware validation.

## 12. Explicit OPEN items

- Platform-specific numeric CPU/memory/bandwidth/queue/frame-time floors and measured feasibility profiles.
- Concrete wire schemas/IPC and cross-service generation transaction protocol.
- Exact pressure thresholds, dwell times and service-to-resource-domain mapping on each platform.
- Exact semantic announcement quotas, locale/audio fallback and notification rate policy.
- Runtime policy enforcement, compositor restart protocol and backend health signals.
- Multi-display/shared-display privacy transition and remote-session policy details.
- Runtime fault injection/replay acceptance matrix (W4.10a-G).

These are not silently decided by this semantic integration contract.

## 13. Safety and maturity

Documentation-only cross-component contract. No runtime/source code or tests were changed or executed. No host metrics, filesystem content, VM/Guest, kernel, namespace, mount, L5, GPU, display, audio, input hardware, device access or external AI submission was performed. The daily host remains protected under the A-grade boundary. No commit/push.

**Acceptance maturity:** SPECIFIED integration policy only. It does not prove scheduler enforcement, resource guarantees, privacy isolation, accessibility conformance, frame timing or physical display continuity.
