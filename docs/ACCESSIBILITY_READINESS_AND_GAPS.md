# W4.12-A7.2 — Accessibility Readiness and Residual-Gap Review

**Date:** 2026-12-07  
**Status:** ACCEPTED — bounded in-process software reference readiness review  
**Review scope:** W4.12-A0 through A7.1; static source/document/test-evidence inspection only  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`

## 1. Executive decision

W4.12 is accepted as a **bounded in-process accessibility software reference pipeline**. The core reference path now exists across semantic contract/model, typed source-provider seam, semantic tree owner, independent navigation cursor, typed action bridge, exact WindowManager ACTIVATE adapter, bounded announcement-intent queue and test-only multi-owner acceptance.

This decision does **not** mark W4.12 as a complete user-facing desktop accessibility system, a production OS service, an authenticated accessibility endpoint, or a WCAG/platform assistive-technology conformance implementation. A3.2 remains blocked; multiple canonical owner handoffs and all platform/device outputs remain separate work.

The accepted maturity is deliberately narrow:

- deterministic, synchronous, in-process, in-memory software behavior;
- synthetic or explicitly trusted STATIC_PUBLIC semantic fixtures;
- target-owner revalidation for the one supported action, parameter-free WindowManager ACTIVATE;
- independent accessibility cursor state;
- bounded announcement intents, not playback;
- explicit owner separation and no cross-owner transaction claim.

## 2. Traceability and implementation inventory

| Slice | Delivered artifact(s) | Evidence / maturity | Readiness |
|---|---|---|---|
| A0–A1 | Owner/privacy boundary and `semantic-tree/1` contract | Static scope and schema/design acceptance | ACCEPTED as design |
| A2 | `runtime/accessibility_semantic_tree.py` | 30 focused; 609 selected regression | ACCEPTED pure in-memory model |
| A3.0–A3.1 | `runtime/accessibility_tree_owner.py` | 25 focused; 634 selected regression | ACCEPTED provider seam/tree owner; no live component adapters |
| A3.2 | Live component source adapters | Requires typed source APIs and Privacy/Consent authority | BLOCKED; not implemented |
| A4.0–A4.1 | `runtime/accessibility_navigation.py` | 32 focused; 194 selected regression | ACCEPTED independent cursor reference owner |
| A5.0–A5.1 | `runtime/accessibility_action_bridge.py` | 13 focused bridge tests | ACCEPTED typed protocol/reference bridge |
| A5.2–A5.3 | `runtime/accessibility_window_activation.py` | 10 adapter tests; 23 combined A5.1/A5.3 focused; 296 selected regression | ACCEPTED exact in-process ACTIVATE path |
| A6.0–A6.1 | `runtime/accessibility_announcements.py` | 20 focused; 316 selected regression | ACCEPTED bounded STATIC_PUBLIC intent queue only |
| A7.0–A7.1 | Test-only integration scope and `tests/test_accessibility_integration_acceptance.py` | 5 focused; 321 selected regression | ACCEPTED bounded integration evidence |
| A7.2 | This readiness review | Static traceability and residual-gap audit | ACCEPTED; no runtime/test changes |

Test counts are per historical acceptance record and are not additive; regression sets overlap. The 321-test A7.1 selected regression is the latest explicitly recorded cross-owner/accessibility baseline, not a full-repository test result.

## 3. Authority and data-flow readiness

| Flow/domain | Current canonical authority | W4.12 status | Remaining boundary |
|---|---|---|---|
| Semantic projection | SemanticTreeOwner over registered typed providers | Implemented in-process | Providers are synthetic/static-public; no live component adapters |
| Semantic model and validation | A2 pure model | Implemented | No wire serializer or process-boundary compatibility contract |
| Navigation position | AccessibilityNavigationOwner | Implemented | Caller supplies full immutable snapshot; no direct event-stream subscription |
| Keyboard focus | W4.11 FocusPolicy | Separate owner | `FocusRequest` is not translated into `FocusTransitionRequest` |
| Workspace selection | W4.11 WorkspaceService | Separate owner | `WorkspaceSelectionRequest` is not translated into Workspace request/decision |
| Activation | WindowManagerService + PolicyCapabilityAdapter | One exact ACTIVATE path implemented | Other actions unavailable; session identity is trusted in-process composition |
| Privacy/classification/consent | No canonical runtime owner | BLOCKED dependency | Opaque `PrivacyDecisionRef` is shape/provenance data, not authorization |
| Announcement publication | AccessibilityAnnouncementQueue | Implemented | STATIC_PUBLIC `node.name` only; no dynamic/user-derived text |
| Speech/captions/device output | W4.14 Audio / future platform services | Not integrated | No consumer, TTS, screen reader, captions UI or physical output |
| Raw input/device identity | W4.13 InputRouter | Not integrated | No device event, IME, pointer capture or normalized input handoff |
| Native platform accessibility | Future OS/platform bridge | Not started | No AT-SPI/ATK, UIA, NSAccessibility or equivalent integration/conformance evidence |

## 4. Residual gaps and release gates

### G1 — Privacy/Consent authority (hard prerequisite for dynamic content)

No canonical service currently owns content classification, consent scope, expiry, revocation, redaction, or an authenticated decision receipt. A non-null `PrivacyDecisionRef` is not authorization. Keep all dynamic/user-derived names, descriptions, values, metadata and announcements unavailable. A3.2 must remain blocked until a real authority and revocation/freshness semantics exist.

### G2 — Live component semantic source adapters (A3.2)

WindowManager, Workspace, DisplayMapping, Theme, Presentation and App lifecycle snapshots are not themselves approved accessibility fragments. Add only explicit typed projection APIs from their canonical owners, each carrying exact source owner/object/generation/revision and privacy disposition. Do not scrape arbitrary state or UI labels.

### G3 — Workspace and Focus request translation

The activation adapter currently preserves `WorkspaceSelectionRequest` and `FocusRequest` as typed outputs. Neither is the canonical request shape expected by WorkspaceService or FocusPolicy. Any translator must be separately scoped, preserve requester/scope/idempotency and owner generations, and let the destination owner make the final decision. No automatic follow-up or retry is permitted.

### G4 — Assistive session identity and replay lifecycle

Bridge requester identity comes from trusted in-process dependency injection. There is no OS-authenticated AssistiveSession owner, durable replay ledger or restart recovery. Before exposing actions to an untrusted platform endpoint, define authenticated session lifecycle, revocation, generation rollover and replay behavior.

### G5 — W4.13 normalized input integration

Navigation/action owners have no raw input authority. W4.13 must define normalized intents, device/session identity, cancellation and replay before keyboard, switch, touch, pointer or IME events can safely drive the accessibility cursor/actions.

### G6 — W4.14 announcement consumer and output

The queue is intent-only. A separately authorized Audio consumer must recheck provenance immediately before fan-out, define text-to-speech/caption policy, cancellation, interruption, device loss and output privacy. No accepted intent currently proves speech or visual announcement delivery.

### G7 — Platform accessibility bridge and conformance

Native role/state/action mapping, event ordering, focus interoperability, localization, high contrast, text scaling, reduced motion, screen reader behavior and platform-specific conformance remain unimplemented and unverified. WCAG/AT conformance cannot be inferred from semantic schema tests.

### G8 — Additional action coverage

Only parameter-free ACTIVATE is executable. SET_VALUE, EXPAND, COLLAPSE, SCROLL_FORWARD, SCROLL_BACKWARD and DISMISS remain unavailable until each target owner supplies a typed, policy-checked, replay-safe mutation API.

### G9 — Cross-owner consistency and deadlines

Tree providers are read sequentially, not as a simultaneous global snapshot. A5 deadline budget is metadata, not enforced cancellation/preemption. No global transaction, rollback, timeout guarantee or cross-owner atomicity exists. Any future requirement must be separately designed rather than inferred from the test composition.

### G10 — Wire/process compatibility

Current contracts and replay ledgers are in-process/in-memory. Serialization, schema evolution, transport authentication, reconnect, durable cursor/announcement state and cross-process delivery are not implemented. Do not reuse the in-process identity/replay claims as IPC guarantees.

## 5. Evidence caveats and documentation reconciliation

1. A7.1's five integration tests are high-level compositions; the 321-test regression suite supplies broader owner-level negative-path evidence. Not all 13 A7.0 scenarios are independently instantiated in the integration module.
2. In particular, `test_tree_model_navigation_and_source_revision_are_composed_without_focus_or_wm_mutation` exercises tree and navigation owners but does not instantiate FocusPolicy/WindowManager to compare their snapshots. The no-side-effect guarantee is supported by owner/API separation and their independent suites, but that specific integration-level before/after assertion is not directly demonstrated by the named test. Do not describe it as a direct cross-owner mutation assertion.
3. Focus handoff is verified as a typed `FocusRequest` output; no production FocusPolicy translator is present. Workspace DEFERRED is similarly a typed output, not a completed WorkspaceService handoff.
4. `docs/ACCESSIBILITY_ANNOUNCEMENT_ARCHITECTURE.md` previously stated 19 focused tests while the A6.1 acceptance record and test module establish 20; this review reconciles the architecture document to 20.
5. Historical `Next:` labels inside old slice acceptance records describe the next step at that record's acceptance time. They are not current scheduling authority; the master execution plan remains the only active ordering source.
6. A4.1 navigation receipt retention uses a documented bounded FIFO eviction plus sequence high-water fencing. The no-silent-eviction guarantee for announcement pending/receipt queues must not be generalized to the navigation receipt ring.

## 6. Recommended dependency order after W4.12

1. Continue W4.13 InputRouter scope/contract work as the next W4 wave package; keep raw device/hardware access outside the current host authorization.
2. Define a canonical Privacy/Consent owner before any dynamic/user-derived semantic projection is enabled; then separately scope A3.2 component adapters.
3. Continue W4.14 Audio consumer/output work independently; only connect it to AnnouncementIntent after provenance recheck, cancellation and privacy gates are defined.
4. Scope Workspace and Focus translation adapters as separate owner-to-owner contracts; do not fold them into Accessibility.
5. Only after the above contracts stabilize, scope native platform accessibility bridges and conformance tests.

The master plan controls actual scheduling. This sequence is a dependency recommendation, not authorization to touch devices, kernel, compositor, physical audio or hardware.

## 7. Final readiness decision

**W4.12 ACCEPTED at bounded in-process software reference maturity.** A0–A7.2 are complete as the currently scoped reference pipeline and its readiness review. A3.2 and G1–G10 remain explicit residual gates; they are not silently included in this acceptance.

This is not a release-ready, production OS accessibility service. No platform or WCAG conformance is claimed. The next unique work package is W4.13 InputRouter scope/contract review, subject to the master plan and existing A-grade safety boundaries.
