# W4.15-A3.0 — Multi-window / System Surface Composition Static Scope Review

**Date:** 2026-12-08  
**Status:** ACCEPTED — static source/contract review only  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**Predecessor:** W4.15-A2.6 accepted bounded in-process CPU single-window SoftwareCompositor  
**Authorization:** User explicitly authorized W4.15-A3.0 static scope review.

## 1. Decision

A3.0 confirms that Mainspace already contains useful partial contracts for application identity, interaction-surface geometry/order, immutable prepared asset pixels, and semantic accessibility trees. However, these contracts are owned by separate subsystems and do not yet form one canonical, revision-bound visual composition input.

**Decision: broader multi-window/system-surface/asset-text composition is NOT READY for Runtime implementation.** No Runtime/test allowlist is issued by A3.0. The next safe step is a documentation-only cross-domain source-binding contract design, followed by a separate implementation-readiness review. A3.0 authorizes no code changes, tests, physical display, GPU, backend, VM, device, driver or hardware work.

## 2. Source inventory and findings

### 2.1 AppInstanceRef → Presentation frame identity

**Existing evidence**

- `runtime/spatial_contracts.py`: `AppInstanceRef(owner_id, instance_id, generation, application_id, application_version)` is a typed immutable exact instance identity.
- `runtime/spatial_contracts.py`: `WindowProjection` carries the exact `app_instance: AppInstanceRef`.
- `runtime/window_manager_model.py`: `WindowRecord` carries an exact `AppInstanceRef`; WindowManager lifecycle updates validate the exact reference.
- `runtime/app_lifecycle_adapter.py` and `runtime/graph/application_supervisor.py`: lifecycle records/events preserve exact AppInstanceRef and owner generation.
- `runtime/presentation_supervisor.py`: `AppPresentationState`, `FrameSubmission`, `_applications`, `_pending`, `_pending_prepared` and `_active_prepared` are keyed by `application_id: str`.
- `runtime/scene.py`: `SceneFrame` contains only `scene_id`, `generation`, and commands. It carries no AppInstanceRef, app owner, instance ID, app generation, WindowRef, Shell transaction or DisplayMappingRef.
- The App lifecycle contract explicitly permits multiple concurrent instances of one application. Therefore application_id is not a unique running-instance identity.

**Finding**

The A2.6 join from WindowProjection.application_id to PresentationSupervisor's application_id map is not merely missing metadata: it cannot distinguish two live instances of the same application. A stale frame from a previous instance can be indistinguishable at the Presentation key boundary if IDs/scene generations are reused or incorrectly bridged. One eligible window per display does not solve the missing instance binding.

**Required contract before implementation**

Define one immutable presentation source identity that includes the exact AppInstanceRef and a monotonic per-instance frame/source revision. Bind WindowRef only where the frame is genuinely window-scoped; do not assume one app instance always owns exactly one window. Define close/restart/replacement fencing and reject stale owner/instance generations. Do not silently key the new canonical state only by application_id. Any legacy application_id API must be an explicit compatibility adapter with a documented ambiguity restriction.

### 2.2 Multi-window visual stacking

**Existing evidence**

- `runtime/shell_composition.py`: `ShellDisplayComposition.projections` is produced by sorting WindowRecords by `(owner_id, window_id, generation)`. This is stable identity order, not visual order.
- `runtime/scene.py`: `SceneNode.z_index` / `DrawCommand.z_index` orders commands inside one SceneFrame. It does not order separate windows or Shell/system surfaces.
- `runtime/interaction_scene.py`: `InteractionSurfaceDescriptor` carries `SurfaceBand`, `stack_order`, bounds, input regions, clip regions and input disposition. It is bound to a Shell transaction/catalog revision and the exact DisplayMapping; WINDOW descriptors must match exact WindowProjection identity and geometry.
- `docs/INTERACTION_SCENE_OWNER_ARCHITECTURE.md`: InteractionSceneOwner is explicitly an input/hit-test authority and does not render.
- `docs/SHELL_COMPOSITION_TRANSACTION_CONTRACT_SCOPE.md`: the Shell transaction binds surface-catalog and composition-policy revisions, but numeric z-order values and geometry breakpoints remain OPEN; D3F1 uses typed semantic bands/classes only.

**Finding**

InteractionScene's stack order is useful evidence for input hit testing, but it is not currently declared or validated as the visual compositor's authoritative stack order. The catalog producer is a trusted synthetic contract in tests; no production Shell surface-catalog producer is present in Runtime. Reusing the input stack as render order would couple two authorities without a contract and could make visual/input order disagree.

**Required contract before implementation**

Create or identify one canonical Shell-owned surface catalog/ordering authority whose immutable snapshot is consumed by both rendering and interaction projection. It must define total order or explicit ambiguity rejection, semantic bands, per-band stack token, tie behavior, owner/generation/revision, visibility, parent/clip semantics, and how window-local SceneFrame z-index composes with window-level order. InteractionScene may project the same canonical order; it must not become an implicit visual authority merely because it has a stack_order field.

### 2.3 SystemShellSurface / SystemFallbackSurface geometry and content

**Existing evidence**

- `runtime/presentation_supervisor.py`: `SystemShellSurface` contains only `visible`, `message` and `presentation_mode`.
- `SystemFallbackSurface` contains only `application_id`, `message` and `bounds: Rect | None`; bounds are derived from the retained app frame's command union. It has no DisplayMappingRef/space, surface identity/generation, Shell transaction, z-order/band, content frame, clip policy or accessibility target.
- `AppPresentationState` carries a fallback pointer but no separate system-surface owner/catalog reference.
- `InteractionSurfaceDescriptor` can carry Shell-owned bounds, band and stack_order for a SHELL_SURFACE target, but it is an input descriptor, not a render payload. It is not linked by exact identity to PresentationSupervisor's SystemShellSurface/SystemFallbackSurface.
- Shell transaction contract names SystemRail, SystemTray and SystemRecovery as OS-owned surfaces, while geometry breakpoints and numeric ordering remain open.

**Finding**

There is no renderable system surface contract. Interaction descriptors may help supply geometry and interaction policy in a future shared catalog, but they do not provide pixels, text shaping, assets, visual state, or an exact link to the current Presentation fallback/status values. The fallback's current bounds are app-content bounds, not an authoritative system-overlay layout.

**Required contract before implementation**

Define stable OS surface identity, owner/generation/revision, DisplayMapping-bound geometry, clipping, band/order, visibility and failure/recovery policy. Separate system-owned visual content from app SceneFrame content. Bind status/fallback content to a typed immutable system surface frame or render model, and bind its semantic/accessibility and interaction projections to the same surface identity/revision. A missing critical/recovery surface must fail closed; do not publish an incomplete desktop image.

### 2.4 Asset and glyph prepared-resource lifetime

**Existing evidence**

- `runtime/presentation_asset_pipeline.py`: `PreparedFrameAssets` is frozen; handle/assets/fallback maps are copied into MappingProxyType. READY asset pixels are copied into immutable `ColorBuffer.rgba8: bytes`, with explicit color-space and alpha metadata.
- `PresentationAssetPreparer.poll_frame()` resolves handles and converts decoded images into working-space immutable ColorBuffers. `release_frame()` releases coordinator handles and forgets the scene lease scope.
- `runtime/presentation_supervisor.py`: active/pending prepared frames are separate maps from `PresentationSnapshot`; `active_prepared_frame()` and `pending_prepared_frame()` are separate reads. A2.6's shared Gate can prevent Presentation owner mutations during a future combined capture when all writers use that Gate, but there is no named atomic capture/bundle API or compositor consumption reservation.
- `runtime/glyph_masks.py`: `PreparedGlyphMasks` is an immutable tuple of positioned glyph masks with aggregate pixel/byte/work counts; `GlyphMaskService.prepare()` returns masks from an injected provider.
- `runtime/rasterizer.py`: accepts prepared asset and glyph-mask mappings, but does not own their lifecycle or connect them to PresentationSupervisor.
- No Runtime code connects GlyphMaskService output to PresentationSupervisor or a frame-scoped glyph lease owner.

**Finding**

Ready image pixels are immutable owned byte copies, so their raster-read safety is stronger than a raw external decoder buffer; releasing coordinator handles does not mutate the ColorBuffer already held by PreparedFrameAssets. However, the compositor still needs a coherent frame/resource bundle and exact frame identity. Glyph masks have no comparable owner/lease/binding path. The current split accessors do not themselves communicate which frame revision the prepared resources belong to, and a future async backend would need explicit retention through completion.

**Required contract before implementation**

Define a `PreparedPresentationFrame` (or equivalent) binding exact AppInstanceRef, frame/source revision, SceneFrame identity, resource status, prepared asset pixels, prepared glyph masks, mapping/source context and resource provenance. For the synchronous CPU path, specify whether immutable copied bytes are the lifetime boundary and provide one atomic capture method under the shared Gate. For any asynchronous backend, add bounded retain/release or completion-fence ownership so resources outlive use. Define fallback behavior for missing assets/glyphs and never combine resources from different frame generations.

### 2.5 Accessibility and InteractionScene same-revision binding

**Existing evidence**

- `InteractionSceneSnapshot` in `runtime/spatial_contracts.py` binds InteractionScene owner/generation/revision, policy revision, exact ShellCompositionTransactionRef and DisplayMappingRef.
- `InteractionSurfaceCatalogSnapshot` binds exact Shell transaction, surface catalog revision and composition policy revision. Its descriptors validate WindowRef, owner generation/source revision and exact geometry against WindowProjection; Shell descriptors validate Shell owner generation and composition revision.
- `SemanticTreeSnapshot` in `runtime/accessibility_semantic_tree.py` has its own SemanticTreeRef/revision and typed SemanticSourceRef list.
- `SemanticNodeSnapshot` carries semantic source identity, an independent `order_key`, and optional `SemanticBoundsRef(owner_id, bounds_id, generation, mapping_revision)`.
- Semantic tree schema has no explicit Shell transaction, DisplayMappingRef, InteractionScene revision, WindowRef, AppInstanceRef, SceneFrame ID/generation or shared composition bundle identity.
- SceneGraph DrawCommand can carry local `SemanticNode` annotations, but no canonical adapter is present that proves those annotations correspond to the separately owned SemanticTreeSnapshot.
- Accessibility navigation and announcement owners consume semantic tree snapshots independently; they do not subscribe to a compositor-published composition revision.

**Finding**

InteractionScene and Accessibility each have useful immutable revisioned snapshots, but their revisions are independent. InteractionScene is bound to Shell transaction and mapping; SemanticTree is bound to source refs and its own tree revision. There is no same-revision cross-domain composition token and no exact bridge from semantic nodes/bounds to the rendered frame/window instance. Semantic `order_key` is semantic navigation order, not visual stack order.

**Required contract before implementation**

Define a composition bundle or explicit revision vector that binds Shell transaction, DisplayMapping owner/revision, WindowManager source revision, AppInstanceRef/frame revision, InteractionScene revision, SemanticTree revision, system surface catalog revision and resource bundle revision. Specify whether each member must be exact-equal, monotonic-compatible, or may be independently stale with a safe degraded mode. Bind semantic bounds to exact surface/window identity and mapping identity, not mapping revision alone. Privacy/disclosure authority remains independent; a render bundle must not grant broader semantic disclosure.

## 3. Cross-domain dependency model

The broader compositor cannot be implemented safely as a single feature patch. Required order:

1. **Source identity contract:** exact AppInstanceRef/frame revision, window association policy, replacement/close fencing, multiple instances of one application.
2. **Canonical surface catalog/order contract:** Shell-owned visual surfaces, window geometry, semantic bands, authoritative stack order, ties, visibility and clipping; shared projection to InteractionScene without conflating input and render authority.
3. **System surface contract:** stable OS surface identity/content/geometry/order/accessibility/interaction; fallback and OS-critical continuity.
4. **Prepared resource bundle contract:** frame-scoped asset/glyph immutable copies and lifetime; synchronous CPU vs asynchronous backend ownership.
5. **Cross-domain revision bundle:** explicit compatibility rules for Shell, mapping, WM, app/frame, InteractionScene, SemanticTree, system surfaces and resources.
6. **Implementation readiness review:** re-audit all mutation paths, lock order, callback boundaries, resource bounds, failure behavior and exact source/test allowlist.
7. **Only then** consider separately authorized Runtime implementation and selected tests.

Some design work can proceed in parallel after source identity and catalog authority are agreed, but no implementation should assume missing fields or borrow another subsystem's authority.

## 4. A3.0 disposition matrix

| Topic | Existing partial contract | Confirmed gap | A3.0 decision |
|---|---|---|---|
| App/frame identity | AppInstanceRef on WindowRecord/WindowProjection | Presentation keyed by application_id; SceneFrame has no app/instance/window identity | Contract design required |
| Window visual order | Scene z_index within frame; InteractionSurfaceDescriptor stack_order for hit testing | No canonical visual cross-window order or production Shell catalog producer | Contract design required |
| System surfaces | Shell surface names/revision; Presentation status/fallback values; input descriptors with bounds | No renderable stable system surface identity/content/geometry/order bundle | Contract design required |
| Assets | immutable PreparedAsset ColorBuffer bytes; frame asset handles | No unified compositor frame/resource capture API; no async completion retention contract | Contract design required |
| Glyphs | bounded GlyphMaskService and immutable PreparedGlyphMasks; Rasterizer consumer | No frame-scoped owner/binding/lifetime integration | Contract design required |
| Accessibility | independent revisioned SemanticTreeSnapshot | No exact frame/window/mapping/InteractionScene/Shell composition binding | Contract design required |
| InteractionScene | exact Shell transaction + mapping + interaction descriptor stack | Input/hit-test authority only; no visual-order authority declaration | Shared projection design required |

## 5. Scope and validation boundary

- Static source and documentation review only.
- No Runtime or test files changed.
- No tests, py_compile or broad pytest run.
- No tests/l5, VM, process, display server, GPU, DRM/KMS, driver, kernel, physical display or hardware operation.
- Existing A2.6 uncommitted changes were preserved; no reset, checkout, clean, commit, push or history rewrite.
- Documentation whitespace validation is recorded at phase closure.

## 6. Next candidate

**W4.15-A3.1 — Cross-Domain Compositor Source Binding & Canonical Surface Catalog Contract Design (PROPOSED; pending separate authorization).** Documentation-only design. Freeze the identity and revision-vector model, define one Shell-owned visual surface catalog and its distinct InteractionScene projection, define system/recovery surface identity/content/geometry, and specify prepared asset/glyph bundle ownership plus accessibility binding. A3.1 must not edit Runtime/tests or claim the producer exists. After A3.1, conduct a separate A3.2 implementation-readiness static review before proposing any Runtime/test allowlist.

