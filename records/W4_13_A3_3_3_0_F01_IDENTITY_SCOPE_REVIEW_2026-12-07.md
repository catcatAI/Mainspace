# W4.13-A3.3.3.0 — F-01 Identity-Domain Correction Scope Review

**Date:** 2026-12-07  
**Disposition:** STATIC SCOPE REVIEW COMPLETE — proposed allowlist; implementation not authorized  
**Parent design:** `records/W4_13_A3_3_2_INTERFACE_BOUNDARY_DESIGN_2026-12-07.md`  
**Review basis:** source/API inspection of Input/2 contracts, SeatInputStateOwner receipts, spatial projection evidence, SyntheticInputAdapter and all direct test construction sites  
**Runtime/shared-contract/test modifications in this review:** None

## 1. Review conclusion

F-01 is not safely fixed by replacing one Adapter comparison. The correction must establish three independent identity domains and bind them together:

1. **SeatRef identity:** exact `SeatRef.owner_id + seat_id + generation`; remains in `InputEventEnvelopeV2.seat` and `InputDecisionProvenance.seat`.
2. **SeatInputStateOwner lifecycle identity:** owner ID + lifecycle generation, plus a unique immutable per-instance identifier so two simultaneously instantiated owners with accidentally equal ID/generation cannot exchange receipts.
3. **Event/receipt identity:** exact retained APPLIED receipt, event/device/sequence/SeatRef, and the exact SeatInputStateOwner lifecycle/instance identity that issued it.

The source currently conflates (1) and (2): `SyntheticInputAdapter.route()` compares `provenance.seat` with `self.seat_state.owner_id/generation`, and `InputRouterCompatibilityProjection._validate_spatial_hit()` compares `SpatialPointEvidence.state_owner` with `provenance.seat`. `SeatInputStateReceipt` carries exact SeatRef but no issuing-owner identity. Consequently, equal receipt fields from a different owner instance can compare equal if the owner IDs/generations and event fields coincide.

**Decision:** add a distinct immutable `OwnerIdentityStamp(owner_id, generation, instance_id)`. Add it as an additive optional binding to Input/2 provenance, owner-issued receipt and spatial-point evidence. New Adapter admission requires all three bindings and fails closed if any are absent or disagree. The optional representation preserves construction/read compatibility for existing Input/2 consumers; it does not promise that legacy unbound evidence remains admissible through the new Adapter.

The `instance_id` is generated once when `SeatInputStateOwner` is constructed, remains stable for that object's lifetime, and is never caller-supplied or reset by seat/device replacement. Use a UUID-based opaque identifier (or an equally collision-resistant standard-library mechanism); do not use `id(self)`, a mutable revision, or SeatRef generation as a substitute.

## 2. Exact proposed implementation allowlist

### Runtime / shared-contract files

| File | Permitted symbols | Intended change | Explicit exclusions |
|---|---|---|---|
| `runtime/input_contracts.py` | new `OwnerIdentityStamp`; `InputDecisionProvenance` | Add frozen typed owner identity; append optional `seat_state_owner` field; validate type when present. Keep `seat` exclusively SeatRef generation. | No Input/1 dataclass or ABI changes; no renaming/reinterpretation of `SeatRef`; no InputRouter or SpatialTarget contract changes. |
| `runtime/seat_input_state.py` | `SeatInputStateOwner.__init__`; new read-only `identity` property; `SeatInputStateReceipt`; `_receipt()` | Create one stable per-instance `OwnerIdentityStamp`; append optional `state_owner` stamp to receipt; every Owner-generated receipt (APPLIED, DUPLICATE, STALE, REJECTED, BACKPRESSURE and control/event receipts using this helper) carries that identity. | No changes to state transition semantics, high-water ledgers, fence behavior, capacity, resync, or event receipt retention policy. |
| `runtime/input_adapter_contracts.py` | `SpatialPointEvidence`; `InputRouterCompatibilityProjection.__post_init__`; `_validate_spatial_hit()` | Append optional `state_owner_instance_id` to spatial point evidence; validate it against `provenance.seat_state_owner` together with owner ID/generation. Keep `state_owner: OwnerRevisionStamp` as the revision-bearing evidence; do not compare it to `provenance.seat`. Accepted Adapter projections require the new binding. | No hit-test, mapping, target, focus, Shell or legacy projection semantic changes; do not bump projection version for this additive optional evidence field unless implementation review discovers serialized compatibility constraints. |
| `runtime/input_adapters.py` | `SyntheticInputAdapter.route()` | Compare provenance owner stamp to `self.seat_state.identity`; compare receipt owner stamp to that same identity; retain exact SeatRef comparison separately; require the retained receipt to equal the supplied receipt; ensure spatial-point owner ID/generation/instance ID matches the same stamp. | No changes to Router admission order, Scene transaction, cancellation retry, reservation semantics (F-03), or adapter completion cache. |

### Tests

| File | Permitted test updates/additions |
|---|---|
| `tests/test_input_v2_contracts.py` | Owner identity value validation; SeatRef generation 2 with state-owner generation 1; optional legacy provenance construction; wrong identity domain rejection. |
| `tests/test_seat_input_state.py` | Owner identity stability for one instance; distinct instance IDs for two owners with equal owner_id/generation; all Owner-generated receipt statuses carry the exact identity. |
| `tests/test_input_adapter_contracts.py` | Projection binds point owner identity to provenance owner identity; SeatRef generation is independently validated; absent/mismatched instance ID fails closed for accepted spatial routes. |
| `tests/test_input_adapters.py` | ReceiptStore fixture exposes identity; manual receipts carry owner identity; reject foreign-instance receipt even when owner_id/generation, SeatRef, event ID, sequence, revision and status match; allow SeatRef generation to differ from Owner generation when both bindings are correct. |
| `tests/test_interaction_scene.py` | Shared `event_envelope()` fixture accepts optional state-owner identity and places it in provenance; preserve Scene-only tests that intentionally construct unbound provenance; forged receipt fixture carries the issuing identity when relevant. |
| `tests/test_input_pipeline_integration.py` | Update all spatial-point evidence and routed event fixtures to bind the actual `SeatInputStateOwner.identity`; extend the controlled SeatRef-generation reproduction to assert successful valid replacement routing and stale old-SeatRef/foreign-owner rejection. Keep all existing A3.3.1 cases intact. |

No other runtime or test file is authorized in this slice. If implementation discovers a required consumer outside this allowlist, stop and report the exact symbol/callsite; do not silently expand scope.

## 3. Required invariants

- `provenance.seat` always means exact SeatRef, never SeatInputStateOwner identity.
- `provenance.seat_state_owner` always means exact SeatInputStateOwner lifecycle + instance identity, never SeatRef generation.
- `SpatialPointEvidence.state_owner` remains an `OwnerRevisionStamp`; its owner ID/generation and new `state_owner_instance_id` must match the provenance owner identity.
- `SeatInputStateReceipt.seat` must match the exact envelope SeatRef; `receipt.state_owner` must match provenance and the live owner identity.
- The retained receipt returned by `self.seat_state.receipt(device,event_id)` must equal the supplied receipt, including its issuing-owner identity.
- A different SeatInputStateOwner object with the same owner ID/generation must receive a different instance ID and must reject the first owner's receipt and spatial evidence.
- A replacement SeatRef generation may differ from SeatInputStateOwner generation. This is valid if the exact replacement SeatRef is registered, its baseline is applied, and all owner identity/receipt bindings match.
- An old SeatRef receipt, old owner lifecycle stamp, foreign instance ID, absent required binding, or mismatched spatial evidence is rejected before Router statistics or Scene revision changes.
- No broad deletion of generation checks. ProviderRef, DeviceRef, SeatRef, state-owner lifecycle, and InputStreamRef remain separate identity domains.

## 4. Compatibility and versioning constraints

- Input/1 is frozen and must remain byte/constructor compatible.
- Input/2 gains only optional additive owner-binding fields. Existing code can still construct legacy Input/2 values without the fields, but the new Adapter path must fail closed for missing owner bindings. Do not silently infer owner identity from `provenance.seat`.
- `SeatInputStateReceipt` keeps existing positional constructor compatibility by appending an optional field; Owner-generated receipts always populate it. Adapter admission rejects caller-created/legacy receipts with no owner identity.
- `SpatialPointEvidence` keeps the existing revision-bearing `state_owner` field and appends an optional instance ID; accepted spatial Adapter projections require it. If implementation finds the evidence is serialized externally, pause and propose an explicit projection version transition rather than changing the format in place.
- The owner instance ID is runtime-lifetime identity, not persistent identity. This slice makes no cross-process or durable-restart identity guarantee.

## 5. Acceptance matrix

| Case | Expected result | Downstream invariant |
|---|---|---|
| SeatRef gen 1 / Owner gen 1 / matching instance | Admit | Router and Scene progress normally. |
| SeatRef gen 2 / Owner gen 1 / matching identity + exact new receipt + complete baseline | Admit | Confirms independent generation domains. |
| Old SeatRef gen 1 with new SeatRef gen 2 current owner | STALE | No Router queue/capture or Scene revision change. |
| Same owner_id/generation but different owner object/instance ID | STALE | Foreign receipt and spatial evidence cannot cross owners. |
| Correct provenance, foreign receipt identity | STALE | No downstream mutation. |
| Correct receipt, foreign spatial-point instance ID | REJECTED/STALE | No downstream mutation. |
| Missing provenance owner stamp, receipt owner stamp or spatial instance ID on accepted spatial path | STALE/REJECTED | Fail closed; no inferred identity. |
| SeatRef owner_id/seat_id/generation mismatch | REJECTED/STALE | Existing exact SeatRef validation remains. |
| Owner lifecycle generation mismatch | STALE | Existing lifecycle boundary remains. |
| Exact duplicate event and exact owner-bound receipt | DUPLICATE | No repeated downstream commit. |
| Owner replacement/recreation with same owner_id/generation | STALE across instances | Unique instance identity prevents receipt substitution. |

Additionally run the full A3.3.1 integration matrix (73), focused composition suite (152), and selected regression suite (488). New focused test counts are recorded after implementation, not pre-claimed here.

## 6. Implementation sequence after authorization

1. Implement `OwnerIdentityStamp` and immutable per-instance identity in `SeatInputStateOwner`; bind every Owner-generated receipt.
2. Add optional Input/2 provenance and SpatialPointEvidence owner-instance sidecars; update validation and fixture builders.
3. Update Adapter to validate the independent SeatRef and state-owner identity domains and exact retained receipt.
4. Add deterministic cross-instance substitution and SeatRef-generation mismatch tests; verify all rejection paths occur before downstream mutation.
5. Run focused tests, py_compile, full 73/152/488 regression matrix, and `git diff --check`; inspect compatibility and changed-file allowlist.

F-02 stream-generation inspection and F-03 admission reservation remain out of scope. F-04 orchestration remains out of scope. Do not fold those changes into this slice.

## 7. Static inventory result

Source inspection found the production implementation boundary in four runtime files listed above. Direct `InputDecisionProvenance` construction sites are concentrated in the test fixture/helper files listed above; the 49 `SpatialPointEvidence` constructions are in the integration matrix plus the projection fixture. Directly constructed `SeatInputStateReceipt` test values are concentrated in `tests/test_input_adapters.py` and `tests/test_interaction_scene.py`; production receipts are minted through `SeatInputStateOwner._receipt()`.

The test suite has many `event_envelope()` consumers that do not exercise Adapter admission. The shared helper must therefore allow an absent owner binding for Scene-only tests, while every accepted Adapter projection fixture must explicitly pass the actual owner identity. Do not default the owner identity from SeatRef, because that would recreate the original defect and make the generation-2/owner-generation-1 test falsely pass for the wrong reason.

## 8. Disposition

**A3.3.3.0 static scope review COMPLETE. Proposed F-01 implementation allowlist: four runtime files + six test files, exactly as enumerated above. Implementation is NOT AUTHORIZED by this review.** The next candidate is a single consolidated authorization for this allowlist. After F-01 passes, F-02 and F-03 can rely on an unambiguous owner identity model; they remain separate slices with separate allowlists.
