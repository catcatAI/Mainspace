# W4.15-A3.12.18 — Graph Lifecycle / FramePublicationAuthority Gate Integration Source Readiness Review

**Disposition:** ACCEPTED — static source/API review; implementation readiness NOT READY.  
**Date:** 2026-12-08  
**Reviewed:** `runtime/graph/application_supervisor.py`, `runtime/owner_mutation.py`, `runtime/composition_freshness.py`, `docs/FRAME_PUBLICATION_AUTHORITY_CONTRACT.md`, `docs/GRAPH_APPLICATION_LIFECYCLE_GATE_PHASE_CONTRACT.md`.

## 1. Executive decision

The A3.7 FramePublicationAuthority remains design-only. Repository source contains no runtime FramePublicationAuthority, no AppInstanceFrameSource capability type, no lifecycle-issued capability mint/revoke API and no per-AppInstance frame_source_revision owner. GraphApplicationSupervisor therefore has no existing API that can be Gate-integrated to revoke/activate the exact capability required by the A3.12.17 phase contract.

This is not a constructor-only gap. The neutral capability contract must exist first so Graph lifecycle and frame publication can share an exact typed authority without either importing the other's implementation. The A3.12.17 lifecycle phase design is sound as a sequencing model, but it cannot yet be implemented against a non-existent capability API.

## 2. Findings

### F-01 — FramePublicationAuthority runtime implementation absent

Repository-wide Python source search finds no:
- `FramePublicationAuthority`;
- `AppInstanceFrameSource` or equivalent capability type;
- `FramePublicationEnvelope`;
- per-AppInstance `frame_source_revision` allocation/high-water owner;
- exact capability currentness/revocation API.

The only occurrences of `frame_source_revision` are the new neutral visual contract's AppFrameContentRef schema. This is a consumer reference field, not an authority.

### F-02 — GraphApplicationSupervisor currently exposes lifecycle identity/events, not frame authority

`runtime/graph/application_supervisor.py` currently:
- creates AppInstanceRef from supervisor owner, instance ID, generation, application ID and selected version;
- maintains lifecycle source revision/events under its Condition;
- publishes STARTING/RUNNING/STOPPING/FAILED/STOPPED transitions;
- has no Gate constructor parameter and no frame capability state;
- executes factory/dispatcher/application.close outside the Condition, while reserving/updating lifecycle state under the Condition.

The A3.12.17 phase contract preserves these callback boundaries, but requires a neutral capability object and exact mint/revoke state to be added to Graph's short transition phases.

### F-03 — Gate protocol supports required lanes but does not solve the missing capability contract

`runtime/owner_mutation.py` exposes:
- non-reentrant ordinary `hold()`;
- mandatory `mandatory(intent)` with duplicate coalescing and priority during DRAINING;
- cooperative deadline checking;
- close only after holders/waiters/intents quiesce.

`OwnerMutationGateProtocol` currently declares `hold()` and `deadline_exceeded()`, but not the mandatory lane. A3.12.17's Graph lifecycle implementation therefore also needs a neutral lifecycle-gate protocol extension or a separate narrowly typed mandatory-gate protocol. Do not make Graph import the concrete compositor Gate.

### F-04 — No source-revision currentness authority exists for consumer validation

A3.7 requires FramePublicationAuthority to own per-AppInstance frame_source_revision, immutable envelope and exact capability currentness. Without that owner, Presentation/Shell/Compositor cannot validate that a frame is the latest publication for an exact AppInstanceRef. Application ID, SceneFrame generation and lifecycle event cursor are not substitutes.

## 3. Minimal dependency cut

The smallest acyclic order is:

1. **Neutral frame-source capability schema:** exact AppInstanceRef + opaque capability identity + lifecycle source revision/state + accepting/revoked semantics. No Graph/FrameAuthority implementation imports.
2. **Neutral Gate lifecycle protocol:** ordinary hold + mandatory intent context + cooperative deadline; Graph depends on protocol only.
3. **Graph lifecycle phase integration:** mint/activate/revoke exact capability under the shared Gate; callbacks/waits remain outside Gate.
4. **FramePublicationAuthority implementation:** consumes capability, assigns per-instance frame_source_revision, creates immutable envelope/fingerprint and exact currentness oracle.
5. **Host adapter:** passes capability and trusted coordinate-space snapshot; application payload never supplies capability.
6. **Consumer migration:** Presentation/Asset/Glyph/Shell/Compositor later consume envelope.

Do not implement Graph Gate injection alone with ad hoc booleans, capability strings or callbacks. Do not let FramePublicationAuthority call Graph to check currentness. The capability state must be readable under the shared Gate without reverse owner locking/callback.

## 4. Six-dimensional cycle review

- Import/module: neutral capability and Gate protocols must be leaf contracts; Graph and FrameAuthority implementations remain peers.
- Call/control flow: no Graph callback into FrameAuthority; no FrameAuthority callback into Graph; Gate protects state phases only.
- Data/identity/revision: exact AppInstanceRef capability identity and independent per-instance frame_source_revision.
- Lifecycle: STARTING no capability; RUNNING activates; STOPPING/FAILED/CLOSED revokes before Gate release.
- Resource/lease/lock: callbacks outside Gate; later frame readers/OutputLeases retire separately.
- Security/authority: app payload cannot mint/copy/choose capability; no accepting capability without exact shared Gate.

No cycle is accepted. The root cause is missing neutral capability/runtime authority, not a missing Gate decorator.

## 5. Readiness and exclusions

- A3.7 FramePublicationAuthority design: exists.
- FramePublicationAuthority Runtime/API: absent.
- Neutral AppInstanceFrameSource capability Runtime/API: absent.
- Graph Gate constructor/phase integration: absent.
- Shared Gate ordinary/mandatory primitives: exist; protocol declaration is incomplete for mandatory use.
- Implementation readiness: NOT READY.
- No Runtime/test changes, tests, py_compile, E0 measurement, host stress, VM/kernel/device/driver/display/hardware.

## 6. Next

**W4.15-A3.12.19 — Neutral AppInstance Frame-Source Capability & Gate Lifecycle Protocol Schema (documentation-only).** Freeze exact neutral capability identity/state/revision schema, lifecycle transition table, mandatory Gate protocol shape and exact FramePublicationAuthority consumer validation contract. Reconcile with A3.7 and A3.12.17; ensure no duplicate lifecycle owner, no capability reconstruction and no reverse callback. No Runtime/test allowlist.
