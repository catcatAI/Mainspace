# W4.15-A3.12.6 — Aggregate Compositor Resource Profile Inventory & Measurement Plan

- **Status:** ACCEPTED — documentation-only source inventory and measurement plan; no measured profile produced; Runtime implementation NOT READY.
- **Date:** 2026-12-08.
- **References read/applied:** R-GOV-001; R-UX-002 Spatial Desktop; R-UX-005 InteractionScene/Input; R-UX-006 Presentation/Accessibility. R-APP-001 not triggered.
- **Scope boundary:** static source/document review only. No Runtime/test edits, tests, py_compile, host memory/allocator observation, benchmark, VM/kernel/device/display/GPU/storage/hardware operations.

## 1. Source evidence

Reviewed:
- runtime/software_compositor.py
- runtime/rasterizer.py
- runtime/scene.py
- runtime/asset_decode.py
- runtime/asset_async.py
- docs/COMPOSITOR_SHORT_GATE_TRANSACTION_CONTRACT.md
- docs/SHELL_CRITICAL_SURFACE_AUTHORITY_CONTRACT.md
- docs/SPATIAL_RESOURCE_AND_CONTINUITY_CONTRACT.md
- docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md

## 2. Findings

Added docs/COMPOSITOR_AGGREGATE_RESOURCE_PROFILE_AND_MEASUREMENT_PLAN.md.

Confirmed:
1. No aggregate CompositorResourceProfile or one compositor lifetime accounting owner exists.
2. A2.6 returns raw SoftwareOutput from both LKG property and compose result; external references can outlive LKG replacement without lease accounting.
3. RasterLimits defaults are per-render: 4096×4096, 4,194,304 pixels, 16 MiB output, 32 MiB conversion working check, 4096 commands and 16,777,216 estimated pixel operations.
4. At maximum output, bytearray and bytes(buffer) coexist at 16 MiB each during conversion. PixelSurface then wraps immutable bytes without another pixel-payload copy.
5. SceneFrame itself has no command-count validation. SoftwareCompositor expands frame.commands into a transformed list before Rasterizer enforces max_commands; a manually constructed oversized SceneFrame can therefore cause oversized intermediate allocation before rejection. This is a confirmed source-level gap.
6. SceneGraph default max_nodes=2048 but constructor allows up to 100,000; its max_asset_bytes default 64 MiB is not a compositor aggregate profile.
7. AssetDecode limits (16 MiB encoded/decoded) and AssetAsync limits (64 MiB encoded/decoded reservations, 4 inflight, 64 leases per asset) are separate owner budgets and are not integrated with current A2.6 SoftwareCompositor. Do not add these values and claim a combined cap.
8. Image/glyph raster command paths can retain backing bytes, but current SoftwareCompositor rejects asset/shaped-text commands; any future integration must add exact backing-store/lease accounting before use.
9. Shell failsafe resources from A3.12.5 are a future allocation class and must share the one aggregate ledger/profile; no second memory pool/ledger.

## 3. Root causes and minimal cuts

- No aggregate owner: create one future CompositorOutputResourceLedger; it owns all output allocations/leases and exact-once release. Do not duplicate counters across Shell/Rasterizer/Presentation.
- Raw output escape: replace owning returns with explicit OutputLease or a strictly non-escaping borrowed view; GC timing is not policy.
- Oversized SceneFrame expansion: enforce command-count admission before transformed list allocation; reuse one agreed bound, not multiple divergent counters.
- Per-render vs aggregate confusion: keep RasterLimits local and require separate immutable measured platform profile.
- Failsafe resource gap: include prevalidated critical resources in same ledger/profile and reserve critical capacity from measured target evidence.

## 4. Profile/measurement plan

The new contract defines a versioned immutable profile with target architecture/OS/interpreter/build/allocator identity, source revisions, workload hashes, allocation classes, conservative peaks/counts, concurrency/lifetime assumptions, critical reserve, lease budget, instrumentation coverage, uncertainty and independent acceptance.

Future measurement requires an isolated disposable software environment or separately approved dedicated target. It combines ledger transition instrumentation, Python allocation tracing and process-level peak memory; tracemalloc alone is insufficient for native allocations/fragmentation. Workloads cover cold/warm state, LKG+candidate overlap, retired leases, maximum raster, failure cleanup, shutdown and failsafe. No measurement occurred in A3.12.6.

## 5. Additional source gap

SceneFrame command cardinality is not self-bounded and compositor materializes transformed commands before Rasterizer rejects >4096. This must be part of the next readiness review and future negative tests; do not silently assume default SceneGraph max_nodes protects arbitrary SceneFrame producers.

## 6. Next step

**Sole next candidate: W4.15-A3.12.7 — Corrected Short-Gate Compositor End-to-End Readiness Static Review (PROPOSED; documentation/source review only; covered by the accepted pre-Demo standing authorization; documentation/source review only).**

Review A3.12.3–A3.12.6 as one corrected design; check exact source gaps, Shell critical authority, OutputLease, early command admission, measured-profile availability and test oracles. Expected outcome may remain NOT READY because no target-specific measured profile or canonical Shell Runtime producer exists. Do not create guessed profile values or authorize implementation if any hard prerequisite remains open.

## 7. Validation

Documentation-only. No tests/py_compile, Runtime/test edits, host measurement, benchmark, VM/kernel/device/display/GPU/storage/hardware operations. No commit/push/reset/rebase/checkout/clean/history rewrite.

