# W4.13-A3.3.1 — Phase Closure Audit

**Date:** 2026-12-07  
**Disposition:** TEST MATRIX COMPLETE; INTERFACE ACCEPTANCE BLOCKED  
**Maturity:** Real-owner in-process software integration evidence only  
**Implementation allowlist used:** `tests/test_input_pipeline_integration.py` only  
**Runtime/shared-contract modifications:** None

## 1. Verification snapshot

- Real-owner integration matrix: **73 passed**.
- Combined integration + adapter + router + SeatInputStateOwner suite: **152 passed**.
- Selected cross-owner input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite: **488 passed**.
- Targeted `py_compile`: passed.
- `git diff --check`: passed.
- No commit or push.

Tests 65–73 complete a three-DeviceRef, mixed-modality SeatRef replacement failure matrix (POINTER, POINTER, TOUCH). All three failure boundaries are exercised at all three positions:
- Head: tests 68–70.
- Middle: tests 65–67.
- Tail: tests 71–73.

Failure boundaries:
1. Router cancellation submission BACKPRESSURE.
2. Router cancellation acknowledgement BACKPRESSURE.
3. SeatInputStateOwner upstream fence-prefix acknowledgement BACKPRESSURE after downstream reconciliation.

The tests verify exact fence retention/replay, unread-tail rejection/cursor protection where applicable, retry of only the failed operation, idempotent downstream replay where applicable, and ordered prefix reclamation. Tail tests additionally prove that already-delivered facts are still owner-acknowledgeable independent of downstream completion.

## 2. Consolidated findings

### F-01 — SeatRef generation is conflated with owner-instance generation

**Classification:** Confirmed runtime interface defect  
**Evidence:** Controlled experiment and source predicate documented in `records/W4_13_A3_3_1_SEAT_GENERATION_ADAPTER_BOUNDARY_DISPOSITION_2026-12-07.md`.  
**Impact:** SeatInputStateOwner accepts a valid event and exact APPLIED receipt on replacement SeatRef generation 2, while SyntheticInputAdapter rejects it as STALE because it compares SeatRef generation to SeatInputStateOwner instance generation 1.  
**Required direction:** Separate owner instance identity/lifecycle generation from SeatRef identity/generation; bind the receipt/event to the exact current SeatRef; retain stale replacement rejection and define race behavior. Do not remove generation checks wholesale.

### F-02 — Retained receipt from superseded InputStreamRef generation is not rejected before Router

**Classification:** Confirmed early-validation interface gap; final state remains fail-closed  
**Evidence:** Test 18 and source/API inspection in `records/W4_13_A3_3_1_STREAM_GENERATION_REPLAY_DISPOSITION_2026-12-07.md`.  
**Impact:** A fresh Adapter can submit an old but still-retained APPLIED receipt to Router after a newer stream generation has begun. SceneOwner rejects it and exact Router cancellation compensates; final queue/capture/scene state is preserved. This is compensation, not early stale rejection.  
**Required direction:** Define an Adapter-visible, typed read-only stream-generation validation capability keyed by exact DeviceRef and stream_id, including current/stale/unknown/retired/lifecycle-unavailable states. Preserve non-evictable high-water semantics. A query alone does not close races.

### F-03 — Generation revocation can race receipt validation and Router admission

**Classification:** Confirmed cross-owner atomicity/TOCTOU gap  
**Evidence:** Deterministic injected races for DeviceRef, ProviderRef, SeatRef and InputStreamRef generation changes, documented in `docs/INPUT_PIPELINE_INTEGRATION_SCOPE.md` and corresponding tests.  
**Impact:** An event whose exact receipt was valid at Adapter validation can still be admitted by Router after revocation; capture may be briefly published. Device/Provider/Seat fences subsequently clean downstream state. Stream-generation replacement has no synthetic SeatStateFence and relies on SceneOwner rejection plus exact cancellation compensation. Final-state cleanup is not atomic admission.  
**Required direction:** Design reservation/commit-time validation or equivalent serialization spanning exact receipt validation and Router admission, with explicit behavior for all four revocation sources. A second unsynchronized lookup is insufficient.

### F-04 — Downstream completion is an orchestration responsibility, not an Owner acknowledgement invariant

**Classification:** Confirmed responsibility boundary / contract clarification, not an Owner defect  
**Evidence:** Tests 68–73 and test 67. SeatInputStateOwner validates delivered high-water and contiguous exact prefix; it does not know whether SceneOwner and Router have completed reconciliation.  
**Impact:** A later delivered fence can be acknowledged by the Owner API even if an earlier fence's downstream work is unresolved. The orchestrator must enforce head-of-line processing and must not treat Owner-level acceptance as proof of downstream completion.  
**Required direction:** Define a single orchestration state machine/order contract and test that it cannot request upstream prefix reclamation before all corresponding downstream obligations are complete. Keep Owner's bounded ledger semantics explicit.

## 3. Coverage and residual review

- Real owner composition uses SeatInputStateOwner, InteractionSceneOwner, Adapter and Router; successful routes include KEY, POINTER, WHEEL and TOUCH, plus neutral/no-capture/OS_MODAL behavior.
- Replay identity/content changes, receipt eviction/substitution, capacity/backpressure, fence ordering, duplicate replay, multi-device/multi-modality replacement, provider/device/seat isolation and generation high-water recovery have explicit evidence.
- The three-device mixed-modality failure matrix now covers head/middle/tail × Router submission/Router acknowledgement/upstream prefix acknowledgement.
- The remaining acceptance blockers are not missing permutations in the current test-only allowlist. They are F-01 through F-03 interface/runtime issues and F-04 orchestration contract ownership.
- A3.3.1 does not claim hardware, kernel, process-boundary, persistence, cross-process serialization or production desktop integration maturity.

## 4. Ordered follow-up placement

### A3.3.2 — Interface-boundary review/design (proposed; requires separate scope authorization)

One consolidated design review should define:
1. Owner instance identity/lifecycle versus SeatRef identity/generation and exact receipt binding (F-01).
2. Adapter-visible stream-generation high-water validation semantics (F-02).
3. Atomic reservation/commit or equivalent serialization from exact receipt validation through Router admission, including DeviceRef/ProviderRef/SeatRef/InputStreamRef revocation races (F-03).
4. Orchestration state machine for ordered SceneOwner → Router submission → Router acknowledgement → upstream prefix reclamation (F-04).

### Subsequent isolated implementation slices (not authorized by this record)

Order by dependency:
1. F-01 SeatRef/owner-generation identity boundary correction and owner/adapter tests.
2. F-02 stream-generation query/validation contract and stale-replay tests.
3. F-03 reservation/commit or serialization protocol spanning the race window; test all four revocation sources and compensation/failure paths.
4. F-04 orchestrator ordering implementation and failure/retry tests, unless A3.3.2 determines an existing orchestrator owns this responsibility and only its contract/tests need adjustment.
5. Re-run the full A3.3.1 real-owner integration matrix and the 488-test selected regression suite against the corrected interfaces before A4 synthetic integration acceptance.

Each implementation slice requires its own explicit shared-contract/runtime allowlist and acceptance evidence. No such runtime/shared-contract work is authorized by A3.3.1 or this audit.

## 5. Disposition

The A3.3.1 test-only matrix is complete at bounded in-process real-owner integration maturity. A3.3.1 is **not accepted as end-to-end input-pipeline correctness** while F-01, F-02 and F-03 remain open and F-04 lacks an explicitly owned orchestration contract. These are consolidated here rather than treated as repeated per-defect authorization interruptions.

No runtime/shared-contract changes were made. Existing unrelated working-tree changes are preserved. No commit or push.
