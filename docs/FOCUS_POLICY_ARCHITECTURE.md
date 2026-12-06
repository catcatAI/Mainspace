# FocusPolicy Owner Architecture — W4.11-D3E1

**Status:** IMPLEMENTED / PURE IN-MEMORY REFERENCE OWNER  
**Shared contract:** runtime/spatial_contracts.py — spatial/1  
**Implementation:** runtime/focus_policy.py  
**Tests:** tests/test_focus_policy.py  
**Owner generation:** independent from WindowManager generation and FocusPolicy state revision

## 1. Responsibility

FocusPolicy is the sole owner of the selected global keyboard-focus target and focus-transition arbitration. It consumes immutable inputs from:

- WindowManager: exact WindowRef generation, lifecycle, visibility, App runtime state, Workspace membership/selection, DisplayMapping membership and source revision;
- OS Shell: trusted FocusScopeSnapshot with Shell surface catalog, allowed target set, blocking/modal state, preemption target and safe anchor.

It publishes FocusTransitionOutcome receipts and a read-only FocusPolicySnapshot. It never mutates either input owner.

Pointer capture, pointer-stream leases, normalized input events and event queues remain InputRouter responsibilities (W4.13). Accessibility navigation cursor is separate (W4.12). DisplayBroker's legacy focus field and InputRouter's legacy focus field remain untouched and are not authoritative.

## 2. Focus target eligibility

Exactly one target is selected at a time.

A WINDOW target is eligible only when its exact FocusTargetRef converts to the current WindowRef and the immutable WindowManager snapshot contains that exact record with:

- lifecycle READY;
- visibility VISIBLE;
- App runtime RUNNING;
- Workspace still present and equal to the active Workspace;
- exact DisplayMappingRef still present in the current mapping catalog.

A SHELL_SURFACE target is eligible only when it exists in the current trusted Shell focus-scope snapshot and is owned by that snapshot's Shell owner. The Shell owner must equal WindowManager's configured Shell owner.

The safe anchor is always a Shell-owned target in the current Shell target catalog. It is the fail-safe destination when the current target becomes invalid or blocked and no valid declared preemption target can be used.

## 3. Requester trust, fencing and replay

The owner is constructed with an explicit immutable allowlist of (requester_owner, requester_generation) pairs. This is a local trust boundary, not a substitute for Capability Policy and not an authorization token. A requester outside this allowlist is denied.

Each request is bound to request ID, fingerprint, requester identity/generation, source revision, target and exact Shell scope owner/generation/revision. Per-requester source revisions are monotonic. Scope snapshots are checked for owner identity, owner generation, scope identity/generation/revision and freshness. WindowManager snapshots are checked for FocusPolicy owner/generation, WindowManager owner identity/generation and non-regressing source revision. A WindowManager or Shell owner-generation change requires recreating FocusPolicy with a new policy generation; it is not hot-swapped.

Receipts are bounded (maximum 256 by default) and are never silently evicted. Exact request/idempotency retries replay the original receipt; conflicting fingerprint reuse fails closed. When receipt capacity is exhausted, new requests receive DEFERRED before any focus state mutation. FocusPolicy generation and internal focus-state revision are independent counters.

## 4. Arbitration semantics

- EXPLICIT: accepts an eligible target if it is inside the current blocking scope's allowed set.
- AUTOMATIC: cannot steal a still-valid current target; it returns DEFERRED. It cannot independently establish a new focus target.
- OS_PREEMPT: accepted only for OS_MODAL or OS_CRITICAL scopes, and only for the exact declared preemption target.
- RESTORE: requires a retained identifier-only FocusRestorationToken bound to this FocusPolicy generation and the restored Shell scope identity/generation. A still-blocking scope defers restoration. A stale/ineligible prior target selects the current safe anchor; otherwise the exact prior target is restored and the token is consumed.

When a new input snapshot makes the current target invalid or a blocking scope excludes it, FocusPolicy immediately selects the declared eligible preemption target, or the safe anchor. If the displaced target is a WindowRef-backed App target, a bounded restoration token is retained against the prior scope identity. If token capacity is exhausted, focus still moves to the safe destination but no restoration promise is made.

A FocusTransitionOutcome describes the requested target and decision. The actual selected target is read from FocusPolicySnapshot.current_target; this keeps decision evidence distinct from current owner state.

## 5. WindowManager compatibility

Existing FocusRequest/FocusOutcome and WindowManager reducers remain unchanged. FocusPolicy.compatibility_outcome() projects a generic result only if its target is WINDOW; a Shell target cannot be coerced into WindowRef. A denied/stale generic result is still a decision receipt, not a WindowManager state mutation. The caller must separately submit the projected outcome to WindowManager's existing source-revision-fenced reducer.

This is an in-process reference owner. It does not provide a distributed transaction across FocusPolicy, WindowManager and Shell. A focus decision, WindowManager activation, Shell composition and Presentation result remain separate owner commits.

## 6. Bounded state and concurrency

The owner serializes transitions and snapshot updates with one process-local RLock. It retains at most 256 decision receipts, 64 trusted requesters and 64 restoration tokens by default. There is no filesystem persistence, process coordination, IPC, wall-clock dependency, event queue, callback execution or background worker.

## 7. Explicit non-goals / open integration

- No migration or mutation of runtime/inputrouting.py or runtime/display.py.
- No pointer capture, keyboard event normalization, IME, Accessibility cursor or semantic tree.
- No Shell surface lifecycle, compositor, z-order renderer, hit testing or PresentationSupervisor handoff.
- No PolicyModule integration; requester allowlist is injected and must not be mistaken for capability grants.
- No persistent focus/session restoration, cross-process fencing or atomic multi-owner transaction.
- No hardware, physical display, GPU, driver, kernel, VM/Guest or device access.

The next dependent owner is the Shell Composition Coordinator scope review. Input integration remains W4.13 and must not create a second focus authority.
