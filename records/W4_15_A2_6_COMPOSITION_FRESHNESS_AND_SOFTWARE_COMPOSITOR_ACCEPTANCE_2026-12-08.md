# W4.15-A2.6 — Composition Freshness Gate + Single-Window SoftwareCompositor

**Date:** 2026-12-08  
**Status:** ACCEPTED — bounded in-process CPU software-composition reference only  
**Authority:** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md  
**Predecessors:** W4.15-A2.1–A2.5  
**Scope authority:** User explicitly authorized the exact A2.6 Runtime/test allowlists after A2.5 readiness review.

## 1. Acceptance statement

A2.6 implements a shared, non-reentrant FIFO CompositionFreshnessGate across the four input owners and a synchronous, single-window CPU SoftwareCompositor. The compositor holds the Gate from before its first owner snapshot through validation, composition, rasterization and publish/discard. The implementation is accepted only for the in-process software reference boundary defined here.

It does not establish a production desktop compositor, a physical display path, multi-window stacking, complete system-shell composition, cross-process freshness, persistent output recovery, or hardware support.

## 2. Exact implementation allowlist

### Runtime

1. runtime/composition_freshness.py — bounded FIFO Gate, finite waiter capacity/acquisition timeout, cooperative hold deadline, fail-closed BUSY error, owner mutation decorator.
2. runtime/window_manager.py — exact Gate injection; all 15 public state mutators acquire Gate before the existing owner lock; snapshots remain local-lock reads for use while compositor already owns Gate.
3. runtime/shell_composition.py — exact Gate injection; both public mutators serialized before the owner lock.
4. runtime/display_mapping.py — exact Gate injection; all four public mutators serialized before the owner lock.
5. runtime/presentation_supervisor.py — exact Gate injection, local RLock, all state reads/writes protected, per-application reservation tokens, two-phase begin/poll/revalidation, callback and lease-release execution outside Gate and owner lock, late-result retirement, rollback to previous pending frame on failed new preparation.
6. runtime/compositor_domain.py — non-canonical wiring validator requiring four distinct owners with the exact same open Gate.
7. runtime/software_compositor.py — synchronous one-display/one-eligible-window CPU composition, exact mapping/shell/presentation snapshot checks, scene/window/display transform, safe/window/target/command clipping, existing SoftwareRasterizer adapter, one Software Output LKG.
8. runtime/asset_async.py — independent non-reentrant lock for public queue/job/lease/pump state; nested public calls refactored to private already-locked helpers.

### Tests

1. tests/test_composition_freshness.py
2. tests/test_compositor_domain.py
3. tests/test_software_compositor.py
4. tests/test_window_manager_runtime.py
5. tests/test_shell_composition.py
6. tests/test_display_mapping.py
7. tests/test_presentation_supervisor.py
8. tests/test_asset_async.py

No other Runtime or test files were changed for A2.6. No changes to runtime/spatial_integration_harness.py, runtime/rasterizer.py, runtime/display.py, or tests/l5.

## 3. Implemented invariants

### 3.1 CompositionFreshnessGate

- Non-reentrant FIFO acquisition.
- Explicit finite acquisition timeout and waiter cap.
- Cooperative hold-deadline query; the Gate never force-releases a live owner.
- Waiter saturation, timeout or closed Gate raises CompositionFreshnessBusy before a serialized owner mutation.
- Same exact Gate object is injected into WindowManagerService, ShellCompositionCoordinator, DisplayMappingProvider and PresentationSupervisor.
- Global lock order is Gate before owner-local lock.
- Owner snapshot reads use their local lock only; this is intentional because SoftwareCompositor already holds the shared Gate while taking snapshots.

### 3.2 PresentationSupervisor callback and lease lifecycle

- Presentation state is protected by an owner-local RLock; Gate is always acquired before it for mutation.
- begin_frame, poll_frame and release_frame execute outside both Gate and owner lock.
- Per-application reservation tokens prevent stale begin/poll results from restoring or replacing state after newer submission, close, policy change or another callback.
- A poll-in-flight lease is not released by close/policy/new-frame mutation while the callback is using it. Retirement occurs after callback return (or exception).
- Concurrent poll/preparation for the same application is rejected/skipped rather than allowing overlapping lease ownership.
- A failed new begin_frame restores the previous pending submission and prepared lease when its reservation is still current.
- Reentrant callback tests verify the shared Gate is not held during begin/poll/release callbacks.

### 3.3 AssetAsyncCoordinator

- Public state reads, mutation methods and pump are serialized by its own non-reentrant lock.
- Internal nested operations use private already-locked helpers to avoid deadlock.
- Worker callbacks execute under the coordinator lock and must be bounded and must not re-enter the coordinator or call Presentation/owner APIs.

### 3.4 SoftwareCompositor

- Requires a validated CompositorDomain with four distinct owners and the exact same open Gate.
- Captures WindowManager, Shell, DisplayMapping and Presentation snapshots only after Gate acquisition.
- Requires one exact available DisplayMappingSnapshot and exactly one matching ShellDisplayComposition.
- Requires WindowManager owner/generation/revision to match the accepted Shell display source stamp.
- Rejects malformed projection state; zero eligible windows is UNAVAILABLE; more than one eligible window is REJECTED_MULTI_WINDOW. It never chooses a window by tuple order, ID, focus or active-window status.
- Joins the frame by exact application_id string only; this does not prove AppInstanceRef identity (see limitations).
- Requires a healthy RUNNING Presentation state with a retained SceneFrame.
- Requires trusted explicit scene extent (0,0,window_width,window_height); no implicit fit/stretch.
- Accepts only solid-color rectangle DrawCommands. Asset-backed and shaped-text commands reject the whole candidate.
- Converts scene-local → window logical → viewport origin/rational scale → clockwise orthogonal rotation.
- Uses the existing rasterizer's four-corner transformed bounds, floor/ceil pixel bounds and inverse-mapped pixel-center coverage.
- Clips to transformed window bounds, transformed DisplayMapping safe area, output target and command-local clip. Empty clip intersections paint no pixels rather than becoming unbounded.
- Target dimensions are exactly derived from mapping viewport × rational scale and rotation.
- Output remains the existing PixelSurface contract: RGBA8 premultiplied, LINEAR_SRGB, PREMULTIPLIED alpha.
- Gate hold deadline is checked before publication. BUSY, unsupported, stale, invalid or raster failure does not replace the prior Software Output LKG.
- Exactly one current Software Output LKG pointer is retained by this owner.

## 4. Validation evidence

### Exact selected test command

    python3 -m pytest -q tests/test_composition_freshness.py tests/test_compositor_domain.py tests/test_software_compositor.py tests/test_window_manager_runtime.py tests/test_shell_composition.py tests/test_display_mapping.py tests/test_presentation_supervisor.py tests/test_asset_async.py

**Result: 190 passed in 0.62s.**

Coverage includes FIFO/exclusion/non-reentrancy/timeout/waiter capacity/cooperative deadline; exact Gate wiring; all four real-owner single-window pipeline; transform/rotation/safe-area mapping; multi-window rejection and LKG preservation; Presentation begin/poll/close/policy/new-frame reservation behavior; lease not released while poll callback is using it; rollback of prior pending candidate after failed preparation; callbacks/release outside Gate; AssetAsync concurrency serialization; and selected owner regressions.

### Syntax and whitespace

python3 -m py_compile passed for the exact eight Runtime and eight test allowlist files.

git diff --check passed.

No broad pytest, no tests/l5, no VM, no real device, no driver, no hardware, no display backend and no physical display operation.

## 5. Defect / gap / limitation disposition

### Fixed within A2.6

- Presentation callback execution previously had no enforceable cross-owner reservation boundary; added two-phase reservation and callback-outside-lock protocol.
- Close/policy/new-frame could race an in-flight poll and release a lease too early; added in-flight poll ownership and deferred retirement.
- Failed new prepared-frame admission could lose the previous pending candidate; rollback now restores the previous pending submission and prepared lease while the reservation remains current.
- AssetAsyncCoordinator queue/job/lease state lacked independent serialization; added non-reentrant lock and private locked helpers.
- SoftwareCompositor had no actual mapping/raster/LKG path; added bounded CPU path and integration tests.
- Empty clip intersections are handled as empty output coverage, never interpreted as no clipping.

### Confirmed deferred gaps / accepted limits

1. App instance binding: Presentation state is keyed by application_id and SceneFrame carries no AppInstanceRef. The join proves only application_id equality, not exact owner/instance/generation identity.
2. Visual stack order: Shell projection tuple order is identity order, not render order. The first slice rejects multiple eligible windows; no global z-order is inferred.
3. System surfaces: SystemShellSurface/SystemFallbackSurface are not rasterized. If a fallback surface is present and visible, the candidate is rejected rather than publishing an incomplete image.
4. Assets and text: Asset-backed and shaped-text frames are rejected until atomic snapshot-plus-lease capture or bounded compositor-owned copies are designed.
5. Accessibility/input coherence: No same-revision Accessibility/InteractionScene capture is added.
6. Freshness domain: The Gate serializes the four captured target owners only. It does not establish global atomicity with every upstream authority or external source.
7. Execution model: In-process only; no persistence, cross-process recovery, crash recovery, async backend queue, output-buffer completion/fence or multi-display synchronization.
8. Display model: Raster dimensions derive from logical viewport and declared rational scale/rotation. No physical pixel size, DPI, monitor discovery, output encoding, HDR, wide gamut or calibration claim.
9. Hardware/backend: No DRM/KMS, GPU, Wayland/X11, scanout, real-time scheduling, physical display, driver, firmware or device access.
10. Gate deadline: Hold deadline is cooperative and checked by SoftwareCompositor before publication; it is not a preemptive watchdog.
11. AssetAsync callback rule: Worker callbacks run under the coordinator's own lock and must not re-enter that coordinator or Presentation/owner APIs.

### Follow-up classification

- A2.6 accepted limitations: items 1–11 above.
- Next static scope review should decide requirements and allowlist for multi-window ordering, exact AppInstanceRef-to-frame binding, system surface geometry/order and asset-enabled composition. It must not infer or fabricate a z-order or owner identity.
- Physical display/backend work remains in later W4.16/W8 gates.
- No unresolved A2.6 acceptance test failure remains within the authorized bounded slice.

## 6. Repository and safety boundary

- Preserved existing uncommitted work; no reset, checkout, clean, commit, push or history rewrite.
- No hardware/device/driver/kernel/VM operation.
- A2.6 is accepted only as a bounded in-process software reference, not production compositor or hardware readiness.

