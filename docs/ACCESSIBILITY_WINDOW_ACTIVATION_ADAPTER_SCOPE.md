# W4.12-A5.2 — Trusted WindowRef Resolver and WindowManager Activation Adapter Scope

**Date:** 2026-12-07  
**Status:** ACCEPTED — static/API review only  
**Depends on:** W4.12-A5.0/A5.1; W4.11-D2B WindowManagerService; W4.11-D3D1 PolicyCapabilityAdapter  
**Next:** W4.12-A5.3 bounded WindowManager ACTIVATE adapter implementation

## 1. Decision

A trusted resolver can be implemented without changing the shared spatial contract or WindowManager owner API. The canonical source is the injected WindowManagerService.snapshot() immutable state. WindowManagerState.window(ref) and its windows tuple expose the exact currently registered WindowRef values. The resolver must select only a record whose complete owner_id, window_id and per-window generation exactly match the semantic descriptor; it returns the record's existing ref object/value, never constructs a new reference from descriptor strings.

The production activation adapter is also feasible using existing owner APIs:
- WindowManagerService.snapshot() provides current window_owner, window_owner_generation and capability_policy_generation.
- PolicyCapabilityAdapter.decide_window() obtains the canonical PolicyModule decision and translates it to the existing typed CapabilityDecision; missing exact grants and query failures are DEFER, never ALLOW.
- WindowManagerService.activate_window() invokes the final reducer, which independently validates WindowManager owner generation, wm-model/2, policy owner/generation, exact requester/request/fingerprint, WINDOW_ACTIVATE, exact WindowRef subject generation, ALLOW, replay receipt and requester sequence, then checks current lifecycle/runtime/display/workspace preconditions.
- No new generic action callback, shared ref type or target-owner API is required.

A5.2 is static only. It does not wire production ports or claim that ACTIVATE now executes.

## 2. Exact resolver design

Proposed A5.3 resolver input is the exact SemanticActionRef; only ACTIVATE is eligible.

1. Read one immutable WindowManagerService.snapshot().
2. Require action.target_owner == state.window_owner.
3. Find a single WindowRecord whose existing record.ref.owner_id, record.ref.window_id and record.ref.generation equal the descriptor's target owner/object/generation.
4. Require exactly one match. Zero matches is STALE; duplicate matches or malformed owner snapshot is UNAVAILABLE/REJECTED.
5. Return ResolvedActionTarget(..., typed_ref=record.ref).
6. Do not resolve by label, semantic node ID, source fragment, title, list index, path or object name. Do not synthesize WindowRef.

The resolver proves current registration and exact identity only. It does not decide whether the window is ready, visible, in the active Workspace or activatable; those are target-owner preconditions and remain WindowManager's responsibility.

**Generation distinction:** WindowRef.generation is the per-window subject generation carried by SemanticActionRef.target_generation. WindowManagerState.window_owner_generation is a separate owner-instance generation required by wm-model/2 RequestRef.target_generation. A5.3 must not conflate them. The activation request must use the latest owner generation from the current WindowManager snapshot; the capability subject remains the exact per-window WindowRef.

## 3. Policy and request mapping

A5.3 must create a real runtime.window_manager_model.RequestRef:
- request_id, source_owner, source_generation, request_sequence, idempotency_key and fingerprint derive unchanged from the accepted A5.1 bridge request;
- target_owner is the current WindowManager owner;
- target_generation is the current WindowManagerState.window_owner_generation;
- contract version remains wm-model/2.

Call PolicyCapabilityAdapter.decide_window(request_ref, CapabilityId.WINDOW_ACTIVATE, exact_window_ref) for each new operation. Convert its actual typed CapabilityDecision to the bridge's typed policy result; do not infer ALLOW from node/action presence, visibility, successful resolution or a prior decision. Preserve the canonical policy_owner, capability_generation, decision_id, outcome, and reason_code.

The current A5.1 ActionPolicyDecision does not carry the WindowManager owner generation needed to reconstruct the exact RequestRef, nor the canonical reason_code. A5.3 therefore has an explicit narrow bridge-contract extension: carry those fields as typed policy-decision metadata (or use an equivalently exact bounded per-request handoff with a reviewed concurrency bound). Prefer carrying them directly so no unbounded side cache or request-to-decision map is needed. Version the bridge contract if the resulting record is treated as a changed public contract.

The final adapter must reconstruct/use the exact same RequestRef and CapabilityDecision pair passed through policy evaluation. WindowManager remains the final authority and independently checks current generations and all request/subject fields.

## 4. Typed target acknowledgement extension

WindowManagerService.activate_window() returns a RuntimeOperationResult whose transition may be:
- ACCEPTED with a separate FocusRequest;
- DEFERRED with a separate WorkspaceSelectionRequest;
- REJECTED or DUPLICATE.

The current A5.1 ActionTargetAck has no typed fields for these independent follow-up requests. A5.3 must extend it with optional, exact shared-contract fields for FocusRequest and WorkspaceSelectionRequest (or an equivalently typed response envelope). Do not stringify these requests or bury them in reason/receipt IDs.

Mapping:
- ACCEPTED → action acknowledgement ACCEPTED; expose its FocusRequest independently, without asserting that FocusPolicy granted focus.
- DEFERRED → action acknowledgement remains non-success/deferred/unavailable; expose the WorkspaceSelectionRequest independently. Do not select the Workspace automatically, and do not automatically retry activation.
- REJECTED/DUPLICATE → preserve the exact target-owner status and reason/receipt semantics.
- FocusPolicy denial/preemption is not an action rollback and must not rewrite the WindowManager result.

Workspace selection requires its own requester/capability/request/ack cycle. Any later activation attempt is a new explicit operation after re-reading the semantic tree and revalidating the target. There is no cross-owner transaction or automatic retry after uncertain outcomes.

## 5. Composition and trust boundary

The resolver, policy adapter and WindowManager target adapter must be constructed by a trusted in-process composition root with references to the canonical WindowManagerService and PolicyCapabilityAdapter(PolicyModule). Test doubles remain test-only.

A5.1's requester owner/generation are immutable for one bridge instance but are not independently authenticated by the bridge. A5.3 must accept them only from a trusted assistive-session/composition owner, never from an untrusted UI command payload. The repository does not yet provide a separately implemented authenticated AssistiveSession identity owner; therefore A5.3 may demonstrate explicit trusted dependency injection in the bounded software harness, but must not claim OS-level session authentication or expose a user-facing privileged endpoint.

PolicyModule capability grants are exact over requester owner/generation, PO_WINDOW_ACTIVATE, subject owner/object/generation. No grant → DEFER. A policy generation change between query and target commit is rejected by WindowManager's own generation check.

## 6. Concurrency and replay

- Resolver snapshot is a lookup snapshot, not a reservation. WindowManager rechecks the exact ref and current preconditions under its own lock at commit.
- Owner generation and policy generation are separate. Construct RequestRef.target_generation from the latest WindowManager snapshot; stale policy decisions must fail at the target.
- Preserve bridge idempotency key/fingerprint/request identity and sequence exactly. Never issue a new request after uncertain target outcome.
- WindowManager has its own bounded receipts and source-owner sequence cursor. Bridge receipts are an additional in-process layer, not a replacement.
- A bridge instance restart resets its local sequence. Production composition must provide a fresh registered requester identity/generation or an authoritative monotonic sequence source; do not silently restart a session at sequence 1 under the same requester generation. No durable replay is claimed.
- Keep bridge lock out of resolver, policy and target owner calls.

## 7. A5.3 exact allowlist proposal

New:
- runtime/accessibility_window_activation.py
- tests/test_accessibility_window_activation.py
- records/W4_12_A5_3_WINDOW_ACTIVATION_ADAPTER_ACCEPTANCE_2026-12-07.md

Narrow bridge extension:
- runtime/accessibility_action_bridge.py
- tests/test_accessibility_action_bridge.py
- docs/ACCESSIBILITY_ASSISTIVE_ACTION_ARCHITECTURE.md

Plan/status/index:
- plans/MAINSPACE_ACCESSIBILITY_PLAN.md
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- PROJECT_STATUS.md
- docs/README.md
- records/README.md

Do not modify:
- runtime/accessibility_semantic_tree.py / existing tests;
- runtime/accessibility_tree_owner.py / existing tests;
- runtime/accessibility_navigation.py / existing tests;
- runtime/window_manager*.py / existing tests;
- runtime/policy.py, runtime/policy_capability.py, runtime/workspace_service.py, FocusPolicy or runtime/spatial_contracts.py;
- live component adapters, Privacy/Consent runtime, InputRouter, Audio, platform or hardware APIs.

If A5.3 discovers a missing target-owner contract or a need to modify those excluded owners, stop and create a separate scope review.

## 8. A5.3 acceptance matrix

1. Resolver returns only an existing exact WindowRef from the current WindowManager snapshot.
2. Wrong owner/object/per-window generation, missing ref and stale ref never dispatch.
3. No WindowRef is synthesized from semantic strings; duplicate/malformed matches fail closed.
4. RequestRef uses the current WindowManager owner generation, while the policy subject uses the exact per-window generation.
5. PolicyCapabilityAdapter is called for every new request; no grant/query exception/DEFER never reaches target.
6. Actual policy owner/generation/decision ID/outcome/reason code are preserved; stale policy generation is rejected by WindowManager.
7. Target receives the exact RequestRef and CapabilityDecision pair; WindowManager independently revalidates.
8. ACCEPTED, DUPLICATE, REJECTED and DEFERRED are mapped without synthetic success.
9. WorkspaceSelectionRequest and FocusRequest are preserved as separate typed outputs; no automatic Workspace selection/focus mutation/retry.
10. Exact replay, conflicting key reuse, sequence high-water, target receipts and bounded bridge state remain effective.
11. Multiple sessions do not share requester sequence or decision state; requester identity comes only from trusted composition.
12. No cross-owner atomicity, durable replay, OS-level authentication or platform accessibility conformance is claimed.

## 9. Static review result

**ACCEPTED.** Existing canonical APIs are sufficient for an exact read-only WindowRef resolver and a narrow in-process WindowManager activation adapter; no shared-contract or existing owner changes are required. Implementation is gated by the explicit A5.3 bridge metadata/typed-follow-up extension and trusted composition-root requester identity. This is a design/API feasibility finding, not live execution evidence.
