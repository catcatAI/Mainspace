"""Pure in-memory tests for W4.11-D3D1 PolicyModule capability grants/adapter."""
from dataclasses import FrozenInstanceError, replace

import pytest

from runtime.policy import (
    CAPABILITY_POLICY_POINTS, CapabilityGrant, PolicyGrantOutcome,
    PolicyModule, PolicyReply,
)
from runtime.policy_capability import PolicyCapabilityAdapter, PolicyCapabilityError
from runtime.spatial_contracts import (
    AppInstanceRef, AppRuntimeState, DisplayMappingRef, LogicalRect,
    WindowRef, WorkspaceRef,
)
from runtime.window_manager import WindowManagerService
from runtime.window_manager_model import (
    CapabilityDecision, CapabilityDecisionKind, CapabilityId, ModelLimits,
    RequestRef, TransitionStatus, create_state,
)
from runtime.workspace_service import (
    WorkspaceCapabilityId, WorkspaceDecision, WorkspaceDecisionKind, WorkspaceMutationStatus,
    WorkspaceRequestRef, WorkspaceService,
)


POLICY_OWNER = "capability-policy"
WINDOW_OWNER = "window-manager"
APP_OWNER = "app-runtime"
WORKSPACE_OWNER = "workspace-service"
DISPLAY_OWNER = "display-mapping"
FOCUS_OWNER = "focus-policy"
SHELL_OWNER = "shell-composition"
PRESENTATION_OWNER = "presentation"
_SEQUENCE = 0


def make_policy(*, max_grants=16):
    return PolicyModule(None, owner_id=POLICY_OWNER, max_capability_grants=max_grants)


def grant(requester, capability, subject_owner, subject_id, *,
          requester_generation=1, subject_generation=1,
          outcome=PolicyGrantOutcome.ALLOW):
    return CapabilityGrant(
        requester, requester_generation, capability,
        subject_owner, subject_id, subject_generation, outcome,
    )


def window_request(name="1", *, source="app-runtime", source_generation=1,
                   target_generation=1):
    global _SEQUENCE
    _SEQUENCE += 1
    return RequestRef(
        f"wm-request-{name}", source, WINDOW_OWNER,
        f"wm-idem-{name}", f"wm-fingerprint-{name}",
        target_generation, "wm-model/2", source_generation, _SEQUENCE,
    )


def workspace_request(name="1", *, source="shell", source_generation=1,
                      target_generation=1):
    global _SEQUENCE
    _SEQUENCE += 1
    return WorkspaceRequestRef(
        f"ws-request-{name}", source, WORKSPACE_OWNER,
        f"ws-idem-{name}", f"ws-fingerprint-{name}",
        target_generation, "workspace-model/1", source_generation, _SEQUENCE,
    )


def test_policy_module_has_stable_owner_and_initial_generation():
    policy = make_policy()
    assert policy.owner_id == POLICY_OWNER
    assert policy.policy_generation == 1
    assert policy.max_capability_grants == 16


def test_policy_reply_keeps_legacy_four_positional_arguments():
    reply = PolicyReply("ALLOW", "legacy.policy", 5000, "legacy")
    assert reply.decision == "ALLOW"
    assert reply.policy_id == "legacy.policy"
    assert reply.ttl_ms == 5000
    assert reply.reason == "legacy"
    assert reply.policy_generation == 1
    assert reply.decision_id == ""
    assert reply.policy_owner == ""


def test_grant_is_immutable_and_requires_exact_registered_point():
    item = grant("app-runtime", CapabilityId.WINDOW_CREATE.value,
                 WINDOW_OWNER, "window-1")
    with pytest.raises(FrozenInstanceError):
        item.subject_id = "other"
    with pytest.raises(ValueError):
        grant("app-runtime", "PO_WINDOW_UNKNOWN", WINDOW_OWNER, "window-1")
    with pytest.raises(ValueError):
        grant("app-runtime", "PO_EXEC", WINDOW_OWNER, "window-1")


def test_capability_point_registry_matches_owner_enums():
    expected = {item.value for item in CapabilityId} | {item.value for item in WorkspaceCapabilityId}
    assert CAPABILITY_POLICY_POINTS == expected


def test_missing_capability_grant_defers():
    policy = make_policy()
    reply = policy.query(
        CapabilityId.WINDOW_CREATE.value,
        inputs={"requester_owner": "app-runtime", "requester_generation": 1,
                "subject_owner": WINDOW_OWNER, "subject_id": "window-1",
                "subject_generation": 1},
    )
    assert reply.decision == "DEFER"
    assert reply.policy_id.endswith(".ungranted")
    assert reply.policy_generation == 1


def test_unregistered_window_point_defers():
    policy = make_policy()
    reply = policy.query("PO_WINDOW_NOT_REGISTERED", inputs={
        "requester_owner": "app-runtime", "requester_generation": 1,
        "subject_owner": WINDOW_OWNER, "subject_id": "window-1",
        "subject_generation": 1,
    })
    assert reply.decision == "DEFER"
    assert reply.policy_id.endswith(".unregistered")


def test_exact_grant_allows_and_returns_policy_generation():
    policy = make_policy()
    item = grant("app-runtime", CapabilityId.WINDOW_CREATE.value,
                 WINDOW_OWNER, "window-1")
    generation = policy.set_capability_grant(item)
    assert generation == 2
    reply = policy.query(CapabilityId.WINDOW_CREATE.value, inputs={
        "requester_owner": item.requester_owner,
        "requester_generation": item.requester_generation,
        "subject_owner": item.subject_owner, "subject_id": item.subject_id,
        "subject_generation": item.subject_generation,
    })
    assert reply.decision == "ALLOW"
    assert reply.policy_generation == generation
    assert reply.policy_owner == POLICY_OWNER
    assert reply.decision_id


def test_exact_deny_grant_denies():
    policy = make_policy()
    item = grant("app-runtime", CapabilityId.WINDOW_CREATE.value,
                 WINDOW_OWNER, "window-1", outcome=PolicyGrantOutcome.DENY)
    policy.set_capability_grant(item)
    reply = policy.query(CapabilityId.WINDOW_CREATE.value, inputs={
        "requester_owner": item.requester_owner,
        "requester_generation": item.requester_generation,
        "subject_owner": item.subject_owner, "subject_id": item.subject_id,
        "subject_generation": item.subject_generation,
    })
    assert reply.decision == "DENY"


@pytest.mark.parametrize("field,value", [
    ("requester_owner", "other-app"),
    ("requester_generation", 2),
    ("subject_owner", "other-window-owner"),
    ("subject_id", "other-window"),
    ("subject_generation", 2),
])
def test_grant_does_not_match_any_changed_identity(field, value):
    policy = make_policy()
    item = grant("app-runtime", CapabilityId.WINDOW_CREATE.value,
                 WINDOW_OWNER, "window-1")
    policy.set_capability_grant(item)
    context = {
        "requester_owner": item.requester_owner,
        "requester_generation": item.requester_generation,
        "subject_owner": item.subject_owner, "subject_id": item.subject_id,
        "subject_generation": item.subject_generation,
    }
    context[field] = value
    assert policy.query(item.capability_id, inputs=context).decision == "DEFER"


def test_identical_grant_is_idempotent():
    policy = make_policy()
    item = grant("app-runtime", CapabilityId.WINDOW_CREATE.value,
                 WINDOW_OWNER, "window-1")
    assert policy.set_capability_grant(item) == 2
    assert policy.set_capability_grant(item) == 2
    assert policy.policy_generation == 2


def test_replacing_allow_with_deny_advances_generation():
    policy = make_policy()
    allow = grant("app-runtime", CapabilityId.WINDOW_CREATE.value,
                  WINDOW_OWNER, "window-1")
    deny = replace(allow, outcome=PolicyGrantOutcome.DENY)
    assert policy.set_capability_grant(allow) == 2
    assert policy.set_capability_grant(deny) == 3


def test_revoke_grant_advances_generation_and_fences_old_permission():
    policy = make_policy()
    item = grant("app-runtime", CapabilityId.WINDOW_CREATE.value,
                 WINDOW_OWNER, "window-1")
    policy.set_capability_grant(item)
    assert policy.revoke_capability_grant(item) == 3
    assert policy.revoke_capability_grant(item) == 3
    reply = policy.query(item.capability_id, inputs={
        "requester_owner": item.requester_owner,
        "requester_generation": item.requester_generation,
        "subject_owner": item.subject_owner, "subject_id": item.subject_id,
        "subject_generation": item.subject_generation,
    })
    assert reply.decision == "DEFER"
    assert reply.policy_generation == 3


def test_grant_capacity_refuses_before_mutation():
    policy = make_policy(max_grants=1)
    first = grant("app-runtime", CapabilityId.WINDOW_CREATE.value,
                  WINDOW_OWNER, "window-1")
    second = grant("app-runtime", CapabilityId.WINDOW_CLOSE.value,
                   WINDOW_OWNER, "window-1")
    policy.set_capability_grant(first)
    before = policy.policy_generation
    with pytest.raises(ValueError):
        policy.set_capability_grant(second)
    assert policy.policy_generation == before


def test_trust_mutations_advance_policy_generation_only_when_effective():
    policy = make_policy()
    assert policy.policy_generation == 1
    policy.trust("tool")
    assert policy.policy_generation == 2
    policy.trust("tool")
    assert policy.policy_generation == 2
    policy.revoke_trust("tool")
    assert policy.policy_generation == 3
    policy.revoke_trust("tool")
    assert policy.policy_generation == 3
    policy.deny("tool")
    assert policy.policy_generation == 4
    policy.deny("tool")
    assert policy.policy_generation == 4


def test_unknown_po_stays_deferred_and_unknown_non_po_legacy_allow_is_unchanged():
    policy = make_policy()
    assert policy.query("PO_UNKNOWN").decision == "DEFER"
    assert policy.query("LEGACY_UNKNOWN").decision == "ALLOW"


def test_policy_none_sink_does_not_write_files():
    policy = make_policy()
    reply = policy.query("PO_UNKNOWN")
    assert reply.decision == "DEFER"
    assert policy.last_decision_append is not None
    assert policy.last_decision_append.status.value == "not_configured"


def test_adapter_returns_exact_window_capability_decision_bound_to_request():
    policy = make_policy()
    req = window_request()
    subject = WindowRef(WINDOW_OWNER, "window-1", 1)
    policy.set_capability_grant(grant(req.source_owner, CapabilityId.WINDOW_CREATE.value,
                                      WINDOW_OWNER, subject.window_id))
    decision = PolicyCapabilityAdapter(policy).decide_window(
        req, CapabilityId.WINDOW_CREATE, subject,
    )
    assert type(decision) is CapabilityDecision
    assert decision.outcome == CapabilityDecisionKind.ALLOW
    assert decision.policy_owner == POLICY_OWNER
    assert decision.capability_generation == policy.policy_generation
    assert decision.request_id == req.request_id
    assert decision.request_fingerprint == req.fingerprint
    assert decision.requester_owner == req.source_owner
    assert decision.subject_id == subject.window_id


def test_adapter_missing_grant_returns_typed_defer():
    policy = make_policy()
    req = window_request()
    decision = PolicyCapabilityAdapter(policy).decide_window(
        req, CapabilityId.WINDOW_CREATE, WindowRef(WINDOW_OWNER, "window-1", 1),
    )
    assert type(decision) is CapabilityDecision
    assert decision.outcome == CapabilityDecisionKind.DEFER


def test_adapter_returns_exact_workspace_decision():
    policy = make_policy()
    req = workspace_request()
    subject = WorkspaceRef(WORKSPACE_OWNER, "workspace-2", 1)
    policy.set_capability_grant(grant(req.source_owner, WorkspaceCapabilityId.CREATE.value,
                                      WORKSPACE_OWNER, subject.workspace_id))
    decision = PolicyCapabilityAdapter(policy).decide_workspace(
        req, WorkspaceCapabilityId.CREATE, subject,
    )
    assert type(decision) is WorkspaceDecision
    assert decision.outcome == WorkspaceDecisionKind.ALLOW
    assert decision.issuer_owner == POLICY_OWNER
    assert decision.issuer_generation == policy.policy_generation


def test_adapter_allow_once_fails_closed(monkeypatch):
    policy = make_policy()
    monkeypatch.setattr(policy, "query", lambda *args, **kwargs:
                        PolicyReply("ALLOW_ONCE", "legacy.once", 100, "single-use"))
    req = window_request()
    decision = PolicyCapabilityAdapter(policy).decide_window(
        req, CapabilityId.WINDOW_CREATE, WindowRef(WINDOW_OWNER, "window-1", 1),
    )
    assert decision.outcome == CapabilityDecisionKind.DEFER


def test_adapter_query_exception_fails_closed(monkeypatch):
    policy = make_policy()
    monkeypatch.setattr(policy, "query", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("fail")))
    req = window_request()
    decision = PolicyCapabilityAdapter(policy).decide_window(
        req, CapabilityId.WINDOW_CREATE, WindowRef(WINDOW_OWNER, "window-1", 1),
    )
    assert decision.outcome == CapabilityDecisionKind.DEFER
    assert decision.reason_code == "policy.adapter.query_failed"


def test_adapter_rejects_wrong_request_type_and_unregistered_capability():
    policy = make_policy()
    adapter = PolicyCapabilityAdapter(policy)
    with pytest.raises(PolicyCapabilityError):
        adapter.decide_window(object(), CapabilityId.WINDOW_CREATE,
                              WindowRef(WINDOW_OWNER, "window-1", 1))
    with pytest.raises(PolicyCapabilityError):
        adapter.decide_window(window_request(), "PO_WINDOW_CREATE",
                              WindowRef(WINDOW_OWNER, "window-1", 1))


def test_adapter_rejects_request_subject_owner_mismatch():
    policy = make_policy()
    req = window_request()
    with pytest.raises(PolicyCapabilityError):
        PolicyCapabilityAdapter(policy).decide_window(
            req, CapabilityId.WINDOW_CREATE, WindowRef("foreign-owner", "window-1", 1),
        )


def test_adapter_decision_is_consumed_by_workspace_service():
    policy = make_policy()
    service = WorkspaceService(owner_id=WORKSPACE_OWNER, policy_owner=POLICY_OWNER,
                               initial_workspace_id="workspace-1")
    req = workspace_request("create")
    subject = WorkspaceRef(WORKSPACE_OWNER, "workspace-2", 1)
    policy.set_capability_grant(grant(req.source_owner, WorkspaceCapabilityId.CREATE.value,
                                      WORKSPACE_OWNER, subject.workspace_id))
    decision = PolicyCapabilityAdapter(policy).decide_workspace(
        req, WorkspaceCapabilityId.CREATE, subject,
    )
    service.update_policy_generation(source_owner=POLICY_OWNER,
                                     generation=policy.policy_generation)
    result = service.create_workspace(req, decision, subject.workspace_id, "Workspace 2")
    assert result.status == WorkspaceMutationStatus.ACCEPTED
    assert result.workspace_ref == subject


def test_adapter_decision_is_consumed_by_window_manager():
    policy = make_policy()
    ws = WorkspaceRef("workspace-service", "workspace-1", 1)
    display = DisplayMappingRef(DISPLAY_OWNER, "display-1", 1)
    state = create_state(
        window_owner=WINDOW_OWNER, app_runtime_owner=APP_OWNER,
        workspace_owner=WORKSPACE_OWNER, display_owner=DISPLAY_OWNER,
        policy_owner=POLICY_OWNER, focus_owner=FOCUS_OWNER,
        shell_owner=SHELL_OWNER, presentation_owner=PRESENTATION_OWNER,
        workspaces=(ws,), mappings=(display,), active_workspace=ws,
        capability_policy_generation=policy.policy_generation,
        limits=ModelLimits(),
    )
    service = WindowManagerService(state)
    req = window_request("create")
    app = AppInstanceRef(APP_OWNER, "app-instance-1", 1, "calculator", "1")
    window = WindowRef(WINDOW_OWNER, "window-1", 1)
    geometry = LogicalRect("desktop", 0, 0, 640, 480, display)
    policy.set_capability_grant(grant(req.source_owner, CapabilityId.WINDOW_CREATE.value,
                                      WINDOW_OWNER, window.window_id))
    decision = PolicyCapabilityAdapter(policy).decide_window(
        req, CapabilityId.WINDOW_CREATE, window,
    )
    service.update_capability_policy_generation(source_owner=POLICY_OWNER,
                                                 generation=policy.policy_generation)
    result = service.create_window(req, decision, window, app, ws, geometry,
                                   AppRuntimeState.RUNNING)
    assert result.transition.status == TransitionStatus.ACCEPTED


def test_revoked_policy_generation_makes_old_consumer_decision_stale():
    policy = make_policy()
    req = window_request("revocation")
    subject = WindowRef(WINDOW_OWNER, "window-revoked", 1)
    item = grant(req.source_owner, CapabilityId.WINDOW_CREATE.value,
                 WINDOW_OWNER, subject.window_id)
    policy.set_capability_grant(item)
    old = PolicyCapabilityAdapter(policy).decide_window(req, CapabilityId.WINDOW_CREATE, subject)
    policy.revoke_capability_grant(item)
    fresh = PolicyCapabilityAdapter(policy).decide_window(
        window_request("after-revoke"), CapabilityId.WINDOW_CREATE, subject,
    )
    assert old.capability_generation < fresh.capability_generation
    assert old.outcome == CapabilityDecisionKind.ALLOW
    assert fresh.outcome == CapabilityDecisionKind.DEFER
