# W4.15-A3.12.1 — Short-Gate Compositor Transaction Contract Design

- Date: 2026-12-08
- Disposition: **ACCEPTED — documentation-only contract closure**
- No Runtime/test allowlist or source changes. No tests, py_compile, hardware, device, driver, kernel, VM or display-backend operations.

## 1. Reference use

- **R-GOV-001 — required and read:** docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md. Applied six dependency dimensions, smallest cycle core, causal-root analysis, minimal cut, lock order, bounded resource/retirement and falsifiable acceptance.
- **R-UX-002 / R-UX-005 / R-UX-006 — inherited constraints:** Spatial Shell, InteractionScene/Input and Presentation/Accessibility boundaries from A3.5/A3.3 remain binding. This slice does not implement their missing visual catalog, input projection, semantic tree or privacy authority.
- **R-APP-001 — not triggered:** this is not a Graph-native application dependency model task.
- A3.12 review and current Runtime sources were inspected; no external product/reference implementation was copied.

## 2. Root cause and minimal cut

A2.6 holds shared Gate across owner capture, coordinate transformation, command validation, raster allocation/pixel work and LKG publication. The smallest cycle core is: compositor freshness requires owner mutations to serialize; owner mutations require shared Gate; compositor holds Gate for expensive raster work; releasing it without reservation permits concurrent/out-of-order candidates and stale publication.

Accepted minimal cut: (1) Gate phase 1 captures immutable exact owner state and reserves one candidate; (2) raster/coordinate work runs outside Gate and owner locks; (3) Gate phase 2 revalidates complete owner-specific revision vector and atomically publishes/discards; (4) one active candidate prevents overlap without queue or second authority; (5) aggregate admission includes prior LKG, candidate output, scratch and captured metadata. Gate remains neutral infrastructure.

## 3. Freshness-vector closure

The contract records exact identities and owner-local freshness for WM, Shell, DisplayMapping and Presentation, plus compositor candidate token/LKG sequence.

Two source gaps are normative migration requirements:
- **Shell policy:** current ShellCompositionSnapshot does not expose current policy; update_policy() can mutate policy without changing accepted composition revision. A read-only freshness token must include Shell owner identity/generation, complete current policy snapshot, monotonic policy-state revision and accepted composition snapshot/revision. Policy changes advance appropriate source revision; no-op does not.
- **Presentation system message:** set_system_message() changes SystemShellSurface without incrementing Presentation generation. The complete immutable surface is included in the vector; changes to visible/message/presentation_mode advance generation. This does not claim current compositor renders the status surface.

Presentation exposes no separate owner ID/generation; contract uses exact injected object identity plus snapshot generation and forbids inventing a parallel owner counter.

## 4. Candidate/resource lifecycle

One active candidate, no queue; second compose returns BUSY before raster allocation. Candidate token is monotonic/non-reused and bound to compositor object. Terminal states are immutable; one idempotent retirement operation releases exact reservation/budget once. Late completion cannot clear a newer reservation. Old LKG remains charged and intact during rasterization. Aggregate cap is not guessed: measured platform profile required; missing profile/unknown allocation size rejects before allocation. Ordinary errors preserve LKG; newly active critical security/recovery state uses A3.3 fail-closed invalidation/failsafe.

## 5. Validation and boundary

Documentation-only validation:
- git diff --check passed.
- Changed documentation link checks passed.
- Trailing-whitespace scan of changed documentation passed.
- Master Plan contains exactly one authoritative NEXT candidate.
- Runtime/test working-tree status is unchanged from pre-phase A2.6/A3.11 implementation baseline.
- No tests or py_compile were run, as required for docs-only phase.
- No commit/push.

## 6. Phase closure and next step

A3.12.1 is **ACCEPTED** as normative design, not implementation readiness or Runtime acceptance. A2.6 implementation remains unchanged.

Sole next candidate: **W4.15-A3.12.2 — Short-Gate Software Compositor Implementation Readiness Static Review**. Inspect exact mutation paths, Shell policy token feasibility, Presentation generation updates, one-candidate reservation/exact-once cleanup, Gate/lock order, aggregate platform-profile evidence and the falsifiable matrix in §8 of docs/COMPOSITOR_SHORT_GATE_TRANSACTION_CONTRACT.md. Issue an exact Runtime/test allowlist only if implementation is demonstrably acyclic and bounded. A3.12.2 is static review only; any migration requires separate explicit authorization.
