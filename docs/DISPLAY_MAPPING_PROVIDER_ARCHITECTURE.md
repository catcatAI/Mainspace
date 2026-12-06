# DisplayMapping Provider Architecture — W4.11-D3C1

**Status:** ACCEPTED — bounded pure in-memory logical mapping owner
**Implementation:** runtime/display_mapping.py
**Tests:** tests/test_display_mapping.py
**Scope authority:** docs/DISPLAY_MAPPING_PROVIDER_SCOPE.md
**Next:** W4.11-D3D0 — Capability Policy owner scope review

## 1. Role

DisplayMappingProvider is the canonical owner of logical display mapping identity, generation, coordinate-space descriptor, logical viewport, safe insets, availability and immutable snapshots.

It reuses DisplayMappingRef and LogicalRect from runtime.spatial_contracts. It does not define duplicate shared identities and does not modify spatial/1.

## 2. Owner boundaries

- DisplayMappingProvider owns logical mapping descriptors/snapshots, per-display mapping generation, provider owner generation/revision, trusted DisplayCapabilitySource identity and bounded request receipts/cursors.
- WindowManager owns windows and window geometry. It consumes DisplayMappingRef snapshots and independently rejects stale mapping references. Provider updates never rewrite WindowManager geometry.
- Shell/layout owners own component anchors, responsive layout and composition transactions.
- InputRouter/FocusPolicy own input capture and keyboard focus.
- DisplayBroker/PresentationSupervisor own surfaces, frames, timing and presentation/LKG state.
- Physical display devices, monitor enumeration, EDID, DPI, mode setting, GPU/DRM and hotplug are outside this owner.

The legacy DisplayBroker and X11/XWD bridge are not DisplayMapping providers or trusted mapping sources.

## 3. Immutable value model

- DisplaySafeInsets stores finite, non-negative top/right/bottom/left logical-unit insets.
- DisplayMappingDescriptor stores display ID, logical space ID, logical viewport width/height, rational output scale numerator/denominator, rotation and safe insets. It contains no physical pixel dimensions or device metadata.
- DisplayMappingSnapshot binds exact DisplayMappingRef, provider owner generation/revision, descriptor, availability, viewport/safe-area LogicalRect values and the source owner/generation/revision that supplied it.
- DisplayMappingRequestRef uses display-mapping/1 and binds request/source/target identities and generations, source snapshot revision, monotonic sequence, idempotency key, operation, display ID and canonical payload fingerprint.
- Provider state is immutable; transitions replace it atomically under a process-local RLock.

## 4. Geometry semantics

Viewport is the logical rectangle (0, 0, viewport_width, viewport_height). Safe area is derived from the four insets:
- x = left
- y = top
- width = viewport_width - left - right
- height = viewport_height - top - bottom

Both rectangles use the exact DisplayMappingRef and descriptor logical space ID. Insets must leave positive safe width/height. Scale is a positive rational pair; rotation is one of 0/90/180/270. This owner records mapping metadata; it does not infer DPI or perform physical output transforms.

## 5. Generation and publication

- First publish for a display ID creates mapping generation 1.
- A changed descriptor advances that display generation and provider revision once.
- An identical available descriptor is a duplicate; it consumes a request receipt/cursor but does not advance mapping generation or provider revision.
- Invalidation publishes an unavailable snapshot with a new mapping generation and provider revision. Re-publishing after invalidation advances generation again.
- Repeated invalidation is an idempotent duplicate.
- A display ID retains one bounded catalog slot, including while unavailable. Tombstones are not evicted to admit a new ID; stale generations are never resurrected.
- Provider owner-generation changes advance provider revision and refresh owner-generation/revision metadata in all retained snapshots. They do not guess or rewrite consumer geometry.
- Trusted source-generation changes fence requests from the prior source generation.

## 6. Trusted source and replay fencing

Only the configured OS DisplayCapabilitySource owner/generation may publish or invalidate mappings. The provider does not call PolicyModule and does not accept App or WindowManager authority.

The canonical fingerprint is calculated over operation and exact descriptor payload. Request source snapshot revision must not move backwards within one source generation; request sequence must strictly advance. Exact retained retries return the original receipt. Reuse of an idempotency key with different request identity/fingerprint rejects. Bounded receipt eviction does not remove requester high-water cursors.

The descriptor is caller-supplied software capability data. It is not evidence of a real monitor or display state.

## 7. Bounds

Default limits:
- 16 known display IDs, including unavailable snapshots;
- 256 retained receipts;
- 8 source cursors (one configured trusted source in this implementation);
- 256 UTF-8 bytes per display/space identifier;
- 65,536 maximum numerator or denominator;
- finite positive logical viewport extents no greater than the shared 1,000,000,000 logical geometry bound.

All validation and capacity checks precede publication. The implementation has no background threads, callbacks, filesystem, network, subprocess, host telemetry or display API.

## 8. WindowManager compatibility

WindowManager consumes immutable DisplayMappingRef values and does not import DisplayMappingProvider. It validates exact owner/display/generation membership. A mapping replacement/invalidation makes old geometry stale for composition until WindowManager explicitly re-resolves/moves that geometry. The provider never mutates another owner's state.

One Shell composition transaction must use one mapping generation consistently for render, hit-test and semantic/accessibility bounds; mixed generations reject as a whole under the existing A1 composition contract.

## 9. Evidence boundary

D3C1 is a synchronous in-process Python reference owner and a pure in-memory software model. It has no persistence, IPC, wire serializer, cross-process atomicity, real DisplayCapabilitySource adapter, WindowManager integration, display enumeration, physical output transform, compositor, GPU/DRM, device, kernel, VM/Guest or hardware behavior.
