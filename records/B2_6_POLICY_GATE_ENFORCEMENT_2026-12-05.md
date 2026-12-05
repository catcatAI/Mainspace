# B2.6 — Fail-Closed Policy Integration

**Status:** First implementation complete in working tree; not committed.

## Enforcement paths

- Mainspace._policy_allows is the single decision adapter for Gate/object/handle/job policy calls.
- Only ALLOW and ALLOW_ONCE proceed. ALLOW_ONCE is evaluated per operation and is not cached.
- DENY, DEFER, unknown decision values and policy exceptions fail closed.
- Gate service registration now includes supported method IDs, handle argument/right contracts and explicit policy point metadata.
- A registered method with a handle contract but no policy point is rejected with MS_E_POLICY.
- An unsupported method ID is rejected with MS_E_NOTSUP before handler invocation.
- Gate uses server-side job tenant/persona metadata. GateCall.persona_tag and the caller-supplied persona parameter do not override trusted identity.
- create_object checks PO_OBJECT_CREATE.
- grant_handle checks namespace access and PO_HANDLE_GRANT.
- close_handle checks PO_HANDLE_CLOSE unless the Gate dispatcher has already checked that point.
- destroy_job checks PO_JOB_DESTROY before changing job state.
- FS, Mem and Object handlers declare explicit policy points for supported methods.
- PolicyModule now has explicit baseline rules for object create, handle grant/use/close, shared-memory alloc/free, sandbox stat and job destroy. Unknown PO_* points still DEFER.

## Tests

- DENY blocks handler invocation and releases the operation lease.
- DEFER and unknown decision strings fail closed.
- Policy exceptions fail closed.
- ALLOW_ONCE is queried independently for every operation.
- Forged GateCall.persona_tag and caller persona cannot override job persona.
- Handle grant, close, object creation and job destruction policy denials do not mutate state.
- Unknown policy points fail closed.
- Policy baseline rules require complete object/rights context.
- Policy + Mainspace + Handle + Wire Gate + metrics + benchmark + L5 Translator focused suite: **85 passed**.

## Remaining limitations

- Baseline rules are deterministic in-process policy, not a separate policy broker or human approval workflow.
- PO_OBJECT_REVOKE and tenant administration policy are not yet wired.
- Policy decision IDs are not propagated into GateResult.policy_id (the current GateResult field is numeric while PolicyReply.policy_id is textual).
- Mainspace and HandleTable are not thread-safe; B2.8.
- MemService FREE still performs premature slot deletion before final object finalization; B2.7.
