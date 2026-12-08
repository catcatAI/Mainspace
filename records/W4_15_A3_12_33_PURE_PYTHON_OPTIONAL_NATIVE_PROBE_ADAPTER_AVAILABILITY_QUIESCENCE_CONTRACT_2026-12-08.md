# W4.15-A3.12.33 — Pure-Python Optional Native Probe Adapter / Availability / Quiescence Contract

**Date:** 2026-12-08  
**Status:** ACCEPTED — documentation/design only; Runtime/native implementation NOT READY

## Objective

Define the pure-Python adapter that explicitly enables the optional native loss counter, safely reports absence/incompatibility, propagates evidence-incomplete status, and coordinates producer quiescence before final snapshot and native close.

## Prior contracts reconciled

- A3.12.27: Graph remains lifecycle authority; observer is evidence-only; callback observation cannot settle lifecycle/resource handoff; host-side drain and Gate measurement stay outside callback/owner locks.
- A3.12.29: fixed-capacity ring, non-blocking producer behavior, independent atomic loss counter, bounded host drain, no numeric capacity yet.
- A3.12.31: optional separate native distribution, explicit import, four-method C API, lock-free validation, no fallback.
- A3.12.32: no current observer seam, root build backend or CI matrix; native object lifetime and adapter semantics remain open.

## Decisions frozen

1. Normal runtime, runtime.graph, CLI and application startup never import the optional native module.
2. Only explicit probe-owner enablement imports and validates the provider. No auto-enable, environment-variable side channel, package installation or runtime compilation.
3. Provider absence/incompatibility/initialization failure produces typed bounded UNAVAILABLE reasons and never changes Graph callback or normal runtime behavior.
4. AVAILABLE means only provider initialization succeeded; evidence completeness remains false until final reconciliation.
5. Evidence-incomplete is monotonic. Loss, provider failure, unconfirmed quiescence, missing pairs/gaps, incomplete drain or early target termination cannot be repaired by a later zero snapshot.
6. Host/probe orchestration and callback producer surfaces are separate. Import, snapshot, drain, logging, serialization, close and arbitrary callbacks are forbidden on Graph callback paths.
7. A callback producer uses only prevalidated bounded ring operations and, on drop, one native try_record_drop call. Exact Python-to-C return/allocation semantics remain a native review item.
8. Producer admission is a measurement-only token. It is not an AppInstanceRef, lifecycle token, capability or resource lease.
9. Closing observation admission does not stop Graph callbacks. Complete evidence requires separately accepted Graph lifecycle shutdown/terminal receipts before final quiescence.
10. Final order is: stop workload and prove Graph callbacks/close callbacks terminal through Graph-owned protocol → close observer admission → wait for exact producer count zero → fully drain ring/reconcile pairs/sequences → final native snapshot → release references → close provider.
11. Quiescence timeout never fabricates completion, decrements a producer count or authorizes final snapshot/close. Target destruction is not callback completion.
12. Adapter states are monotonic within a run: DISABLED → ENABLING → ACTIVE → QUIESCING → QUIESCENT → CLOSED, with UNAVAILABLE/FAILED branches. No reactivation/reset within one run.

## Remaining readiness blockers

- Producer admission must be proven bounded/non-blocking on the approved target.
- The exact handshake between Graph-owned shutdown receipts and observer quiescence is not implemented.
- C/Python object lifetime, close/use and return-object behavior need native source review.
- Isolated CI target/artifact policy remains unapproved.
- Graph observer injection, Gate Protocol v2, Graph lifecycle receipt/token implementation and E0 stress target remain separate blockers.
- No numeric ring capacity/resource profile is selected.

## Validation and disposition

Documentation-only. git diff --check and relative-link audit passed. Master Plan and PROJECT_STATUS each contain exactly one matching NEXT item.

No Runtime/test/native/build edits, package installation, native compile/link, tests/py_compile, stress/benchmark/hung-callback experiments, target provisioning, numeric caps, Graph/Gate integration, hardware/device/kernel/VM operations, commit or push.

**Next candidate:** W4.15-A3.12.34 — Optional Probe Adapter / Producer Admission and Graph Lifecycle Shutdown Ordering Source-Readiness Review (documentation-only). Review producer admission/quiescence against actual ring and Graph lifecycle state machines; no implementation.
