# W4.10a-F — Resource & Continuity Acceptance

**Date:** 2026-12-06  
**Status:** ACCEPTED — documentation / cross-component semantic contract only  
**Scope:** Align Spatial Desktop with existing Presentation resource, frame, asset, Theme, accessibility and privacy authorities.

## 1. Delivered

Added `docs/SPATIAL_RESOURCE_AND_CONTINUITY_CONTRACT.md`.

The contract:

- Maps Spatial Desktop responsibilities to existing P1 pressure arbitration, P2 PresentationSupervisor/LKG, P3 deadline scheduling, P4a multi-resource budgets, P4b replay decisions, P5 asset provenance, P6a CPU rasterizer, P6b bounded asset/text/color/frame-lease integration, and Theme A0–A5.
- Explicitly prohibits duplicating the existing resource arbiter, scheduler, PresentationSupervisor, async asset coordinator, rasterizer or frame lease pipeline.
- Defines OS-critical > Presentation continuity > ordinary Apps, with protected logical shell/recovery/input/semantic/privacy/consent floors and no invented numeric reservations.
- Defines bounded admission, owner/generation-scoped cancellation, coalescing, backpressure and atomic candidate publication.
- Separates frame, component, Theme/asset, display mapping, semantic, privacy and consent freshness. Privacy/authorization freshness outranks visual LKG continuity; stale sensitive content must be redacted before fan-out.
- Defines failure/degradation/recovery behavior for Apps, scheduler/backend, resources, Theme/assets, assistive provider, consent/policy broker, input/focus, audio and OS-critical services.
- Preserves essential status, recovery, focus, semantic labels, consent review/cancel, drafts, pending attachments and canonical history through degradation.
- Records numeric platform budgets, runtime enforcement, IPC schemas and W4.10a-G replay/fault matrix as OPEN.

## 2. Source alignment reviewed

- `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md`
- `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md`
- `docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md`
- `docs/THEME_DESIGN_TOKEN_CONTRACT.md`
- `docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md`
- `docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md`
- `docs/SPATIAL_COMPONENT_CONTRACTS.md`
- `docs/SPATIAL_VISIBILITY_AND_MOTION_POLICY.md`
- `docs/SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md`
- `plans/MAINSPACE_PRESENTATION_P6B_PLAN.md`
- `plans/MAINSPACE_SPATIAL_DESKTOP_PLAN.md`
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`

## 3. Acceptance checks

- [x] Existing Presentation owners and completed P1–P6b/Theme work are reused; no parallel resource/presentation implementation proposed.
- [x] OS critical, Presentation continuity and App priority are separated and ordered.
- [x] Logical minimums are distinguished from measured numeric reservations.
- [x] LKG validity is separated from privacy/consent validity; revocation cannot be rolled back by stale visual state.
- [x] Failure matrix covers app/provider/resource/asset/assistive/consent/input/audio/OS-critical failures.
- [x] Degradation and recovery preserve OS recovery, essential semantics, redaction, consent cancellation and user draft state.
- [x] Atomic generation-aware recovery and stale candidate rejection are specified.
- [x] OPEN items and non-claims are explicit.
- [x] `git diff --check` passed.
- [x] Markdown relative-link audit passed; exact counts recorded below.

## 4. Scope and evidence

- Documentation-only; no runtime/source code changed.
- No tests or `py_compile` executed.
- No VM/Guest, kernel, namespace, mount, L5, host metrics, GPU/display/audio/input hardware, device access, filesystem content operation or external AI submission.
- No commit/push.
- This acceptance establishes policy/specification consistency only, not runtime behavior or physical display continuity.

**Link audit:** 15 Markdown relative links checked, 0 missing; 11 F source/evidence paths checked, 0 missing.


## W4.10a Gate Remediation Amendment (2026-12-06)

F §7 is explicitly the global resource-class admission/dispatch authority. D §8 is subordinate and may only reduce optional quality/cost for Presentation work that F has admitted. The global order is not duplicated by D.
