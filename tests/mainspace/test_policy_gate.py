from types import SimpleNamespace

import pytest

from runtime.contract.errors import MsError, code_of
from runtime.contract.gate import GateCall, GateResult
from runtime.contract.handle import RIGHT_READ
from runtime.mainspace import Mainspace, Namespace, ObjectType


class SelectivePolicy:
    def __init__(self, decisions=None, raise_points=None):
        self.decisions = decisions or {}
        self.raise_points = set(raise_points or ())
        self.calls = []

    def query(self, point, **kwargs):
        self.calls.append((point, kwargs))
        if point in self.raise_points:
            raise RuntimeError("synthetic policy failure")
        return SimpleNamespace(decision=self.decisions.get(point, "ALLOW"),
                               policy_id=f"test.{point}", ttl_ms=0)


def _registered(ms, gate_id=70, handler=None, decision="ALLOW"):
    calls = []
    def run(call, ctx):
        calls.append((call, ctx))
        return GateResult(status=0)
    ms.register_service(
        gate_id, handler or run,
        {0: (0, RIGHT_READ)},
        {0: ("PO_HANDLE_USE", "", 0)},
    )
    return calls


def test_gate_policy_deny_blocks_handler_and_releases_lease():
    policy = SelectivePolicy({"PO_HANDLE_USE": "DENY"})
    ms = Mainspace(policy=policy)
    job = ms.create_job("deny-job")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "f", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    calls = _registered(ms)

    result = ms.gate(GateCall(gate_id=70, method=0, args=[handle, 0, 0, 0]), job_id=job)
    assert result.status == code_of(MsError.MS_E_POLICY)
    assert calls == []
    assert ms.handle_tables[job].inspect(handle).refcount == 0
    assert ms.get_object(obj.obj_id) is not None


@pytest.mark.parametrize("decision", ["DEFER", "UNRECOGNIZED"])
def test_gate_policy_defer_or_unknown_decision_fails_closed(decision):
    policy = SelectivePolicy({"PO_HANDLE_USE": decision})
    ms = Mainspace(policy=policy)
    job = ms.create_job("defer-job")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "f", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    calls = _registered(ms)

    result = ms.gate(GateCall(gate_id=70, method=0, args=[handle, 0, 0, 0]), job_id=job)
    assert result.status == code_of(MsError.MS_E_POLICY)
    assert calls == []
    assert ms.handle_tables[job].inspect(handle).refcount == 0


def test_gate_policy_exception_fails_closed():
    policy = SelectivePolicy(raise_points={"PO_HANDLE_USE"})
    ms = Mainspace(policy=policy)
    job = ms.create_job("policy-exception")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "f", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    calls = _registered(ms)

    result = ms.gate(GateCall(gate_id=70, method=0, args=[handle, 0, 0, 0]), job_id=job)
    assert result.status == code_of(MsError.MS_E_POLICY)
    assert calls == []
    assert ms.handle_tables[job].inspect(handle).refcount == 0


def test_allow_once_is_per_operation_and_not_cached():
    policy = SelectivePolicy({"PO_HANDLE_USE": "ALLOW_ONCE"})
    ms = Mainspace(policy=policy)
    job = ms.create_job("once-job")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "f", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    calls = _registered(ms)

    for _ in range(2):
        result = ms.gate(GateCall(gate_id=70, method=0, args=[handle, 0, 0, 0]), job_id=job)
        assert result.ok
    assert len(calls) == 2
    assert [point for point, _ in policy.calls].count("PO_HANDLE_USE") == 2


def test_policy_uses_trusted_job_persona_not_gate_supplied_persona():
    policy = SelectivePolicy()
    ms = Mainspace(policy=policy)
    job = ms.create_job("persona-job", persona_id="trusted-persona")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "f", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    _registered(ms)

    result = ms.gate(
        GateCall(gate_id=70, method=0, args=[handle, 0, 0, 0], persona_tag=0xDEADBEEF),
        job_id=job, persona="spoofed-persona",
    )
    assert result.ok
    gate_call = [kwargs for point, kwargs in policy.calls if point == "PO_HANDLE_USE"][-1]
    assert gate_call["persona"] == "trusted-persona"


def test_handle_grant_close_and_job_destroy_policy_denials_fail_closed():
    policy = SelectivePolicy({"PO_HANDLE_GRANT": "DENY"})
    ms = Mainspace(policy=policy)
    job = ms.create_job("policy-ops")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "f", job_id=job)
    assert ms.grant_handle(obj.obj_id, job, RIGHT_READ) == 0

    policy.decisions = {"PO_HANDLE_GRANT": "ALLOW", "PO_HANDLE_CLOSE": "DENY"}
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    assert handle != 0
    closed = ms.close_handle(handle, job)
    assert closed.status == code_of(MsError.MS_E_POLICY)
    assert ms.handle_tables[job].inspect(handle).state.value == "VALID"

    policy.decisions = {"PO_JOB_DESTROY": "DENY"}
    assert ms.destroy_job(job) is False
    assert ms.job_states[job] == "ACTIVE"


def test_object_creation_policy_denial_is_not_silently_ignored():
    policy = SelectivePolicy({"PO_OBJECT_CREATE": "DENY"})
    ms = Mainspace(policy=policy)
    job = ms.create_job("create-denied")
    with pytest.raises(PermissionError, match="MS_E_POLICY"):
        ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "blocked", job_id=job)


def test_unknown_gate_policy_point_is_fail_closed():
    from runtime.policy import PolicyModule

    ms = Mainspace(policy=PolicyModule(None))
    job = ms.create_job("unknown-point")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "f", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    calls = []
    def handler(_call, _ctx):
        calls.append(True)
        return GateResult(status=0)
    ms.register_service(
        71, handler, {0: (0, RIGHT_READ)},
        {0: ("PO_UNDECLARED_GATE_OPERATION", "", 0)},
    )
    result = ms.gate(GateCall(gate_id=71, method=0, args=[handle, 0, 0, 0]), job_id=job)
    assert result.status == code_of(MsError.MS_E_POLICY)
    assert calls == []
