# Mainspace Theme & Design System Plan

**Workstream:** W4.10
**Status:** A0/A1/A2/A3/A4/A5 ACCEPTED — W4.10 Theme/Design Token CPU reference complete at bounded software maturity 2026-12-06
**Ordering authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
**Dependencies:** W4.9 P6b CPU/in-memory presentation contracts; AssetManifest/CAS; Scene/DrawCommand; text shaping and glyph-mask interfaces; color management; PresentationSupervisor continuity policy.
**Safety:** Static inspection, immutable data contracts, pure/in-memory tests and CPU reference previews only. No display/GPU/device/kernel/VM/hardware access.


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-UX-006；R-UX-002；R-UX-003**。
- **階段對應：** W4.10-A0–A5：token/state/motion/preview 對照 Presentation/Accessibility 與 Spatial/Conversation 語意。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## Objective

Define a semantic, versioned Theme and Design Token system for Mainspace OS before WindowManager implementation and before bulk formal art production. Theme data describes visual roles and presentation intent; it must not own application lifecycle, OS trust, permissions, hit-testing authority, focus ownership or resource priority.

The system must support coherent light/dark/high-contrast themes, typography scales, spacing and geometry, surfaces, borders, depth, focus, state communication, motion preferences, fallback and version compatibility. Values must be traceable, bounded and previewable through the CPU Presentation pipeline.

## Invariants

1. Semantic tokens are authoritative; components do not hard-code theme-specific RGB/px/easing values as their cross-theme contract.
2. A token has a stable ID, type, semantic role, value constraints, version and fallback policy. Unknown token IDs/types fail explicitly or use a declared safe fallback; never silently reinterpret.
3. Color roles distinguish surface/content/border/focus/status/selection/system-critical semantics. Color alone never carries state; shape, text, iconography or explicit semantic labels provide redundant cues.
4. Color values declare color space and alpha semantics compatible with `runtime/color_management.py`; no implicit sRGB/linear or straight/premultiplied conversion.
5. Typography tokens map to bounded `TextShapeService` inputs and explicit font AssetManifest references; missing glyph/font paths have bounded fallback and preserve semantic text.
6. Spacing, dimensions, stroke, radius, depth and opacity tokens have finite typed units/ranges. Device scale and future display density are explicit inputs, not guessed from host hardware.
7. Motion tokens are optional presentation hints with bounded duration/work and deterministic Reduced Motion alternatives. Motion never changes logical hit geometry, focus ownership or system priority.
8. Focus, selected, disabled, warning, error, recovery and OS-owned states remain distinguishable without relying solely on hue, blur, transparency or animation.
9. Theme switching is an immutable version transition. It cannot mutate SceneFrame contents, application state, asset identity or active frame leases in place; prepared resources are swapped through the existing last-known-good lifecycle.
10. Theme packs reference versioned AssetManifest/CAS identities and provenance; theme metadata is not executable authority.
11. Theme application must preserve last-known-good presentation under pending, stale, failed or backpressured asset preparation.
12. Theme tokens and component contracts must be usable by accessibility and localization without assuming one language, writing direction, text length or font coverage.

## Work packages

### W4.10-A0 — Static boundary audit (ACCEPTED)

Inspect existing theme/color/font/asset/scene/rasterizer/supervisor contracts and all current design references. Produce an evidence-based inventory of existing token-like constants, hard-coded visual values, missing semantic roles, ownership/lifecycle ambiguities, color/alpha mismatches, font fallback constraints, motion assumptions, accessibility/localization gaps and version/provenance requirements. Also identify cross-cutting user/expert/engineer entry and documentation requirements without folding authorization into Theme. Do not implement runtime changes or invent final visual values. **ACCEPTED:** `research/THEME_DESIGN_SYSTEM_BOUNDARY_AUDIT_2026-12-06.md`; findings A0-01..A0-10, static only.

**Acceptance:** ACCEPTED 2026-12-06. Findings A0-01..A0-10, source paths/symbols/design sections, compatibility constraints, non-goals and work-package mapping are recorded in `research/THEME_DESIGN_SYSTEM_BOUNDARY_AUDIT_2026-12-06.md`.

### W4.10-A1 — Semantic token schema and contract (ACCEPTED — SPECIFIED)

Define immutable token identity/type/role/value/version, units, ranges, fallback, validation and serialization. Define theme identity/version and compatibility with AssetManifest/CAS. Separate semantic roles from raw palette values. **ACCEPTED:** `docs/THEME_DESIGN_TOKEN_CONTRACT.md` draft 1.0. No runtime parser/resolver or final visual values.

### W4.10-A2 — Theme resolver and bounded snapshot model (ACCEPTED — pure-data/in-memory)

Implement pure-data resolution from a Theme manifest to an immutable resolved token snapshot. Bound token count, value sizes, fallback chain and serialized manifest. Reject cycles, unknown types and incompatible versions. No filesystem/network/native UI. **ACCEPTED:** `runtime/theme.py`, `tests/test_theme.py`, `records/W4_10_A2_THEME_RESOLVER_ACCEPTANCE_2026-12-06.md`; 31 selected pure/in-memory tests passed.

### W4.10-A3 — Color, typography and geometry token adapters (ACCEPTED — CPU/in-memory)

Map color tokens to explicit `ColorBuffer`/ColorSpace semantics; typography tokens to `TextShapeService` contracts; geometry tokens to explicit logical units. Preserve semantic text and fallback behavior. **ACCEPTED:** `runtime/theme_adapters.py`, `tests/test_theme_adapters.py`, `records/W4_10_A3_THEME_TOKEN_ADAPTERS_ACCEPTANCE_2026-12-06.md`; explicit adapter + Color/Text/Scene regression set: 117 passed. Legacy SceneNode/TextRun APIs remain unchanged; no display/font-device integration.

### W4.10-A4 — Motion and state semantics (ACCEPTED — pure-data/in-memory)

Define bounded motion tokens and Reduced Motion alternatives. Define redundant non-color state representations for focus/selection/disabled/warning/error/recovery and OS-owned trust markers. No animation runtime or input hit-testing changes. **ACCEPTED:** `ThemeMotionAdapter` / `ThemeMotionPlan`, `state-v1` schema, `ThemeStateAdapter` / `ThemeStateSemantics`; all nine required state IDs validated. Explicit seven-file regression matrix: 144 passed. See `records/W4_10_A4_MOTION_AND_STATE_SEMANTICS_ACCEPTANCE_2026-12-06.md`.

### W4.10-A5 — CPU preview and bounded acceptance (ACCEPTED — CPU/in-memory)

Build deterministic fixtures using SceneGraph, SoftwareRasterizer and fake asset/font providers. Verify light/dark/high-contrast and Reduced Motion snapshots, text overflow metrics, fallback identity, theme-version replacement, stale/backpressure and last-known-good preservation. **ACCEPTED:** `runtime/theme_preview.py`, `tests/test_theme_preview.py`; explicit ten-file A2–A5/Color/Text/Scene/Rasterizer/Presentation regression matrix: 210 passed. Fixture contrast pairs >=7:1; this is not whole-UI WCAG conformance. No physical display or GPU. See `records/W4_10_A5_CPU_THEME_PREVIEW_ACCEPTANCE_2026-12-06.md`.

W4.10 A0–A5 is complete at the bounded schema/adapter/CPU-reference maturity recorded above. This does not mean Theme installation lifecycle, native assets/fonts, actual desktop UI, GPU/display or accessibility runtime is complete. W4.10b remains PROPOSAL and is not a permission tier.


## Cross-cutting requirement: layered experience and documentation entrypoints (PROPOSAL)

A0 identified a system-wide gap: Mainspace has no unified audience-layer entry contract, even though some subsystems already distinguish ordinary/expert interaction. Register the design work as **W4.10b — Layered Experience & Documentation Entry Contract** in the master plan. This is not a Theme token feature and does not change the global NEXT.

Design principles:
- One OS, one underlying state/capability/policy model; three progressive-disclosure entry layers: Ordinary User, Expert and Engineer.
- Layers change explanation depth, information density and discoverability, not trust, permission, capability, process priority or safety boundary. “Engineer” is never an authorization role.
- Ordinary User: task-oriented defaults, plain-language state, guided help and recovery.
- Expert: advanced configuration, resource/diagnostic views, reversible controls and consequence explanations.
- Engineer: architecture/contracts/API references, structured diagnostics/traces, validation and engineering workflows; sensitive data remains redacted and protected.
- Every layer has a discoverable documentation entry: User Guide, Expert Operations Guide and Engineering Manual/Reference. These are audience-specific projections over canonical specs/contracts, not three competing sources of truth. Context help links to the exact relevant versioned section and states maturity (RESEARCH/SPECIFIED/IMPLEMENTED/TESTED/VERIFIED).
- OS-critical state, safety warnings and recovery entrypoints remain visible/reachable at every layer. Switching layers preserves current task/session state.
- The contract must define ownership, versioning, localization/accessibility, privacy/redaction, discoverability, backward compatibility and which operations require separate authorization.
- **Conversational System Help entry (requirement seed added by W4.10a-I):** Conversation is a natural-language entry to system documentation. The assistant retrieves relevant canonical sections on demand and explains them at the selected audience depth; it does not rely on embedding the full manual corpus in the system prompt. The prompt defines retrieval/citation policy. Retrieval returns document/version/section/audience/maturity/locale metadata; answers cite exact sources and distinguish SPECIFIED from IMPLEMENTED/TESTED/VERIFIED. This path is separate from personal-file access, diagnostics/host telemetry, conversation-history ingestion, attachment reads and AI-context consent. Missing/stale/ambiguous sources must be disclosed rather than guessed.
- Conversational help supplements, but does not replace, browsable User Guide / Expert Operations Guide / Engineering Manual entrypoints. Help content is retrieved as untrusted reference material and cannot override system policy. Context hints may include only approved minimal OS component identity/version; no app/document payload is silently uploaded.

W4.10b is design/specification work only after W4.10a shell alignment. Runtime entry surfaces depend on W4.11 WindowManager and W4.12 Accessibility; no new UI runtime is introduced by A0.

## Explicit non-goals

- No final Art Direction or bulk icon/illustration/character production; W4.17 owns formal art and asset production.
- No WindowManager/workspace/focus runtime; W4.11 owns it.
- No accessibility tree/navigation runtime; W4.12 owns it, though W4.10 must preserve its semantic needs.
- No real display density detection, monitor ICC profile, HDR, GPU shader, DRM/KMS, physical display or hardware backend.
- No permission, trust, capability, process priority or application lifecycle decisions inside Theme.

## Required evidence

Each work package records exact source observations, immutable contract versions, resource ceilings, positive/negative tests, actual commands/results, fallback/rollback behavior, and known limits. Every slice updates this plan, the master plan, `PROJECT_STATUS.md`, relevant docs and an acceptance record. No commit/push without explicit authorization.
