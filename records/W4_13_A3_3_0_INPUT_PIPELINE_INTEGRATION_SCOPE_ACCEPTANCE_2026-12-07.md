# W4.13-A3.3.0 — Input Pipeline Integration Scope Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — static test-only scope review  
**Runtime/test changes in this review:** none

The A3.3 integration gate is limited to deterministic composition of the already accepted SeatInputStateOwner, InteractionSceneOwner, input-router-projection/1, SyntheticInputAdapter and InputRouter. A3.3.1 has a single-file test allowlist: tests/test_input_pipeline_integration.py. No runtime, shared contract, platform or hardware change is permitted.

The acceptance matrix covers real owner successful paths for KEY, POINTER capture lifecycle, WHEEL prior-pointer sample and TOUCH contact lifecycle; exact replay; state loss/fence delivery; Router backpressure; scene/mapping/generation races; and bounded capacity/recovery. Assertions must include queue contents, owner revisions, exact retained receipts, scene bindings, Router leases and both owners' fence acknowledgement cursors.

Initial A3.3.1 test-only work has begun in the allowlist: twelve real-owner integration tests currently pass, covering keyboard state routing, pointer capture BEGIN/UPDATE/END, stateless WHEEL routing against the retained prior pointer sample, and touch BEGIN/UPDATE/END. This is interim evidence, not full A3.3 acceptance.

**Next:** W4.13-A3.3.1 — complete the test-only integration/failure matrix.
