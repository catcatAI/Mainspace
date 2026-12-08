# W4.15-A3.12.9 — Prerequisite Contract/API Scope Review & E0 Probe Implementation Readiness

**Disposition:** ACCEPTED — source/static scope review only; implementation readiness NOT READY.  
**Date:** 2026-12-08  
**Scope:** P0–P4 source/API seam inspection; exact proposed change boundaries; E0 runner gate.  
**Normative inputs:** docs/COMPOSITOR_SHORT_GATE_TRANSACTION_CONTRACT.md; docs/SHELL_CRITICAL_SURFACE_AUTHORITY_CONTRACT.md; docs/COMPOSITOR_AGGREGATE_RESOURCE_PROFILE_AND_MEASUREMENT_PLAN.md; docs/W4_15_SHORT_GATE_DEPENDENCY_CUT_AND_E0_PROBE_DESIGN.md; docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md.

## 1. Executive disposition

A3.12.8's dependency order is consistent with the inspected source, but P0–P4 are not implementation-ready as one combined change. The source confirms distinct seams and several important subtleties:

- Shell has a trusted in-process policy snapshot type, but no canonical visual-surface catalog, critical manifest, activation authority or trusted failsafe producer.
- Shell policy updates do not enforce revision advancement for changed catalog/policy values, and the published Shell composition snapshot does not expose the complete current policy token required by short-Gate revalidation.
- Presentation's existing generation is advanced for frame promotion and app health changes, but not by `set_policy()` or `set_system_message()`.
- Presentation ingress already checks `max_frame_commands` (default 2048), but `SceneFrame` itself accepts an arbitrary commands object and the validation does not freeze/copy it to an immutable tuple. `SceneGraph.compile()` builds its full command list before producing the frame. The compositor then expands the retained frame into a second transformed list while holding the Gate. Therefore the correct minimal cut is immutable bounded admission at the authoritative frame ingress, plus a defensive compositor-side pre-expansion bound; do not add competing independent limits.
- Owner snapshots are individually lock-protected and mostly immutable, but Shell's policy/catalog/critical authority facts are absent from the snapshot vector. The accepted A2.6 Gate still spans the whole compositor operation; no short-Gate reservation exists.

**Conclusion:** Keep A2.6 unchanged. Freeze API contracts before Runtime changes. Implement P0–P4 as separately reviewed slices with exact owner boundaries, then E0 probe only after an isolated runner is selected. No test, Runtime, measurement or hardware operation was performed here.

## 2. Source evidence and findings

### F-01 — Shell visual and critical authority is absent (P0)

**Inspected:** `runtime/shell_composition.py`, especially `ShellCompositionPolicySnapshot`, `ShellCompositionSnapshot`, `ShellCompositionCoordinator.__init__`, `snapshot()`, `update_policy()`, `submit()`.

**Evidence:**
- `ShellCompositionPolicySnapshot` currently contains owner ID/generation, surface catalog revision, composition policy revision and FocusScope snapshot.
- `ShellCompositionSnapshot` contains composition revision, latest transaction, display projections and FocusScope; it has no exact complete current policy value, visual surface descriptors/order, required critical manifest, typed activation/invalidation facts or failsafe resource binding.
- The coordinator derives and publishes WindowProjection tuples. No Shell-owned canonical visual catalog producer or critical/failsafe owner is present in this source path.

**Root cause:** The current Shell authority models app-window projection composition, not the complete visual surface catalog and security/recovery authority required by A3.12.5.

**Minimal cut:** One Shell-owned canonical catalog/critical authority and immutable snapshot; no compositor-owned registry and no Presentation fallback inference. Shell must be able to establish trusted failsafe state without calling the compositor.

**Proposed isolated source boundary:** new Shell visual-catalog owner module + its focused tests, then a separately reviewed adapter into ShellCompositionCoordinator. Exact public API and files must be frozen in the next contract/API design; do not begin implementation from guessed names.

### F-02 — Shell policy revision/freshness semantics are incomplete (P1)

**Inspected:** `ShellCompositionCoordinator.update_policy()`, `snapshot()`, `submit()`, `ShellCompositionPolicySnapshot`.

**Evidence:**
- `update_policy()` rejects identity changes and revision regressions.
- It explicitly requires FocusScope revision to advance when FocusScope value changes.
- It does not equivalently require `surface_catalog_revision` or `composition_policy_revision` to advance when their corresponding policy facts change.
- `ShellCompositionSnapshot` does not carry the complete current policy snapshot/value. `SoftwareCompositor` reads only `shell_composition.snapshot()`.

**Root cause:** Revision monotonicity is checked, but semantic value-to-revision binding is incomplete; downstream consumers cannot revalidate all policy facts from one immutable Shell snapshot.

**Minimal cut:** Require changed catalog/policy values to advance their existing corresponding source revisions exactly once; semantic no-op leaves them unchanged. Publish the exact immutable policy value and existing owner-generation/revision tuples in the read-only freshness token. Do not add a duplicate policy counter.

**Proposed source/test boundary:** `runtime/shell_composition.py`; `tests/test_shell_composition.py`. Keep the catalog owner implementation separate from this adapter/revision correction.

### F-03 — Presentation output-relevant generation changes are not fenced (P2)

**Inspected:** `runtime/presentation_supervisor.py`: `set_policy()`, `set_system_message()`, `_generation`, `_snapshot_locked()`, `_owner_locked`, `_critical()`.

**Evidence:**
- `_generation` begins at zero and is incremented by accepted frame promotion, preparation failure for a new app, unhealthy-state transition and resume.
- `set_policy()` changes `_mode` and replaces `_shell`, but does not increment `_generation`.
- `set_system_message()` replaces `_shell`, but does not increment `_generation`.
- Both values are returned in `PresentationSnapshot` and consumed by the compositor.

**Root cause:** Existing snapshot generation does not cover every output-relevant mutation of its own snapshot.

**Minimal cut:** Compare the complete next immutable SystemShellSurface and presentation mode against current state; advance the existing generation exactly once when output-relevant values change; no-op changes do not advance. Do not introduce a second shell-generation counter. Preserve current Gate → state-lock order and deferred release outside locks.

**Proposed source/test boundary:** `runtime/presentation_supervisor.py`; `tests/test_presentation_supervisor.py`.

### F-04 — Frame command admission is bounded at one ingress but not immutable/end-to-end (P3)

**Inspected:** `runtime/scene.py` (`SceneFrame`, `SceneGraph.compile()`); `runtime/presentation_supervisor.py` (`_validate_frame()`, `_submit_frame_locked()`); `runtime/software_compositor.py` (command transformation loop).

**Evidence:**
- `SceneFrame` is a frozen dataclass with annotated `commands: tuple[DrawCommand, ...]`, but has no runtime `__post_init__` validation; frozen dataclass does not freeze a mutable list passed as `commands`.
- `SceneGraph.compile()` first accumulates a Python list of visible DrawCommand entries, then creates a tuple for SceneFrame. SceneGraph node count is bounded but may be configured up to 100,000.
- PresentationSupervisor has `max_frame_commands` default 2048 and rejects `len(frame.commands)` above it before accepting the frame. It does not require the commands container to be an immutable tuple or snapshot/copy mutable caller input.
- SoftwareCompositor iterates the retained frame and constructs a transformed `commands` list before Rasterizer's own command ceiling is applied. It currently has no explicit early `len(frame.commands)` check.

**Root cause:** The command cap exists at Presentation ingress, but immutability/provenance is not guaranteed and the compositor's expansion boundary does not independently enforce the same agreed cap.

**Minimal cut:** Make the accepted frame command sequence immutable and validated at ingress; use one versioned command-count limit shared by Presentation and compositor admission. Add a defensive check before transformed-list allocation. If SceneGraph must avoid building a large intermediate list, stream/count during traversal or enforce a compatible node/visible-command ceiling before append; do not create a second incompatible command policy. The exact relationship among SceneGraph node cap, visible commands and Presentation command cap must be specified first.

**Proposed source/test boundary:** contract first; then `runtime/scene.py`, `runtime/presentation_supervisor.py`, `runtime/software_compositor.py` only if the accepted API requires all three; tests limited to `tests/test_scene.py`, `tests/test_presentation_supervisor.py`, `tests/test_software_compositor.py`. No broad test invocation.

### F-05 — Snapshot capture is lock-local but lacks complete vector (P4)

**Inspected:** Shell `snapshot()`; Presentation `snapshot()`; SoftwareCompositor `compose()`; `CompositorDomain`; existing shared Gate wrappers.

**Evidence:**
- Shell snapshot takes its local RLock and returns the immutable current composition snapshot.
- Presentation snapshot takes its state lock and returns an immutable mapping proxy copy of application state.
- SoftwareCompositor captures WM, Shell, DisplayMapping and Presentation snapshots while holding the shared Gate, one owner snapshot call at a time; it then performs command expansion and rasterization before releasing the Gate.
- Current Shell snapshot omits the policy/critical catalog facts required by A3.12.
- Current Presentation snapshot generation misses `set_policy` and `set_system_message` mutations.

**Root cause:** The four-owner A2.6 capture is coherent only for the facts its snapshots currently expose; it is not the complete A3.12 cross-domain authority vector. The Gate is also held through expensive CPU work.

**Minimal cut:** Complete each owner snapshot contract first. Only then migrate to reservation/capture → compute outside Gate → final exact revalidation/publish. Do not add a compositor callback into owners or hold compositor-local lock while reading owners.

**Proposed boundary:** No new cross-owner aggregator. Use the existing neutral OwnerMutationGate and inject the exact same object at composition root. Short-Gate transaction remains a later separate slice.

## 3. E0 runner and probe readiness

A3.12.8's probe design is technically sufficient as a measurement protocol but no concrete isolated target/runner has been selected or evidenced. Thus **probe implementation readiness = NOT READY**.

Before implementation/measurement, record:
- exact disposable E0 target or approved isolated CI runner identity and reset/rebuild procedure;
- resource limits, timeout, network policy and artifact retention;
- source revision, interpreter/allocator build and hashes;
- proof that no daily-host stress/peak-memory experiment occurs;
- Python allocation tracing plus process RSS/peak and any native allocator/provider instrumentation;
- workload corpus/hash and all maximum-concurrency/lease/failure scenarios;
- raw evidence destination, integrity hashes and independent profile review;
- explicit stop conditions for unknown/unobservable allocation classes.

A3.12.9 does not select the developer's daily machine as the measurement target and does not run the probe.

## 4. Proposed staged allowlists (not implementation authorization)

| Slice | Proposed files | Required focused tests | Explicit exclusions |
|---|---|---|---|
| P0-A Shell catalog/critical authority contract-to-API freeze | API contract/design first; likely new Shell-owned module only after review | New focused catalog tests only after scope acceptance | No compositor, Presentation, InteractionScene or device integration |
| P0-B Shell composition adapter + P1 freshness | `runtime/shell_composition.py` | `tests/test_shell_composition.py` | No duplicate registry/counter; no compositor implementation |
| P2 Presentation generation | `runtime/presentation_supervisor.py` | `tests/test_presentation_supervisor.py` | No Shell catalog authority or new generation counter |
| P3 frame immutability/early admission | `runtime/scene.py`, `runtime/presentation_supervisor.py`; compositor defensive check only if required | `tests/test_scene.py`, `tests/test_presentation_supervisor.py`, `tests/test_software_compositor.py` | No rasterizer expansion or asset/glyph integration |
| P4 snapshot-vector conformance | Exact owner source files proven necessary by preceding contracts | Exact focused owner/compositor tests, frozen before implementation | No long-Gate migration, no resource ledger |
| E0 probe | Standalone measurement harness outside production Runtime | Harness-owned tests plus controlled disposable-runner validation | No production admission/lease/ledger authority; no daily-host measurement |

These are proposed boundaries for future individual work items. They are not a blanket multi-file authorization. Each slice must have its own static scope/acceptance record before implementation; user standing authorization covers routine pre-Demo work but does not waive the project safety gates.

## 5. Six-dimensional cycle and authority review

- **Import/module:** Shell owner must not import SoftwareCompositor; compositor consumes Shell snapshot types only.
- **Call/control flow:** no Shell/Presentation callback into compositor during snapshot capture or rasterization.
- **Data/identity/revision:** Shell policy values bind to existing source revisions; Presentation uses its existing generation; frame command limit is one shared versioned fact.
- **Lifecycle/init/shutdown:** trusted Shell failsafe exists independently of compositor startup; output shutdown waits for leases.
- **Resource/lease/lock/retirement:** probe is not ledger; one production ledger; Gate → one owner lock; no locks during rasterization.
- **Security/authority/capability:** Shell critical activation is typed and trusted; Presentation message/fallback metadata is not critical authority.

No new cycle is accepted. Root cause and minimal cut for each are stated above.

## 6. Validation and maturity

- Static source review only; no Runtime/test files modified.
- No tests, py_compile, E0 measurement, benchmark, host stress, VM, kernel, device, display backend or hardware operation.
- `git diff --check`: PASS.
- Local Markdown link validation: PASS, zero broken links.
- Master plan has exactly one NEXT.
- A2.6 remains accepted unchanged.
- Short-Gate implementation and E0 probe implementation remain NOT READY.

## 7. Next

**W4.15-A3.12.10 — Shell Visual Catalog/Critical Manifest API Contract Freeze (documentation-only).** Freeze the minimal Shell-owned catalog/critical-manifest/failsafe API, snapshot contents, policy revision binding and independent fallback lifecycle against A3.12.5 and actual Shell source. It must avoid introducing a second catalog already represented by existing Shell/InteractionScene facts, and prove the six-dimensional dependency direction. No Runtime/test allowlist, no E0 measurement.
