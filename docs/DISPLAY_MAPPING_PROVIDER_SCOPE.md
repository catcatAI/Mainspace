# DisplayMapping Provider — W4.11-D3C0 Scope Review

**Gate:** W4.11-D3C0
**Decision:** ACCEPTED — exact pure-software D3C1 scope
**Implementation:** W4.11-D3C1 (ACCEPTED)
**Next:** W4.11-D3E1 — FocusPolicy pure software owner
**Canonical owner:** OS DisplayMapping Provider
**Hardware/backend:** NOT AUTHORIZED

## 1. Static source findings

Reviewed:
- runtime/spatial_contracts.py: shared DisplayMappingRef(owner_id, display_id, generation) and LogicalRect(space_id, x, y, width, height, mapping).
- runtime/window_manager_model.py: create_state and update_display_snapshot accept immutable DisplayMappingRef tuples; move_window rejects stale/foreign mapping refs; composition eligibility checks that a window geometry references a current mapping.
- runtime/display.py: legacy DisplayBroker owns mutable Surface/frame/focus/composition state and timing. It is not a logical DisplayMapping provider, FocusPolicy or physical display proof.
- runtime/winedisplay.py: legacy X11/XWD bridge uses subprocess and external display tooling. Static inspection only; it is explicitly excluded from D3C1.
- docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md §§4–5, docs/SPATIAL_CANONICAL_OWNER_MATRIX.md, docs/SPATIAL_COMPONENT_CONTRACTS.md and docs/WINDOW_MANAGER_ARCHITECTURE_CONTRACT.md.

No canonical DisplayMapping provider or versioned logical mapping snapshot implementation was found.

## 2. Canonical ownership

The OS DisplayMapping Provider is the sole owner of:
- mapping identity and per-display mapping generation;
- logical coordinate space identity and logical viewport extent;
- logical-to-output scale ratio and orientation metadata;
- safe insets and derived available logical bounds;
- mapping availability/invalidation and immutable mapping snapshots;
- provider owner generation and snapshot revision.

It does NOT own:
- WindowRecord, window geometry or window-to-workspace membership (WindowManager);
- component anchors, layout policy or responsive composition (Shell/layout owners);
- input capture or keyboard focus (InputRouter/FocusPolicy);
- surfaces, frames, frame timing or LKG promotion (DisplayBroker/PresentationSupervisor);
- physical display devices, EDID, DPI, monitor enumeration, mode setting, GPU/DRM or hotplug detection.

DisplayBroker remains a legacy surface/frame broker. It must not be adapted into the DisplayMapping owner. The X11/XWD bridge is not a trusted mapping source and is excluded from the implementation/test path.

## 3. Shared identity and mapping values

Reuse DisplayMappingRef and LogicalRect from runtime.spatial_contracts. Do not define duplicate shared identity classes or modify spatial/1 in D3C1.

D3C1 introduces provider-specific immutable values in runtime/display_mapping.py:
- DisplaySafeInsets: finite, non-negative top/right/bottom/left values in logical units.
- DisplayMappingDescriptor: opaque display ID, logical space ID, logical viewport width/height, rational output scale numerator/denominator, rotation (0/90/180/270), and DisplaySafeInsets.
- DisplayMappingSnapshot: exact DisplayMappingRef, provider owner generation/revision, descriptor, availability state, viewport LogicalRect and safe-area LogicalRect.
- DisplayMappingRequestRef and bounded request receipt/cursor values using display-mapping/1.
- DisplayMappingProviderState, limits and immutable update result.

No physical pixel width/height, DPI, EDID, device path, monitor model or hardware handle belongs in these values. Logical viewport/safe bounds are in logical units (lu); output scale is an explicit rational supplied by the trusted source, not inferred.

## 4. Generation and publication semantics

- DisplayMappingRef is keyed by (provider owner_id, display_id, generation). One live snapshot exists per display_id.
- First publish creates generation 1. Any changed descriptor or invalidation advances that display's generation and the provider revision exactly once.
- Publishing an identical currently available descriptor is an idempotent duplicate and does not advance generation/revision.
- Invalidation publishes an unavailable snapshot with a new generation. Old refs become stale immediately. Re-publication after invalidation advances generation again.
- Each display_id is one stable catalog slot. Replacing or invalidating that display advances its mapping generation; unavailable snapshots remain in the bounded catalog. A stale generation is never resurrected, and identities are not silently evicted to admit a new display_id.
- Every snapshot is immutable and includes owner ID/generation and provider revision. Consumers validate the exact DisplayMappingRef; they do not compare only display_id.
- One published composition frame must use one mapping generation for render bounds, hit bounds and semantic/accessibility bounds. Mixed generations reject as a whole under the A1 Shell composition transaction.
- A WindowManager geometry whose mapping ref is no longer current is not composition-eligible until an explicit geometry re-resolution/move is accepted. Provider update does not rewrite WindowManager geometry or guess a transform for it.

## 5. Trusted input and request fencing

D3C1 accepts only a typed DisplayMappingDescriptor from one configured OS DisplayCapabilitySource owner identity/generation. It does not call PolicyModule and does not accept arbitrary App/WindowManager updates as mapping authority.

The display-mapping/1 request envelope binds request ID, source owner/generation and source snapshot revision, target provider owner/generation, monotonic source sequence, idempotency key and canonical fingerprint. The published snapshot retains the exact source identity/generation/revision used to produce it. Exact retries return the original bounded receipt; idempotency-key reuse with a different request identity/fingerprint rejects. Stale source/target generations and replayed/lower sequences fail closed.

The descriptor is caller-supplied test/software capability data. D3C1 performs no device query and makes no claim that the values describe a real monitor.

## 6. Bounded D3C1 model

Initial software-model limits:
- maximum known display IDs, including unavailable snapshots: 16 (aligned with WindowManager ModelLimits.max_displays);
- maximum retained request receipts: 256;
- maximum trusted source cursors: 8;
- maximum display/space identifiers: 256 UTF-8 bytes;
- logical viewport extent: finite, positive and bounded by the shared logical geometry range;
- scale numerator/denominator: positive bounded integers;
- rotation: exactly 0, 90, 180 or 270 degrees;
- safe insets: finite/non-negative and must leave positive available width and height.

Capacity and descriptor validation happen before publication. No background thread, callback, filesystem, network, subprocess, host telemetry or display API is allowed.

## 7. Exact D3C1 source/test allowlist

Allowed:
- New runtime/display_mapping.py.
- New tests/test_display_mapping.py.
- docs/DISPLAY_MAPPING_PROVIDER_ARCHITECTURE.md, plans/status/acceptance record/index updates.

Read-only dependencies/regression:
- runtime/spatial_contracts.py (DisplayMappingRef and LogicalRect only).
- runtime/window_manager_model.py and runtime/window_manager.py.
- runtime/display.py (static inspection only).
- tests/test_window_manager_model.py and tests/test_window_manager_runtime.py.

Explicitly forbidden:
- edits to runtime/display.py or runtime/winedisplay.py;
- edits to runtime/spatial_contracts.py or WindowManager source/tests;
- X11/XWD invocation, subprocess, monitor enumeration, EDID/DPI, DRM/GPU, display mode setting, hotplug/device probing, compositor, physical pixel capture or hardware;
- Shell composition, InputRouter, FocusPolicy and PresentationSupervisor integration.

Any need to change a frozen shared type or an existing owner requires a new scope review.

## 8. D3C1 acceptance matrix

- One canonical DisplayMapping owner and exact shared DisplayMappingRef identity.
- Immutable mapping descriptor/snapshot and safe-area bounds.
- Logical units remain distinct from physical pixels.
- Rational output scale and rotation are explicit; no inferred DPI.
- Per-display generation and provider revision advance deterministically.
- Identical publish is idempotent; invalidation fences old refs.
- Trusted source identity/generation and target owner generation are validated.
- Request idempotency, fingerprint conflict and sequence replay are tested.
- Safe inset/scale/extent validation and bounded capacity fail before mutation.
- WindowManager can consume immutable mapping refs without importing DisplayMappingProvider implementation.
- Explicit pure in-memory tests only; AST audit excludes device/process/network/filesystem APIs.
- Selected WindowManager regression remains green; no broad pytest discovery or physical display testing.

## 9. Safety and maturity

D3C0 is documentation/static-source review only. D3C1 remains a pure in-memory logical mapping provider. Real display backend, multi-monitor enumeration, mode changes, hotplug, EDID/DPI, compositor, GPU/DRM and hardware work remain separately gated (W4.15 or later).
