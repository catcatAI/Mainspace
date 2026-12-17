# W4.10-A0 Theme / Design System Static Boundary Audit

**Date:** 2026-12-06  
**Work package:** W4.10-A0-THEME-DESIGN-SYSTEM-STATIC-BOUNDARY-AUDIT  
**Status:** ACCEPTED — static source/document audit only  
**Scope:** Existing source contracts, design documents, ownership/lifecycle and documentation entry requirements. No runtime implementation or visual-value selection.

## 1. Audit method and limits

Inspected the current working-tree versions of:

- `runtime/color_management.py`
- `runtime/text_shaping.py`
- `runtime/scene.py`
- `runtime/rasterizer.py`
- `runtime/assets.py`
- `runtime/presentation_asset_pipeline.py`
- `runtime/presentation_supervisor.py` (existing P6b lifecycle boundary, reviewed through its documented contract and P6b.6.5 acceptance record)
- `docs/COLOR_MANAGEMENT_CONTRACT.md`
- `docs/TEXT_SHAPING_CONTRACT.md`
- `docs/ASYNC_ASSET_LIFECYCLE_CONTRACT.md`
- `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md`
- `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md`
- `docs/PROJECT_DOCUMENTATION_GOVERNANCE.md`
- `plans/MAINSPACE_SPATIAL_DESKTOP_PLAN.md`
- `plans/MAINSPACE_PRESENTATION_ART_PIPELINE_PLAN.md`

This is a static boundary audit, not a full repository-wide visual-constant census. It does not measure actual rendering, accessibility conformance, localization quality, native font behavior, memory usage, concurrency, GPU/display behavior or hardware safety. Findings below distinguish observed implementation from inference and missing contracts.

## 2. Findings

### A0-01 — No Theme/Design Token runtime or schema currently exists

- **Classification:** OBSERVED / GAP
- **Evidence:** The inspected runtime modules define ColorBuffer/ColorSpace, TextRun/FontFaceRef, SceneNode/DrawCommand and AssetManifest, but no Theme manifest, DesignToken identity/schema, resolver, immutable resolved-theme snapshot or theme-version transition service is present in the inspected paths.
- **Implication:** Existing visual inputs are low-level primitives, not a complete semantic design system. Do not claim themes, token inheritance, theme switching or token compatibility are implemented.
- **Follow-up:** W4.10-A1 token schema; A2 resolver/snapshot; A3 adapters; A5 CPU preview.

### A0-02 — Color and alpha semantics are explicit at the color boundary, but not yet semantic token roles

- **Classification:** OBSERVED / GAP
- **Evidence:** `runtime/color_management.py::ColorSpaceId`, `AlphaMode`, `ColorBuffer`, `ColorTransformService`; `docs/COLOR_MANAGEMENT_CONTRACT.md` specifies sRGB, linear-sRGB, Display-P3, linear-Display-P3 and straight versus linear-light premultiplied alpha. `runtime/rasterizer.py::RasterImageCommand.__post_init__` requires linear-sRGB premultiplied image pixels. `runtime/scene.py::SceneNode.fill_color` and `text_color` remain raw RGBA byte tuples.
- **Implication:** The pipeline has a defined working-space contract, but no semantic mapping for surface/content/border/focus/status/selection/system-critical roles. Raw scene colors are not a cross-theme contract. Do not silently interpret them as a Theme role or display-ready color.
- **Follow-up:** W4.10-A1 role taxonomy and typed values; A3 color adapter; A5 golden/compatibility fixtures. Keep output/display color transform explicitly outside the current CPU working-surface claim.

### A0-03 — Typography has bounded shaping and provenance, but visual scale is still supplied as raw pixel values

- **Classification:** OBSERVED / GAP
- **Evidence:** `runtime/text_shaping.py::FontFaceRef` binds font identity to `AssetManifest`; `TextRun` carries `font_size_px`, `letter_spacing_px`, optional `line_height_px`, language, script, direction, features and fallback fonts. `TextShapeLimits` bounds font size to 512 px, letter spacing magnitude to 256 px, line height to 1,024 px, and fallback count to 8 by default. `runtime/scene.py::SceneNode.text_font_size_px` defaults to 16.0; `DrawCommand.text_font_size_px` also defaults to 16.0. `docs/TEXT_SHAPING_CONTRACT.md` preserves logical source text and does not fabricate fallback glyphs.
- **Implication:** Shaping inputs are bounded and locale/script/direction aware, but no semantic roles such as body, label, heading, caption, code or system-status typography are defined. The 16 px default is an implementation default, not a chosen Mainspace design scale.
- **Follow-up:** W4.10-A1 typography token roles/units; A3 TextShapeService adapter; A5 multilingual and overflow fixtures. Preserve logical text and explicit font AssetManifest identity.

### A0-04 — Scene and raster contracts expose visual values directly; semantic-to-style ownership is missing

- **Classification:** OBSERVED / GAP
- **Evidence:** `runtime/scene.py::SceneNode` and `DrawCommand` expose `opacity`, `fill_color`, `text_color`, `text_font_size_px` and `text_line_height_px`. `runtime/rasterizer.py::RasterCommand`, `RasterImageCommand` and `RasterGlyphCommand` accept concrete colors/opacity; `PixelSurface` is a quantized linear-sRGB premultiplied RGBA8 CPU working surface (per P6b.6.2 contract).
- **Implication:** Scene content and style are conceptually separated in `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md`, but current data objects still carry concrete visual values. A later adapter must preserve constructor/API compatibility while ensuring theme-specific RGB/px values are not the long-term cross-theme component contract.
- **Follow-up:** W4.10-A1 define token references and explicit literal/legacy compatibility; A3 adapters. Do not change SceneFrame or active prepared frame leases in place.

### A0-05 — Asset provenance/version/localization metadata exists; theme-pack semantics do not

- **Classification:** OBSERVED / GAP
- **Evidence:** `runtime/assets.py::AssetManifest` includes asset ID/version/content hash, media type, byte length, license provenance, optional dimensions/duration/color space/locale/variant, alt text and bounded metadata. `to_bytes()`/`from_bytes()` enforce schema version 1 and canonical bounded serialization. `to_graph_node()` creates descriptive ART_ASSET metadata. `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md` identifies THEME/DESIGN_TOKEN nodes and typed relations as proposed graph vocabulary.
- **Implication:** Asset identity, licensing and some localization metadata are represented, but there is no Theme pack manifest, token-to-asset reference contract, theme-level provenance graph, fallback locale policy or compatibility declaration.
- **Follow-up:** W4.10-A1/A2 theme identity/version and asset references; W4.17 formal asset pipeline/localization. Metadata remains descriptive, not executable authority.

### A0-06 — Last-known-good resource lifecycle exists for prepared presentation frames; Theme transition is not integrated

- **Classification:** OBSERVED / GAP
- **Evidence:** `runtime/presentation_asset_pipeline.py::PreparedFrameAssets` is immutable and retains handles/assets/fallbacks; `PresentationSupervisor` manages candidate promotion and active frame resources. `records/PRESENTATION_P6B_6_5_BOUNDED_INTEGRATION_ACCEPTANCE_2026-12-06.md` records bounded frame-generation, coalescing, rollback and lease handoff acceptance.
- **Implication:** The required lifecycle primitive is available as a reference, but no theme snapshot/resource preparation or atomic theme-version swap is implemented. P6b counters are coordinator accounting, not RSS/native allocator evidence; the integration is CPU/in-memory only.
- **Follow-up:** W4.10-A2/A5 model immutable theme snapshots and LKG replacement using fake providers. No claim of concurrent/native/GPU/display continuity.

### A0-07 — Motion and state semantics are design requirements, not implemented Theme contracts

- **Classification:** OBSERVED / GAP
- **Evidence:** `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md` and `plans/MAINSPACE_PRESENTATION_ART_PIPELINE_PLAN.md` require reduced-motion alternatives, stable hit geometry, focus/opacity separation, and explicit hover/focus/open/closed states. No motion token schema or bounded motion resolver was found in the inspected runtime modules.
- **Implication:** Motion duration/easing must not become implicit component constants or alter hit geometry, focus ownership, system priority or lifecycle. State must not rely on hue, blur, opacity or animation alone.
- **Follow-up:** W4.10-A4; formal art/motion direction remains W4.17. No animation runtime in W4.10.

### A0-08 — Accessibility/localization foundations are partial and must not be mistaken for full support

- **Classification:** OBSERVED / INFERRED / GAP
- **Evidence:** `runtime/presentation.py::SemanticNode` and `AssetManifest.alt_text` provide semantic/alternative-text fields; `TextRun` supports language/script/direction and explicit font fallback. Spatial Desktop design requires keyboard, touch and assistive-technology equivalents, high contrast, reduced transparency and reduced motion. W4.12 accessibility tree/navigation is not implemented.
- **Implication:** Existing fields are useful foundations, but they do not prove complete semantic navigation, screen-reader support, translated strings, locale negotiation, bidirectional layout, font coverage or contrast conformance.
- **Follow-up:** W4.10-A4 preserve semantic states and locale/direction needs; W4.12 owns accessibility runtime; W4.17 owns formal localization/asset pipeline. Test multiple scripts/directions in CPU fixtures when adapters exist.

### A0-09 — Presentation design already separates content/style/asset/backend conceptually, but component-facing token ownership remains open

- **Classification:** OBSERVED / INFERRED
- **Evidence:** `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md` §2 and §3 defines Theme & Design System as the owner of color/type/spacing/radius/depth/motion/sound vocabulary and states “content and style separation”; Scene, Asset, Renderer and Theme have separate conceptual responsibilities. Existing SceneNode still accepts raw visual values (A0-04).
- **Implication:** The architecture direction is established, but the exact API between semantic components, resolved token snapshots and renderer inputs is not frozen.
- **Follow-up:** W4.10-A1/A3 freeze the contract; keep Theme free of WindowManager focus authority, app lifecycle, capability, trust and resource priority.

### A0-10 — Layered user/expert/engineer entrypoints and matching documentation are a cross-cutting requirement, not a Theme feature

- **Classification:** OBSERVED / PROPOSAL / GAP
- **Evidence:** `docs/PROJECT_DOCUMENTATION_GOVERNANCE.md` defines document authority and README discipline but not audience-specific entry paths. `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md` defines SystemRail, ContextDock, Start and stable recovery entrypoints, but no audience-layer model. `docs/MAINSPACE_STORAGE_FABRIC_ARCHITECTURE.md` already mentions ordinary/expert interfaces, demonstrating a local precedent rather than a system-wide contract.
- **Proposal:** One coherent OS and one underlying capability/policy model, with progressive-disclosure entry layers:
  - **Ordinary user:** task-oriented, safe defaults, plain-language status, guided recovery and task-based help.
  - **Expert:** advanced settings, resource/diagnostic views, explicit reversible controls and explanation of consequences.
  - **Engineer:** architecture/contracts/API references, structured diagnostics, traces, validation tools and engineering workflows.
- **Hard boundary:** An entry layer changes information density and discoverability, not authority. “Engineer” is not a capability, privilege, trust level or bypass. Every operation still goes through normal capability/policy checks; sensitive diagnostics are redacted and privileged operations require independent authorization. No layer may hide OS-critical status or recovery paths. Users can move between layers without losing task/session state.
- **Documentation proposal:** Each layer has a matching entry in the OS help/documentation surface and a curated guide: User Guide, Expert Operations Guide, Engineering Manual/Reference. All guides link to canonical architecture/contracts/API and versioned procedures; context-sensitive help opens the relevant section. A single canonical fact must not be copied into three competing manuals. Maintain audience-specific explanations/projections over shared authoritative sources, with version and maturity labels.
- **Follow-up:** Add W4.10b Layered Experience & Documentation Entry Contract (design/specification only after W4.10a alignment; runtime entrypoints later depend on shell/accessibility). Update documentation governance. This is not part of Theme token schema or authorization implementation.

## 3. Cross-cutting compatibility and ownership constraints

1. Existing SceneNode/DrawCommand/TextRun callers may rely on positional construction and explicit raw values. Theme adapters must be additive or versioned; do not silently reinterpret existing RGBA/px fields.
2. Theme identity/version and token snapshot must be immutable. Active SceneFrame, application state, AssetManifest identity and active resource leases remain immutable.
3. Theme packs and documentation metadata are descriptive data, never executable authority.
4. Theme must not own focus, hit testing, input routing, capability, trust, application lifecycle, OS priority or resource arbitration.
5. Theme fallback cannot replace or clear the active last-known-good presentation while assets/fonts are pending, stale, failed or backpressured.
6. No real display density, monitor profile, ICC/HDR, GPU, DRM/KMS, physical device, kernel, VM or hardware work in this audit.
7. No final palette, typography scale, spacing, radius, depth, easing or animation duration is selected by this audit.
8. No accessibility-tree runtime, WindowManager, full shell, native font engine or bulk art production is implemented here.

## 4. Work-package mapping

| Finding | Follow-up |
|---|---|
| A0-01 Theme schema absent | W4.10-A1, A2 |
| A0-02 Semantic color roles absent | W4.10-A1, A3, A5 |
| A0-03 Semantic typography scale absent | W4.10-A1, A3, A5 |
| A0-04 Scene raw visual inputs | W4.10-A1, A3 |
| A0-05 Theme pack/provenance contract absent | W4.10-A1, A2; W4.17 |
| A0-06 Theme LKG transition absent | W4.10-A2, A5 |
| A0-07 Motion/state token contract absent | W4.10-A4; W4.17 |
| A0-08 Accessibility/localization incomplete | W4.10-A4; W4.12; W4.17 |
| A0-09 Component/resolver/renderer API open | W4.10-A1, A3 |
| A0-10 Audience-layer entry/documentation absent | W4.10b proposal; W4.10a/W4.11/W4.12 alignment |

## 5. Acceptance

- [x] Findings cite exact source paths, symbols or design sections.
- [x] Findings classify OBSERVED / INFERRED / GAP / PROPOSAL.
- [x] Compatibility constraints and explicit non-goals are recorded.
- [x] Each finding maps to a later work package.
- [x] No runtime/theme values or device integration were introduced.
- [x] Master plan, Theme plan and project status synchronized.

**Conclusion:** W4.10-A0 is ACCEPTED as a static boundary audit only. W4.10-A1 is the next Theme work package under the W4.10 stream; the global NEXT remains W4.10-A0 until the master plan is updated by this acceptance. The audience-layer/documentation proposal is registered as W4.10b and does not replace or reorder the single global NEXT.
