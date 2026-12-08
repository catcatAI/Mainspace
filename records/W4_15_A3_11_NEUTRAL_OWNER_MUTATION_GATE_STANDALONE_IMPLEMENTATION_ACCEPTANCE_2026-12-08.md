# W4.15-A3.11 — Neutral OwnerMutationGate Standalone Implementation

- Date: 2026-12-08
- Status: ACCEPTED — standalone in-process synchronization infrastructure
- Authorization: user said “是，照計畫繼續” after A3.10 identified A3.11 as the sole NEXT candidate.
- References actually reviewed:
  - **R-GOV-001 (required):** docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md, especially six dependency dimensions, root-cause/minimal-cut procedure, lock/callback/resource rules and explicit test boundaries.
  - **R-APP-001 (conditional, triggered):** docs/GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md and the A3.9/A3.10 lifecycle evidence were checked only to validate why the mandatory intent reservation derives from 32 active instances plus one owner-wide close_all barrier. The Gate does not import or own Graph lifecycle state.
  - Mainspace normative contract: docs/OWNER_MUTATION_GATE_PROTOCOL.md; source evidence: A3.9 protocol closure and A3.10 readiness review.
- Scope: implement and test the neutral Gate alone; preserve A2.6 compatibility without wiring domain owners.

## 1. Root cause and minimal cut

A3.10 found a lifecycle safety/liveness conflict: ordinary bounded BUSY admission is valid for optional work, but lifecycle revocation cannot be dropped or rejected because the ordinary queue is full. The smallest cut is one neutral synchronization primitive with two admission lanes, not a second Gate or a central domain coordinator.

## 2. Implementation

Changed exactly:
1. runtime/owner_mutation.py — new neutral infrastructure.
2. runtime/composition_freshness.py — compatibility aliases that re-export the exact same class/config/error objects; no wrapper, subclass or second lock.
3. tests/test_owner_mutation.py — new standalone Gate tests.
4. tests/test_composition_freshness.py — legacy close lifecycle expectation updated to OPEN→DRAINING→CLOSED.

Selected compatibility regression files:
5. tests/test_compositor_domain.py
6. tests/test_software_compositor.py

Behavior:
- Ordinary lane: FIFO, configured finite waiter capacity and finite acquisition timeout; BUSY before owner mutation.
- Mandatory lane: priority over ordinary waiters; no ordinary timeout/capacity BUSY; bounded 33 outstanding unique intents; overflow waits without allocating tickets.
- Duplicate mandatory intent keys coalesce while outstanding; one caller receives execute=True, duplicates wait and receive False.
- Mandatory admission remains available during DRAINING.
- CLOSED is terminal and only allowed after holder, ordinary waiters, mandatory waiters and outstanding mandatory intents are quiescent.
- Non-reentrant; release is owner-thread-only; context managers release on exceptions; hold deadline is cooperative.
- OwnerMutationGateProtocol is a neutral structural protocol. The Gate owns no domain state.
- Compatibility config retains historical acquisition_timeout_seconds and max_waiters spellings; these describe ordinary-lane settings. Mandatory intent capacity defaults to 33.

## 3. Six-dimensional dependency check

| Dimension | Result |
|---|---|
| Import | owner_mutation.py imports no Graph, Frame, Presentation, Shell, Asset/Glyph or Compositor module. Compatibility module imports only the neutral primitive. |
| Call/control | Gate invokes no owner callback; callers perform transitions inside the acquired context. |
| Data/identity | Only caller-supplied hashable intent keys are tracked transiently; no AppInstanceRef/frame identity or revision is owned. |
| Lifecycle | Gate owns only OPEN/DRAINING/CLOSED admission state; domain lifecycle remains with GraphApplicationSupervisor. |
| Resource/lock | One Condition protects Gate internals; Gate→one owner-local lock remains caller contract. No forced unlock or preemptive watchdog. |
| Security/authority | Gate is not an authorization boundary or same-process sandbox; capability authority remains with GraphApplicationSupervisor. |

## 4. Validation

- py_compile: exact 2 Runtime + 4 selected test files passed.
- Selected tests: tests/test_owner_mutation.py, tests/test_composition_freshness.py, tests/test_compositor_domain.py and tests/test_software_compositor.py — **26 passed** (final rerun; previous 24-case run also passed in 0.50s).
- git diff --check: passed.
- No broad pytest; no tests/l5; no namespace/kernel/device/VM/hardware tests.
- No hardware/device/driver/kernel/VM operations.
- No commit/push/reset/rebase/checkout/clean/history rewrite.

## 5. Explicit exclusions and remaining gates

- No GraphApplicationSupervisor Gate/capability integration.
- No FramePublicationAuthority or frame envelope.
- No Presentation/Asset/Glyph/Shell integration.
- No SoftwareCompositor critical-section change. A2.6 still holds its legacy Gate through rasterization and must not share the canonical lifecycle Gate in that state.
- No durable/cross-process synchronization or crash recovery.
- Mandatory progress can wait indefinitely if the current holder does not progress; no wall-clock guarantee under starvation/process failure is claimed.

## 6. Closure and next step

A3.11 is ACCEPTED as a standalone primitive only. The next global candidate is **W4.15-A3.12 — SoftwareCompositor Gate Critical-Section Migration Readiness Static Review**, static-only and pending separate authorization. It must inspect capture/reservation, expensive work outside Gate, final currentness revalidation and bounded LKG publication before any compositor migration is authorized.
