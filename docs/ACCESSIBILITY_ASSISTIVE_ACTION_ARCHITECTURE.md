# Accessibility Assistive Action Bridge — W4.12-A5.1/A5.3

**Status:** ACCEPTED — bounded in-process software integration  
**Current contract:** assistive-action/2  
**Bridge:** runtime/accessibility_action_bridge.py  
**WindowManager adapter:** runtime/accessibility_window_activation.py  
**Tests:** tests/test_accessibility_action_bridge.py; tests/test_accessibility_window_activation.py

## 1. Authority boundary

Accessibility is an intent-validation and routing layer. It is not the policy authority, canonical window-state owner, focus owner, Workspace owner, input owner or action executor.

A5.1 established the immutable request/ack bridge. A5.2 statically identified the canonical WindowManager snapshot as an exact WindowRef source. A5.3 added a real in-process resolver/policy/target adapter. In a trusted composition with canonical dependencies, parameter-free ACTIVATE now reaches WindowManagerService.activate_window(). The target owner remains the final arbiter and independently revalidates all state.

This is bounded software integration, not a platform-facing screen reader or an authenticated OS accessibility endpoint.

## 2. Request and identity

ActionBridgeRequest binds:
- contract version assistive-action/2;
- bridge-session requester owner/generation, fixed at bridge construction;
- request ID derived from requester identity and monotonic session sequence;
- bounded idempotency key and SHA-256 fingerprint;
- exact canonical SemanticTreeRef, tree revision and SemanticNodeRef;
- exact SemanticActionRef, target owner and per-window generation;
- bounded deadline budget metadata (1–5000 ms; default 1000 ms).

The bridge accepts a canonical SemanticTreeOwner, not a caller-supplied snapshot. It reads the current snapshot, checks exact node/action membership, and re-reads the owner snapshot after policy evaluation immediately before target dispatch. A changed tree identity/revision or missing exact action fails closed.

The fingerprint binds requester identity, sequence, tree identity/revision, node identity and all action descriptor fields/parameters. Same-key exact replay returns DUPLICATE; changed content with the same key rejects. Sequence high-water and receipt/in-flight quotas are session-local. Receipts are retained without eviction; capacity exhaustion returns BACKPRESSURE.

## 3. Trusted WindowManager adapter

WindowManagerActivationAdapter implements the bridge resolver, policy and target ports.

### Exact resolver

- Reads WindowManagerService.snapshot(), an immutable canonical WindowManagerState.
- Requires the descriptor target owner to equal state.window_owner.
- Finds exactly one existing WindowRecord.ref with exact owner_id, window_id and per-window generation.
- Returns that existing typed ref. It never synthesizes WindowRef from descriptor strings, labels, node IDs, paths or indices.
- The resolver proves current registration only. WindowManager still checks lifecycle, App runtime, DisplayMapping and Workspace preconditions at mutation time.

### Policy mapping

For every new operation, the policy port constructs wm-model/2 RequestRef from the bridge request and the current WindowManager owner generation, then calls PolicyCapabilityAdapter.decide_window() with CapabilityId.WINDOW_ACTIVATE and the exact WindowRef.

The bridge policy record requires:
- exact policy owner/generation/decision ID/outcome;
- exact request/fingerprint/requester/subject identity;
- WindowManager owner generation for RequestRef.target_generation;
- canonical PolicyCapabilityAdapter reason_code.

No exact PolicyModule grant, DENY, DEFER, query exception or stale policy generation becomes ALLOW.

**Generation distinction:** SemanticActionRef.target_generation and WindowRef.generation are the per-window subject generation. WindowManagerState.window_owner_generation is the WindowManager instance generation used by RequestRef.target_generation. They are different fences and are never substituted for one another.

### Target mapping

The target port reconstructs the same RequestRef and CapabilityDecision pair used during policy evaluation and calls WindowManagerService.activate_window(). The WindowManager reducer independently checks owner generation, wm-model/2, policy owner/generation, exact requester/request/fingerprint, capability ID, exact subject generation, ALLOW, replay receipts, sequence high-water, lifecycle, App runtime, DisplayMapping and Workspace.

## 4. Typed outcomes and follow-ups

ActionTargetAck echoes request/idempotency/fingerprint/target identity and carries target revision. It may additionally carry:
- WorkspaceSelectionRequest when the WindowManager result is DEFERRED;
- FocusRequest when the WindowManager result is ACCEPTED.

The bridge preserves these typed objects:
- ACCEPTED means WindowManager accepted/committed activation; it does not mean keyboard focus was granted.
- DEFERRED preserves the Workspace prerequisite; Accessibility does not select Workspace or automatically retry activation.
- REJECTED and DUPLICATE preserve target-owner status/reason semantics.
- FocusPolicy remains a separate authority; focus denial/preemption does not rewrite a valid WindowManager action result.

No automatic cross-owner transaction, Workspace selection, FocusPolicy transfer or retry is performed.

## 5. Unsupported actions and execution limits

- Only parameter-free ACTIVATE is registered.
- ACTIVATE descriptors with any parameters fail closed; the WindowManager API has no parameter contract and parameters are never silently ignored.
- SET_VALUE, EXPAND, COLLAPSE, SCROLL_FORWARD, SCROLL_BACKWARD and DISMISS remain UNAVAILABLE until their canonical target owners expose typed APIs.
- Workspace selection, window visibility/move/close and other operations are not implicitly exposed as semantic actions.
- The deadline budget is bounded metadata passed through the request. A5.3 does not enforce cancellation, preemption or a wall-clock deadline.
- Resolver, policy and target calls execute outside the bridge lock.
- No direct mutation of another owner, no arbitrary callback, no pointer/selection/input/audio side effect, no IPC/process/filesystem/network/persistence/hardware operation.

## 6. Composition, session and replay limits

Resolver, PolicyCapabilityAdapter and WindowManagerService are injected by a trusted in-process composition root. Requester owner/generation must come from that trusted composition/session boundary, never from an untrusted UI command payload.

The repository does not yet provide a separately implemented authenticated AssistiveSession identity owner. The current requester binding is therefore trusted dependency injection, not OS-level authentication. Bridge sequence/receipts are in-memory; after bridge restart, composition must provide a fresh registered requester identity/generation or an authoritative monotonic sequence source. Durable replay/restart recovery is not implemented.

WindowManager maintains its own independent bounded receipts and requester sequence cursor. Bridge replay state is an additional in-process layer, not a replacement.

## 7. Verification

- A5.1 bridge tests use protocol doubles to validate request/ack, exact membership, replay, quotas and fail-closed behavior.
- A5.3 adapter tests use real in-process SemanticTreeOwner, WindowManagerService, PolicyModule and PolicyCapabilityAdapter instances.
- Combined A5.1/A5.3 focused tests: 23 passed.
- Selected cross-owner/accessibility regression suite: 296 passed.
- py_compile and git diff --check passed.

The tests prove only bounded in-process software behavior. They do not prove OS-level session authentication, durable replay, platform accessibility conformance, Privacy/Consent enforcement, InputRouter, Audio, compositor/display, physical presentation or hardware behavior.

## 8. Historical next gate at A5.3 acceptance

At the time this architecture was accepted, W4.12-A6.0 was the next static/API scope review for assistive output intents. A6.0/A6.1 and A7.0–A7.2 have since been accepted. Current W4.12 status and scheduling are governed by `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`. Audio remains the sole synthesis/mixing/device authority; the Privacy/Consent gate must not be bypassed.
