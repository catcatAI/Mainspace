# W4.13-A3.3.3.1 — F-01 Identity-Domain Correction Implementation Acceptance

**Date:** 2026-12-07  
**Disposition:** ACCEPTED — bounded in-process synthetic Adapter interface slice  
**Scope authority:** User authorization for the exact allowlist in records/W4_13_A3_3_3_0_F01_IDENTITY_SCOPE_REVIEW_2026-12-07.md  
**Implementation boundary:** Four Runtime files + six test files only  
**Commit/push:** None

## 1. Result

F-01 is implemented and accepted within the authorized software boundary. SeatRef identity/generation is now independent from SeatInputStateOwner lifecycle/instance identity. Owner-issued receipts and accepted spatial projections are bound to the exact issuing Owner instance. Adapter admission fails closed when identity bindings are missing, stale or foreign.

This acceptance does **not** accept the complete A3.3 input pipeline. F-02, F-03 and F-04 remain open; A3.3.1 end-to-end interface acceptance remains BLOCKED pending those slices and re-integration.

## 2. Implemented contract

- Added frozen OwnerIdentityStamp(owner_id, generation, instance_id) in runtime/input_contracts.py.
- Added optional InputDecisionProvenance.seat_state_owner. Its meaning is strictly SeatInputStateOwner lifecycle + exact in-process instance; provenance.seat remains exact SeatRef.
- SeatInputStateOwner creates one UUID-backed immutable instance identity at construction and exposes it through read-only identity.
- Appended optional SeatInputStateReceipt.state_owner; all receipts minted by the Owner's _receipt() carry the exact identity, including non-APPLIED statuses.
- Appended optional SpatialPointEvidence.state_owner_instance_id. Spatial projection validation matches its owner ID/generation and instance ID against provenance.seat_state_owner; state_owner remains the revision-bearing OwnerRevisionStamp.
- SyntheticInputAdapter.route() independently checks exact SeatRef, provenance owner identity, live Owner identity, receipt owner identity and exact retained receipt equality. It does not infer Owner identity from SeatRef.

## 3. Acceptance evidence

| Verification | Result |
|---|---:|
| Six authorized test files | **190 passed** |
| Integration + Adapter + Router + SeatInputStateOwner focused composition | **155 passed** |
| Selected input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression | **505 passed** |
| py_compile on all ten authorized files | Passed |
| git diff --check | Passed |

The integration file now contains 74 tests (the previous A3.3.1 matrix had 73). The additional controlled case proves SeatRef generation 2 can route under SeatInputStateOwner generation 1 when exact identity and receipt bindings match. It also proves an old SeatRef and a different Owner instance with identical owner ID/lifecycle generation are rejected before Router queue or Scene revision changes.

## 4. Exact modified-file allowlist

Runtime (4): runtime/input_contracts.py; runtime/seat_input_state.py; runtime/input_adapter_contracts.py; runtime/input_adapters.py.

Tests (6): tests/test_input_v2_contracts.py; tests/test_seat_input_state.py; tests/test_input_adapter_contracts.py; tests/test_input_adapters.py; tests/test_interaction_scene.py; tests/test_input_pipeline_integration.py.

No other Runtime or test file was modified for F-01. Pre-existing unrelated working-tree changes were preserved. No Input/1 ABI change, no F-02 stream inspection, no F-03 reservation, no F-04 coordinator, no hardware/device access, and no commit/push.

## 5. Residual boundaries

- Optional fields preserve construction compatibility, but unbound legacy Input/2 evidence cannot pass the new Adapter admission boundary.
- instance_id is process-instance identity only; no persistence or cross-process identity guarantee is claimed.
- The Adapter's retained-receipt check is still a read followed by separately locked downstream admission. F-03 remains necessary; F-01 does not close TOCTOU races.
- Superseded stream-generation receipts are not yet rejected by an Adapter-visible Owner query. F-02 remains necessary.
- Fence reconciliation and downstream-before-upstream acknowledgement ordering remain orchestration responsibilities. F-04 remains necessary.

## 6. Disposition

**W4.13-A3.3.3.1 F-01 implementation: ACCEPTED within the authorized in-process synthetic interface boundary.**  
**A3.3.1 end-to-end interface acceptance: BLOCKED, not accepted.**  
Next candidate: **W4.13-A3.3.3.2 — F-02 stream-generation inspection static scope review**.

