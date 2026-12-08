# W4.15-A3.12.41 — OwnerMutationGate Protocol v2 / Mandatory Admission and Close-Quiescence Implementation Acceptance

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — narrow in-process Runtime implementation and focused regression scope  
**Contract authority:** A3.12.40, docs/OWNER_MUTATION_GATE_MANDATORY_WAITER_AND_CLOSE_QUIESCENCE_CONTRACT.md

## 1. Implemented allowlist

Only the A3.12.40 allowlist was changed:

- runtime/owner_mutation.py
- tests/test_owner_mutation.py
- tests/test_composition_freshness.py
- docs/OWNER_MUTATION_GATE_PROTOCOL.md
- docs/APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md
- this acceptance record and the two navigation indexes

No Graph, FramePublicationAuthority, compositor owner, assembly root, native probe, E0, hardware, or numeric resource-profile changes.

## 2. Runtime decisions and evidence

### Protocol v2

- OwnerMutationGateProtocol.hold() now declares the caller-facing ContextManager[OwnerMutationGateProtocol] result.
- mandatory(intent: Hashable) now declares ContextManager[bool].
- deadline_exceeded() -> bool remains unchanged.
- Concrete @contextmanager generator methods retain Iterator annotations; caller-facing Protocol types are not conflated with generator implementation annotations.

### Mandatory admission accounting

- Added Condition-guarded internal _mandatory_admissions.
- The CLOSED check and count increment are atomic under the Gate Condition.
- Duplicate joiners and distinct-key capacity waiters remain counted while waiting.
- Unique ticket admission is not decremented until the exact ticket is represented by the mandatory queue or holder.
- Duplicate completion is not decremented until the exact original intent disappears and the duplicate result is linearized.
- Success, duplicate, reentrant error, closed rejection after waiting, interruption and ticket-setup failure paths balance the caller's own count in finally; waiters are notified.

### Mandatory context accounting

- Added Condition-guarded internal _mandatory_contexts.
- Public mandatory() admits its context scope before acquisition and retains it through the entire yielded body, including execute=False.
- A True executor releases its exact holder before its context count is decremented.
- A False duplicate never releases the leader's ticket; its scope remains counted through receipt inspection.
- Acquisition/body/release exceptions still settle the context count exactly once.

### Close linearization

- close() checks holder, ordinary queue, mandatory queue, intent map, admission count and context count atomically under the same Condition.
- Any live item makes close fail immediately with OwnerMutationError; state remains DRAINING.
- DRAINING continues to accept mandatory work.
- CLOSED rejects new mandatory context scopes before entering their body.
- Repeated close after CLOSED remains idempotent.
- Existing capacities, ordinary FIFO/priority behavior, concrete direct acquire_mandatory() compatibility, and legacy runtime.composition_freshness object aliases are preserved.

## 3. Focused verification

Exact commands:

- python3 -m py_compile runtime/owner_mutation.py tests/test_owner_mutation.py tests/test_composition_freshness.py — PASS.
- pytest -q tests/test_owner_mutation.py tests/test_composition_freshness.py — **26 passed**.
- git diff --check — PASS.

New deterministic tests use a test-local proxy around a real threading.Condition and Events to prove duplicate/capacity wait states. No production test hook, public waiter counter, extra production queue, or sleep-based proof was added. Coverage includes duplicate scope lifetime after leader release, capacity waiter handoff, multiple duplicate contexts, direct low-level duplicate/capacity accounting, body/acquisition exceptions, CLOSED rejection and repeated close, Protocol signatures, and legacy alias shutdown behavior.

## 4. Phase-closure issue classification

### Confirmed defects fixed in this slice

- Structural Protocol omitted the already-implemented mandatory lane and did not type the caller-facing context managers.
- close() could overtake duplicate/capacity waiters because those callers were not represented in its quiescence predicate.
- close() could overtake an execute=False context body performing owner receipt inspection because context lifetime was not represented.

### Remaining coverage gaps / follow-up

- Graph still has no operation tokens, exact completion receipts, terminal receipts, owner-wide close_all barrier receipt, or Gate integration. This is explicitly outside A3.12.41 and remains NOT READY.
- No Graph receipt semantics are stored in Gate; Graph must inspect its own exact receipt inside mandatory() and retry the same stable key if pending.
- No native observer/provider lifetime, FramePublicationAuthority, production assembly root, or E0 measurement was introduced.

### Accepted limitations

- The Gate is in-process synchronization only; it does not provide process/crash recovery, hard callback termination, durable receipts, or a security sandbox.
- Direct low-level acquire_mandatory() remains for compatibility/testing. A direct duplicate caller receiving False has no context-scope protection for later owner receipt inspection; future Graph/Frame consumers must use mandatory().
- Intent hash/equality must remain stable while outstanding. Immutable primitive tuples remain the intended keys.
- Mandatory waiters remain bounded in ticket allocation, not by a newly selected global thread count. No numeric capacity was guessed or changed.

## 5. Acceptance boundary

A3.12.41 is ACCEPTED for the neutral Gate Protocol v2 declaration and bounded in-process mandatory admission/context close-quiescence behavior only. This does not imply Graph/Frame/Compositor integration readiness or change any previously accepted hardware, E0, native probe, or Demo gate.

No commit or push.
