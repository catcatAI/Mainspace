# Mainspace Presentation Pipeline Integration Contract

**Workstream:** W4.9 / P6b.6  
**Current status:** P6b.6.0–P6b.6.1 ACCEPTED; NEXT P6b.6.2  
**Implementation:** `runtime/presentation_asset_pipeline.py`

## P6b.6.1 — Asset reference resolution and async color preparation

### Exact asset identity

`AssetRef.version` is an optional field appended after the existing positional prefix for compatibility. New producers (`LoadedAsset.to_ref()`) populate it.

`AssetCatalog.resolve_ref()`:

- With a version, resolves the exact `(asset_id, version)` entry.
- Without a version, resolves by `(asset_id, content_hash)` only if exactly one manifest matches. Multiple versions with the same hash are ambiguous and require an explicit version.
- Rechecks content hash, media type, byte length and every optional width/height/duration/color-space/license/alt-text claim supplied by the reference.
- Fails closed on missing identity, ambiguity or metadata mismatch.

### Frame-scoped preparation

`PresentationAssetPreparer.begin_frame(application_id, SceneFrame)` validates unique node IDs and creates a frame-scoped set of per-node async asset handles. `AssetAsyncCoordinator.submit()` publishes a newer `(application_id, scene_id)` generation only after that request passes admission. For a shared asset job, the new-generation lease is attached before old-generation leases are released, so the shared job cannot be retired underneath the new request.

If every asset request is blocked by coordinator capacity, the frame is `FrameAssetStatus.BACKPRESSURED`: it does not advance scene generation or stale the last admitted frame, and the caller retries `begin_frame()` when capacity is available. If some requests are admitted and others are blocked, the admitted leases establish the new generation while blocked nodes receive explicit capacity fallbacks; the frame remains pending until admitted assets settle. Asset-free frames and permanent all-fallback frames may fence older work after their outcome is known. Duplicate node IDs are rejected before any lease is published.

The caller separately invokes `pump(ResourceBudget)` and `poll_frame()`:

- PENDING remains PENDING and does not imply that a frame is ready to present.
- READY decoded RGBA8 must be unpremultiplied and have an explicit supported source color-space identifier. Unknown identifiers are not guessed.
- READY pixels are converted to `linear-srgb` with `PREMULTIPLIED` linear-light alpha for the renderer working space.
- `PresentationAssetLimits` bounds asset count (default 128 (half of the async coordinator's 256 retained-job slots, leaving room for one active and one replacement frame)) and total prepared RGBA bytes per frame (default 16 MiB). Unknown-dimension manifests reserve the decoder's maximum decoded-byte allowance; actual transformed output is checked again before retention.
- Decode, catalog, color-space or transform failures become explicit fallbacks preserving command bounds, clip, opacity, z-index and available alt text.
- A stale frame returns STALE and must never publish. A BACKPRESSURED frame is also not publishable and must be retried rather than replacing last-known-good.

`PreparedFrameAssets` is immutable. It holds transformed pixels and the exact handles that pin async decoded data. `release_frame()` releases only that frame's leases. `forget_scene()` explicitly releases the bounded scene-generation registry slot after all frame leases are gone.

### Ownership boundary

This preparer does not call `PresentationSupervisor`, submit frames, rasterize images, or release another frame's resources. The host must keep pending frames out of the presented-frame slot and retain the existing last-known-good frame until preparation reaches READY or READY_WITH_FALLBACK. P6b.6.4 owns the supervisor/lease handoff.

## Remaining integration sequence

- P6b.6.2: add explicit color-space/alpha metadata to `PixelSurface`; image blit and linear-light blend migration.
- P6b.6.3: carry semantics/TextRun through SceneGraph and define a bounded glyph-mask provider; fake masks only.
- P6b.6.4: integrate prepared frames with PresentationSupervisor, retaining active-frame leases until replacement and preserving last-known-good on pending/stale/failure.
- P6b.6.5: final bounded integration matrix.

No native codec/font engine, display, GPU, device, kernel, VM or hardware access is included.
