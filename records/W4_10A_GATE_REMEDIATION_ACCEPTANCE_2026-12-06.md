# W4.10a Gate Remediation — ACCEPTED

**Date:** 2026-12-06  
**Work package:** W4.10a-GATE-REMEDIATION-01  
**Result:** ACCEPTED — integrated semantic/specification gate only  
**Focused re-review:** PASS  
**Next:** W4.11-A — WindowManager canonical contract  
**Runtime maturity:** NOT IMPLEMENTED / NOT TESTED

## 1. Remediation applied

| Original finding | Contract change | Result |
|---|---|---|
| GR-01 D/F resource-pressure precedence | F §7 is the single global admission/degradation sequence; D §8 maps only to F's Presentation-local steps 2/3/4/5/7/9 and cannot reorder F-1/F-6/F-8 or consume protected reserves | CLOSED |
| GR-02 input routing arbitration | B §5.1 defines OS modal/preemption → DisplayMapping generation validation → compatible pointer capture for that pointer stream → exact hit owner → owner-local policy → neutral/no-target drop; C §7.1 and I §5.1 bind to it; wheel never belongs to pointer capture | CLOSED |
| GR-03 H/I traceability | G §6.1 adds 24 per-invariant rows covering H-INV-01–12 and I-INV-01–12, each with upstream authority, downstream dependency, failure oracle and scenario IDs; G-S27–G-S29 add combined cases | CLOSED |
| GR-04 canonical owner matrix | `docs/SPATIAL_CANONICAL_OWNER_MATRIX.md` promoted as canonical state-domain owner matrix, explicitly separating source-service state from viewport/projection state and focus/input/presentation authorities | CLOSED at semantic ownership level |
| GR-05 atomic generation publication | A1 §4.4 defines immutable composition transaction envelope, DisplayMapping provider authority, OS Shell Composition Coordinator commit boundary, PresentationSupervisor frame/LKG promotion separation, rollback and privacy-revocation fencing | CLOSED at semantic protocol level; wire schema OPEN |
| GR-06 G1/G2 model evidence | No Spatial model/replay runtime created in this documentation remediation | OPEN follow-up; mandatory before W4.11 runtime/integration acceptance, not a blocker for W4.11-A contract design |
| GR-07 numeric/API/platform details | Remain explicitly OPEN and assigned to owning future slices | OPEN by design |

## 2. Focused static audit

- Canonical invariant/scenario definitions: **109 IDs, 109 unique**.
  - G: 18 invariants + 29 scenarios.
  - H: 12 invariants + 18 scenarios.
  - I: 12 invariants + 20 scenarios.
- H/I per-invariant traceability: **24 rows**, 24 unique invariant IDs, six columns per row.
- Canonical state-domain owner matrix: **20 rows**, 20 unique state domains, four columns per row.
- Relative Markdown links in 13 touched documents/plans/status files: **17 checked, 0 broken**.
- Global master-plan NEXT marker: **exactly 1**.
- `git diff --check`: **PASS**.

The ID audit counts canonical definition tables only; references in traceability rows are not duplicate definitions.

## 3. Gate decision

The original GR-01/02/03 blockers are closed by the cited contract amendments. GR-04/05 are resolved at semantic contract level. The integrated W4.10a gate is therefore **ACCEPTED at SPECIFIED maturity only**. This does not claim `MODEL-TESTED`, `INTEGRATION-TESTED`, `PLATFORM-TESTED`, working UI, scheduler enforcement, privacy isolation, accessibility conformance or physical display continuity.

W4.11 is released only for **W4.11-A contract/design**. W4.11-B pure in-memory model and G1 tests follow after W4.11-A acceptance. W4.11-C G2 mock/replay follows after G1. W4.11-D runtime remains gated until A/B/C, typed schemas/capabilities, owner dependency review and a separate software-runtime scope review pass.

## 4. Safety boundary

Documentation/static checks only. No pytest, py_compile, runtime, user-data access, filesystem content traversal, VM/Guest, kernel, namespace, mount, L5, GPU/display/audio/input hardware, device operations or external AI submission. No commit/push/reset/history rewrite. A-grade daily-host hardware protection preserved.
