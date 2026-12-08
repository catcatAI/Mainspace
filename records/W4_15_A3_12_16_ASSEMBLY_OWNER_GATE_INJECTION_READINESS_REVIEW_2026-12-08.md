# W4.15-A3.12.16 — Assembly/Owner Gate Injection Source Readiness Review

**Disposition:** ACCEPTED — static source review; full assembly integration NOT READY.  
**Date:** 2026-12-08  
**Scope:** exact Gate injection, owner mutation surfaces, lock/callback phases and assembly readiness.

## 1. Executive decision

Four existing compositor owners already support the same optional Gate injection and are identity-checked by `CompositorDomain`: WindowManager, DisplayMappingProvider, ShellCompositionCoordinator and PresentationSupervisor. This is a valid bounded A2.6 compositor subdomain, not a production Mainspace assembly root.

Two critical upstream owners are not integrated:
- GraphApplicationSupervisor has no Gate constructor/API and no lifecycle transition serialization through the shared Gate.
- InteractionSceneOwner has no Gate constructor/API and has many state-mutating entry points.

A blanket `@owner_mutation_serialized` decorator on either owner is unsafe because their methods call external callbacks or call other public methods while holding an RLock. The Gate is non-reentrant. The correct minimal cut is a phase-based mutation contract: acquire Gate only for short state transition/publication, release before callbacks/waits/user code, then reacquire for exact-token revalidation/final state publication. InteractionScene additionally needs private under-lock helpers so one outer Gate transaction does not re-enter through public methods.

**Conclusion:** do not add Gate constructor arguments or decorators mechanically. Freeze the phase-based Graph/Interaction mutation API first. No Runtime/test changes in this review.

## 2. Existing exact Gate integration

### F-01 — Four-owner compositor subdomain already enforces exact object identity

**Evidence:**
- `WindowManagerService.__init__(..., freshness_gate=None)` stores `_freshness_gate`; state-changing methods use `@freshness_serialized`.
- `DisplayMappingProvider.__init__(..., freshness_gate=None)` stores the Gate; publish/invalidate/owner-generation updates use the same decorator.
- `ShellCompositionCoordinator.__init__(..., freshness_gate=None)` stores the Gate; update_policy/submit use the same decorator.
- `PresentationSupervisor.__init__(..., freshness_gate=None)` stores the Gate; `_critical()` and `_owner_locked` serialize its state transitions.
- `CompositorDomain.__post_init__` requires an open CompositionFreshnessGate, four distinct owner instances, and exact `owner._freshness_gate is domain.gate` identity for all four.

**Disposition:** This is an existing bounded compositor wiring validator. Reuse it as a subdomain; do not replace or duplicate its Gate identity checks. It does not include GraphApplicationSupervisor, InteractionSceneOwner, Shell visual catalog, or assembly startup/shutdown.

### F-02 — No production assembly/lifecycle root

**Evidence:** No production Mainspace assembly/bootstrap owner was found. The existing SpatialIntegrationHarness and test constructors assemble the four owners for tests. CompositorDomain validates an already-constructed four-owner tuple but does not construct owners, own lifecycle, validate app identity, establish InteractionScene, coordinate startup readiness or shut down in reverse dependency order.

**Minimal cut:** A future assembly remains wiring/lifecycle only and can wrap the existing CompositorDomain. It must not become a visual catalog or data owner.

## 3. GraphApplicationSupervisor — missing Gate and callback-phase constraints

**Inspected:** `runtime/graph/application_supervisor.py`.

**Evidence:**
- Constructor accepts max_instances/owner_id/owner_generation only; no Gate.
- State is protected by a Condition(RLock); lifecycle source revisions/events are advanced under that condition.
- `start()` publishes STARTING under the condition, calls factory outside the condition, then publishes RUNNING/FAILED under the condition. If closed during factory, it calls application.close() outside the condition and publishes STOPPED/FAILED afterward.
- `invoke()` reserves inflight under the condition, calls dispatcher outside the condition, then updates lifecycle failure/inflight and may call application.close() outside the condition.
- `stop()` changes state under the condition, waits for inflight work, calls application.close() outside the condition, then publishes terminal state.
- `start_registered()` calls `start()`; `close_all()` marks closed then calls `stop()` for each instance.

**Root cause:** Graph lifecycle transitions and FramePublicationAuthority capability revocation are not fenced by the same Gate as Shell/Presentation/WindowManager. But callbacks, waits and user code must never run under Gate.

**Minimal cut:** Phase API:
1. short Gate + condition: reserve exact lifecycle operation token, update STARTING/STOPPING/closed state and publish lifecycle event;
2. release Gate/condition: factory, dispatcher, wait for inflight, application.close();
3. short Gate + condition: revalidate exact token/instance generation and publish RUNNING/FAILED/STOPPED or revocation receipt;
4. mandatory lane for close/revoke/close_all intent; no Gate held while waiting for inflight callbacks.
`start_registered` must not acquire Gate and then call a Gate-taking `start`; `close_all` must not hold Gate while invoking Gate-taking `stop`. Internal under-Gate helpers or an outer orchestration protocol are required.

## 4. InteractionSceneOwner — missing Gate and nested public mutation calls

**Inspected:** `runtime/interaction_scene.py`.

**Evidence:**
- Constructor accepts owner_id/generation/limits only; no Gate.
- Mutating surfaces include publish_scene, pointer grant issue/commit, touch binding begin/commit/resolve, upstream state fence, acknowledge_fences, invalidate_mapping and shutdown.
- `read_fences()` advances `_read_fence_highwater`; despite its read name it mutates owner state.
- Nested public calls under the owner's RLock include:
  - prepare_pointer_capture_grant → issue_pointer_capture_grant;
  - commit_pointer_capture_grant → issue_pointer_capture_grant;
  - prepare_touch_binding → bind_touch_begin;
  - preview_touch_binding → resolve_touch_binding;
  - commit_touch_binding_event → preview_touch_binding → resolve_touch_binding.
- These work today because the local lock is an RLock. Adding Gate acquisition to every public method would cause non-reentrant Gate acquisition on these paths.
- publish_scene prepares a candidate from immutable inputs before taking the local lock, then validates monotonicity/high-waters and publishes under the lock.
- shutdown/invalidate_mapping retire active pointer/touch bindings and emit fences under the local lock.

**Root cause:** Input owner state has nested local transaction helpers but no shared cross-owner mutation fence.

**Minimal cut:** Define one outer Gate transaction per state-changing public operation and extract private `*_locked` helpers that assume both the outer Gate and local lock are already held. Pure previews may remain local-lock-only only if they provably leave no persistent state change; `read_fences` must be classified as a mutation because it advances the delivery cursor. Mandatory shutdown/mapping revocation uses the Gate mandatory lane; fence retirement must be atomic with invalidation.

## 5. Gate protocol implications

- Existing Gate is non-reentrant; never wrap a public method which calls another Gate-taking public method.
- Ordinary owner updates use `hold()` / `owner_mutation_serialized`.
- Lifecycle close/revocation uses `mandatory(intent)`; duplicate intent coalescing must preserve exact receipt semantics.
- Gate → one owner lock only. No simultaneous Graph Condition + Interaction lock + Shell lock; no owner callbacks under Gate.
- Gate hold deadline is cooperative; do not wait for app callbacks, inflight counts, workers, resource retirement or filesystem persistence while holding Gate.
- Mandatory lane can run while DRAINING; assembly cannot close Gate until mandatory intents, holders and waiters quiesce.

## 6. Six-dimensional cycle review

| Dimension | Finding | Minimal cut |
|---|---|---|
| Import/module | Owners do not need assembly imports | assembly imports/constructs; owners never import/call root |
| Call/control flow | Graph callbacks/waits and Interaction nested methods make blanket decorators unsafe | phase-based transactions and private under-Gate helpers |
| Data/identity/revision | Graph lifecycle revision must revoke/mint exact AppInstanceRef/frame capability under same Gate | exact operation token + AppInstanceRef generation/source revision |
| Lifecycle | no shared startup/close path for Graph/Interaction | assembly lifecycle; mandatory close/revoke |
| Resource/lease/lock | Graph inflight and Interaction bindings/fences cannot be waited/released under Gate | reserve → external work → revalidate; no wait under Gate |
| Security/authority | Graph app capability revocation is not synchronized with presentation currentness | revoke AppInstanceRef/frame publication before stale output can remain current |

## 7. Readiness and exclusions

- Existing four-owner CompositorDomain exact Gate identity check: PASS, bounded A2.6 subdomain only.
- GraphApplicationSupervisor Gate integration: NOT READY.
- InteractionSceneOwner Gate integration: NOT READY.
- Production assembly root/startup/shutdown: NOT READY.
- No Runtime/test changes, tests, py_compile, E0 measurement, host stress, VM/kernel/device/driver/display/hardware.
- Existing worktree preserved; no commit/push/history rewrite.

## 8. Next

**W4.15-A3.12.17 — Graph Lifecycle & InteractionScene Phase-Based Gate Mutation Contract (documentation-only).** Freeze exact phase/state diagrams, mandatory versus ordinary Gate operations, internal helper boundaries, operation-token/revision semantics, callback/wait exclusion, and focused concurrency/failure test oracles. It must prevent Gate reentrancy and guarantee that AppInstanceRef/frame capability revocation and InteractionScene binding/fence retirement are ordered before downstream currentness can be claimed. No Runtime/test allowlist.
