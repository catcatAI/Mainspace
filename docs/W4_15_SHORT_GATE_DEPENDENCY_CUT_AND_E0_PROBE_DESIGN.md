# W4.15-A3.12.8 — Short-Gate Prerequisite Dependency Cut & E0 Resource-Profile Probe Design

**Status:** ACCEPTED — documentation/design only; no Runtime/test implementation or measurement executed.  
**Date:** 2026-12-08  
**Scope:** Minimal acyclic implementation order for the short-Gate compositor prerequisites; evidence-only E0 resource-profile probe design; boundary between the accepted A2.6 reference and the first Runnable Common-Application Demo.  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` is the sole global work-order authority. The pre-Demo standing authorization covers ordinary scoped software/documentation work, but not host stress measurement, VM/kernel/device/hardware operations, restricted tests or irreversible operations.

## 1. Decision summary

A3.12.8 accepts three decisions:

1. **Do not implement the short-Gate compositor as one large cross-domain change.** Its prerequisites have a minimal acyclic order: trusted Shell visual/critical authority and immutable snapshot; owner freshness corrections; bounded frame admission; measured profile evidence; one output resource ledger/leases; then the short-Gate transaction. Each step has a single owner and explicit acceptance boundary.
2. **The E0 measurement probe is evidence-only.** It runs only in a later approved disposable E0 software environment or isolated CI runner. It has no production admission policy, canonical resource ledger, output leases, owner authority or publication API. It emits a target-specific immutable profile and raw evidence; the production ledger consumes that profile later.
3. **A2.6 remains a valid bounded CPU reference, not a completed desktop compositor.** It may support isolated software demonstrations within its accepted one-window/solid-rectangle/in-process scope. It is not sufficient evidence for a Runnable Common-Application Demo that claims a usable integrated GUI desktop. The first demo must not wait for the entire multi-window, asset/glyph, accessibility, physical-display or hardware compositor roadmap; it must instead define and implement a minimal, explicit application presentation path with the required safety and lifecycle guarantees.

No source code, tests, measurements, host instrumentation, VM, kernel, device or hardware operations are authorized by this design record. No A2.6 acceptance scope is expanded or revoked.

## 2. Minimal dependency cut and acyclic owner order

### 2.1 Dependency graph

The minimum dependency direction is:

```text
Shell Visual Surface Catalog + Critical Manifest + Trusted Failsafe Authority
                  |
                  v
Immutable Shell Composition/Critical Snapshot + exact freshness token
                  |
                  +------------------------------+
                  |                              |
                  v                              v
Presentation generation semantics       Frame input admission bound
                  |                              |
                  +---------------+--------------+
                                  |
                                  v
                  Owner snapshot/freshness conformance
                                  |
                                  v
           E0 measurement-only probe (evidence only)
                                  |
                                  v
             Immutable target-specific Resource Profile
                                  |
                                  v
          One production Output Resource Ledger + OutputLease
                                  |
                                  v
            Short-Gate compositor transaction migration
                                  |
                                  v
        Integrated application presentation acceptance
```

The graph is intentionally not a set of layers that call back into each other:

- Shell owns visual surface identity, order, policy and critical/failsafe authority.
- Presentation owns its existing generation and presentation state.
- Scene/frame producer owns frame publication and bounded input facts.
- The probe observes allocation/lifetime behavior but owns no runtime state.
- The profile is immutable measured input, not a service.
- One production ledger owns aggregate compositor output accounting.
- The compositor consumes immutable owner snapshots and owns output publication only.
- No owner imports or calls the compositor; no compositor callback mutates an owner.

### 2.2 Ordered prerequisites

| Order | Work item | Sole authority / output | Exit condition |
|---|---|---|---|
| P0 | Shell visual catalog and critical/failsafe authority | Shell; immutable catalog, required manifest, typed activation/invalidation and trusted fallback | Exact identity/order/policy/critical state and fail-closed behavior have a source-backed contract and producer boundary |
| P1 | Shell freshness token | Shell; complete immutable current policy plus existing source generation/revision tuples | Every output-relevant policy mutation advances the corresponding existing source revision; no duplicate counter |
| P2 | Presentation generation correction | PresentationSupervisor; existing generation | `set_policy` and `set_system_message` advance once for output-relevant changes; semantic no-op does not |
| P3 | Early frame/command admission | Frame publication boundary / compositor ingress | Reject over-limit or malformed input before allocating transformed command collections; one versioned bound, no duplicate downstream limits |
| P4 | Cross-owner snapshot conformance | Each owner remains its own authority | Immutable snapshots, exact owner identity/revision/value and no dual-owner lock; exact vector can be revalidated |
| P5 | E0 measurement-only probe | Standalone harness only | Reproducible allocation/lifetime evidence and raw measurements; no policy/authority/publication |
| P6 | Immutable target-specific resource profile | Reviewed artifact | Platform/build/allocator/workload identity, conservative caps, concurrency and lease envelope, evidence and uncertainty documented |
| P7 | Production output resource ledger + OutputLease | One compositor resource owner | Admission before allocation; exact-once lease/retirement; all live/retired outputs charged; bounded shutdown |
| P8 | Short-Gate migration | SoftwareCompositor | Capture/reserve → compute outside locks → exact revalidate/publish; full falsifiable matrix passes |
| P9 | Demo presentation integration | App presentation path | A selected common app can launch, render, interact, save/reopen and recover within declared compatibility scope |

P0 is not permitted to depend on the compositor. Its failsafe must be independently renderable/available from the trusted Shell authority path. P5 must not depend on P7: otherwise measurement requires the ledger whose capacity it is supposed to establish. P7 consumes P6; it must not feed back into P5. P8 consumes the completed owners/profile/ledger and cannot create a second owner registry.

### 2.3 Cycle cores explicitly cut

| Cycle core / root cause | Smallest safe cut |
|---|---|
| Profile ↔ Ledger: ledger needs limits; measurement appears to need ledger accounting | Evidence-only probe → immutable measured profile → production ledger → post-implementation conformance. Probe has no admission authority. |
| Compositor ↔ Shell: compositor needs critical state; Shell needs compositor output to prove its own fallback | Shell owns a self-contained critical manifest/failsafe resource and snapshot; compositor only consumes/revalidates it. |
| Compositor lock ↔ Gate/Owner locks: owner capture while compositor lock held risks reverse order | Gate → brief compositor reservation lock → release compositor lock → one owner lock at a time → brief compositor attach lock; never compositor lock → Gate/Owner. |
| Frame expansion ↔ Rasterizer limit: transformed command allocation precedes downstream rejection | Enforce the one agreed frame-command bound at ingress before transformation/expansion. |
| Output lifetime ↔ LKG pointer: callers retain old output without accounting | One allocation registry and explicit leases; LKG is one lease; retired bytes remain charged through final release. |
| Demo ↔ full compositor roadmap: all desktop features appear to block any app demo | Define a minimal supported app-presentation slice and its explicit limitations; do not claim full Spatial Desktop. Multi-window, assets/glyphs, accessibility and physical backend remain separately gated unless a chosen app requires them. |

These are minimal cuts, not permission to create extra registries, counters, fallback authorities, or compatibility layers.

## 3. E0 resource-profile probe

### 3.1 Purpose and non-authority

The probe answers: *for one frozen target/software build and declared concurrency envelope, what are the measured allocation peaks and lifetimes required by the proposed short-Gate compositor transaction?*

It is not a production resource manager. It must not:
- admit/reject production work;
- expose or own OutputLease;
- own LKG or candidate publication;
- reserve resources on behalf of Runtime owners;
- maintain a second canonical byte ledger;
- call Shell/Presentation/Scene owners or mutate their state;
- infer a platform-wide cap from Python-only allocation tracing.

The probe records observations from a reproducible synthetic workload. A separately reviewed profile artifact is the only output consumed by the production ledger.

### 3.2 Target identity and reproducibility

Every run records:
- target class: disposable E0 software environment or approved isolated CI runner;
- architecture, OS and relevant ABI/runtime version;
- Python implementation, version, build/ABI and allocator configuration;
- source revision and hashes of Runtime/contract files under test;
- RasterLimits and every other enabled component limit;
- probe version, workload corpus version/hash and exact scenario list;
- cold/warm state, repetitions, process start parameters and concurrency assumptions;
- instrumentation providers and blind spots (Python allocations, process RSS/peak, native allocator/provider allocations);
- raw event stream, logs, summary, run exit status and artifact hashes.

A profile is scoped to this exact identity. A different interpreter, allocator, source/contract version, target or workload requires a new profile; no silent reuse.

### 3.3 Workload matrix

The probe must cover the declared maximum envelope, not merely an average frame:

| Scenario | Allocation/lifetime behavior | Required observation |
|---|---|---|
| Cold initialization | Initial compositor metadata and baseline surfaces | Baseline retained and peak allocations |
| Warm steady-state | Repeated same-size frames | Stable retained floor and per-frame transient peak |
| Maximum admitted output | Largest profile-permitted raster output | bytearray + immutable bytes conversion overlap |
| LKG plus candidate | Current LKG remains live while one candidate is prepared | Simultaneous old output, candidate and scratch |
| Retired external outputs | Retain outputs up to proposed lease count while replacing LKG | Retired backing bytes remain live and charged in model |
| Command maximum | Exact maximum admitted frame command count | Command/transform objects, tuple/list and sort scratch |
| Oversized command rejection | Input just beyond maximum | Rejection before transformed command expansion/allocation |
| Candidate contention | Second compose while one candidate is active | No second candidate/raster allocation |
| Failure cleanup | Inject failures at reserve, capture, transform, raster, revalidate and publish boundaries | Temporary allocations retire; LKG remains or is invalidated only by critical policy |
| Lease exhaustion/release | Count/byte budget boundary, exact release, double/stale release | No unaccounted output or duplicate decrement |
| Shutdown with leases | Outstanding external output leases | Shutdown remains non-CLOSED until exact release or reports bounded outstanding state |
| Critical failsafe | Trusted Shell critical/failsafe resources, once producer exists | Failsafe resource peak included in same aggregate envelope |

Image/glyph/asset workloads are excluded until those paths are explicitly integrated into this compositor generation. Their separate component limits must not be added to the compositor profile without an evidenced shared-lifetime path.

### 3.4 Measurement method

- Python allocation tracing is necessary but insufficient.
- Record process-level resident and peak memory.
- Instrument native allocator/provider allocations wherever present; if any class cannot be observed or conservatively bounded, mark the profile incomplete.
- Record allocation identity/class, size, creation, alias/shared-backing proof, peak simultaneous count, and release event.
- Preserve raw measurements; do not only store a summarized peak.
- Repeat controlled runs; report observed range and a justified conservative bound/margin. Do not choose an arbitrary percentage.
- Use an isolated disposable environment. No stress/peak-memory measurement on the daily development host under this work item.
- A profile is NOT READY if workload coverage, allocator visibility, concurrency envelope, release accounting or target identity is incomplete.

### 3.5 Profile artifact schema

The immutable profile must include:
1. schema version and unique profile ID;
2. exact target/runtime/allocator/source/contract identity;
3. probe and workload versions/hashes;
4. allocation classes and ownership/lifetime definitions;
5. conservative peak bytes and maximum simultaneous count per class;
6. LKG, retired leases, candidate, conversion copies, scratch, command/owner metadata, lease metadata and critical/failsafe reserve;
7. maximum outstanding lease count/bytes and one-candidate concurrency proof;
8. aggregate maximum charge and reserved critical minimum;
9. measurement method, raw evidence references, repetitions, uncertainty and conservative-margin rationale;
10. instrumentation blind spots, excluded paths and explicit fail-closed conditions;
11. independent review and acceptance record.

Unknown size, overflow, unproven shared backing, unsupported concurrency, profile mismatch or missing evidence means no admission/publication. The profile must not contain guessed values.

### 3.6 Post-ledger conformance

After P7 implementation, rerun the exact frozen workload with ledger instrumentation. Reconcile ledger charges against allocator/process measurements. Any unexplained retained bytes, untracked native allocation, profile overrun or missing allocation class invalidates the profile and blocks publication until a new profile version is measured and reviewed. This is conformance, not a feedback dependency that changes the original profile in place.

## 4. First Runnable Common-Application Demo boundary

A3.12.8 does not redefine W7.10's global acceptance. It clarifies what W4.15 must provide and what must not be accidentally pulled into the first demo.

### 4.1 A2.6 reuse decision

A2.6 is accepted as a bounded in-process CPU software reference with one app window and solid-color rectangle commands. It is reusable for:
- deterministic software previews and tests;
- isolated single-window demonstrations that explicitly state the A2.6 limitations;
- exercising coordinate mapping and LKG behavior inside its accepted scope.

It is not sufficient to claim:
- a fully integrated Mainspace desktop;
- trusted Shell critical/recovery/security surfaces;
- multiple app windows or canonical AppInstanceRef-bound frame publication;
- image/glyph/text rendering, accessibility/input scene coherence or physical display output;
- robust aggregate output memory accounting or short-Gate concurrency behavior.

### 4.2 Minimum Demo presentation contract

W7.10 should select the smallest path that supports the chosen common application set. Before calling it a GUI application demo, it must demonstrate:
- one explicit application instance identity and lifecycle;
- bounded application frame/input admission and stale-frame rejection;
- one supported window/surface with deterministic geometry and ordering;
- trusted system critical/recovery surface precedence or an explicitly headless demo that makes no desktop safety claim;
- bounded output lifetime and memory admission for the selected renderer;
- user input routed to the exact active app instance, with focus/capture invalidation on close/replacement;
- file open/save through the selected filesystem compatibility boundary;
- app close/reopen and recovery from the last durable commit/checkpoint;
- clear supported-app/version/ABI/feature matrix and known limitations.

A CLI-only demonstration may be an earlier application-runtime milestone, but must not be mislabeled as a GUI desktop demo. A GUI Demo must use a reviewed presentation path; it cannot quietly treat A2.6 as if it already supplied the missing Shell and resource guarantees.

### 4.3 Deferred beyond first Demo unless selected workload proves necessary

- multi-window visual stack and full Spatial Desktop;
- complete Shell visual ecosystem beyond the minimum trusted critical/failsafe surface;
- full asset/glyph/shaped-text pipeline;
- complete Accessibility/SemanticTree/InteractionScene composition;
- GPU, DRM/KMS, physical display, real input/audio devices and drivers;
- multi-display, HDR, color-managed physical output;
- VM/guest kernel and hardware boot.

This does not defer prerequisite software research. Hardware/driver/firmware documentation research can occur before Demo under W6.1-R; actual device/driver/kernel/boot integration remains in the post-Demo W8 gates.

## 5. Acceptance criteria for A3.12.8

- One acyclic dependency graph and ordered prerequisite table exist.
- Each cycle has a stated root cause and smallest cut; no duplicate owner/registry/counter is introduced.
- Probe is strictly evidence-only and cannot become a second resource authority.
- Workload includes maximum output, simultaneous LKG/candidate/copy peak, retired leases, command maximum, early rejection, exception cleanup and shutdown.
- Target identity, raw evidence, instrumentation gaps and profile schema are explicit.
- A2.6 reuse and limitations are unambiguous.
- GUI Demo requirements are distinguished from CLI-only milestone and full desktop.
- No Runtime/tests, measurement, host stress, VM/kernel/device/hardware operation occurred.

## 6. Open decisions carried forward

- Exact E0 disposable runner/target identity and authorization.
- Measured allocation values and conservative margins.
- Numeric maximum command count and metadata budget after source/contract review.
- OutputLease API shape and caller ownership semantics.
- Minimum trusted Shell failsafe implementation and its independent resource floor.
- First Demo's exact application list and whether its GUI surface requires image/glyph/text support.
- Whether first Demo uses the migrated short-Gate compositor or a separately reviewed narrower presentation path.

These remain explicit decisions, not assumed defaults. A3.12.8 does not authorize guessing them.

## 7. Maturity and exclusions

A3.12.8 is ACCEPTED at documentation/design maturity only. It changes no Runtime/test behavior and produces no measured platform profile. A2.6 remains accepted unchanged. Short-Gate implementation remains NOT READY until P0–P7 are completed and separately reviewed. W7.10 remains the first Runnable Common-Application Demo gate; W8 physical hardware/boot remains post-Demo and independently gated.
