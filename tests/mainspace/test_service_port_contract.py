from runtime.contract.errors import MsError, code_of
from runtime.contract.gate import GateCall, GateResult
from runtime.contract.handle import RIGHT_READ
from runtime.mainspace import Mainspace, Namespace, ObjectType
from runtime.services.objects import (
    GATE_OBJECT, METHOD_CLOSE, METHOD_LOOKUP, METHOD_OPEN,
    METHOD_OPEN_WITH_RIGHTS, make_handler,
)


class Policy:
    def __init__(self, deny_close=False):
        self.deny_close = deny_close
        self.points = []

    def query(self, point, **kwargs):
        self.points.append(point)
        class Reply:
            pass
        reply = Reply()
        reply.decision = "DENY" if self.deny_close and point == "PO_HANDLE_CLOSE" else "ALLOW"
        return reply


def test_gate_handler_context_exposes_scoped_port_not_mainspace():
    ms = Mainspace(policy=Policy())
    job = ms.create_job("service-port-context")
    observed = {}

    def handler(call, ctx):
        observed.update(ctx)
        assert ctx["service"].job_id == job
        assert ctx["service"].inspect_handle(12345) is None
        return GateResult(status=0)

    ms.register_service(91, handler, {}, {7: ("PO_HANDLE_USE", "", 0)})
    result = ms.gate(GateCall(gate_id=91, method=7), job_id=job)
    assert result.ok
    assert "mainspace" not in observed
    assert set(observed) == {"job_id", "tenant_id", "persona", "service"}


def test_builtin_object_service_uses_job_scoped_port_and_gate_checked_close():
    policy = Policy()
    ms = Mainspace(policy=policy)
    job = ms.create_job("service-port-object")
    ms.register_service(GATE_OBJECT, make_handler(ms))

    opened = ms.gate(GateCall(gate_id=GATE_OBJECT, method=METHOD_OPEN,
                              args=[[ObjectType.FILE].index(ObjectType.FILE), [Namespace.PER_JOB].index(Namespace.PER_JOB), 0, 0]),
                    job_id=job)
    assert opened.ok and opened.handle_out

    looked_up = ms.gate(GateCall(gate_id=GATE_OBJECT, method=METHOD_LOOKUP,
                                 args=[opened.handle_out, 0, 0, 0]), job_id=job)
    assert looked_up.ok
    before = policy.points.count("PO_HANDLE_CLOSE")
    closed = ms.gate(GateCall(gate_id=GATE_OBJECT, method=METHOD_CLOSE,
                              args=[opened.handle_out, 0, 0, 0]), job_id=job)
    assert closed.ok
    assert policy.points.count("PO_HANDLE_CLOSE") == before + 1


def test_untrusted_close_authorization_does_not_bypass_policy():
    policy = Policy(deny_close=True)
    ms = Mainspace(policy=policy)
    job = ms.create_job("service-port-denied-close")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "denied",
                           job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    port = ms.service_port().for_job(job)

    result = port.close_handle(handle, authorization=object())
    assert result.status == code_of(MsError.MS_E_POLICY)
    assert ms.inspect_handle(handle, job) is not None


def test_service_port_cannot_be_rebound_to_another_job():
    ms = Mainspace(policy=Policy())
    ms.create_job("service-port-a")
    ms.create_job("service-port-b")
    port = ms.service_port().for_job("service-port-a")
    try:
        port.for_job("service-port-b")
    except PermissionError:
        pass
    else:
        raise AssertionError("job-bound service port was rebound")


def test_legacy_policy_checked_boolean_is_removed():
    ms = Mainspace(policy=Policy())
    job = ms.create_job("service-port-no-boolean")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "legacy-flag",
                           job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    try:
        ms.close_handle(handle, job, policy_checked=True)
    except TypeError:
        pass
    else:
        raise AssertionError("legacy boolean bypass must not remain callable")


def test_observation_facade_is_detached_and_recursively_read_only():
    ms = Mainspace(policy=Policy())
    job = ms.create_job("service-port-observe")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "observed",
                           data={"nested": {"items": [1, 2]}}, job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)

    observed = ms.observe()
    assert job in observed.jobs
    assert observed.job_states[job] == "ACTIVE"
    assert observed.objects[0].obj_id == obj.obj_id
    assert observed.handles_by_job[job][0].encode() == handle

    try:
        observed.job_states[job] = "DESTROYED"
    except TypeError:
        pass
    else:
        raise AssertionError("job state observation must be immutable")
    try:
        observed.objects[0].data["nested"]["items"] = (9,)
    except TypeError:
        pass
    else:
        raise AssertionError("nested object observation must be immutable")
    assert ms.observe().job_states[job] == "ACTIVE"


def test_service_port_does_not_expose_owner_maps_or_policy_objects():
    ms = Mainspace(policy=Policy())
    ms.create_job("service-port-shape")
    port = ms.service_port().for_job("service-port-shape")
    for forbidden in ("objects", "handle_tables", "jobs", "policy", "sticky", "services"):
        assert not hasattr(port, forbidden)


def test_job_scoped_port_cannot_read_update_or_discard_another_jobs_object():
    ms = Mainspace(policy=Policy())
    job_a = ms.create_job("service-port-owner-a")
    job_b = ms.create_job("service-port-owner-b")
    owned = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "owned-by-a",
                             data={"value": 1}, job_id=job_a)
    port_b = ms.service_port().for_job(job_b)

    assert port_b.read_object_data(owned.obj_id) is None
    assert not port_b.update_object_data(owned.obj_id, {"value": 2})
    assert not port_b.discard_unreferenced_object(owned.obj_id)
    assert ms.read_object_data(owned.obj_id)["value"] == 1
    assert ms.get_object(owned.obj_id) is not None


def test_mainspace_sticky_scope_and_nonzero_declared_handle_argument_index():
    policy = Policy()
    ms = Mainspace(policy=policy)
    job_a = ms.create_job("sticky-job-a")
    job_b = ms.create_job("sticky-job-b")
    obj_a = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "sticky-a", job_id=job_a)
    obj_b = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "sticky-b", job_id=job_b)
    handle_a = ms.grant_handle(obj_a.obj_id, job_a, RIGHT_READ)
    handle_b = ms.grant_handle(obj_b.obj_id, job_b, RIGHT_READ)
    assert (handle_a >> 32) == (handle_b >> 32) == 1
    assert (handle_a & 0xffffffff) == (handle_b & 0xffffffff) == 1

    def handler(call, ctx):
        assert ctx["service"].inspect_handle(call.args[2]) is not None
        return GateResult(status=0)

    ms.register_service(92, handler, {5: (2, RIGHT_READ)},
                       {5: ("PO_HANDLE_USE", "", 0)})
    args_a = [111, 222, handle_a, 444]
    args_b = [111, 222, handle_b, 444]
    for _ in range(2):
        assert ms.gate(GateCall(gate_id=92, method=5, cookie=55, args=args_a), job_id=job_a).ok
    assert ms.gate(GateCall(gate_id=92, method=5, cookie=55, args=args_b), job_id=job_b).ok

    stats = ms.sticky.snapshot_stats()
    assert stats["hit"] >= 1
    entries = ms.sticky.snapshot_entries()
    scoped = [e for e in entries if e.cookie == 55 and e.handle_generation == 1]
    assert len(scoped) == 2
    assert {e.job_id for e in scoped} == {job_a, job_b}
    assert {e.table_id for e in scoped} == {
        ms.handle_tables[job_a].identity, ms.handle_tables[job_b].identity,
    }

    assert ms.close_handle(handle_a, job_a).ok
    remaining = [e for e in ms.sticky.snapshot_entries() if e.cookie == 55]
    assert len(remaining) == 1 and remaining[0].job_id == job_b
