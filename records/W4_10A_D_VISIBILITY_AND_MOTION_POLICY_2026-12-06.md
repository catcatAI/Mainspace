# W4.10a-D Visibility & Motion Policy — Acceptance Record

**Date:** 2026-12-06  
**Status:** ACCEPTED — documentation/semantic policy contract only  
**Contract:** `docs/SPATIAL_VISIBILITY_AND_MOTION_POLICY.md`

## Scope reviewed

Cross-reviewed W4.10a A1 coordinate/surface ownership, B state/focus, C component ownership/lifecycle, the spatial desktop experience, Theme token semantics (including A4 Reduced Motion and A5 preview boundaries), Presentation System architecture and System Resource Priority/Presentation Continuity.

## Delivered decisions

- Visibility is an orthogonal presentation dimension; focus, hover, selection, accessibility cursor and lifecycle remain separate.
- Opacity affects pixels only. Active essential content cannot fade to zero; ConversationHistory fade is viewport-only; Composer and canonical records remain unchanged.
- Contrast is evaluated after compositing. Targets are 7:1 for critical/essential text, 7:1 preferred/4.5:1 floor for ordinary text, 4.5:1 preferred/3:1 floor for large text, and 3:1 for meaningful non-text controls. These are design targets, not full UI/WCAG certification.
- Attention is divided into system-critical, system-action-required, user-directed, contextual, passive and decorative classes. Apps cannot self-promote severity.
- Spatial Start keeps two axes/four hit branches, neutral center/outside state and stable hit geometry; non-active axis remains available.
- Motion is optional, bounded, interruptible and deterministic when skipped. Reference normal transition band is 80–220 ms, hard cap 300 ms; no unbounded shell loops.
- Reduced Motion removes spatial/decorative movement; Reduced Transparency selects opaque/outlined fallbacks.
- Pinning preserves owner-scoped placement/recall preference, not topmost/focus/priority privilege.
- Resource-pressure degradation is ordered from decorative motion/effects through asset quality/secondary surfaces/App presentation, while retaining OS status, input recovery and LKG; recovery is gradual/hysteretic.

## Cross-contract consistency

- Does not transfer keyboard focus ownership from OS FocusPolicy to PresentationSupervisor.
- Does not grant Theme/App control over focus, trust, capabilities, hit geometry, process priority or lifecycle.
- Preserves A1 DisplayMapping generation consistency and C canonical component owners.
- Preserves OS critical > Presentation continuity > ordinary Apps.

## Validation and safety

- Documentation-only; no runtime/source code changed.
- `git diff --check`: passed.
- Explicit registered-path audit: 8 paths checked, 0 missing. Markdown link regex found no inline-link targets in the newly authored contract/record/plan sections (0 candidates); README relative links remain existing repository references.
- No pytest/py_compile, no broad test discovery, no filesystem-content reads beyond the listed design documents, no VM/Guest/namespace/mount/L5/GPU/display/audio/input hardware/device access.
- Daily host A-grade protection retained; no commit/push.

## Explicit limitations / OPEN

Final palette-specific opacity values, component-specific alpha limits, exact attention severity mapping, preference persistence/scope, compaction breakpoints, semantic tree/announcement, keyboard/touch equivalence, final easing/timing profile, audio ducking and all runtime enforcement remain OPEN for subsequent slices.

**Decision:** W4.10a-D is ACCEPTED at semantic policy maturity only. W4.10a remains IN PROGRESS; W4.10a-E is the next slice. W4.11 remains gated until all W4.10a slices are complete and accepted.


## W4.10a Gate Remediation Amendment (2026-12-06)

D §8 is now explicitly Presentation-local quality reduction only. Global resource admission/dispatch belongs to F §7; F has precedence and D cannot reorder cross-class priorities or consume protected reserves. The original acceptance remains valid for D visibility/motion semantics, with this authority amendment applied.
