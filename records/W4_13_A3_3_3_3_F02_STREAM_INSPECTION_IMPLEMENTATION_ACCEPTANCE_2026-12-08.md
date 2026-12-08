# W4.13-A3.3.3.3 — F-02 Stream-Generation Inspection Implementation Acceptance

**Date:** 2026-12-08  
**Disposition:** ACCEPTED — bounded in-process synthetic Adapter boundary  
**Prerequisite:** F-01 accepted; F-02 static scope review accepted  
**Implementation allowlist:** exactly two Runtime files and three test files  
**Commit/push:** none

## 1. Delivered behavior

`SeatInputStateOwner` now exposes a typed, read-only `inspect_stream_generation(device, stream_id, generation)` query. Its immutable result binds the exact OwnerIdentityStamp, DeviceRef, stream ID, requested generation, retained high-water, active stream (if any), retirement status, terminal event identity and Owner revision observed under the Owner lock.

The status vocabulary distinguishes OWNER_CLOSED, DEVICE_INACTIVE, STREAM_UNSEEN, SUPERSEDED, NEWER_CANDIDATE, CURRENT_ACTIVE, CURRENT_ENDED, CURRENT_FENCED and CURRENT_RETIRED_UNCLASSIFIED.

Retirement metadata is bounded by the same non-evictable `(DeviceRef, stream_id)` identity capacity as the generation high-water. Accepted END/CANCEL stores exact event ID, sequence and phase. Accepted newer BEGIN clears the previous retirement fact. Device-wide fencing marks every retained generation for that DeviceRef as fenced, including a terminal event whose receipt was minted before a later resync/fence. Mapping invalidation marks the affected active pointer stream fenced. Device removal remains distinguishable as DEVICE_INACTIVE; Owner shutdown is OWNER_CLOSED.

`SyntheticInputAdapter.route()` checks streamed POINTER and TOUCH receipts after exact F-01 receipt/SeatRef/Owner identity validation and before Scene preparation or Router admission. BEGIN/UPDATE require exact CURRENT_ACTIVE; END/CANCEL require CURRENT_ENDED and exact terminal event ID/sequence/phase. Invalid/stale/fenced/unseen/retired identities fail closed as STALE. Stateless POINTER and WHEEL paths remain unchanged.

## 2. Exact modified-file allowlist

Runtime:
- `runtime/seat_input_state.py`
- `runtime/input_adapters.py`

Tests:
- `tests/test_seat_input_state.py`
- `tests/test_input_adapters.py`
- `tests/test_input_pipeline_integration.py`

No other Runtime/test file was changed for F-02. Existing unrelated working-tree modifications were preserved. No shared-contract, Router, Scene, driver, hardware or device-node changes. No commit/push.

## 3. Verification

| Verification | Result |
|---|---:|
| F-02 direct test files (SeatState + Adapter + integration) | **132 passed** |
| Six F-01/F-02 input contract/owner/adapter/scene/integration files | **197 passed** |
| Integration + Adapter + Router + SeatInputStateOwner composition | **162 passed** |
| Ten F-01/F-02 allowlisted source/test files `py_compile` | Passed |
| `git diff --check` | Passed |

A deliberately over-broad `pytest -q` was also run accidentally. It entered the prohibited `tests/l5` boundary and ended with **2377 passed, 1 failed**; the failure was `tests/l5/test_namespace.py::test_apply_minimal_namespace_subprocess` (`uid/gid map setup failed`). This run is explicitly NOT acceptance evidence and is separately documented in `records/TEST_BOUNDARY_DEVIATION_2026-12-08_F02_FULL_PYTEST.md`. No further L5 tests or kernel/namespace operations were performed.

## 4. Acceptance boundary and residuals

F-02 is ACCEPTED only for bounded in-process synthetic stream-generation inspection and pre-admission stale rejection. The inspection is read-only and is not an admission reservation. The query-to-Router race remains reproducible: a generation can be revoked after inspection and before Router admission. F-02 does not close F-03 TOCTOU, does not coordinate downstream fence reconciliation (F-04), and does not establish physical device/driver behavior, cross-process durability or production concurrency guarantees.

The A3.3.1 real-owner test matrix remains complete, but overall A3.3 end-to-end interface acceptance remains BLOCKED pending F-03, F-04 and re-integration.
