# W4.15-A2.1 — Source-backed Compositor Contract Reconciliation

**Date:** 2026-12-08  
**Result:** DOCUMENTATION REVISION COMPLETE — READY FOR A NEW STATIC READINESS REVIEW, NOT IMPLEMENTATION  
**Authorization:** documentation-only; no Runtime/test implementation  
**Global order authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`

## 1. Files changed

- `docs/COMPOSITOR_INTEGRATION_CONTRACT.md` — revised A1 broad design into a source-reconciled single-display synchronous CPU software-output first slice, with explicit deferred integration gates.
- `records/W4_15_A2_1_COMPOSITOR_CONTRACT_RECONCILIATION_2026-12-08.md` — this evidence and decision record.
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` — updated W4.15 status and sole NEXT.
- `PROJECT_STATUS.md` — updated current status snapshot.
- `records/README.md` — indexed this record.

No Runtime, test, research or hardware files were modified. No tests, py_compile, display server, subprocess, VM, GPU, DRM/KMS, driver or physical device operations were performed. No commit/push/history operation was performed.

## 2. Source-backed decisions

### 2.1 Projection and application frame join

`WindowProjection` includes `AppInstanceRef` and logical geometry. `AppPresentationState` is keyed only by `application_id`; `SceneFrame` contains only scene ID, scene generation and commands. Therefore application-ID equality is the only join currently supported by these owners, and it does not prove exact App instance owner/instance/generation binding. The revised contract makes that limitation explicit, rejects duplicate eligible projections with the same application ID in one display transaction, and defers exact instance binding to a future trusted lifecycle/presentation contract.

### 2.2 System surfaces

`SystemShellSurface` has visibility/message/presentation mode; `SystemFallbackSurface` has application ID/message/optional bounds. Neither is a pixel-ready SceneFrame or a complete trusted system surface catalog. The first slice therefore excludes system/recovery pixel layers and rejects a transaction when an OS-critical/recovery overlay is required. It invents no geometry, z-band or priority.

### 2.3 Assets and glyphs

`PresentationSnapshot` and `active_prepared_frame()` are separate reads. `present_pending()` promotes semantic state and changes prepared lease ownership. The first slice therefore rejects asset-backed and shaped-text commands and does not borrow prepared leases. A later slice must introduce atomic snapshot-plus-lease capture or a documented bounded copy/lease protocol.

### 2.4 Mapping transform

`DisplayMappingDescriptor` supplies logical viewport extent, rational scale numerator/denominator, rotation restricted to 0/90/180/270 and safe insets. `DisplayMappingSnapshot` supplies exact viewport and safe-area rectangles bound to its mapping ref. It does not supply raster pixel dimensions. The revised contract defines caller-supplied dimensions as software dimensions, requires exact ceil-scaled viewport dimensions with width/height swapped for quarter-turn rotation, defines clockwise point transforms, four-corner rectangle conversion, floor-min/ceil-max edge rounding and clipping to the transformed safe-area rectangle. It explicitly states the transform is not currently applied by `render_scene()` and needs its own tested adapter.

### 2.5 Color and publication

The first slice publishes only the existing `PixelSurface` working contract: RGBA8 premultiplied, linear-sRGB, premultiplied alpha. It claims no display-encoded sRGB, transfer function, HDR or wide-gamut output. Transaction flow is synchronous CAPTURE/BIND/ADMIT/COMPOSE/RASTERIZE/VALIDATE/RECHECK/PUBLISH; one active Software Output LKG is preserved on failure. No backend submission/completion/fence or physical presentation is implied.

### 2.6 Bounds

The contract reuses the existing Shell per-display projection cap (64) and the actual configured RasterLimits. Defaults recorded from source are max width/height 4096, 4 Mi pixels, 16 MiB output bytes, 32 MiB working bytes, 4096 commands and 16 Mi pixel operations. No asynchronous queue, output pool, new receipt history or ungrounded numeric capacity is introduced.

## 3. Deliberately deferred gates

- Exact AppInstanceRef-to-active-frame identity.
- System shell/recovery pixel layers and trusted geometry/order catalog.
- Asset/glyph lease-safe capture.
- Display output color conversion.
- Accessibility/InteractionScene same-revision binding.
- Backend submit/completion/fence/device-loss lifecycle.
- Multi-display synchronization and persistence/crash recovery.

These are not silently treated as completed or as defects in the existing bounded owners.

## 4. Next decision

**W4.15-A2.2 — compositor first-slice implementation-readiness static review** is proposed as the sole next step, pending authorization. It must verify:

1. The specified rotation/scale/edge-rounding algorithm against existing Rasterizer geometry and clipping behavior.
2. Whether Shell projection tuple order is guaranteed as render order by the Shell owner contract; if not, obtain/define an explicit ordering guarantee rather than infer it.
3. Whether exact owner snapshot recheck and atomic Software Output LKG publication can be implemented without lock inversion or owner calls under the publication lock.
4. Whether the solid-rectangle-only content restriction and AppInstance identity non-claim are acceptable for a useful first implementation slice.
5. Exact Runtime and test allowlist, selected test files, acceptance criteria and non-goals.

A2.2 is static review only. No Runtime/test allowlist is authorized by A2.1. Implementation requires a subsequent explicit authorization after A2.2.

## 5. Phase closure classification

- **Confirmed defects:** none newly established in existing bounded owners.
- **Resolved contract ambiguities:** first-slice scope, layer order proposal, system-surface exclusion, asset/glyph exclusion, mapping math, software target dimensions, working-color-only output and synchronous LKG publication boundary.
- **Confirmed limitations carried forward:** AppInstanceRef-to-frame identity is not provable from current fields; `render_scene()` does not apply DisplayMapping transforms; prepared asset snapshot/lease capture is not atomic; system surfaces are not pixel-ready.
- **Unverified assumptions:** Shell tuple order is render order; transform algorithm can be adapted without changing Rasterizer semantics; owner recheck/publication can be made race-safe with current APIs.
- **Accepted limitations:** no backend/physical display, no system/recovery pixel layer, no asset/glyph content, no output encoding conversion, no accessibility same-revision claim, no multi-display or crash recovery.

No implementation, tests, hardware, commit, push or history operation was performed.
