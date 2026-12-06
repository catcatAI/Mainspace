# W4.12-A5.2 — Trusted WindowRef Resolver and WindowManager Activation Adapter Scope Acceptance

**Date:** 2026-12-07  
**Status:** ACCEPTED — static/API review only  
**Scope:** docs/ACCESSIBILITY_WINDOW_ACTIVATION_ADAPTER_SCOPE.md  
**Next:** W4.12-A5.3 bounded WindowManager ACTIVATE adapter implementation

## Reviewed canonical APIs

- runtime/window_manager.py: WindowManagerService.snapshot() returns the current immutable WindowManagerState; activate_window() delegates to the owner reducer under the service lock.
- runtime/window_manager_model.py: WindowManagerState.windows contains existing WindowRecord.ref; WindowManagerState.window(ref) performs exact typed-ref equality lookup. activate_window() independently validates owner generation, wm-model/2, policy issuer/generation, request/fingerprint/requester binding, stable capability ID, exact subject generation, ALLOW, bounded receipts, sequence high-water, current READY lifecycle, running App runtime, current DisplayMapping and Workspace.
- runtime/policy_capability.py: PolicyCapabilityAdapter.decide_window() calls canonical PolicyModule.query() and returns the existing typed CapabilityDecision; query failure and missing grants fail closed as DEFER.
- runtime/policy.py: capability grants are exact over requester owner/generation, capability point, subject owner/object/generation; no exact grant returns DEFER.
- runtime/accessibility_action_bridge.py: A5.1 policy decision metadata omits WindowManager owner generation and canonical reason code; target acknowledgement omits typed Workspace prerequisite and FocusRequest fields.

## Findings

1. A trusted resolver is feasible without a new API: read the injected canonical WindowManager snapshot, find exactly one existing record by the descriptor's owner/object/per-window generation, and return its existing WindowRef. Never construct a ref from untrusted strings.
2. WindowRef.generation and WindowManagerState.window_owner_generation are different fences. The former is the exact target subject generation; the latter belongs in RequestRef.target_generation.
3. The activation adapter can use existing PolicyCapabilityAdapter and WindowManagerService.activate_window; target reducer remains final authority and catches races/stale policy generation.
4. A5.1 policy metadata must carry current WindowManager owner generation and canonical reason code to reconstruct the exact typed target request/decision without an unbounded side cache.
5. A5.1 target ack needs optional typed WorkspaceSelectionRequest and FocusRequest passthrough; these remain separate owner flows and must not be automatically executed.
6. Bridge requester identity is fixed per instance but not independently authenticated. Only trusted composition may inject it. No separate authenticated AssistiveSession owner is implemented; do not claim OS-level authentication.
7. Bridge sequence state is in-memory. A restarted bridge must not reuse the same requester generation with sequence 1; production needs a fresh trusted requester identity/generation or authoritative monotonic sequence source. No durable replay is claimed.

## Acceptance

- Canonical resolver source and exact matching method identified.
- Existing PolicyCapabilityAdapter and WindowManager activation API are sufficient; no shared spatial or target-owner extension required.
- Owner and subject generation distinctions documented.
- Workspace and Focus follow-up semantics remain typed and separate.
- Exact A5.3 allowlist and 12-item acceptance matrix frozen.
- Static/API review only; no runtime/test source changed and no tests were run.
- No commit/push/reset/rebase/history rewrite.

## Next

**W4.12-A5.3 — Bounded WindowManager ACTIVATE adapter implementation.** Implement the exact resolver, PolicyCapabilityAdapter mapping and WindowManagerService target adapter; extend A5.1 bridge policy metadata and typed target follow-up acknowledgements as frozen in the scope document. Use only the A5.3 allowlist. Keep trusted requester injection explicit and in-process; do not claim OS session authentication or durable replay.
