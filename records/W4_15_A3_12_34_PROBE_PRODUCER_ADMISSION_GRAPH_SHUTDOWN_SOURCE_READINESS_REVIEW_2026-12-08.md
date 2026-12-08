# W4.15-A3.12.34 — Probe Producer Admission / Graph Shutdown Source-Readiness Review

**Date:** 2026-12-08  
**Status:** ACCEPTED — static source-readiness review; implementation NOT READY

## Reviewed sources

- runtime/graph/application_supervisor.py
- tests/test_supervisor.py
- tests/test_supervisor_lifecycle_export.py
- docs/GRAPH_CALLBACK_OBSERVATION_BOUNDED_BUFFER_AND_LOSS_ACCOUNTING_DESIGN.md
- docs/GRAPH_OPTIONAL_NATIVE_PROBE_EXTENSION_BUILD_ABI_BOUNDARY.md
- docs/GRAPH_PURE_PYTHON_OPTIONAL_NATIVE_PROBE_ADAPTER_AVAILABILITY_QUIESCENCE_CONTRACT.md
- docs/GRAPH_LIFECYCLE_DRAIN_STOP_CLOSE_ALL_STATE_MACHINE.md
- docs/BOUNDED_INVOKE_COMPLETION_RECEIPT_AND_MANDATORY_DRAIN_PROTOCOL.md

## Findings

1. Exact callback boundary inventory is six sites: one FACTORY, one DISPATCHER, four CLOSE callbacks. No observer/ring/probe source, observer seam, operation token, completion receipt or terminal receipt exists.
2. START reservation and close_all admission closure share the Graph Condition. A START committed before _closed=True is included in close_all's retained-instance snapshot; later START is rejected. This is useful ordering but not a completion proof.
3. Confirmed factory-cancellation race: the late factory success transitions to STOPPING and calls application.close() without storing the application or claiming close. A concurrent STOP can see no application and publish STOPPED while that close callback is still running.
4. Confirmed dispatcher-failure close-join gap: invoke may claim and run close outside Condition; concurrent STOP observing FAILED does not wait on close_claimed because its wait branch is restricted to STOPPING. STOP/close_all may return before close callback completion.
5. INVOKE directly increments/decrements inflight; START and CLOSE have no exact operation/terminal receipts. close_all has no owner-wide immutable barrier receipt. Lifecycle event history/snapshot is not an authoritative callback-quiescence ledger.
6. A3.12.33's fixed producer admission gate/active count has no implementation primitive in A3.12.31's two-field native counter API. A Python counter/lock cannot safely cover producers that fail the ring lock but still call native drop accounting.
7. Minimal primary proof is Graph-owned: close ordinary admission → settle every accepted START/INVOKE → settle every unique CLOSE callback → publish exact per-instance terminal receipts and owner-wide close_all receipt → close observer admission → drain/reconcile → final native snapshot → close provider.
8. Observer END must be written before its corresponding Graph completion/close receipt. This makes Graph terminal receipts the primary producer-quiescence proof; independent native producer accounting is only optional redundancy and requires a separate API review if retained.
9. Existing tests cover blocked INVOKE STOP, blocked START close_all, ordinary STOP close ordering and close failure, but not the two confirmed races, multiple close_all receipt joining, or observer/lifecycle receipt ordering.

## Disposition

A3.12.34 ACCEPTED as static review. Adapter/ring/Graph implementation NOT READY.

No Runtime/test/native/build changes, tests/py_compile/stress, package installation, target provisioning, numeric capacities, Graph/Gate integration, hardware/device/kernel/VM operations, commit or push.

**Next candidate:** W4.15-A3.12.35 — Graph Lifecycle Receipt / Callback-Terminal Proof Schema Reconciliation (documentation-only). Consolidate operation-token, mandatory-drain, close_all barrier and resource-profile contracts into one exact proof surface and determine whether producer accounting is redundant after Graph terminal receipts. No implementation.
