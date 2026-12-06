# Spatial Desktop — W4.10a Cross-Contract Full Gate Review & Focused Re-review

**Work package:** W4.10a-FULL-GATE-REVIEW  
**Date:** 2026-12-06  
**Original result:** BLOCKED — GR-01/02/03 required remediation.  
**Focused re-review:** PASS — integrated semantic/specification gate ACCEPTED; W4.11-A contract phase released. Runtime remains gated.  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**Scope:** A1/B/C/D/E/F/G/H/I, spatial experience, Presentation/Theme upstream contracts and current project status  
**Execution boundary:** static/documentation review only; no runtime, tests, VM, kernel, hardware or user data access

## 1. Executive decision

W4.10a-A1/B/C/D/E/F/G/H/I are individually accepted at their explicitly stated semantic, ownership, policy or test-specification maturity. That does **not** establish integrated cross-contract consistency. This review found two gate-blocking integration gaps and several non-blocking completion items.

**Historical decision:** W4.10a was blocked pending GR-01/02/03 remediation. The remediation and focused static re-review are now complete; W4.10a is ACCEPTED at SPECIFIED maturity only. W4.11-A contract/design is released; no WindowManager runtime is released.

The review did not identify a reason to invalidate the individual A1–I acceptance records. The findings concern integration and precedence that those records did not jointly close.

## 2. Canonical owner matrix — normalized view

The following table separates state domains that were previously described under one UI component. “Surface/projection owner” is not automatically the owner of the data shown by that surface.

| Mutable state/domain | Canonical owner | Read/request participants | Boundary / failure behavior |
|---|---|---|---|
| WorkspaceCanvas composition and Shell surface placement | OS Shell | PresentationSupervisor, Theme, DisplayMapping | Shell owns composition intent; PresentationSupervisor owns frame continuity only |
| SystemRail and SystemTray surface identity/lifecycle | OS Shell | NotificationService, OS status/recovery providers | Distinct surface identities; Tray does not own canonical service data |
| Notification records and notification transitions | NotificationService | Rail, Tray, ConversationHistory projections | Projection actions route to NotificationService; no second notification store |
| Conversation messages and canonical per-conversation order | Conversation/History service | Timeline, Composer submit adapter | Timeline is read-only; only service acknowledgement establishes accepted/delivered state |
| ConversationHistory viewport, scroll anchor and local projection | OS Shell surface controller | Conversation/History service, NotificationService, OS event owners | Viewport cannot mutate source records or notification state |
| ConversationComposer draft, editing, selection and IME composition | OS Shell Composer owner | Input/IME adapter, Conversation service adapter | Composer owns draft/UI only; IME/input transaction and submit acknowledgement remain separate |
| Submit, delivery and durable message creation | Conversation service | Composer via authorized session adapter | Explicit immutable request; owner acknowledgement required; retry is idempotent/reconciled |
| PendingAttachmentSet UI references and per-item handoff state | OS Shell handoff coordinator | ContentHandoffController, bounded resolver | Reference does not imply content read, recursive traversal, submit or AI consent |
| Attachment bytes/metadata read and extraction | Controlled content resolver/service under policy | Handoff coordinator, authorized Conversation service | Separate `content.read` authorization; bounded and source-generation checked |
| Spatial Start surface, axis state, navigation cursor and local selection | OS Shell / SpatialStart controller | Registry/Graph/Workspace immutable projections, Input | No app catalog, executable, process or WindowManager lifecycle ownership |
| Application definition/catalog identity | ApplicationRegistry / Graph Registry | Spatial Start, AppCapsule, WindowManager | Stable owner+ID+version/hash; not a live AppInstance or WindowRef |
| Workspace identity/order/active selection | Workspace service (W4.11 contract owner) | WindowManager, Spatial Start, Shell Overview | Stable WorkspaceRef; WindowManager owns membership only |
| App window identity, geometry, visibility, lifecycle and workspace membership | WindowManager (W4.11-A contract accepted; runtime not implemented) | Spatial Start/AppCapsule/Overview request adapters, Workspace service | No competing owner; actual keyboard focus remains FocusPolicy-owned |
| StartFolder identity, content navigation and viewport | OS Shell folder/navigation owner | FolderContentViewport, catalog/content providers | Folder scroll scope is local; opening does not authorize content reads |
| Actual keyboard focus arbitration and restoration | OS Input/Focus Policy | Shell surfaces, App surfaces, Accessibility | Single active keyboard focus owner; restoration token is not capability |
| Accessibility semantic tree/navigation cursor | Accessibility subsystem (W4.12) | Component owners, Input | Immutable semantic projection; action is revalidated by target owner |
| DisplayMapping and safe insets | OS display capability provider | Layout, render, hit-test, semantic projection | One mapping generation per published composition; backend remains unimplemented |
| Theme token snapshots and asset provenance | Theme service / Asset service | Components, Presentation | Presentation-only; no authority/focus/geometry/priority ownership |
| Frame/scene LKG and presentation continuity | PresentationSupervisor | Shell, compositor/backend later | No Shell business state or global keyboard-focus ownership |
| Global resource admission/priority decisions | Existing Resource Priority / decision services | Presentation, Apps and OS services | Spatial components cannot create a second arbiter or reserve |

### Owner audit result

- No confirmed duplicate canonical owner remains after applying C's explicit split of focus policy, ConversationHistory viewport versus records, Composer draft versus submitted message, and pending attachment references versus content resolver.
- A1's owner table predates the SpatialStart row and describes ConversationHistory as a “Conversation service adapter”; C/H clarify that this phrase must be read as a read-only source adapter while Shell owns viewport state. The normalized split above is required in future API/schema work.
- A1–I do not yet define concrete process/package boundaries or typed ownership schemas. These are OPEN, not evidence of a second owner.

## 3. Cross-contract traceability matrix

The matrix records the minimum end-to-end chain for each contract. It is a gate-level consolidation; detailed invariant IDs and full scenario oracles remain in each source contract.

| Source contract / invariant family | Upstream authority | Downstream dependencies | Required failure behavior | Existing scenario coverage | Current maturity |
|---|---|---|---|---|---|
| A1 coordinate, surface and owner rules | Spatial experience; DisplayMapping and Presentation contracts | B/C/D/E/F/G/H/I; later W4.11–W4.13 | Reject mixed mapping generations; preserve OS surface and canonical owner; neutral fallback | G-S09/S22; H-S08/S17; I-S10/S14/S15 | SPECIFIED |
| B workspace/focus/overlay orthogonality | A1; OS Input/Focus policy boundary | C/D/E/G/H/I; W4.11–W4.13 | Reject implicit focus transfer; invalidate stale token; restore OS safe anchor | G-INV-03/04, G-S10–S13; H-S02/S08/S17; I-S01–S06/S14/S16 | SPECIFIED |
| C component owner/lifecycle/capability | A1/B; existing service/Presentation owners | D/E/F/G/H/I; later WindowManager and service APIs | Reject unauthorized/stale/duplicate requests; isolate provider failure; no owner takeover | G-INV-01/02/07/17/18; G-S01/S02/S18/S19/S23/S24; H-S07/S12/S15/S18; I-S12/S13/S20 | SPECIFIED |
| D visibility/contrast/motion/pinning | A1/B; Theme A0–A5; Presentation policy | E/F/G/H/I; later Theme/Accessibility/Presentation runtime | Preserve hit/semantic geometry and state; deterministic static/opaque fallback | G-INV-06/14; G-S11/S20–S22; H-S01/S10/S16; I-S01–S06/S19/S20 | UPSTREAM-VERIFIED only for Theme primitives; Spatial behavior SPECIFIED |
| E semantic navigation/privacy/consent | A1/B/C/D; canonical source and policy owners | F/G/H/I; search, notification, diagnostics, attachment and AI services | Unknown classification → sensitive; unknown consent → not granted; redact before fan-out; cancel/review remains reachable | G-INV-10–13/16; G-S14–S19/S26; H-INV-07/09/10, H-S09/S10/S13–S15/S18; I-S12/S18/S20 | SPECIFIED |
| F resource/continuity/LKG/recovery | Existing P1–P6b, Theme A0–A5; A1/B/C/E | D/G/H/I; future Presentation and platform backend | Preserve OS critical and presentation continuity; reject stale candidate; privacy revocation outranks LKG; bounded recovery | G-INV-07–16; G-S01–S09/S16/S23–S25; H-S16/S18; I-INV-12/I-S20 | UPSTREAM-VERIFIED only for existing upstream owners; Spatial integration SPECIFIED |
| G cross-contract test oracle | A1–F and existing upstream regression owners | All later model, mock/replay and platform acceptance | Fail on forbidden side effects, owner/generation mismatch, stale disclosure or false success | G-INV-01–18; G-S01–S26 | SPECIFIED test model; no Spatial model tests |
| H Timeline/Composer | A1/B/C/D/E/F/G; Conversation and Notification owners | W4.11–W4.13, search, content handoff and AI session | Preserve canonical order/drafts; no implicit submit; stale cell cleared; redact before fan-out | H-INV-01–12; H-S01–S18; relevant G-S09/S11/S16–S19/S22–S26 | SPECIFIED |
| I Spatial Start/Folder | A1/B/C/D/E/F/G; Registry/Graph/Workspace owners | W4.11–W4.13, StartFolder, SystemTray and accessibility | Neutral/no implicit wheel target; reject stale identity; no focus theft; retain safe navigation | I-INV-01–12; I-S01–S20; relevant G-S09–S15/S18/S20–S22/S25 | SPECIFIED |

### Traceability gap

G's source matrix (§6) currently stops at A1–F. H and I provide their own invariants/scenarios, and this review maps them at contract-family level, but the canonical test model has not yet been updated with per-invariant cross-links to upstream source, downstream dependency, failure oracle and scenario IDs. The gate-level matrix does not replace that future machine-checkable traceability.

## 4. Gate findings ledger

| ID | Severity | Finding | Evidence | Required closure |
|---|---|---|---|---|
| GR-01 | BLOCKER | D and F describe different global resource-pressure degradation order. D's presentation ladder reduces decorative effects/blur/assets before ordinary App presentation work; F's global order pauses speculative App/background work before reducing optional presentation effects. Their scope boundary is not explicit, so implementations could make contradictory admission decisions. | `docs/SPATIAL_VISIBILITY_AND_MOTION_POLICY.md` §8; `docs/SPATIAL_RESOURCE_AND_CONTINUITY_CONTRACT.md` §7 | Declare F as global resource-class/admission authority and D as a presentation-quality sub-policy that cannot override F; rewrite D's sequence or make the scope/order explicit and cross-reference it. Add one deterministic combined pressure scenario. |
| GR-02 | BLOCKER | Input routing precedence is not fully closed across overlapping/adjacent Spatial Start, FolderContentViewport, ConversationHistory, ComposerDropTarget, modal OS overlay and pointer capture. B explicitly delegates exact wheel/gesture precedence to C/I; I specifies active-axis routing and local-owner scrolling, but does not define the complete arbitration order for simultaneous eligible owners/capture/modal scope. | B §5; C §7; I §§5, 8, 11; experience §3.4.1/§3.10 | Define one ordered routing transaction: OS modal/critical scope and preemption; validate DisplayMapping generation; validate compatible capture for the same pointer stream; otherwise exact current-generation hit owner; then that owner's local scroll/gesture policy. Neutral/outside-X must not fall through; wheel is never inherited by pointer capture. Define cancel/owner-loss behavior. Add pairwise overlap/capture/modal replay cases. |
| GR-03 | MAJOR | G's canonical traceability table maps only A1–F. H/I invariant and scenario families are not first-class rows in G's traceability model, and cross-family links are prose-level rather than per-invariant. | G §6 versus H §12 and I §11 | Extend G or a canonical linked matrix with all H-INV-01–12 and I-INV-01–12 mapped to upstream source, downstream dependency, failure behavior and G/H/I scenarios. Preserve unique IDs and avoid duplicate oracle definitions. |
| GR-04 | MAJOR | Owner authority is semantically resolvable but split differently across documents; A1 predates SpatialStart and uses shorthand for ConversationHistory. A single normalized matrix is needed before typed API/schema work. | A1 §6; C §§3.1–3.3; H §2; I §2 | Promote `docs/SPATIAL_CANONICAL_OWNER_MATRIX.md` as the canonical state-domain owner matrix and use it as the source for later schema design. No runtime owner implementation until W4.11 and relevant service contracts are approved. |
| GR-05 | MAJOR | DisplayMapping generation coherence is specified, but atomic publication protocol across render/hit/semantic/scroll/focus projections is not concretely typed; generation identity is required but transaction envelope/commit owner remains OPEN. | A1 §§4.2/5; B §6; C §§3.2/4; E §3; F §§5/8; G G-INV-05/G-S09 | A1 §4.4 and `docs/SPATIAL_CANONICAL_OWNER_MATRIX.md` §3 now define the semantic transaction envelope, Shell Composition Coordinator commit boundary, DisplayMapping authority and rollback/privacy-fencing semantics. Concrete wire schemas remain OPEN. |
| GR-06 | MAJOR | Evidence maturity is correctly conservative, but no Spatial G1 reference model or G2 mock/replay exists. Existing upstream tests cannot be promoted to Spatial integration evidence. | G §§1, 6–10; D/F maturity sections; H §14; I §14 | After semantic gate closure, create pure immutable G1 models and explicit G2 fake-owner replay. Keep platform/hardware work separately gated. |
| GR-07 | OPEN | Numeric geometry, breakpoints, wheel sign mapping, key/gesture bindings, typed API/schema, capability IDs, runtime owners and platform resource floors remain open. | A1 §8; C §8; D §12; E §12; F §12; G §9; H §13; I §12 | Not a defect in this documentation gate; must be frozen in the correct later slices before corresponding runtime implementation. |

## 5. Cross-dimension audit

### 5.1 Coordinate, focus and input routing

- DisplayLogicalSpace, WorkspaceLogicalSpace and ComponentLocalSpace are distinguished; logical units are not physical pixels. A1 requires render/hit/semantic bounds to share one DisplayMapping generation.
- B separates workspace mode, overlay stack, keyboard focus, pointer hover/capture, accessibility cursor and visual attention. Hover does not steal focus; stale restoration returns to OS safe anchor.
- H separates timeline scroll anchor, keyboard focus, accessibility cursor and text caret/selection. Composer input/IME state is independent of History scroll.
- I fixes two X axes/four branch regions, neutral center/outside, whole-axis depth, stable hit geometry and no implicit wheel fallthrough.
- **Not closed:** a single ordered input-routing transaction across modal OS scope, pointer capture, exact hit owner and local scroll/gesture owner. This is GR-02.

### 5.2 Privacy and consent ordering

- E explicitly separates reference, metadata inspection, content read, AI-context inclusion and submission; classification is owner-derived and unknown defaults to sensitive; unknown consent defaults to not granted.
- E requires redaction before notifications, logs, crash reports, telemetry, semantic trees, previews and AI context. H requires redaction/revocation before every projection/fan-out and says privacy outranks LKG. F independently validates classification and consent freshness and forbids restoring stale sensitive pixels.
- I requires classification/redaction before labels, icons, search snippets, semantic publication and diagnostics; opening/hovering does not authorize content access.
- **Result:** semantic ordering is consistent. Exact cross-service atomic policy-generation publication remains open (GR-05), not permission to weaken fail-closed behavior.

### 5.3 Resource and continuity

- Existing P1–P6b and Theme services remain the canonical upstream owners; no duplicate arbiter, scheduler, asset coordinator, rasterizer or LKG owner is specified.
- OS critical > Presentation continuity > ordinary Apps is consistent as the service-class hierarchy. Privacy/consent freshness outranks visual LKG continuity.
- **Conflict:** optional presentation degradation versus ordinary App work ordering is not scoped consistently between D and F (GR-01). The global arbiter must be authoritative; D may define only the internal presentation-quality ladder. Remediation contract: F §7 is global admission authority; D §8 is subordinate Presentation-local quality reduction.

### 5.4 Accessibility and degraded profiles

- E defines non-spatial keyboard and semantic navigation, named landmarks, action owner revalidation, focus separation, text scaling, High Contrast, Reduced Motion/Transparency and screen-reader privacy parity.
- I requires keyboard, touch, semantic list/search access to every node; constrained layout can replace X rendering with list/tabs while preserving two-axis grouping and stable identity.
- H provides semantic chronological collection, previous/next navigation and separate Composer landmark.
- D makes depth/opacity/motion optional and supplies static/opaque/high-contrast alternatives.
- **Result:** semantic parity is specified; no runtime accessibility conformance is tested. W4.12 remains required.

## 6. Evidence maturity matrix

| Area | Highest justified maturity now | Evidence boundary |
|---|---|---|
| A1/B/C/E/H/I semantic and ownership contracts | SPECIFIED | Accepted documents and static cross-review only |
| D Theme token/contrast/reduced-motion primitives | UPSTREAM-VERIFIED | Theme tests support Theme primitives, not complete Spatial UI or WCAG conformance |
| F Presentation priority/LKG/asset/resource primitives | UPSTREAM-VERIFIED | Existing P1–P6b tests support their own owners, not Spatial integration or physical continuity |
| G cross-contract acceptance model | SPECIFIED | Test oracles and allowlist exist; no Spatial reference model executed |
| H Timeline/Composer | SPECIFIED | No Timeline, Composer, IME, search or virtualization runtime evidence |
| I Spatial Start | SPECIFIED | No navigator, catalog activation, wheel, touch or accessibility runtime evidence |
| W4.10a integrated desktop | SPECIFIED; integrated semantic gate ACCEPTED | No G1/G2 Spatial model/integration evidence |
| W4.11 WindowManager | W4.11-A contract/design READY; runtime NOT RELEASED | G1/G2 and typed schemas/owner review required before runtime |
| Platform/display/input/kernel/hardware | NOT TESTED / NOT AUTHORIZED | No platform or hardware evidence; A-grade host boundary unchanged |

No `MODEL-TESTED`, `INTEGRATION-TESTED` or `PLATFORM-TESTED` maturity is claimed for Spatial Desktop.

## 7. W4.11 release decision

**W4.10a integrated semantic gate: ACCEPTED (SPECIFIED only).** The focused re-review closed GR-01/02/03 and confirmed GR-04/05 at semantic contract level. GR-06/07 remain explicit future prerequisites, not hidden assumptions.

**W4.11-A: RELEASED for contract/design only. W4.11 runtime: NOT RELEASED.** The next slice is WindowManager canonical contract and state model definition. This is a bounded design task and does not authorize device, kernel, VM/Guest, compositor or platform work.

### Remaining W4.11 prerequisites

1. W4.11-A freezes typed WindowId/owner/generation/workspace/window state schemas, legal lifecycle transitions, logical geometry/constraints, capability/error/cancel semantics, FocusPolicy integration and restore protocol.
2. W4.11-B creates the pure in-memory reference reducer and passes G1 deterministic tests using synthetic fixtures only.
3. W4.11-C creates fake-owner deterministic replay and passes G2 before multi-component runtime integration.
4. W4.11-D runtime requires A/B/C acceptance, frozen schemas/capability IDs, reviewed owner dependency graph and a separate exact software-runtime scope review.
5. Numeric X-axis geometry, physical wheel/key/gesture mappings and platform/display values remain with their owning later slices; WindowManager must use logical units and versioned DisplayMapping without guessing physical dimensions.
6. Platform/backend and hardware work remains separately gated; A-grade daily-host boundary is unchanged.

GR-06 (no Spatial G1/G2 evidence) is therefore a mandatory runtime-entry/acceptance prerequisite. GR-07 numeric/API/platform items remain OPEN until their assigned slices. No `MODEL-TESTED`, `INTEGRATION-TESTED` or `PLATFORM-TESTED` maturity is claimed for Spatial Desktop.

## 8. Remediation implementation status (2026-12-06)

The remediation documentation edits have been applied to D §8, F §7, B §5.1, C §7.1, I §5.1, A1 §4.4, G §6 and the canonical owner matrix. G §6 contains 24 per-invariant H/I traceability rows; G-S27–G-S29 cover combined resource/input cases. Focused static audit passed: 109 canonical IDs unique, 24 traceability rows unique, 20 owner domains unique, 17 Markdown links checked with 0 broken, one master NEXT pointer and `git diff --check` PASS. Formal record: `records/W4_10A_GATE_REMEDIATION_ACCEPTANCE_2026-12-06.md`.

## 9. Safety and scope record

- Read-only inspection of the current working tree and relevant Markdown contracts/plans/status only.
- No tests, `py_compile`, runtime, host metrics, user-data reads, filesystem content traversal, VM/Guest, kernel, namespace, mount, L5, GPU, display, audio, input hardware or device operations.
- No external AI submission, commit, push, reset or history rewrite.
- A-grade daily-host hardware protection remains unchanged.

**Final gate status: ACCEPTED at SPECIFIED maturity only.** W4.11-A contract/design is released; WindowManager runtime and all platform/hardware work remain gated. This is not a claim that Spatial Desktop has been implemented or platform-tested.
