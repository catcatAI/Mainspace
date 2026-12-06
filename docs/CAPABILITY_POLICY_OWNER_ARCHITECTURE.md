# Capability Policy Owner Architecture — W4.11-D3D1

**Status:** ACCEPTED — bounded in-memory grant authority and typed consumer adapter  
**Canonical authority:** runtime/policy.py — PolicyModule  
**Adapter:** runtime/policy_capability.py  
**Tests:** tests/test_policy_capability.py  
**Scope authority:** docs/CAPABILITY_POLICY_OWNER_SCOPE.md  
**Next:** W4.11-D3E0A — FocusTarget / FocusScope shared contract extension scope review

## 1. Role and ownership

PolicyModule remains the one canonical mutable policy authority. It owns:
- stable policy owner ID;
- execution trust/deny state;
- exact WindowManager/Workspace capability grants and denials;
- monotonic policy generation;
- policy point evaluation and explainable PolicyReply;
- decision evidence through the existing injected DecisionSink.

PolicyCapabilityAdapter is a narrow translation seam. It accepts typed consumer requests, calls allowlisted PolicyModule policy points and returns the exact decision value types already consumed by WindowManager and WorkspaceService. It owns no grants, rules, policy generation, consumer state or evidence store.

WindowManager and WorkspaceService remain decision consumers. They do not call PolicyModule directly and do not infer authorization from UI or active selection.

## 2. Exact grant model

CapabilityGrant is immutable and binds:
- requester owner and generation;
- registered capability point ID;
- subject owner, ID and generation;
- outcome ALLOW or DENY.

The grant key is the exact tuple of those identity fields. There are no wildcard owners, wildcard generations, wildcard subjects or implicit trust inheritance.

Registered policy points are exactly:
- WindowManager: PO_WINDOW_CREATE, PO_WINDOW_ACTIVATE, PO_WINDOW_MOVE, PO_WINDOW_VISIBILITY_SET, PO_WINDOW_CLOSE, PO_WINDOW_RESTORE, PO_WINDOW_QUERY.
- Workspace: PO_WORKSPACE_CREATE, PO_WORKSPACE_SELECT, PO_WORKSPACE_REORDER.

Only an exact grant match can return ALLOW or DENY. Missing grants, malformed context and unregistered points return DEFER. Unknown PO_* remains DEFER. The legacy unknown non-PO default behavior is preserved, but the adapter never accepts or calls non-PO points.

## 3. Generation and revocation

PolicyModule starts at generation 1. An effective grant add/change/revoke advances policy_generation exactly once. Repeating an identical grant or revoking an absent grant does not advance it. Effective execution trust/deny/revoke mutations also advance the same policy generation so previously issued consumer decisions become stale.

The adapter copies the current PolicyModule generation into the consumer decision:
- WindowManager CapabilityDecision.capability_generation;
- WorkspaceDecision.issuer_generation.

After policy changes, the caller must explicitly propagate the new generation through the existing WindowManager and WorkspaceService owner-generation update APIs. Old decisions then fail closed. The adapter never mutates either consumer.

PolicyReply.ttl_ms remains legacy metadata and is not treated as a lease/expiry because consumer decision schemas do not carry an expiry field. ALLOW_ONCE maps to DEFER until a single-use consumption protocol is separately specified.

## 4. Typed adapter behavior

For WindowManager, the adapter accepts wm-model/2 RequestRef, registered CapabilityId and exact WindowRef. It checks target-owner identity, queries the corresponding PO_WINDOW_* point and returns the exact CapabilityDecision type bound to policy owner/generation, request ID/fingerprint, requester, capability and subject.

For Workspace, it accepts workspace-model/1 WorkspaceRequestRef, registered WorkspaceCapabilityId and exact WorkspaceRef. It returns the exact WorkspaceDecision type with the same binding guarantees.

Request target generation and policy generation are still independently validated by the receiving canonical consumer. The adapter does not bypass consumer guards or commit reducers.

Query exceptions, untyped replies, ALLOW_ONCE and unknown future decision values fail closed as DEFER. The existing DecisionSink receipt remains diagnostic evidence; sink failure cannot convert a DENY/DEFER into ALLOW or make evidence persistence an authorization prerequisite.

## 5. Bounds and concurrency

- Maximum retained capability grants: 1,024.
- Maximum UTF-8 bytes per grant owner/capability/subject identifier: 256.
- Requester and subject generations must be positive integers; bool is not accepted as an integer.
- PolicyModule's existing process-local RLock serializes grant changes, trust changes and queries.
- Capacity refusal occurs before grant mutation.
- Grants are in-memory only. Restart/reconstruction has no retained grant unless a separate persistence contract is designed; default is fail closed.

## 6. Compatibility and evidence

- PolicyReply preserves its original first four positional fields: decision, policy_id, ttl_ms, reason. Owner/generation/decision identity metadata is additive.
- Existing non-capability policy point behavior is preserved.
- PolicyModule(None) returns NOT_CONFIGURED evidence receipts without opening a file. D3D1 tests use this form and in-memory fakes only.
- A path-backed DecisionSink remains a separately configured existing capability and is not exercised by D3D1 tests.
- No consumer decision schema/reducer, Mainspace Gate, L5, filesystem, Supervisor, Graph, Input, Display, Presentation or hardware source was changed.

## 7. Evidence boundary

D3D1 is an in-process Python policy model and adapter. It does not provide durable grant storage, signed grants, external identity authentication, IPC, cross-process atomicity, kernel authorization, filesystem/device access control or hardware enforcement.
