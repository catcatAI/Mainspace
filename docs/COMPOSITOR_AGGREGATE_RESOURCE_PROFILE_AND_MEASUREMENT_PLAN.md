# W4.15-A3.12.6 — Aggregate Compositor Resource Profile Source Inventory & Measurement Plan

**Status:** ACCEPTED — documentation-only source inventory and measurement plan; no measured platform profile produced; compositor implementation remains NOT READY.  
**Date:** 2026-12-08  
**Scope:** Corrected short-Gate transaction resource inventory, static ceilings, missing bounds, aggregate lifetime model, and future evidence/measurement procedure.  
**Normative parents:** docs/COMPOSITOR_SHORT_GATE_TRANSACTION_CONTRACT.md; docs/SHELL_CRITICAL_SURFACE_AUTHORITY_CONTRACT.md; docs/SPATIAL_RESOURCE_AND_CONTINUITY_CONTRACT.md; docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md.

## 1. Decision and key distinction

The repository has several bounded component-local limits, but **no canonical aggregate CompositorResourceProfile and no enforceable aggregate compositor accounting owner**. Component limits cannot be added together and called a system memory guarantee: they govern different allocations, lifetimes, and sometimes disconnected pipelines.

A3.12.6 therefore produces:
1. an evidence-backed inventory of allocations and aliases;
2. a distinction between source-derived logical ceilings and measured platform-dependent costs;
3. a lifetime/accounting ownership model for the corrected short-Gate transaction;
4. a reproducible measurement protocol and required profile schema;
5. explicit fail-closed behavior until a target-specific measured profile is reviewed.

No cap is guessed, no host memory is observed, and no Runtime/test code is changed.

## 2. Source evidence reviewed

- `runtime/software_compositor.py`: raw SoftwareOutput exposure, local command expansion, render call, LKG replacement, no candidate reservation or aggregate accounting.
- `runtime/rasterizer.py`: RasterLimits, PixelSurface, render bytearray allocation, immutable bytes conversion, command sorting.
- `runtime/scene.py`: SceneFrame is a frozen container without its own command-count validation; SceneGraph configurable max_nodes and asset budget.
- `runtime/asset_decode.py`: DecodeLimits and DecodedImage immutable bytes payload.
- `runtime/asset_async.py`: independent queue/job/lease/encoded/decoded reservation limits.
- `docs/COMPOSITOR_SHORT_GATE_TRANSACTION_CONTRACT.md`: corrected phase-1 reservation, phase-2 compute, phase-3 revalidation/publication, OutputLease requirements.
- `docs/SHELL_CRITICAL_SURFACE_AUTHORITY_CONTRACT.md`: trusted failsafe resource and LKG invalidation requirements.
- `docs/SPATIAL_RESOURCE_AND_CONTINUITY_CONTRACT.md`: global resource admission/degradation order and measured platform floors.
- `docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md`: OS-critical reserve and presentation continuity constraints.

## 3. Static source inventory

### 3.1 Current A2.6 software compositor path

| Resource / allocation | Source evidence | Static fact | Lifetime / accounting gap |
|---|---|---|---|
| Current LKG output | `SoftwareCompositor._last_known_good` | One compositor-owned pointer | `last_known_good` returns raw SoftwareOutput; external references are not tracked |
| Caller output | `SoftwareCompositionResult.output` | Returns the same SoftwareOutput object created for LKG; no second pixel copy at this boundary | Caller may retain it beyond LKG replacement; no lease or byte charge |
| Retired outputs | Raw immutable PixelSurface bytes | Any prior output can remain alive while any caller retains it | Number and bytes of retired outputs are unbounded by compositor |
| Raster working buffer | `SoftwareRasterizer.render()` | `bytearray(width*height*4)` | Per-render limit only; no aggregate admission against LKG/other outputs |
| Immutable pixel payload | `PixelSurface(width,height,bytes(buffer))` | `bytes(buffer)` creates a second full payload while bytearray is still live; PixelSurface validates/wraps bytes without another pixel copy | Both copies coexist at conversion peak; after return, bytearray can retire and immutable bytes remain |
| Raster command input | `SceneFrame.commands` and compositor-local `commands` list | Compositor builds transformed RasterCommand objects before Rasterizer validates max_commands | SceneFrame itself has no command-count guard; a directly constructed oversized frame can allocate an oversized transformed list before rejection |
| Raster command tuple | `tuple(commands)` passed to render | Additional tuple container references command objects | Container/object overhead is Python-build dependent |
| Raster sort scratch | `sorted(enumerate(commands), ...)` | Temporary list of indexed command pairs | Up to raster command limit, but byte cost is not source-derived |
| Geometry/transform scratch | local tuples/lists/Rect/Transform2D | Bounded by command and owner-snapshot cardinality only if upstream inputs are bounded | No explicit aggregate byte budget |
| Owner snapshots | WM, Shell, DisplayMapping, Presentation snapshots | Immutable snapshots captured under Gate in proposed transaction | Their collection sizes/serialized/object costs are not covered by RasterLimits |
| Candidate reservation | Not implemented in A2.6 | A3.12 contract requires one active non-reused token and pre-admitted peak | No reservation/accounting owner in current source |
| OutputLease metadata | Not implemented | Required by A3.12 contract | No bounded lease count, retired-byte ledger or explicit release |
| Shell failsafe content/resources | No producer/path currently exists | A3.12.5 defines future trusted Shell-owned resources | Must be included in future profile; no current allocation evidence |

### 3.2 Exact source-derived RasterLimits

The current `RasterLimits` defaults are:

| Field | Default | What it bounds |
|---|---:|---|
| max_width | 4096 | One render width |
| max_height | 4096 | One render height |
| max_pixels | 4,194,304 | One render pixel count |
| max_bytes | 16,777,216 (16 MiB) | One RGBA8 output payload |
| max_working_bytes | 33,554,432 (32 MiB) | Existing check requires output byte_count × 2 to fit |
| max_commands | 4096 | One rasterizer input tuple |
| max_pixel_operations | 16,777,216 | Estimated work, not memory |

At the maximum admitted output, pixel payload is 16 MiB. During `PixelSurface(..., bytes(buffer))`, the 16 MiB bytearray and 16 MiB immutable bytes coexist: a source-derived 32 MiB pixel-payload conversion peak for one render, before LKG, retired outputs, owner snapshots, command objects, Python allocator overhead or failsafe resources. This is not a total-process or total-compositor memory cap.

The compositor currently only accepts solid-color rectangle DrawCommands and rejects asset/shaped-text commands. This does not make arbitrary frame cardinality safe: it constructs a local transformed command list before the Rasterizer enforces its 4096 command ceiling.

### 3.3 Other component-local limits — not additive aggregate guarantees

| Component | Source-derived limits | Integration status / warning |
|---|---|---|
| SceneGraph | default max_nodes 2048; constructor permits up to 100,000; default max_asset_bytes 64 MiB; max_depth default 128 (configurable to 512) | SceneFrame itself has no count check; SoftwareCompositor must enforce an early input bound before expanding commands |
| AssetDecodeService | encoded 16 MiB; decoded 16 MiB; 4096×4096; 4,194,304 pixels; metadata 64 KiB; one frame | SoftwareCompositor currently rejects assets; separate decoder limits are not a compositor aggregate budget |
| AssetAsyncCoordinator | pending jobs 64; retained jobs 256; inflight 4; leases per asset 64; total encoded reservation 64 MiB; total decoded reservation 64 MiB; step bytes 256 KiB | Separate coordinator/accounting domain; not injected into compositor's current A2.6 path and not evidence of combined process cap |
| RasterImageCommand / RasterGlyphCommand | image command references ColorBuffer; glyph command holds a bytes coverage mask with width×height consistency | Rasterizer accepts these command types, but no global per-frame image/glyph payload sum is evident in RasterLimits; current SoftwareCompositor rejects these command types before rasterizer use |
| Shell failsafe | A3.12.5 requires prevalidated immutable resources and bounded content | No Runtime producer/path; size/count limits must be measured and versioned before use |

Do not sum SceneGraph 64 MiB, AssetAsync 64 MiB and Rasterizer 32 MiB and claim a 160 MiB limit. They are separate limits with different meanings and potentially overlapping or non-overlapping lifetimes. The actual peak depends on whether backing buffers are copied/shared, retained by leases, and live simultaneously.

## 4. Confirmed gaps and required minimal cuts

### G1 — No aggregate allocation owner

Root cause: local components reserve/check their own limits, while no single compositor lifetime owner sees LKG, candidate, caller leases, retired output and future failsafe resources together.

Minimal cut: one CompositorOutputResourceLedger owns allocation records and total charged bytes/counts. Every output allocation has one stable allocation ID, immutable byte charge, one canonical backing owner, and explicit leases. It performs admission before allocation and exact-once retirement. Do not add independent counters to Shell, Rasterizer, Presentation and Compositor.

### G2 — Raw output escape makes lifetime unbounded

Root cause: immutable bytes are safe to read but not bounded in lifetime; the public API returns owning references with no explicit release.

Minimal cut: replace escaping owning SoftwareOutput/PixelSurface returns with explicit OutputLease or a rigorously non-escaping borrowed view. LKG owns one lease; caller receives separately accounted leases; retired bytes remain charged until final exact release. Do not rely on Python GC timing or weak references as the resource policy.

### G3 — Oversized SceneFrame expands before raster cap

Root cause: SceneFrame has no intrinsic command-count validation and SoftwareCompositor expands the entire tuple into a new list before Rasterizer checks max_commands.

Minimal cut: enforce a versioned maximum input command count at the compositor admission boundary before creating transformed commands; reject malformed/oversized input without partial expansion. Reuse a single agreed command limit or explicit lower source-specific bound; do not add several inconsistent counters. Exact chosen bound remains tied to the accepted platform profile/contract and must be covered by negative tests.

### G4 — Per-render ceilings mistaken for aggregate capacity

Root cause: RasterLimits constrains a single render and its pixel conversion, not concurrent/resident outputs or allocator overhead.

Minimal cut: retain RasterLimits as per-render safety checks; add a separate immutable, measured CompositorResourceProfile consumed by the single ledger. The profile expresses aggregate concurrency/lifetime bounds and includes per-allocation ownership and release evidence.

### G5 — Failsafe path is another live allocation class

Root cause: A3.12.5 defines Shell-owned failsafe resources but they do not yet exist or have resource bounds.

Minimal cut: include the prevalidated failsafe model and its resources in the same aggregate profile and ledger, with an explicit reserved critical minimum. Do not create a second failsafe memory pool/ledger that can overcommit the same physical budget. The numeric critical reserve is target-profile evidence, not a guessed constant.

## 5. Required lifetime model

The future short-Gate transaction must account for the simultaneous peak, not just the final output size:

1. Existing current LKG lease.
2. Any older retired output allocations still held by external OutputLeases.
3. One admitted candidate reservation.
4. Raster bytearray and immutable output bytes copy while both coexist.
5. Command/transform/clip metadata and raster ordering scratch.
6. Owner snapshot copies and their bounded metadata allowance.
7. New LKG lease and any caller OutputLease reserved before allocation/publication.
8. Shell critical/failsafe model and prevalidated resource bundle.
9. Any future image/glyph/prepared asset backing that is explicitly integrated into this compositor generation.

For every allocation specify: allocation ID, type, exact size/charge, backing-store identity, canonical owner, sharing proof, creation/admission point, maximum simultaneous count, lease holders, transition to retired, exact release event and shutdown behavior.

A shared immutable backing allocation may be charged once only when shared identity and lifetime are enforceable. Otherwise charge each copy separately. Metadata and allocator overhead cannot be silently treated as zero.

## 6. Profile schema (versioned, immutable)

A future accepted profile must contain:

- profile schema/version and profile ID;
- exact target platform identity: architecture, OS/kernel ABI where relevant, Python implementation/version/build/ABI, allocator configuration, process model and relevant page/allocator behavior;
- compositor/rasterizer/asset/shell contract versions and build/source revision;
- measurement harness version, workload corpus/hash, warm/cold state and run count;
- allocator and ownership boundary inventory, including Python-managed and native allocations;
- per-allocation-class conservative peak charge and maximum simultaneous count;
- current LKG, retired external outputs, candidate, conversion double-buffer, scratch, metadata, leases and Shell failsafe classes;
- concurrency assumptions and proof (one candidate, bounded callers/leases, asset concurrency only if integrated);
- total reserved critical minimum, ordinary candidate budget, maximum charged bytes and lease count;
- observed peak, measurement method, instrumentation coverage, known blind spots and conservative margin rationale;
- pass/fail result, uncertainty interval or confidence method, source artifacts and independent review record.

Profile values are immutable for one compositor lifetime. A different platform/build/allocator/contract version requires a new profile. Missing fields, unknown allocation sizes, overflow, unproven sharing, concurrency beyond profile or profile identity mismatch cause admission failure/OUTPUT_UNAVAILABLE; never fall back to guessed defaults.

## 7. Measurement protocol — future authorized target only

No measurements are performed by A3.12.6. The profile must be measured **before** production ledger implementation without creating a circular dependency.

### 7.1 Pre-implementation measurement-only probe

When an E0 software target and harness are selected under the master plan:

1. Freeze exact source revision, interpreter/build, allocator settings, OS/runtime environment, component limits and workload hashes.
2. Use a disposable isolated software test environment or explicitly approved CI runner; never run stress/peak-memory experiments on the daily host.
3. Build a standalone measurement-only allocation probe that reproduces the exact bounded allocation/lifetime classes and concurrency envelope: current LKG, one candidate, bytearray + immutable copy, command/transform scratch, owner snapshot metadata, retired output references, lease-count envelope and failsafe resources when available.
4. The probe records allocation events and observed process/allocator peaks only. It has no admission policy, canonical resource ledger, leases exposed to applications, ownership authority or runtime publication API. It must not become a second production owner.
5. Collect Python allocation traces plus process-level resident/peak memory. If native allocations exist, include their allocator/provider instrumentation; Python tracemalloc alone is insufficient.
6. Measure cold start, warmed steady state, repeated replacement, maximum permitted output, one candidate concurrent with current LKG, externally retained retired outputs at the proposed lease maximum, exception/stale/backpressure cleanup, shutdown with outstanding leases, and failsafe activation.
7. Measure command metadata at the proposed accepted maximum and reject-before-expand behavior for oversized frames. Include asset/glyph cases only after those paths are explicitly integrated.
8. Run controlled repetitions; preserve raw measurements, harness logs, environment identity, hashes and uncertainty. Derive a conservative bound from observed peaks plus a justified allocator/platform margin; do not invent a percentage.
9. Independently review and freeze the immutable target-specific profile before production ledger implementation.

### 7.2 Post-implementation conformance

After the single production CompositorOutputResourceLedger is implemented against the frozen profile, rerun the same workload with ledger instrumentation and reconcile charged bytes against allocator/process evidence. Explain retained but untracked memory, shared buffers, fragmentation, caches and native allocations. If observed peaks exceed the frozen profile or an allocation class is missing, reject that profile and issue a new version before the compositor may publish.

The measurement probe is evidence-only; it is not a second ledger. The profile is immutable input to the production ledger. This establishes an acyclic direction: probe → measured profile → ledger implementation → conformance evidence.

A profile is not accepted merely because one run fits. It must cover the declared concurrency/lifetime envelope and demonstrate that all failure paths release reservations exactly once.

## 8. Required future acceptance oracles

- Aggregate admission happens before owner snapshot copies, command expansion and raster allocation.
- At most one candidate exists; second compose backpressures before allocation.
- Current LKG and externally leased retired outputs remain charged while live.
- Bytearray and immutable copy are both charged during conversion.
- Oversized SceneFrame is rejected before transformed command list allocation.
- OutputLease count/byte exhaustion rejects before publication; exact final release retires once; double/stale release cannot corrupt ledger.
- Old LKG remains valid during ordinary candidate failure only if current Shell critical authority still matches.
- Newly active critical surface invalidates unsafe LKG; failsafe resources remain within the reserved critical profile.
- Missing/unmeasured profile, unknown size or profile mismatch fails closed.
- Shutdown does not report CLOSED while external leases or reservations remain.
- Six-dimensional dependency graph remains acyclic: one ledger owns accounting; owners expose immutable snapshots; no callback or reverse dependency during allocation/rasterization.

## 9. Maturity and non-goals

A3.12.6 is documentation/source inventory only. No Runtime/test changes, tests, py_compile, host memory/allocator/process measurement, benchmark, VM, kernel, device, display/GPU, physical storage or hardware operation.

It does not create the CompositorResourceProfile values, ledger, OutputLease, Shell visual catalog, failsafe renderer, real-time guarantee or physical display guarantee. A2.6 remains accepted and unchanged.

The next readiness review must verify that every static limit is correctly classified, the SceneFrame early-expansion gap is represented, and a real target-specific measured profile exists. Until that profile is produced and reviewed, short-Gate publication remains unavailable for implementation acceptance.

