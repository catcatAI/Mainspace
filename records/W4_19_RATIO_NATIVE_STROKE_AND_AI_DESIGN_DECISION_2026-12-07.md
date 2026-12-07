# W4.19 — Ratio-native StrokeObject and AI visual verification design decision

**Date:** 2026-12-07  
**Plan version:** 0.3  
**Status:** DESIGN DECISION / NOT IMPLEMENTED  
**Scope:** Architecture and plan refinement only; no runtime implementation.

## Decision

Mainspace's drawing document is a ratio-native, revisioned object graph. Every editable stroke is a first-class `StrokeObject`, not irreversible pixels. It carries stable identity/revision, proportional path geometry, optional input provenance, brush/style references, layer/group membership, z-order and a non-destructive modifier stack.

Modifiers such as diffusion, softness, edge hardness and sharpness are typed operators with explicit scope (stroke/selection/group/layer/artboard/output), stage, units/basis, ordering, boundary behavior, version and resource limits. A similarly named effect at brush-deposition, vector-edge and post-raster stages is not assumed to be the same operation. Baking creates a derived artifact with provenance rather than silently destroying the editable source.

## AI inspection model

AI receives two complementary evidence channels:

1. Semantic/document evidence: object and layer graph, geometry, anchors, constraints, styles, modifiers, asset references, identities/revisions and provenance.
2. Rendered observation: raster preview/region and render metadata bound to document revision, mapping generation, RenderTarget, renderer version and asset/brush/modifier versions.

The first explains what was constructed; the second allows inspection of what the user will actually see. Neither substitutes for the other. AI edits are proposed as target-revision-bound ChangeSets with explicit object operations and validation results; no direct silent overwrite.

## Non-goals and limits

- This decision does not claim AI can infer artistic quality perfectly from object metadata or pixels.
- Semantic labels inferred by AI are hypotheses, not canonical geometry facts.
- Imported bitmap assets remain pixel assets; their placement is proportional, but they are not automatically losslessly vectorized.
- No runtime, renderer, hardware, GPU, display, input or storage implementation is authorized by this design record.

## Plan integration

`plans/MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md` is updated to v0.2. W4.19.2 includes StrokeObject geometry; W4.19.5 includes per-stroke/per-layer modifiers; new W4.19.6 adds AI semantic introspection and visual verification; persistence/import-export/integration/final review shift to W4.19.7–W4.19.10. The master plan and PROJECT_STATUS register the revised scope. W4.19 remains future proposal work and does not supersede the unique global NEXT.

## Verification

Documentation-only. No runtime/test files changed by this design decision. `git diff --check` is required before acceptance of the document update. No commit/push.


## Object-centric composition decision (v0.3)

The document model separates object identity/ownership, group organization, display ordering, visibility/isolation, effect associations and non-exclusive collections. A Group is primarily a logical organization and common-operation unit; it does not automatically impose a single contiguous z-order block. Cross-group interleaving is allowed (for example, one character's arm may appear in front of another character while its body appears behind). Isolated compositing is an explicit Group mode that composites the subtree into one outer unit.

A canonical ownership/containment tree remains unique and acyclic for lifecycle and serialization. Multiple semantic memberships use Collection/Tag/reference indexes, never multiple ownership parents. Display order is versioned independently within an explicit composition context. Layer is retained as an optional Composition Scope and familiar UI view, not the canonical object container or sole ordering authority. Visibility is distinct from deletion; effect scope is distinct from ownership.

W4.19.0/1 must decide stable order-key encoding, conflict/tie-break semantics, group isolation boundaries, selector snapshot semantics and collection lifecycle. The plan's validation matrix now includes ownership uniqueness, group cycles, cross-group ordering, reorder conflicts and isolation semantics. No implementation is authorized by this design decision.
