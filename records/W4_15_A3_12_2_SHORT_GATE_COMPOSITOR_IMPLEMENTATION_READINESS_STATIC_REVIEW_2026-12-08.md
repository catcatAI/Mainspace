# W4.15-A3.12.2 — Short-Gate Software Compositor Implementation Readiness Static Review

- Date: 2026-12-08
- Disposition: **ACCEPTED static review; implementation NOT READY**
- Scope: Static inspection only. No Runtime/test changes, no tests/py_compile, no device/display/driver/kernel/VM/hardware operations. No implementation allowlist issued.

## 1. References and evidence boundary

- **R-GOV-001 — required and read:** `docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md`. Applied the six dependency dimensions, minimal cycle core/cut, anti-duplicate-authority checks, lock/resource/retirement analysis and falsifiable acceptance rules.
- **R-UX-002 / R-UX-005 / R-UX-006 — inherited:** Shell/spatial, InteractionScene/input and Presentation/accessibility contracts remain upstream constraints. Their absent visual catalog, critical-surface manifest, input/semantic/privacy coherence are not silently supplied by this slice.
- **R-APP-001 — not triggered:** this is not Graph-native application dependency modeling.
- Normative review input: `docs/COMPOSITOR_SHORT_GATE_TRANSACTION_CONTRACT.md`.
- Inspected Runtime: `software_compositor.py`, `compositor_domain.py`, `owner_mutation.py`, `composition_freshness.py`, `window_manager.py`, `shell_composition.py`, `display_mapping.py`, `presentation_supervisor.py`, `rasterizer.py`; selected test definitions in the corresponding explicit test files. This was source inspection, not test execution.

## 2. Readiness summary

The A2.6 long-Gate defect is confirmed. WindowManager, Shell composition, DisplayMapping and Presentation mutation paths generally enter the same injected Gate before their local state lock. However, the A3.12.1 transaction contract itself contains a lock-order contradiction and does not yet define bounded output-buffer retirement. Shell and Presentation freshness tokens also have concrete omissions. The current source has no aggregate resource profile and no typed critical security/recovery authority/failsafe.

**Conclusion: NOT READY. No Runtime/test allowlist.** A short-Gate implementation cannot be accepted without first correcting the contract and closing the missing authority/resource-lifetime boundaries.

## 3. Confirmed source findings

### F01 — A2.6 holds Gate over the full raster transaction (confirmed defect)

`runtime/software_compositor.py:127-285` acquires `gate.hold()` before owner snapshots and retains it through projection/frame checks, coordinate transforms, command construction, `rasterizer.render()`, deadline check and LKG replacement. Rasterization is therefore inside the shared Gate critical section. This is the original causal problem, not merely a performance observation.

### F02 — A3.12.1 phase-1 lock order contradicts its own invariant

The contract §2 says the compositor-local lock must not be held while reading owners. But §4 Phase 1 currently says: acquire compositor-local lock; then capture WM/Shell/Mapping/Presentation snapshots; then release local lock and Gate. That necessarily holds the compositor lock while reading owner snapshots.

**Smallest correction:** under Gate, acquire compositor lock only long enough to reject an existing candidate, allocate/record an empty reservation token and capture the current LKG sequence/reference; release compositor lock. Still under Gate, capture each owner snapshot one at a time, with no compositor lock held. Reacquire compositor lock briefly to attach the immutable revision vector and complete the reservation; then release it and Gate. Phase 3 similarly captures/revalidates owners without compositor lock, then acquires compositor lock only for exact-token/LKG compare-and-publish. Never hold compositor lock while acquiring Gate, calling an owner, or rasterizing.

This is a contract contradiction, so no code should be written against the current Phase 1 wording.

### F03 — Shell has no freshness-visible current-policy snapshot

`ShellCompositionCoordinator.snapshot()` returns only the last accepted `ShellCompositionSnapshot` (`runtime/shell_composition.py:128-130`). `update_policy()` changes `self._policy` (`132-147`) without updating that accepted composition snapshot or its composition revision. A compositor that rechecks only `snapshot()` can miss a policy update.

A read-only method/value must atomically capture, under the Shell local lock, both the current immutable `ShellCompositionPolicySnapshot` and accepted composition snapshot/revision. Consumers compare exact owner identity/generation and the full policy value/revision tuple plus accepted composition identity/revision. The current policy's existing `surface_catalog_revision`, `composition_policy_revision` and `focus_scope.revision` are already owner-specific revision authorities. **Do not add a separate `policy_state_revision` unless a concrete unrepresented mutable field is demonstrated**; otherwise that would duplicate revision authority and violate R-GOV-001's anti-patch rule. Any future mutable policy field must advance its owning source revision.

### F04 — Presentation generation omits output-relevant SystemShellSurface mutations

`PresentationSupervisor.set_system_message()` is Gate/local-lock serialized by `@_owner_locked` but replaces `_shell` without incrementing `_generation` (`runtime/presentation_supervisor.py:194-198`). `set_policy()` also runs under Gate + local lock but replaces `_shell` and `_mode` without incrementing generation (`171-192`). The compositor reads `presentation.shell.visible` and uses Presentation generation in its output metadata. Rechecking generation alone cannot detect these changes.

Both methods must compare the complete output-relevant state and increment generation exactly once when it changes; semantic no-op does not increment. Any further output-relevant Presentation mutation must follow the same rule. This is one Presentation-owned generation, not a second compositor counter.

### F05 — Published PixelSurface lifetime is not bounded by the current LKG pointer

`SoftwareCompositor.last_known_good` returns the current `SoftwareOutput` directly (`runtime/software_compositor.py:65-67`), and every successful `compose()` returns another direct reference in `SoftwareCompositionResult.output`. Replacing `_last_known_good` therefore does not prove the prior `PixelSurface.rgba8` bytes have been released: callers can retain prior result/output references. There is no output lease, explicit release, bounded outstanding-output count, or accounting callback.

A budget cannot retire the old-LKG charge merely when the compositor pointer changes. The contract must choose the smallest enforceable lifetime model: e.g. explicit bounded output leases with exact-once release and a finite outstanding cap, or a strictly bounded immutable-copy/borrow protocol with a provable retention limit. Raw untracked output references cannot be counted as retired. This is a resource/lifecycle blocker, not a Python garbage-collection assumption.

### F06 — No aggregate compositor resource profile exists

`RasterLimits` supplies per-render bounds (4096 dimensions, 4 Mi pixels, 16 MiB output and 32 MiB working memory, plus command/work limits; `runtime/rasterizer.py:152-168, 328-372`). `render()` allocates a mutable bytearray and then creates a second immutable `bytes(buffer)` for `PixelSurface` (`356-372`). These limits do not include the retained prior LKG, externally retained prior outputs, compositor snapshots/command copies, reservation metadata or future prepared assets/glyphs. They are not an aggregate old-LKG + candidate + scratch cap.

No platform-level compositor budget/profile or allocation accounting owner was found in the inspected Runtime. Do not invent a numeric cap or assume the rasterizer's local limit is an aggregate limit. A measured/configured profile and explicit accounting/retirement ownership are required before implementation acceptance.

### F07 — Critical security/recovery invalidation has no current authority source

A3.3 requires newly active critical security/recovery surfaces to invalidate unsafe prior LKG and use a trusted Shell failsafe. A3.5 found no Runtime Shell visual catalog, critical-surface manifest or trusted failsafe model. The current `SystemShellSurface` is only a generic status/message/presentation-mode value; `SystemFallbackSurface` is application-keyed and its geometry is derived from application frame command bounds. Neither is a typed security/recovery authority. The A2.6 compositor rejects visible app fallback, but cannot infer a critical security/recovery transition from these values.

Do not map `PresentationMode.STATIC`, a message string, or app fallback to a security/recovery signal. This migration must either depend on the independent Shell critical-surface authority becoming available, or explicitly remain unavailable whenever that authority is required but absent. It cannot claim A3.3 fail-closed compliance today.

### F08 — Existing exception handling is narrower than the required retirement matrix

`compose()` currently translates `CompositionFreshnessBusy` and `RasterError`, but arbitrary exceptions propagate. A future reservation implementation must use one exact-token, idempotent terminal cleanup path in `finally` for every exception/early return after reservation commit. Cleanup must never clear a newer token or release the same candidate/output budget twice. No such reservation exists in A2.6 today.

## 4. Mutation-path and lock-order disposition

- **WindowManager:** 15 public state mutators are Gate-decorated; each then takes its local RLock. Snapshot reads use only the local lock. This is compatible with Gate → one owner lock.
- **Shell:** `update_policy()` and `submit()` are Gate-decorated; each uses the Shell local RLock. `snapshot()` uses only the local lock. Main gap is current-policy freshness visibility and policy-generation validation, not a discovered reverse callback.
- **DisplayMapping:** four public mutators are Gate-decorated and take the provider lock; snapshot reads use the provider lock. No compositor callback/import edge was found.
- **Presentation:** state mutators use the shared Gate then Presentation RLock (via `_critical()` / `@_owner_locked`); external asset release callbacks occur after Gate/lock exit. The concrete missing generation increments are F04.
- **Gate:** `OwnerMutationGate` is neutral infrastructure with one Condition lock, bounded ordinary waiters/timeouts, mandatory lifecycle lane and no domain state. No new domain-owner cycle was found in this slice.
- **Compositor:** currently takes Gate then snapshots owners one at a time, then rasterizes while still holding Gate. The proposed compositor-local reservation lock is not present yet. The A3.12.1 Phase 1 wording must be corrected per F02 before code.

No two owner-local locks were observed held simultaneously by the current snapshot path. The future design must retain that property.

## 5. Minimal cycle core and cut

**Cycle core:** owner mutations must serialize against the compositor's final freshness decision → the compositor uses the same Gate to capture/revalidate owners → holding Gate during raster blocks all owner mutation → releasing Gate without an exact candidate reservation permits overlapping candidates and stale/out-of-order publication.

**Root causes:** (1) long critical section; (2) missing explicit candidate reservation; (3) freshness token omissions; (4) untracked output lifetime and absent aggregate budget; (5) absent critical-surface authority.

**Smallest safe cut:** Gate phase 1 reserves an empty token and captures immutable owner revisions without holding compositor lock; release Gate; compute outside all locks; Gate phase 3 recaptures/revalidates owners and briefly locks compositor to compare exact token/LKG and publish. Add no second Gate or owner revision counter. Output memory must have an explicit bounded lease/retirement authority. Critical-state handling remains dependent on Shell authority; do not fabricate a parallel signal.

## 6. Falsifiable readiness matrix

The A3.12.1 matrix remains required, with these additions/clarifications:

1. During a blocked raster call, each of the four Owner mutators completes its Gate-protected state change; final revalidation rejects the candidate.
2. Phase 1 reservation lock is not held during any owner snapshot; phase 3 compositor lock is not held during owner recapture.
3. A competing compose returns BUSY before any raster allocation; reservation remains unique.
4. Shell policy update invalidates the candidate even when accepted composition revision is unchanged; no duplicate policy counter is introduced.
5. Both Presentation `set_system_message()` and `set_policy()` advance generation on output-relevant change and not on no-op.
6. Old LKG and all externally leased outputs remain charged until exact release; outstanding output count/bytes remain bounded under repeated publication.
7. Aggregate budget rejection occurs before candidate raster allocation and accounts for old LKG + candidate output + raster bytearray/immutable copy + metadata/command snapshots + leased retired outputs.
8. Every early return, RasterError and arbitrary exception after reservation commit retires only the exact token once; late completion cannot clear a newer reservation.
9. Critical security/recovery activation invalidates unsafe LKG and invokes trusted Shell failsafe; with missing authority, output is unavailable and no hardware-blanking claim is made.
10. Six-dimensional review finds no reverse owner callback/import, duplicated revision authority, unbounded retained output, or candidate queue.

No selected tests were executed in this static phase. The existing test inventory contains only the initial transform/one-success LKG path for SoftwareCompositor; the above concurrency, freshness, retirement, aggregate-budget and exception oracles are not currently present.

## 7. Closure and next step

- A3.12.2 static review is **ACCEPTED; implementation NOT READY**.
- No Runtime/test allowlist issued; no Runtime/test source changes; no tests/py_compile; no hardware/device/display/backend operations.
- A2.6 remains accepted unchanged. Do not migrate its Gate critical section until the contract and prerequisites are corrected.
- `git diff --check` passed; master plan must retain exactly one NEXT; Runtime/test working-tree state must remain unchanged.

**Sole next candidate: W4.15-A3.12.3 — Documentation-only Short-Gate Contract Correction.** Correct the phase-1 lock contradiction; remove unnecessary duplicate policy_state_revision in favor of exact immutable existing policy revision/value tuple; define Presentation generation advancement for both set_policy and set_system_message; define enforceable output lease/retirement; state the Shell critical-authority prerequisite explicitly; and freeze the measured aggregate resource-profile input/owner. Then perform a new static readiness review. No Runtime/test implementation until that review is READY and separately authorized.
