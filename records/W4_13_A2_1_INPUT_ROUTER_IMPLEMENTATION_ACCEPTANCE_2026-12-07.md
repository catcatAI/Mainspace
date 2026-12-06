# W4.13-A2.1 — InputRouter Pure In-memory Owner Acceptance

**Decision:** ACCEPTED — bounded deterministic in-process software reference only  
**Implementation:** `runtime/input_router.py`  
**Tests:** `tests/test_input_router.py`  
**Contract dependency:** W4.13-A1 `input/1` (unchanged)

## Scope delivered

- Injected provider registration and strict provider/device generation fencing.
- Per-device monotonic sequence and clock-domain validation; duplicate event-ID/fingerprint replay; conflicting reuse rejection; sequence-gap metadata.
- Immutable injected route decisions and local generic `InteractionTargetRef`, not a WindowRef alias.
- Bounded ingress-facing target queues, bounded replay receipts and explicit `BACKPRESSURE`/`DEFERRED`; no silent queue eviction.
- Pointer-only MOVE coalescing under exact stream, mapping identity/revision, coordinate space, target and Shell scope equality.
- Stream BEGIN/UPDATE/END/CANCEL lifecycle, generation high-water fencing and idempotent cancellation retention.
- Explicit capture grants bound to exact pointer stream, target owner generation, mapping and Shell scope; capture cannot route wheel/key/text/other pointer.
- Mapping/target/Shell-scope invalidation and device disconnect purge pending intents/captures before drain.
- Bounded revision ledgers, stats and privacy-safe receipt view; no text/payload/fingerprint export.

## Acceptance evidence

- `python3 -m pytest -q tests/test_input_router.py tests/test_input_contracts.py` — **28 passed**.
- Selected cross-owner regression: InputRouter, input contract, legacy InputRouter, FocusPolicy, DisplayMapping, Shell Composition, spatial contracts and spatial integration harness — **216 passed**.
- `python3 -m py_compile runtime/input_router.py` — passed.
- `git diff --check` — passed (final repository check below).

## Exclusions and residual gates

No changes to A1 shared contracts, spatial contracts or legacy InputRouter. No concrete owner imports/calls, hit testing, FocusPolicy selection/mutation, Shell modal arbitration, Accessibility authorization, production provider authentication, hardware/device nodes, evdev/HID/libinput/udev, driver, firmware, kernel, VM, compositor, display, IPC, persistence or network. A2.1 does not establish cross-owner atomic snapshots or physical key/button reset acknowledgement. At the time of this A2.1 acceptance, W6.1-R1 Input research was still pending. It has since been ACCEPTED as the generic upstream evidence baseline; see `records/W6_1_R1_INPUT_SOURCE_RESEARCH_ACCEPTANCE_2026-12-07.md`. A3.0 static adapter scope remains separately gated.

## Decision

A2.1 is ACCEPTED within the pure in-memory allowlist. At this acceptance point, W6.1-R1 was pending. It has since been ACCEPTED; W4.13-A3.0 typed owner-adapter static scope review is now the unique next slice. No commit/push performed.
