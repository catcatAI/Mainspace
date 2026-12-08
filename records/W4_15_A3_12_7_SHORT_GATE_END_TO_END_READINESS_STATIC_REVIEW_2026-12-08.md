# W4.15-A3.12.7 — Corrected Short-Gate Compositor End-to-End Readiness Static Review

- **Review status:** ACCEPTED — static review completed.
- **Implementation readiness:** NOT READY.
- **Date:** 2026-12-08.
- **Scope:** End-to-end review of A3.12.3–A3.12.6 corrected design against current Runtime sources and normative contracts.
- **References read/applied:** R-GOV-001; R-UX-002 Spatial Desktop; R-UX-005 InteractionScene/Input; R-UX-006 Presentation/Accessibility. R-APP-001 not triggered.
- **Boundary:** Source/document review only. No Runtime/test changes, tests/py_compile, host memory measurement, benchmark, VM/kernel/device/display/GPU/storage/hardware operation.

## 1. Sources reviewed

Runtime:
- `runtime/software_compositor.py` — compose path, Gate scope, raw output API, candidate/LKG lifecycle.
- `runtime/rasterizer.py` — RasterLimits, bytearray/immutable copy, PixelSurface and command sort.
- `runtime/scene.py` — SceneFrame and SceneGraph cardinality.
- `runtime/shell_composition.py` — Shell policy snapshot, update_policy(), snapshot(), owner lock and Gate decoration.
- `runtime/presentation_supervisor.py` — set_policy(), set_system_message(), generation and lock behavior.
- `runtime/owner_mutation.py` — neutral Gate and serialization protocol.
- `runtime/asset_async.py`, `runtime/asset_decode.py` — separate asset limits/lifetimes.

Normative:
- `docs/COMPOSITOR_SHORT_GATE_TRANSACTION_CONTRACT.md`
- `docs/SHELL_CRITICAL_SURFACE_AUTHORITY_CONTRACT.md`
- `docs/OWNER_MUTATION_GATE_PROTOCOL.md`
- `docs/COMPOSITOR_AGGREGATE_RESOURCE_PROFILE_AND_MEASUREMENT_PLAN.md`
- `docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md`
- `docs/SPATIAL_RESOURCE_AND_CONTINUITY_CONTRACT.md`

## 2. Readiness findings

| ID | Finding | Source evidence | Status |
|---|---|---|---|
| R01 | A2.6 still holds Gate across owner reads, command conversion, rasterizer.render(), deadline check and LKG replacement | software_compositor.py compose() | Confirmed; corrected short-Gate phases are design only |
| R02 | No candidate token/placeholder, single-candidate reservation, pre-admitted aggregate budget or exact-token retirement | software_compositor.py constructor/compose() | Confirmed absent |
| R03 | Shell snapshot omits complete current policy value and visual catalog/critical manifest; policy snapshot contains only owner/generation/revisions/FocusScope | shell_composition.py ShellCompositionPolicySnapshot/ShellCompositionSnapshot | Confirmed insufficient for A3.12.3/A3.12.5 |
| R04 | update_policy() replaces _policy, while snapshot() returns only _snapshot; no atomic read-only full-policy freshness token is exposed | shell_composition.py update_policy()/snapshot() | Confirmed |
| R05 | set_policy() and set_system_message() change output-relevant Shell surface/mode without incrementing existing Presentation _generation | presentation_supervisor.py lines 171–198 | Confirmed |
| R06 | last_known_good and compose result expose raw SoftwareOutput/PixelSurface ownership; no OutputLease or retired-byte ledger | software_compositor.py | Confirmed |
| R07 | SceneFrame itself does not bound commands; compositor materializes transformed commands before Rasterizer enforces max_commands | scene.py SceneFrame; software_compositor.py command loop; rasterizer.py render() | Confirmed pre-expansion allocation gap |
| R08 | RasterLimits are per-render ceilings; no aggregate output resource ledger/profile exists | rasterizer.py RasterLimits/render(); A3.12.6 inventory | Confirmed |
| R09 | AssetDecode/AssetAsync limits are separate owners and are not integrated with A2.6 compositor; cannot be summed into one process cap | asset_decode.py; asset_async.py | Confirmed |
| R10 | Shell critical-surface catalog, required manifest, typed system visual producers and trusted failsafe Runtime path are absent | A3.5 source review; shell_composition.py | Confirmed |
| R11 | No target-specific measured CompositorResourceProfile exists | repository source/docs reviewed | Confirmed absent; no host measurement attempted |
| R12 | Existing tests do not establish corrected short-Gate transaction, leases, aggregate accounting, critical invalidation or failsafe behavior | A3.12.4 test gap review and current test scope | Confirmed coverage gap |

## 3. Dependency-cycle review and correction

A3.12.6's first measurement wording could be read as requiring an implemented resource ledger to measure the profile, while the ledger implementation itself requires a measured profile for admission. That would create a resource/data dependency cycle:

`Measured Profile → Ledger Implementation → Ledger Instrumentation → Measured Profile`.

The minimal cut is now explicit in the corrected measurement plan:

1. A standalone **measurement-only allocation probe** reproduces the exact bounded allocation/lifetime classes and concurrency envelope in an isolated E0 software environment. It records observations only; it owns no admission decisions, leases, resource policy, or canonical allocation lifetime.
2. Freeze and independently review the target-specific measured profile from the probe and process/allocator evidence.
3. Implement one canonical CompositorOutputResourceLedger that consumes the immutable profile and owns all production allocation/lease admission and retirement.
4. Re-run the probe/conformance workload against the actual ledger implementation; if observed peaks exceed the profile, reject the profile and issue a new version before use.

The probe is not a second ledger or runtime owner. This cuts the cycle without guessing caps or measuring the daily host.

Other dependency directions remain:
- Shell owns visual/critical catalog and failsafe authority; compositor consumes immutable snapshots only.
- One output resource ledger owns output bytes and leases; Rasterizer supplies bounded candidate allocations; no duplicate counters.
- Profile is immutable input to the ledger; measurement probe is evidence-only.
- Composition root injects shared Gate/owners; no reverse callbacks or owner imports.

## 4. Readiness decision

**Short-Gate compositor implementation remains NOT READY.** Hard blockers:
1. canonical Shell visual catalog/critical manifest/system surface producers/failsafe are absent;
2. complete Shell policy freshness token and existing revision discipline are not implemented;
3. Presentation generation updates are missing;
4. candidate reservation and short-Gate phase split are not implemented;
5. raw output APIs have no explicit bounded OutputLease lifetime;
6. aggregate output ledger and early SceneFrame command-count admission are absent;
7. target-specific measured resource profile has not been produced/reviewed;
8. corrected transaction concurrency, fault, lease, critical invalidation and resource tests are absent.

A2.6 remains ACCEPTED as a bounded single-window in-process CPU software reference and is unchanged. This review does not revoke or silently expand A2.6.

The first Runnable Common-Application Demo must separately decide whether its selected W4 path can use the existing bounded A2.6 reference with its declared limitations, or whether the Shell/short-Gate capabilities are a hard pilot requirement. Do not silently treat A3.12 migration as complete or claim critical OS surfaces are rendered. This is a W7.10 scope decision, not an excuse to bypass this compositor's own safety requirements.

## 5. No implementation authorization inferred

The pre-Demo standing authorization covers ordinary registered implementation work, but it does not turn a NOT READY design into an implementation scope. Before Runtime changes, the next work package must establish exact source/test allowlists, prerequisite owner order, and a measured profile produced by the non-authoritative probe on an approved isolated E0 software environment. VM/kernel/device/physical hardware remains separately gated.

No tests/py_compile were run; no source/test changes were made.

## 6. Next step

**Sole next candidate: W4.15-A3.12.8 — Short-Gate Prerequisite Dependency Cut & E0 Resource-Profile Probe Design (PROPOSED; documentation-only; covered by pre-Demo standing authorization).**

Define the smallest acyclic owner/contract implementation order and the non-authoritative E0 measurement probe schema/workload so the measured profile can exist before the production ledger. Also decide which A2.6 limitations are acceptable for the first Runnable Demo versus which W4 capabilities are hard requirements. No guessed resource values, host observation, Runtime/test edits or hardware work.

