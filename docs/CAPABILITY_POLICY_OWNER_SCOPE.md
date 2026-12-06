# Capability Policy Owner — W4.11-D3D0 Scope Review

**Gate:** W4.11-D3D0
**Decision:** ACCEPTED — exact pure-software D3D1 scope
**Implementation:** W4.11-D3D1 (ACCEPTED)
**Next:** W4.11-D3E1 — FocusPolicy pure software owner
**Canonical policy authority:** runtime/policy.py — PolicyModule
**Hardware/backend:** NOT AUTHORIZED

## 1. Static source findings

Reviewed:
- runtime/policy.py and tests/test_policy.py;
- runtime/resmgr_evidence.py DecisionSink/AppendReceipt interfaces;
- runtime/window_manager_model.py CapabilityId, CapabilityDecision and _guard;
- runtime/workspace_service.py WorkspaceCapabilityId, WorkspaceDecision and _guard;
- runtime/window_manager.py bounded façade;
- docs/WINDOW_MANAGER_RUNTIME_RELEASE_GATE.md, docs/WINDOW_MANAGER_OWNER_INTEGRATION_READINESS.md, docs/WORKSPACE_SERVICE_SCOPE.md and D3B1/D3C1 architecture records;
- records/B2_6_POLICY_GATE_ENFORCEMENT_2026-12-05.md and prior policy ownership findings.

Findings:
1. PolicyModule is the existing canonical in-process policy authority and owns explainable PolicyReply decisions plus DecisionSink evidence.
2. It currently has execution trust/deny state and generic string policy points, but no typed capability-grant registry, policy generation, issuer-bound decision identity or adapter for WindowManager/Workspace.
3. Unknown PO_* points correctly return DEFER. Therefore PO_WINDOW_* and PO_WORKSPACE_* currently fail closed, but no explicit rules exist.
4. PolicyReply currently carries decision string, policy_id, ttl_ms and reason only. It is not directly consumable by WindowManager or WorkspaceService.
5. WindowManager and WorkspaceService independently require typed ALLOW/DENY/DEFER decisions bound to exact requester, request/fingerprint, capability, subject and policy generation.
6. PolicyModule has a configurable DecisionSink. A path-backed sink can perform filesystem writes; D3D1 tests must use PolicyModule(None) and must not exercise path-backed logging.
7. PolicyModule currently returns ALLOW for unknown non-PO point names. D3D1 adapter MUST call only allowlisted PO_WINDOW_* / PO_WORKSPACE_* points and reject malformed/unregistered IDs before calling PolicyModule.

## 2. Canonical ownership decision

PolicyModule remains the single canonical mutable policy authority. D3D1 must extend this authority narrowly; it must not introduce a parallel grant database, second policy owner or independent decision store.

- PolicyModule owns a stable owner_id, explicit capability grants/denials, trust state, policy generation, policy point evaluation and decision evidence.
- A narrow PolicyCapabilityAdapter translates typed WindowManager/Workspace requests into allowlisted PolicyModule queries and converts replies into the exact consumer decision value type.
- WindowManager and WorkspaceService remain decision consumers. They do not call PolicyModule, persist policy state or infer authorization from UI state.
- Adapter does not mutate either consumer, invoke reducers, perform IPC or write evidence independently.

The adapter is an integration seam, not a second policy authority.

## 3. D3D1 value and decision contract

D3D1 adds a frozen PolicyCapabilityGrant value in runtime/policy.py (or a neutral local policy value in runtime/policy_capability.py if static import review proves that safer). It binds:
- exact requester owner and generation;
- exact capability point ID;
- exact subject owner, ID and generation;
- outcome ALLOW or DENY.

PolicyModule exposes a stable owner_id, owns a bounded in-memory grant set and monotonically increasing policy_generation. Adding, changing or revoking an effective grant advances generation exactly once. Existing execution trust/deny mutations also advance generation when they actually change policy state. Repeating an identical mutation is idempotent and does not advance generation.

Only exact matching grants produce ALLOW or DENY. Missing grant, unknown capability, malformed identity, stale generation, unsupported decision or query error produces DEFER/rejection. No wildcard subject, wildcard generation, implicit App trust, unknown-PO allow, or UI-derived authorization.

The adapter:
- accepts only typed wm-model/2 RequestRef + CapabilityId + exact WindowRef subject, or workspace-model/1 WorkspaceRequestRef + WorkspaceCapabilityId + exact WorkspaceRef subject;
- verifies request target owner/generation and exact capability/subject binding before querying;
- supplies requester and subject identity fields to PolicyModule;
- maps PolicyReply ALLOW to consumer ALLOW, DENY to DENY, and DEFER to DEFER;
- maps ALLOW_ONCE to DEFER until a separately specified single-use consumption protocol exists;
- binds output decision to PolicyModule owner_id, policy generation, exact request ID/fingerprint, requester, capability and subject;
- returns the exact WindowManager CapabilityDecision or WorkspaceDecision type without changing either consumer's schema.

PolicyReply.ttl_ms is legacy metadata only. D3D1 must not treat it as an enforceable lease because the existing consumer decision schemas have no expiry field. Revocation freshness is enforced by monotonically advancing policy_generation and explicit propagation to WindowManager/WorkspaceService generation update APIs. A decision from an old generation fails closed.

## 4. Bounds and failure behavior

- Default maximum capability grants: 1024; capacity refusal precedes mutation.
- Grant identifiers and owner/subject/capability strings are bounded to 256 UTF-8 bytes.
- Policy generation is a positive monotonic integer.
- Decision adapter is synchronous and in-process; no callbacks under a consumer lock.
- PolicyModule's existing RLock remains the serialization authority for policy state.
- DecisionSink evidence failure must remain visible as an AppendReceipt and must not change the authorization result or masquerade as a policy-state commit failure.
- D3D1 uses PolicyModule(None) for tests; no JSONL path, filesystem or evidence file is opened.
- Grant state is in-memory only. Restart/reconstruction starts with no capability grants unless a separately authorized persistence contract is designed; default is fail closed.

## 5. Exact D3D1 source/test allowlist

Allowed:
- Modify runtime/policy.py only for typed capability grants, monotonic policy generation and explicit fail-closed PO_WINDOW_*/PO_WORKSPACE_* evaluation; preserve existing legacy policy-point behavior and PolicyReply positional compatibility.
- New runtime/policy_capability.py for the narrow request/decision adapter.
- New tests/test_policy_capability.py using PolicyModule(None) and in-memory fake sinks only.
- docs/CAPABILITY_POLICY_OWNER_ARCHITECTURE.md, plans/status/acceptance record/index updates.

Read-only:
- runtime/window_manager_model.py, runtime/window_manager.py, runtime/workspace_service.py;
- runtime/resmgr_evidence.py;
- tests/test_window_manager_model.py, tests/test_window_manager_runtime.py, tests/test_workspace_service.py;
- tests/test_policy.py (static compatibility review only; existing tmp_path tests are filesystem-backed).

Explicitly forbidden:
- changing WindowManager/Workspace consumer decision schemas or reducers;
- direct PolicyModule calls from WindowManager/WorkspaceService;
- edits to Mainspace Gate, L5, filesystem services, Supervisor lifecycle, Graph Registry/Supervisor, InputRouter, DisplayBroker, Presentation or DisplayMapping;
- persistent grant storage, JSONL path-backed tests, network, IPC, process launch, device, kernel, VM/Guest or hardware work.

Any need to change a frozen consumer schema, introduce expiry semantics, or add persistent grants requires a new scope review.

## 6. D3D1 acceptance matrix

- One canonical PolicyModule authority; no duplicate policy state.
- Explicit typed grant/deny records with exact requester/capability/subject identity.
- Monotonic policy generation and idempotent grant/revoke behavior.
- Unknown/missing/malformed grants fail closed.
- Only allowlisted PO_WINDOW_* / PO_WORKSPACE_* points are queried.
- Exact request/fingerprint/requester/subject/issuer-generation binding in returned consumer decision values.
- Exact output types accepted by existing WindowManager and WorkspaceService guards.
- ALLOW_ONCE fails closed until single-use consumption exists.
- Revocation generation fences old decisions in both consumers.
- Bounded grant capacity rejects before mutation.
- Decision sink failures are diagnostic, not authorization.
- Pure in-memory tests only; no JSONL/file-backed PolicyModule construction.
- Selected WindowManager/Workspace regression remains green.

## 7. Evidence boundary

D3D0 is documentation/static-source review only. D3D1 is planned as an in-memory Python policy extension and adapter. It does not provide signed grants, external identity authentication, durable grant persistence, IPC, cross-process atomicity, kernel authorization, filesystem/device access control or hardware enforcement.
