# Frame Publication Authority Contract

- Status: W4.15-A3.7 accepted design; not implemented
- Scope: exact AppInstance-bound immutable frame publication and lifecycle revocation.
- Non-goals: Presentation map migration, asset/glyph bundle implementation, Shell visual catalog implementation, multi-surface compositor, Accessibility/Privacy integration, persistence, IPC, GPU/display/hardware.

## 1. Root cause and minimal dependency cut

A3.4's root cause is not merely that SceneFrame lacks an AppInstanceRef field. The missing authority boundary causes downstream consumers to reconstruct identity independently from application_id, scene_id and SceneGraph generation. That reconstruction is ambiguous because application_id is not an instance identity and SceneGraph generation is not a publication revision.

The smallest sufficient authority structure is two domain authorities plus shared infrastructure:

1. GraphApplicationSupervisor owns AppInstanceRef creation, lifecycle state and revocation.
2. FramePublicationAuthority owns per-AppInstance frame publication sequence, immutable frame envelope and content fingerprint.
3. CompositionFreshnessGate is shared serialization infrastructure only; it owns no App or frame state.

## 2. Canonical one-way dependency graph

GraphApplicationSupervisor issues/revokes AppInstanceFrameSource capability.
That neutral capability is consumed by FramePublicationAuthority.
FramePublicationAuthority also consumes immutable SceneFrame and trusted FrameCoordinateSpaceSnapshot.
FramePublicationAuthority emits FramePublicationEnvelope.
Presentation, Asset/Glyph preparation, Shell catalog and compositor consume the envelope.

The arrow from GraphApplicationSupervisor to the capability contract is a dependency on a neutral value type, not on FramePublicationAuthority's implementation. FramePublicationAuthority consumes that capability and never calls GraphApplicationSupervisor. GraphApplicationSupervisor never imports SceneFrame, Presentation, Shell or asset/glyph implementations.

The exact same OwnerMutationGate instance is injected into lifecycle transition owner and frame publication authority. Their code depends only on a neutral OwnerMutationGate protocol (hold and cooperative deadline query), not on the compositor-specific concrete Gate module. The composition root constructs/injects the concrete implementation. The existing CompositionFreshnessGate may satisfy this protocol; if its concrete module cannot remain outside the Graph import direction, move/re-export the implementation through neutral infrastructure rather than creating a second Gate. Both owners acquire the Gate before their own local lock. No two owner-local locks are held simultaneously. The Supervisor's initial STARTING publication, RUNNING activation, STOPPING/FAILED/STOPPED revocation, owner-wide close admission and close_all revocation all participate in this Gate; waits and application factory/dispatcher/close callbacks occur after releasing it. Gate hold covers only lifecycle state/capability transition or final capability validation plus frame revision/envelope commit. Frame canonicalization/fingerprinting, factory/dispatcher/provider callbacks, asset preparation, shaping, rasterization and backend work execute outside it.

## 3. Lifecycle-issued frame-source capability

Introduce a neutral immutable-identity / controlled-revocation contract, conceptually AppInstanceFrameSource:
- exact AppInstanceRef issued by GraphApplicationSupervisor;
- opaque source-capability identity, not supplied by application payload;
- lifecycle state / lifecycle source revision;
- accepting_frames state controlled only by GraphApplicationSupervisor;
- exact owner generation and source provenance.

The capability is delivered only to the trusted host-side frame publication port for that runtime instance. It is not serialized into app-authored SceneFrame, exposed as an app-controlled field, or resolved from application_id. FramePublicationAuthority binds the first accepted publication for an AppInstanceRef to the exact capability object identity; subsequent publications and currentness checks require that same object, not merely an equal AppInstanceRef or copied descriptive fields.

State transitions:

| Lifecycle state | Frame source |
|---|---|
| STARTING | not accepting |
| RUNNING | accepting |
| STOPPING | immediately non-accepting |
| FAILED | revoked / non-accepting |
| STOPPED | revoked / non-accepting |

A replacement runtime receives a new exact AppInstanceRef and a new capability. It never reactivates or inherits the old source. close_all() revokes all accepting frame-source capabilities in the same Gate-protected transition that closes lifecycle admission, before it iterates individual stop/close operations. The capability is an in-process authority handle, not a security sandbox against arbitrary hostile Python code in the same process; the trusted host boundary must prevent app payloads from obtaining it.

A supervisor instance without the shared Gate may continue to serve legacy lifecycle callers, but it cannot issue an accepting canonical frame-source capability. The canonical frame publication path fails closed unless the exact same Gate instance is injected into both authorities.

GraphApplicationSupervisor remains responsible for lifecycle state. The frame authority reads the capability state under the shared Gate; it does not subscribe through a callback that would create a reverse dependency.

## 3.1 Capability reservation versus activation

The capability handle is reserved in INACTIVE state with the STARTING lifecycle record; the exact RUNNING finalization activates it. “Issued” means reserving stable identity, not granting publication authority. Failed/cancelled starts never become ACTIVE. See APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md.

## 4. Frame publication authority

The trusted host passes:
- the exact lifecycle-issued AppInstanceFrameSource capability;
- an immutable SceneFrame value;
- a trusted immutable FrameCoordinateSpaceSnapshot;
- bounded producer provenance.

The app does not supply or override AppInstanceRef, source revision, frame_id, coordinate-space owner identity or lifecycle state.

FramePublicationAuthority uses a two-part operation:
1. Outside the Gate, validate/copy the supported SceneFrame and coordinate-space value into a bounded, deeply immutable canonical candidate and compute its versioned content fingerprint. This work is pure and performs no provider, filesystem, network or owner callback.
2. Acquire the shared Gate.
3. Verify the exact capability is accepting and has not been revoked.
4. Acquire only the FramePublicationAuthority local lock, allocate the next positive uint64 frame_source_revision for the exact AppInstanceRef, create the opaque frame_id and immutable publication receipt/envelope, and publish the envelope/high-water update atomically.
5. Check the cooperative Gate deadline before committing the high-water/publication pair; if exceeded, discard the candidate without consuming a revision.
6. Release the local lock and Gate.

GraphApplicationSupervisor changes capability state only while holding the same Gate and its own lifecycle lock. FramePublicationAuthority reads the capability state under the Gate without acquiring the Supervisor lock. No two owner-local locks are held simultaneously. No external callback, asset lookup, font shaping, glyph rasterization or pixel rasterization runs while the Gate is held.

A failed validation or expired pre-commit operation does not consume a revision. Once the envelope/high-water pair is committed, its revision is never reused, even if a downstream consumer rejects the envelope.

The canonical key remains exactly (AppInstanceRef, frame_source_revision). frame_id is opaque convenience identity. frame_content_revision is not a second counter; A3.3 §12.1 explicitly makes it unnecessary. A content change always creates a new frame_source_revision and fingerprint.

## 5. Immutable frame envelope

Conceptual FramePublicationEnvelope fields:
- exact AppInstanceRef;
- frame_source_revision (positive uint64, strictly increasing per exact ref);
- opaque frame_id;
- immutable SceneFrame snapshot (scene_id and SceneGraph.generation retained as local metadata only);
- versioned SHA-256 content fingerprint;
- exact FrameCoordinateSpaceRef and its owner/generation/revision snapshot;
- explicit finite positive logical extent;
- producer identity/provenance and publication receipt.

The frame envelope does not require a WindowRef. A frame may be windowless; a later PresentationSurfaceBinding may associate it with zero/one/multiple Shell surfaces subject to exact owner contracts. Do not force one AppInstance to one Window.

### 5.1 Deep immutability and canonical fingerprint

A frozen outer dataclass is insufficient if nested values can contain mutable collections. Publication validates and copies:
- commands are a bounded tuple of supported immutable DrawCommand values;
- Rect, AssetRef, SemanticNode, ShapedText, GlyphRun and nested glyph/features/fallback collections conform to their immutable typed contracts;
- no unknown object, mutable list/dict, callback, file handle, provider object or live runtime reference is retained;
- all floating-point fields are finite and canonicalized consistently (including negative zero);
- field order, tuple order, optional values, strings and numeric encoding are defined by a versioned frame-content-v1 canonical encoder.

The SHA-256 fingerprint covers every field that can affect pixels, semantics, resource references or logical extent. It is integrity evidence, not a substitute for exact owner identity or revision. Do not use repr(), object identity, dictionary insertion order or Python's randomized hash().

The encoder has bounded command count, string/semantic payload size and total canonical byte size. Unknown schema versions reject rather than being silently omitted.

## 6. Trusted coordinate-space snapshot

SceneFrame currently has no declared extent. The publication authority must not infer extent from the union of command bounds, screen dimensions, current monitor DPI or whichever WindowProjection happens to match application_id.

The host supplies an immutable FrameCoordinateSpaceSnapshot containing:
- exact opaque coordinate-space ref;
- source owner identity/generation/revision;
- coordinate-space kind/version;
- explicit finite positive logical extent;
- coordinate origin and unit semantics;
- immutable provenance.

The producer of this snapshot is the trusted authority for the coordinate space. A3.5 Shell/Window visual authority may later publish such a snapshot, but FramePublicationAuthority must not call Shell or import its implementation. It only validates and binds the immutable snapshot. If no trusted coordinate-space snapshot exists, publication is rejected; there is no inferred fallback.

A later consumer revalidates that the coordinate-space snapshot is still applicable to its target surface/mapping. A frame bound to an old geometry snapshot remains an immutable historical publication; it does not mutate or silently stretch to new geometry.

## 7. Consumer freshness validation

Lifecycle snapshots/events remain useful for proactive Presentation cleanup, but event propagation alone is not a sufficient final-promotion oracle: a consumer may be behind the lifecycle event cursor.

FramePublicationAuthority therefore exposes a read-only currentness check for an exact envelope. Under the shared Gate, it verifies:
- the envelope's exact source capability remains accepting;
- the envelope's AppInstanceRef and capability identity match;
- the envelope revision is the latest committed frame_source_revision for that source;
- the envelope has not been revoked or superseded.

A final consumer acquires the shared Gate, asks the authority to validate the candidate (the authority briefly acquires/releases only its own local lock), then acquires its own local lock and commits the candidate. It must not hold its local lock while validating. This preserves Gate → one owner-local lock at a time and prevents a lifecycle transition or newer frame publication between validation and commit. The authority never calls the consumer. Old LKG retirement/removal after lifecycle revocation remains the responsibility of the relevant Presentation/Shell policy; this API only prevents stale candidate promotion.

## 8. Revision, lifecycle and retention rules

- frame_source_revision starts at 1 per exact AppInstanceRef, increments strictly and never wraps/reuses.
- It is independent of lifecycle stream revision, SceneGraph generation, WindowManager revision, Shell composition revision and DisplayMapping revision.
- On uint64 exhaustion, reject further publications for that source; require a new AppInstanceRef generation.
- Old AppInstanceRef capability revocation immediately prevents new publications. Consumers must reject pending/late results for revoked refs and retire resources after reader tokens release.
- Frame authority's per-source capability/high-water state is bounded by an explicit platform retention profile, aligned with the lifecycle owner's retained-source capacity. The current lifecycle source retains at most 256 records and backpressures new starts when full; A3.8 must verify whether that existing bound can be reused without a second inconsistent limit. No silent eviction or counter reset is allowed while an identity can still be referenced. Capacity exhaustion produces explicit backpressure; retention/retirement is tied to downstream frame/resource references. No new numeric cap is guessed in A3.7.
- No durable sequence recovery or cross-process identity guarantee is claimed in this slice.

## 9. Compatibility

- application_id is descriptive metadata, never the canonical key.
- Existing SceneFrame(scene_id, generation, commands) remains a local scene compilation value. It is not itself a published frame.
- Existing application_id-indexed PresentationSupervisor remains A2.6 legacy compatibility only. It may resolve only exactly one live AppInstanceRef; zero is unavailable/stale and multiple is ambiguous/rejected.
- The canonical A3.x path accepts only FramePublicationEnvelope and exact AppInstanceRef.
- Do not add AppInstanceRef fields independently to AssetAsync/GlyphMaskService/Rasterizer as separate authorities. Resource consumers bind to the canonical envelope.

## 10. Dependency and lock rules

- GraphApplicationSupervisor depends only on the neutral capability contract and OwnerMutationGate protocol; it does not import the concrete compositor Gate, SceneGraph, Presentation, Shell, asset or glyph implementations.
- FramePublicationAuthority depends on the neutral capability/coordinate-space contracts, OwnerMutationGate protocol and immutable SceneFrame value types; it does not call back into GraphApplicationSupervisor or Shell.
- Presentation, asset/glyph preparation, Shell catalog and compositor consume the envelope; none assigns or repairs frame identity.
- Shared Gate order is Gate → one owner-local lock at a time. No two owner-local locks simultaneously.
- Lifecycle transitions and publication are serialized; callbacks and expensive work occur outside Gate/owner locks and return through exact token/revision revalidation.
- A Gate does not cure a circular owner dependency. The one-way contract graph is the actual cycle cut.

## 11. Minimal implementation sequence and acceptance gates

1. Add neutral frame-source/coordinate-space/publication contract types without importing graph or compositor implementations.
2. Add lifecycle-owned capability mint/activate/revoke to GraphApplicationSupervisor, with the shared Gate around lifecycle transitions and capability state changes.
3. Add FramePublicationAuthority consuming the capability and SceneFrame, assigning per-instance revisions and canonical fingerprints.
4. Add host-side adapter that obtains the capability from the trusted lifecycle owner and passes a trusted coordinate-space snapshot. Do not expose the capability to app payload.
5. Keep Presentation, AssetAsync, GlyphMaskService and compositor unchanged in this slice. Their later migration consumes the canonical envelope.
6. Test two simultaneous instances with the same application_id and same scene_id/generation; independent revisions, capability identity, STOPPING race, failed/late publication, owner-generation replacement, malformed mutable frame, extent mismatch, fingerprint determinism, revision exhaustion and bounded backpressure.
7. Static review all six dependency dimensions and verify no reverse import/call/lifecycle callback has appeared.

A3.7 is design-only. Runtime/test allowlist and implementation authorization require a separate A3.8 readiness review.

## 12. Independent dependency lanes — no artificial cycle

- The Shell visual catalog/system-surface lane (A3.5 findings) remains independently unresolved. It will later produce trusted coordinate-space/surface snapshots and consume FramePublicationEnvelope. It is not a prerequisite for implementing the frame identity authority against a neutral coordinate-space contract.
- The asset/glyph lane (A3.6 findings) consumes FramePublicationEnvelope and adds exact resource bundle identity/leases. It does not own frame revisions.
- Accessibility/InteractionScene/Privacy and CompositionBundle consume exact frame/catalog identities later.
- These lanes converge at CompositionBundle integration; they do not call one another to manufacture each other's identities. Do not serialize independent work solely because the final consumer is shared.

## 13. Explicit non-goals

No PresentationSupervisor state-map migration, asset/glyph reservations, Shell visual catalog/system surface implementation, Accessibility/InteractionScene/Privacy integration, CompositionBundle runtime, rasterizer/compositor changes, display backend, GPU/DRM/KMS, physical display, driver, firmware, kernel, VM, IPC, persistence or crash recovery.
