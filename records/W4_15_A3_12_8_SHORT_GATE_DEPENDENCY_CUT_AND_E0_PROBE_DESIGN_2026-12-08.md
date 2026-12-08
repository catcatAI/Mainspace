# W4.15-A3.12.8 — Short-Gate Prerequisite Dependency Cut & E0 Resource-Profile Probe Design

**Disposition:** ACCEPTED — documentation/design only.  
**Date:** 2026-12-08  
**Primary design:** `docs/W4_15_SHORT_GATE_DEPENDENCY_CUT_AND_E0_PROBE_DESIGN.md`

## Scope executed

- Reconciled A3.12.3 short-Gate transaction contract, A3.12.5 Shell critical authority contract, A3.12.6 aggregate resource inventory/measurement plan, and A3.12.7 end-to-end readiness review.
- Defined the minimum acyclic owner/prerequisite order from Shell critical authority through freshness, frame admission, evidence-only measurement, immutable profile, one production ledger/OutputLease and short-Gate migration.
- Identified and cut six cycle cores: profile/ledger, compositor/Shell, compositor/Gate/owner locks, frame expansion/raster cap, output lifetime/LKG, and Demo/full-compositor coupling.
- Specified E0 probe target identity, evidence-only non-authority boundary, workload matrix, instrumentation requirements, immutable profile schema and post-ledger conformance.
- Clarified A2.6 reuse: valid bounded software reference; not a complete desktop or sufficient GUI Demo safety/presentation path.
- Defined the minimum GUI Demo presentation contract and explicitly separated CLI-only milestone, first GUI Demo and full Spatial Desktop/hardware roadmap.

## Findings / decisions

1. No new central coordinator, duplicate registry, counter, failsafe authority or resource ledger is introduced.
2. Probe → immutable measured profile → one production ledger → conformance is the only accepted resource-profile dependency direction.
3. Shell owns critical visual authority and must be independently capable of providing trusted failsafe state; compositor only consumes/revalidates it.
4. Oversized frame commands must be rejected before transformed command expansion.
5. A2.6 may be reused only within its accepted one-window, solid-rectangle, in-process CPU reference scope.
6. W7.10 must not claim a usable GUI desktop until the selected app path has exact instance lifecycle, presentation/input binding, bounded output lifetime, file open/save and durable recovery evidence.
7. W6.1-R hardware/driver/firmware source research may precede Demo; real hardware/device/driver/kernel/boot integration remains post-Demo W8 work.

## Validation

- Documentation-only; no Runtime/test files changed by this work item.
- No tests, py_compile, host memory measurement, benchmark, VM, kernel, device or hardware operation.
- `git diff --check`: PASS.
- Relative Markdown links: checked as part of document validation; no broken local links.
- Master plan: exactly one global NEXT after this item.
- No commit/push/history rewrite.

## Residual blockers

- Shell critical catalog/manifest/failsafe producers are not implemented.
- Shell policy freshness and Presentation generation corrections are not implemented.
- Frame command early admission is not implemented.
- No E0 target-specific measured resource profile exists.
- No production aggregate ledger or OutputLease exists.
- Short-Gate compositor remains NOT READY.
- First Demo app set and GUI-vs-CLI first milestone still require W7.10 selection.

## Next

**W4.15-A3.12.9 — Prerequisite Contract/API Scope Review & E0 Probe Implementation Readiness (documentation/static review only).** It must source-check each proposed P0–P4 owner/API seam, freeze the smallest exact implementation boundaries and test matrix, and specify the isolated E0 runner gate. It must not run measurement or modify Runtime/tests. The global order remains governed solely by the master plan.
