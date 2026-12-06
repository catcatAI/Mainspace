# Accessibility Assistive Action Bridge Scope — W4.12-A5.0

**Status:** ACCEPTED — static owner/API review only  
**Date:** 2026-12-07  
**Depends on:** W4.12-A1 semantic action schema, A2 tree model, A3.1 tree owner, A4.1 navigation cursor; W4.11 WindowManager/Workspace/Capability/Focus owners  
**Next:** W4.12-A5.1 typed assistive action bridge contract and bounded implementation

## 1. Purpose and hard authority boundary

A5 is an intent translation and routing layer. It is not an action executor, policy authority, target owner, focus owner, source data owner or generic callback dispatcher.

The only canonical state transition path is:

1. A user-initiated assistive modality produces an explicit command against the current cursor.
2. Accessibility validates the exact current tree, node and action descriptor binding.
3. Accessibility constructs a bounded, typed request addressed to one registered target owner.
4. The target's canonical capability authority evaluates the exact requester, request, capability and target subject.
5. The target owner independently revalidates its own owner generation, target object generation, current state, policy generation, request replay and operation preconditions.
6. The target owner returns its typed acknowledgement. Accessibility reports that acknowledgement without upgrading, rewriting or inferring success.
7. Any keyboard focus transfer is a separate request to FocusPolicy with a separate acknowledgement.

A semantic action descriptor is a locator/description of an available operation, **not a capability grant**. A visible/enabled node, cursor position, label, action ID, tree membership, user preference or prior capability decision cannot authorize an operation.

## 2. Exact source/API inventory

### 2.1 A1/A2 semantic action schema

runtime/accessibility_semantic_tree.py currently defines:
- SemanticActionKind: ACTIVATE, SET_VALUE, EXPAND, COLLAPSE, SCROLL_FORWARD, SCROLL_BACKWARD, DISMISS.
- SemanticActionRef: action_id, target_owner, target_object_id, target_generation, action_kind, bounded scalar parameters (maximum 16).
- SemanticNodeSnapshot.actions: immutable tuple, maximum 32 by schema; the default tree hard limit is 16 actions per node.

The action descriptor does not carry a capability decision, requester identity, request ID, idempotency key, fingerprint, target-owner contract version, target-state revision, deadline, or acknowledgement. The tree contract text specifies the intended request envelope and owner-side validation but A2 has not implemented an action request/ack protocol.

SemanticActionKind is broader than currently implemented target-owner operations. It must not be treated as proof that every action kind is currently executable.

### 2.2 WindowManager

Inspected:
- runtime/window_manager_model.py
- runtime/window_manager.py
- runtime/window_manager_replay.py
- runtime/policy_capability.py
- tests/test_window_manager_model.py
- tests/test_window_manager_replay.py

The current WindowManager request contract is wm-model/2:
- RequestRef: request ID, source/target owner IDs, idempotency key, fingerprint, target generation, source generation and positive request sequence.
- CapabilityDecision: policy owner/generation, decision ID, exact request ID/fingerprint, requester owner/generation, stable CapabilityId, exact subject owner/ID/generation, typed ALLOW/DENY/DEFER and reason code.
- Target reducer checks target owner/generation, contract version, issuer, requester binding, request/fingerprint binding, policy generation, exact capability ID, exact subject generation, ALLOW outcome, retained idempotency receipt and source sequence high-water.
- Request receipts are bounded (default 256; configured model limits).
- Target operations currently include create, activate, visibility set, move and close. No generic SET_VALUE, expand/collapse, scroll or dismiss endpoint exists.
- WindowManagerService is a synchronous in-process façade; it serializes its own reducer updates.
- activate_window commits WindowManager activation and returns a separate FocusRequest; keyboard focus remains FocusPolicy-owned. A deferred activation may require Workspace selection first.
- complete_close and lifecycle acknowledgements are owner-originated operations, not callable semantic actions.

PolicyCapabilityAdapter translates the canonical PolicyModule reply to a typed WindowManager CapabilityDecision; query failure maps to DEFER. A bridge must use this adapter or an equivalent approved canonical adapter, never manufacture ALLOW decisions.

### 2.3 Workspace service

Inspected:
- runtime/workspace_service.py
- runtime/policy_capability.py
- tests/test_workspace_service.py

The current Workspace request contract is workspace-model/1:
- WorkspaceRequestRef binds requester/target owner and generations, request ID, idempotency key, fingerprint and positive sequence.
- WorkspaceDecision binds issuer/policy generation, exact requester/request/fingerprint, stable Workspace capability, exact subject owner/ID/generation and typed ALLOW/DENY/DEFER.
- Owner checks current generation, policy generation, exact request/capability/subject binding, replay receipts and sequence high-water; receipts and requester cursors are bounded.
- Current mutations are create, select and reorder. There is no delete/close API and no action-value/scroll endpoint.
- Selection returns a revision-fenced WorkspaceSelectionAck.

Workspace selection is not an implicit side effect of cursor navigation. It requires its own explicit command and owner request. Window activation may return a Workspace selection prerequisite; only the Workspace owner can commit it.

### 2.4 FocusPolicy

Inspected:
- runtime/focus_policy.py
- runtime/spatial_contracts.py
- tests/test_focus_policy.py

FocusPolicy is the sole keyboard-focus arbiter. Window activation can yield a separate FocusRequest; it does not mean focus has been granted. A5 may return a focus request/ack reference to the caller but must never mutate FocusPolicy state or collapse its outcome into the action acknowledgement.

### 2.5 Current integration gaps

1. No implemented SemanticActionRequest or SemanticActionAck Python types.
2. No canonical action registry mapping a semantic action descriptor to a concrete target-owner request constructor and response decoder.
3. No canonical resolver that proves a semantic target object ID is a current WindowRef, WorkspaceRef or another owner-specific typed ref. Do not construct arbitrary refs from untrusted descriptor strings without an owner snapshot/resolver.
4. No component-owner typed APIs for SET_VALUE, EXPAND, COLLAPSE, SCROLL_FORWARD, SCROLL_BACKWARD or DISMISS.
5. No common action deadline/cancellation contract or cross-owner transaction. Do not promise atomicity across Policy, Workspace, WindowManager and FocusPolicy.
6. A3.2 live component semantic adapters remain blocked on typed component source APIs and a real Privacy/Consent authority. A5 cannot bypass that gate by executing actions against unverified dynamic semantic content.
7. The current action descriptor is a snapshot, not a live authorization. It can become stale immediately after publication.

## 3. Frozen A5 request envelope

A5.1 must introduce a new, immutable, bounded request/ack envelope in its own allowlisted module. It must not edit A1/A2 shared schema or retrofit existing owners.

Minimum request binding:
- bridge contract version;
- unique request ID and idempotency key;
- canonical fingerprint over every action-relevant field;
- exact SemanticTreeRef + tree generation/revision;
- exact SemanticNodeRef + source owner generation;
- exact SemanticActionRef (including exact target owner/object/generation, kind and parameters);
- requester owner ID and generation (the accessibility session/bridge owner, not the App or node source);
- target owner ID and generation;
- exact target typed-ref kind and ref (resolved by a trusted owner registry/resolver);
- expected target state revision where the target API supports one;
- bounded request sequence and deadline/budget;
- exact target capability ID/context reference (not a Boolean or self-issued ALLOW);
- no raw UI label, arbitrary callback, executable payload, filesystem path, process handle, device identifier or unbounded user payload.

Minimum acknowledgement:
- exact request/idempotency/fingerprint binding;
- target owner and generation;
- typed outcome: ACCEPTED, DUPLICATE, REJECTED, STALE, UNAVAILABLE, BACKPRESSURE;
- target's own reason/error class and committed target revision/ref when available;
- optional independent Workspace prerequisite result and optional independent FocusPolicy request/ack reference;
- no fabricated "effect completed" claim beyond what the target owner explicitly acknowledges.

The bridge must distinguish ACCEPTED (owner accepted/committed according to that owner's contract) from external downstream completion (e.g. App runtime effect). It cannot claim the latter unless a separately defined owner event confirms it.

## 4. A5.1 supported-action matrix

| Semantic kind | Current target API evidence | A5.1 decision |
|---|---|---|
| ACTIVATE | WindowManager activate_window exists; requires exact current WindowRef, WINDOW_ACTIVATE capability, and may defer on Workspace selection; FocusPolicy request is separate | Candidate first supported operation, only after trusted resolver proves exact WindowRef binding and capability is re-queried for this exact request |
| SET_VALUE | No generic value owner/API | UNAVAILABLE; do not synthesize component mutation |
| EXPAND / COLLAPSE | No generic disclosure/expansion owner/API | UNAVAILABLE until the owning component publishes a typed API |
| SCROLL_FORWARD / SCROLL_BACKWARD | No generic scroll/viewport owner/API | UNAVAILABLE until the exact viewport owner contract is registered |
| DISMISS | No generic dismiss owner/API; notification/component lifecycles are separate | UNAVAILABLE until a typed target owner API exists |
| Workspace selection | WorkspaceService select_workspace exists but is not a SemanticActionKind | Separate explicit command only; never infer from cursor move or arbitrary ACTIVATE |
| Window visibility/move/close | WindowManager APIs exist but are not represented by current semantic action kinds | Not exposed by A5.1 unless a later explicit semantic action contract and capability review authorize them |

A5.1 should initially implement the request/ack bridge and an explicit WindowManager activation adapter only if the trusted target-ref resolver and canonical PolicyModule dependency are available. If either is missing, ship the typed bridge contract and a rejecting/unavailable adapter; do not add a guessed resolver or fake authorization. Other action kinds remain explicitly unavailable.

## 5. Execution and failure rules

- Revalidate tree identity/generation/revision and exact node/action membership immediately before dispatch. Any tree revision change requires fresh lookup; never replay a stale descriptor by matching action ID, label or target string alone.
- Validate action descriptor exact equality against the current node snapshot, including target generation, kind and parameters.
- Resolve target through a registered trusted target-owner adapter. Unknown owner, unknown target kind or absent resolver → UNAVAILABLE/REJECTED; never fall through to another owner.
- Verify requester identity/generation is the registered bridge/session owner; do not accept caller-supplied owner strings as authentication.
- Allocate a unique request ID, idempotency key, monotonic per-requester sequence and canonical fingerprint. Retries preserve exact identity/fingerprint; changed parameters require a new request identity.
- Re-query canonical capability authority for every new operation. Never reuse an old ALLOW across request ID, target generation, policy generation, source generation or changed fingerprint. DENY/DEFER/query exception is fail-closed.
- Target owner is final arbiter. It independently checks all fields and current state; bridge prechecks are defense-in-depth, not a substitute.
- Exact replay returns the owner's recorded result; conflicting idempotency reuse rejects; stale sequence/generation rejects; receipts and pending work remain bounded.
- Do not retry a mutating operation automatically after uncertain timeout. Query target status using the same idempotency identity if that owner exposes reconciliation; otherwise return UNAVAILABLE/uncertain without issuing a new side effect.
- Owner acknowledgement is copied as typed data, not interpreted as success by the bridge.
- If activation returns a separate Workspace prerequisite, it must be handled by a separately authorized Workspace request; then revalidate/reissue activation under its own documented idempotency semantics. Do not claim cross-owner atomicity.
- If activation returns a FocusRequest, pass it separately to FocusPolicy only under the explicit user activation policy; report focus denial/preemption independently and do not roll back a valid WindowManager commit.
- No action callback may run while holding bridge locks. No arbitrary callbacks are stored in semantic descriptors.
- No direct target state mutation, no focus state mutation, no input/pointer/selection mutation, no announcements/audio, no IPC or process operations.

## 6. Exact A5.1 allowlist proposal

New files only:
- runtime/accessibility_action_bridge.py
- tests/test_accessibility_action_bridge.py
- docs/ACCESSIBILITY_ASSISTIVE_ACTION_ARCHITECTURE.md
- records/W4_12_A5_1_ACCESSIBILITY_ACTION_BRIDGE_ACCEPTANCE_2026-12-07.md

Plan/status/index updates:
- plans/MAINSPACE_ACCESSIBILITY_PLAN.md
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- PROJECT_STATUS.md
- docs/README.md
- records/README.md

No edits to:
- runtime/accessibility_semantic_tree.py / tests/test_accessibility_semantic_tree.py;
- runtime/accessibility_navigation.py / its tests;
- runtime/window_manager*.py / corresponding tests;
- runtime/workspace_service.py / tests;
- runtime/policy.py, runtime/policy_capability.py, FocusPolicy or spatial shared contracts;
- live component adapters, privacy/consent runtime, InputRouter, Audio or platform APIs.

Any required shared-contract extension or new target-owner API discovered during A5.1 must be stopped and separately scoped before modification.

## 7. A5.1 acceptance matrix

1. Valid exact action descriptor/current tree revision dispatches only through its registered adapter.
2. Missing/stale tree, node or source generation is rejected before target invocation.
3. Descriptor mismatch (target owner/object/generation/kind/parameters) is rejected.
4. Unknown target owner or unsupported action kind fails closed without fallback routing.
5. Request identity/fingerprint/idempotency are stable and bounded.
6. Exact replay returns duplicate/owner receipt; conflicting key reuse rejects.
7. Sequence high-water and receipt eviction cannot revive old actions.
8. Policy ALLOW is exact-request/subject/generation-bound; DENY, DEFER, stale policy and query exception fail closed.
9. Target owner independently rejects stale target generation, owner generation and target state.
10. Target owner acknowledgement is passed through without synthetic success.
11. ACTIVATE maps only to an exact trusted WindowRef and WindowManager WINDOW_ACTIVATE.
12. Deferred Workspace prerequisite remains a distinct WorkspaceService request and result.
13. Focus transfer remains a separate FocusPolicy decision; focus denial does not rewrite the action result.
14. SET_VALUE, expand/collapse, scroll and dismiss return unavailable until typed owners exist.
15. No direct state mutation, no generic callbacks, no input/selection/audio side effects.
16. Multiple bridge/session instances remain isolated; quotas and request/receipt storage are bounded.

## 8. Static review decision

W4.12-A5.0 is ACCEPTED as a static inventory and boundary freeze only. It does not implement an action bridge or assert end-to-end action availability. The first safe implementation candidate is a narrowly registered WindowManager activation adapter; all other semantic action kinds remain unavailable until their canonical target owners expose typed APIs.
