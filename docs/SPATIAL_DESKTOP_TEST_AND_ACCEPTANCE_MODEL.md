# Spatial Desktop — Test & Acceptance Model

**Work package:** W4.10a-G  
**Status:** SPECIFIED — test architecture and acceptance oracle; no Spatial Desktop runtime claimed  
**Depends on:** W4.10a-A1/B/C/D/E/F/H/I, Presentation P1–P6b, Theme A0–A5  
**Authority:** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md remains the sole global execution authority.

## 1. Purpose and maturity

This document turns the A1/B/C/D/E/F/H/I contracts into a traceable, deterministic acceptance model. It defines what must be tested, the evidence required, how failures are injected, which existing tests may be reused as upstream dependency evidence, and which environments are forbidden.

W4.10a currently has semantic/design contracts, not an implemented WindowManager, Spatial Desktop runtime, accessibility runtime, input backend or compositor. Therefore this work package does **not** claim that spatial behavior has passed executable tests. It freezes the test model so later implementations cannot choose weaker or ambiguous acceptance criteria.

Acceptance vocabulary:

- **SPECIFIED:** requirement and oracle are explicit, but no implementation/test evidence exists.
- **UPSTREAM-VERIFIED:** an existing Presentation/Theme component test supports that component's own contract; it does not prove Spatial Desktop integration.
- **MODEL-TESTED:** a pure in-memory reference/model test has passed against a declared oracle.
- **INTEGRATION-TESTED:** implemented components pass deterministic mock/replay integration tests.
- **PLATFORM-TESTED:** a separately approved platform environment validates platform behavior. This is not authorized by W4.10a-G.
- **ACCEPTED:** only the stated maturity level and scope are accepted; never infer a higher level.

## 2. Test layers and allowed environment

| Layer | Purpose | Allowed mechanism | Evidence boundary |
|---|---|---|---|
| G0 Contract/static audit | Required fields, owner references, links, policy contradictions, test selection | Read-only text/AST inspection; Markdown/link audit | Proves document/source shape only |
| G1 Pure state model | Workspace/focus/overlay/selection/visibility transitions, identity and generation rules | Immutable values, deterministic reducer, in-memory fake clock | Proves model transitions, not runtime scheduling |
| G2 Mock/replay integration | Owner request/response, event ordering, cancellation, stale completion, policy revocation, provider failure | In-process fakes, synthetic resource snapshots, deterministic event log/replay | Proves adapter/model behavior only |
| G3 CPU reference presentation | Logical geometry, semantic bounds, contrast, reduced-motion equivalence, fallback descriptors | Existing CPU SoftwareRasterizer/ThemeCPUPreview and synthetic fixtures | Not native fonts, display backend or physical output |
| G4 Platform/backend | Real WindowManager, input, compositor, audio, display and kernel integration | Not authorized in W4.10a; separate risk review and explicit approval required | No inference from G0–G3 |

All G1–G3 tests must be deterministic, bounded and offline. They must not access host hardware, physical devices, user data, real services, external AI providers, network endpoints or filesystem-backed fixtures. Fake time advances only through explicit test inputs; tests must not sleep or depend on wall-clock scheduling.

## 3. Canonical test fixture model

The future reference harness should construct only immutable/in-memory fixtures:

- **IdentityFixture:** owner_id, object_id, generation, contract_version and capability reference label (never a real credential).
- **WorkspaceFixture:** workspace_id, mode, display_space_id and stable component identities.
- **FocusFixture:** keyboard_focus, pointer_hover, pointer_capture, accessibility_cursor and restoration token as independent fields.
- **MappingFixture:** mapping_generation, logical viewport, safe insets, transforms, stable hit regions and semantic bounds.
- **PresentationFixture:** scene/frame generation, LKG descriptor, asset lease IDs, Theme version and resource decision sequence.
- **PrivacyFixture:** classification, redaction-policy generation, consent scope, target session, purpose, expiry and revocation state; test content is synthetic.
- **ResourceFixture:** synthetic per-domain capacity/pressure, service-class minimums, queue limits and explicit fake-clock ticks.
- **ProviderFixture:** deterministic success, pending, failure, timeout-by-fake-clock, stale completion and cancellation acknowledgement outcomes.
- **EventLog:** ordered immutable input events and expected decision trace; replay must not call real clocks or providers.

Fixture IDs and content must be synthetic. Tests must not point to the user's documents, folders, actual conversations, connected accounts or actual credentials.

## 4. Cross-contract invariants (non-negotiable oracles)

| ID | Invariant / oracle | Failure outcome |
|---|---|---|
| G-INV-01 | Exactly one canonical owner exists for each mutable state domain; projections cannot write canonical state | Reject request; canonical snapshot unchanged |
| G-INV-02 | Every action validates owner, object identity, generation, current state and capability at commit time | Stale/unauthorized action rejected; never rebind by label/path |
| G-INV-03 | Workspace mode, keyboard focus, hover, pointer capture, accessibility cursor, selection and visual attention remain orthogonal | Reject implicit cross-domain state mutation |
| G-INV-04 | One active keyboard focus owner; invalid restoration token resolves to OS safe anchor | No arbitrary App focus |
| G-INV-05 | Render, hit-test and semantic bounds in one published frame use the same DisplayMapping generation | Reject mixed-generation publication |
| G-INV-06 | Visual depth/opacity/motion does not change hit geometry, trust, permission, focus or scheduling priority | Presentation-only update |
| G-INV-07 | App/provider failure is isolated; OS Shell/recovery and unrelated surfaces remain valid | Region-local fallback or explicit unavailable state |
| G-INV-08 | OS critical > Presentation continuity > ordinary Apps; infeasible protected minimums fail closed | Suppress lower-class dispatch; report infeasibility |
| G-INV-09 | Work/queues/decodes/announcements/traces are bounded; cancellation and backpressure do not corrupt active state | Reject/defer/coalesce; retain active LKG |
| G-INV-10 | Frame, Theme/asset, semantic, mapping, privacy and consent freshness are independently validated | Reject stale candidate or redact projection |
| G-INV-11 | Privacy/authorization freshness outranks visual LKG continuity | Redact before visual, semantic, history, notification, diagnostic or audio fan-out |
| G-INV-12 | Unknown classification or unavailable consent/policy broker is fail-closed | No content read, AI-context inclusion or submit |
| G-INV-13 | Folder drop/share creates pending reference only; no implicit content read, recursion, AI inclusion or submit | Preserve source; require explicit next-stage authorization |
| G-INV-14 | Reduced Motion/Transparency and audio-provider loss preserve semantic state and a non-audio cue | Static/visual/text equivalent |
| G-INV-15 | Candidate recovery publishes atomically across compatible generations; failed/stale/cancelled candidate never replaces LKG | Keep previous valid state/frame |
| G-INV-16 | Recovery cannot roll back newer security/privacy revocation or resume a formerly consented operation | Re-evaluate current policy; require fresh consent |
| G-INV-17 | History and Notification canonical records are not deleted/reordered by viewport fade, tray dismiss or projection failure | Preserve canonical event order and state |
| G-INV-18 | Draft, IME composition, selection and pending attachment identity survive unrelated view reflow/failure | Preserve draft; no implicit submit |

## 5. Scenario catalogue and fault injection

Each scenario must assert both the expected result and forbidden side effects. Inject one fault at a time first; then run selected pairwise combinations. Every event is keyed by deterministic request/event ID and generation.

| ID | Scenario / injection | Required assertions |
|---|---|---|
| G-S01 | App stalls while OS Shell and another App have valid frames | OS Shell, SystemRail/Tray and unrelated App remain; failed App isolated; no global clear |
| G-S02 | App crashes during pending frame replacement | Pending candidate cancelled/fenced; active LKG lease remains; focus/capture references invalidated safely |
| G-S03 | OS critical pressure arrives with queued App work | OS/Priority classes precede Apps; App dispatch suppressed; critical system state remains |
| G-S04 | Infeasible OS + Presentation minimum budget | Fail closed; no lower-class dispatch; report unmet floors without inventing guarantees |
| G-S05 | Resource pressure escalates then recovers | Immediate escalation; hysteretic/gradual recovery; no restart burst |
| G-S06 | Frame scheduler misses deadline or provider disappears | Stale work dropped/deferred; valid LKG retained; neutral fallback if no valid LKG |
| G-S07 | Theme version changes while old frame is pending | Old generation cannot publish; exact new Theme version and asset refs required |
| G-S08 | Asset decode fails, exceeds budget or license/hash mismatches | Explicit approved fallback; no unbounded decode; old valid frame remains |
| G-S09 | DisplayMapping changes during render/hit/semantic preparation | Mixed-generation geometry rejected; all projections rebuilt against one generation |
| G-S10 | Focus target disappears before restoration | Old token rejected; OS safe focus anchor selected |
| G-S11 | Hover enters Spatial Start branch while Composer owns keyboard focus | Axis attention changes only; Composer keyboard focus remains |
| G-S12 | Non-modal ContextDock appears while user types | No focus theft; no draft/IME commit or cancel unless explicitly requested |
| G-S13 | Modal/OS recovery preempts App focus | Scope isolation; App cannot dismiss OS recovery; valid restoration or safe anchor |
| G-S14 | Semantic node generation changes before assistive action | Action rejected as stale; owner re-resolves; no action replay |
| G-S15 | Assistive provider disappears | Valid semantic snapshot retained only while source/policy current; keyboard/OS recovery route remains |
| G-S16 | Consent expires/revokes while sensitive content is in LKG | Redact immediately before every fan-out; stale visual pixels cannot be restored |
| G-S17 | Classification/policy broker unavailable | Unknown defaults sensitive; block read/AI inclusion/submit; review/cancel remains reachable |
| G-S18 | Folder drop then cancel/remove/source mutation | Pending reference only; source unchanged; stale source rejected; no implicit recursive read |
| G-S19 | Notification projection dismisses while History remains | Canonical notification/history record preserved; projection dismiss does not erase event |
| G-S20 | Audio provider lost during critical notification | Visual + semantic/text cue remains; no false claim of audible delivery |
| G-S21 | Reduced Motion/Transparency toggled during transition | Deterministic static/fade alternative; identity, geometry and action semantics unchanged |
| G-S22 | Responsive profile/locale/RTL/high contrast changes during draft | Stable component identity, focus, scroll, draft, attachment and reachable OS controls |
| G-S23 | Cancellation races successful async completion | Completion must revalidate owner/generation/policy; cancelled/stale work cannot publish |
| G-S24 | Candidate partially prepares resources then admission fails | Atomic rollback of candidate resources; active leases and LKG unchanged |
| G-S25 | Repeated pressure/degrade/recover cycles | Counters/queues bounded; no stale generation, leaked lease or duplicate announcement |
| G-S26 | Diagnostic/announcement fan-out under sensitive state | Redaction precedes fan-out; bounded reason codes only; no source content leakage |
| G-S27 | Global resource pressure and Presentation-local quality degradation occur together | F global arbiter first suppresses speculative App/background work and enforces protected budgets; D only degrades admitted Presentation quality; no cross-class priority inversion |
| G-S28 | Pointer capture, OS modal preemption and mapping-generation replacement race | OS modal preempts first; stale mapping/capture rejected; capture cancelled idempotently; no wrong-owner or fallthrough event |
| G-S29 | Spatial Start neutral region overlaps no exact scroll owner while History/Folder/Composer are visible | No target receives the event; no fallthrough; explicit hit on one local viewport routes only to that owner |

For each scenario, capture: initial immutable snapshot, ordered input events, injected provider outcomes, expected transition trace, resulting canonical state, resulting projections, resource/lease counters and forbidden side-effect assertions. A test must fail if it can only verify a screenshot or final enum while missing ownership and intermediate transitions.

## 6. A–I traceability and evidence requirements

| Contract | Required test groups | Existing upstream evidence | Spatial integration status |
|---|---|---|---|
| A1 Composition/coordinates/ownership | G-S09, G-S22; mapping/hit/semantic generation coherence; rail/tray reachability; notification projection ownership | Existing Presentation geometry/semantic tests only cover local primitives | SPECIFIED; no Spatial runtime |
| B State/focus | G-S10–G-S13, G-S18, G-S22; orthogonal state, focus restoration, hover non-stealing, modal scope | No complete Spatial focus runtime tests | SPECIFIED |
| C Component/lifecycle/owner | G-INV-01/02/07/17/18; owner failure, duplicate request, idempotence, dependency direction | PresentationSupervisor tests cover frame owner/failure only | SPECIFIED |
| D Visibility/motion | G-S11, G-S20–G-S22; contrast, reduced motion/transparency, stable hit areas, semantic alternatives | Theme adapter/preview tests cover token state, contrast fixtures and reduced-motion geometry | UPSTREAM-VERIFIED only |
| E Accessibility/privacy | G-S14–G-S19, G-S26; semantic action validation, consent stages, redaction-before-fan-out, unknown fail-closed | Existing tests/test_presentation.py checks local semantic labels; no complete consent broker/runtime test | SPECIFIED |
| F Resource/continuity | G-S01–G-S09, G-S23–G-S25; priority, budget feasibility, LKG, leases, cancellation, staged recovery | Existing P1–P6b tests cover their own resource/presentation owners | UPSTREAM-VERIFIED only |
| Cross-contract | G-S09, G-S16, G-S22–G-S29; atomic multi-generation publish, D/F precedence, routing and policy freshness | No current end-to-end Spatial integration test | SPECIFIED |

### 6.1 H/I per-invariant traceability matrix

| Contract | Invariant | Upstream authority | Downstream dependency | Failure oracle | Scenario IDs |
|---|---|---|---|---|---|
| H Timeline/Composer | H-INV-01 | A1 coordinate/owner; C Conversation/History owners | Conversation service order, Timeline projection, search and virtualization | Reject projection mutation; preserve source order and owner identity | H-S01, H-S11 |
| H Timeline/Composer | H-INV-02 | A1 NotificationService; C owner/data-flow rules | NotificationService, Rail/Tray/History projections | Reject projection write; route action to NotificationService | H-S12 |
| H Timeline/Composer | H-INV-03 | D visibility/virtualization; E semantic/privacy; F LKG | History viewport, search, semantic projection, virtual cells | Preserve canonical records; only viewport changes | H-S01, H-S09, H-S10, H-S14 |
| H Timeline/Composer | H-INV-04 | B orthogonal focus/state; C Shell Composer/History owners | Composer draft, History viewport and mode transitions | Preserve draft/editing snapshot and recall route | H-S02, H-S08, H-S16 |
| H Timeline/Composer | H-INV-05 | B input/focus; C Input/IME boundary | IME adapter and Composer submit gate | Reject implicit submit; preserve composition/draft | H-S03, H-S04 |
| H Timeline/Composer | H-INV-06 | C submit owner/idempotency; E consent | Conversation service/session, Composer status projection | No false accepted/delivered state; require owner acknowledgement | H-S06, H-S07, H-S18 |
| H Timeline/Composer | H-INV-07 | A1 stable identity/generation; C lifecycle; D/F presentation freshness; E privacy | Virtualization cell, async content/layout callbacks | Discard stale callback and clear old cell state before reuse | H-S09, H-S10 |
| H Timeline/Composer | H-INV-08 | B focus/cursor orthogonality; E semantic navigation | FocusPolicy, Accessibility cursor, History scroll and Composer caret | No implicit cross-state movement | H-S02, H-S17 |
| H Timeline/Composer | H-INV-09 | E classification/redaction/revocation; F privacy-over-LKG | Render, semantic, search, notification, history and diagnostics fan-out | Redact/invalidate before next publication; LKG cannot restore payload | H-S10, H-S13, H-S14, H-S18, G-S16/G-S26 |
| H Timeline/Composer | H-INV-10 | C handoff/resolver; E staged consent; F fail-closed | PendingAttachmentSet, content resolver, Composer submit | Keep reference-only; no read/submit/context inclusion without separate authorization | H-S15, H-S18, G-S18 |
| H Timeline/Composer | H-INV-11 | A1 source identity; C event/record owners | Cross-source Timeline merge and search | Stable deterministic tie-break; no false global causality | H-S11 |
| H Timeline/Composer | H-INV-12 | B focus/restoration; C lifecycle; D reflow; F bounded recovery | Composer, IME, attachments, History viewport and focus restore | Restore valid state or explicit safe recovery; never auto-submit | H-S02, H-S07, H-S08, H-S16, H-S18 |
| I Spatial Start | I-INV-01 | A1 coordinate/owner; C catalog/SpatialStart owner | Spatial Start axis projection and catalog adapter | Reject four-axis interpretation; preserve two axis identities | I-S01–I-S06, I-S18 |
| I Spatial Start | I-INV-02 | B neutral/input state; D neutral-depth policy | InputRouter, axis hit state and wheel target | No active axis or wheel target in center/outside-X | I-S04, I-S05, I-S08, G-S29 |
| I Spatial Start | I-INV-03 | A1 logical geometry; D whole-axis presentation | Axis projection and branch-to-axis mapping | Normalize either branch to same parent axis identity | I-S01–I-S03 |
| I Spatial Start | I-INV-04 | A1 mapping/hit geometry; B focus; D visibility/motion | Render, hit-test, focus and scheduler adapters | Presentation-only transition; stable hit/focus/permission/priority | I-S01–I-S06, I-S19 |
| I Spatial Start | I-INV-05 | B orthogonal state; E accessibility/privacy | Pointer hover, preview/selection, activation and semantic cursor | Reject implicit cross-domain mutation | I-S14, I-S16–I-S19 |
| I Spatial Start | I-INV-06 | A1 DisplayMapping; B §5.1; C InputRouter; F generation fencing | InputRouter and SpatialStart axis-local wheel handler | Route only to exact current-generation axis owner; stale/neutral/foreign capture drops with no fallthrough | I-S07–I-S10, G-S28, G-S29 |
| I Spatial Start | I-INV-07 | C Registry/Graph/Workspace identity and activation | Catalog projection, activation request and WindowManager | Reject stale owner+ID+generation; no label/path substitution | I-S11–I-S13 |
| I Spatial Start | I-INV-08 | C versioned catalog projection; F stale completion | Axis ordering and selected-node identity | Preserve selected identity or explicitly invalidate; no index shift | I-S11, I-S12 |
| I Spatial Start | I-INV-09 | A1 Shell surfaces/NotificationService; B modal focus | SystemRail, SystemTray and SpatialStart surface lifecycle | Reject owner merge or App namespace injection | I-S14, I-S20 |
| I Spatial Start | I-INV-10 | B §5.1; C FolderContentViewport/StartFolder owner | Folder viewport, X axis state and handoff adapter | Preserve X topology; exact Folder owner only; no implicit content read | I-S08, I-S09, I-S15 |
| I Spatial Start | I-INV-11 | B focus/input; E semantic/accessibility | Keyboard, touch, screen-reader, semantic list/search | Provide equivalent reachable action path or explicit unavailable state | I-S16–I-S19 |
| I Spatial Start | I-INV-12 | C provider lifecycle; E redaction; F LKG/resource recovery | Catalog, OS Rail/recovery, Presentation and async icon/preview | Keep valid snapshot or explicit unavailable state; never clear OS navigation | I-S20, G-S01, G-S20, G-S25 |


### 6.2 Traceability rules

The H/I rows above are normative traceability entries, not duplicate invariant definitions. The canonical invariant wording remains in H §§12.1 and I §11.1; scenario oracles remain in the originating G/H/I scenario tables. Every invariant must have all four links: upstream authority, downstream owner/dependency, failure behavior and one or more deterministic scenario IDs. A row with a missing link is not traceable and cannot be counted as covered.

G-INV/G-S rows define the shared fault-injection envelope; H-INV/H-S and I-INV/I-S retain component-specific semantics. G-S27–G-S29 are new cross-contract scenarios for D/F ordering and shared input routing. No scenario is considered executed by being listed here.

## 7. Existing upstream regression allowlist (not Spatial acceptance)

These exact files are candidates for a later, explicitly scoped pure/in-memory upstream regression run. The AST audit below counted top-level tests and found no tmp_path/tmpdir fixtures or direct filesystem/process calls in these files. A pytest parameter named request is a local test input, not the pytest request fixture.

| Exact file | Top-level test functions | Evidence role |
|---|---:|---|
| tests/test_presentation.py | 8 | Presentation primitive contracts and semantic labels |
| tests/test_presentation_supervisor.py | 28 | LKG, app isolation, queue bounds, candidate leases and cancellation |
| tests/test_frame_scheduler.py | 13 | Priority, deadlines, coalescing, queue bounds |
| tests/test_resource_priority.py | 17 | Pressure transitions, protected class ordering and staged recovery |
| tests/test_resource_budget.py | 8 | Multi-domain budgets and infeasible minimum fail-closed |
| tests/test_resource_decision.py | 13 | Synthetic snapshot/replay determinism and bounded trace |
| tests/test_theme.py | 31 | Theme schema, immutable snapshots, fallback and bounded values |
| tests/test_theme_adapters.py | 22 | Geometry/color/typography/motion/semantic token adapters |
| tests/test_theme_preview.py | 12 | CPU preview, contrast fixtures, reduced-motion geometry, LKG |
| tests/test_presentation_asset_pipeline.py | 19 | Exact asset identity, generation, budget, lease and fallback |
| **Total** | **171** | Existing upstream owners only; not W4.10a Spatial behavior |

Selection restrictions:

1. Never use broad pytest discovery or a directory-level test target.
2. Before any future execution, re-run AST and source audit on the exact selected files and inspect the complete command.
3. Do not treat -k not tmp_path as a fixture exclusion. It filters test names, not fixture use.
4. Exclude any file/test with tmp_path, tmpdir, filesystem writes, user-data paths, subprocess/process creation, real sockets, device access or external service calls.
5. Use explicit filenames or explicit reviewed node IDs only; fail before pytest if the selection is empty.
6. The allowlist is not an instruction to run tests in this work package. It is an audited candidate set for a separately scoped regression action.

## 8. Explicitly forbidden on the daily host

- tests/l5/ and all real kernel integration: namespace, mount, Landlock, seccomp, privileged operations or syscall isolation experiments.
- Real Guest/VM/KVM, container privilege experiments, device nodes, ioctl, firmware/driver, DMA, VFIO, PCIe passthrough.
- Physical storage writes, filesystem durability/GC/process integration or tests using pytest temporary directories.
- GPU, DRM/KMS, display, monitor, audio, input or other hardware/device tests.
- Real OS scheduler, CPU/RAM/IO reservation, timing guarantee or physical display continuity claims.
- Network, real service, external AI provider or user data/credential tests.

A VM is not automatically safe. Any future VM test requires separate approval, disposable images, strict CPU/RAM/I/O limits and no hardware passthrough.

## 9. Acceptance gates for W4.10a-G

- [x] A–I requirements are mapped to invariants and deterministic scenario IDs; H/I have per-invariant upstream/downstream/failure/scenario rows.
- [x] State/owner/generation, focus, mapping, privacy/consent, resource and recovery oracles are explicit.
- [x] D/F global-versus-local degradation precedence and B/C/I shared input-routing precedence have combined deterministic scenario oracles.
- [x] Fault injection and forbidden side effects are defined.
- [x] Existing upstream evidence is distinguished from Spatial integration evidence.
- [x] Candidate upstream regression files are explicitly enumerated and AST-audited for fixture/filesystem/process boundary.
- [x] Daily-host prohibited test classes and approval boundary are explicit.
- [ ] A real Spatial reference model exists and passes G1 tests.
- [ ] Mock/replay integration exists and passes G2 tests.
- [ ] Spatial component runtime exists and passes G3/G4 as separately authorized.

The last three are intentionally not claimed: A1/B/C/D/E/F/H/I are still contracts and W4.11+ runtime is not released. G is accepted as a **test/acceptance specification**, not as executable Spatial conformance.

## 10. Safety and maturity

This work package is documentation-only. No tests, py_compile, runtime, host metrics, VM/Guest, kernel, namespace, mount, L5, GPU/display/audio/input hardware, device operation, filesystem-backed fixture or external AI submission was executed. Static AST inspection only read the ten candidate test files. No commit/push.

**Acceptance maturity:** SPECIFIED test model. Existing Presentation/Theme tests remain upstream component evidence only; no claim is made that the Spatial Desktop runtime exists or passes these scenarios.
