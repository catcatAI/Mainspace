from runtime.contract.gate import GateCall, GateResult
from runtime.contract.errors import MsError, code_of
from runtime.contract.handle import HandleState, RIGHT_READ, RIGHT_WRITE
from runtime.mainspace import Mainspace, ObjectType, Namespace
from runtime.services.objects import GATE_OBJECT, METHOD_OPEN, METHOD_CLOSE, METHOD_LOOKUP, make_handler


def setup_ms():
    ms = Mainspace()
    ms.register_service(GATE_OBJECT, make_handler(ms))
    return ms


def test_open_returns_handle():
    ms = setup_ms()
    job = ms.create_job("job1")
    r = ms.gate(GateCall(gate_id=GATE_OBJECT, method=METHOD_OPEN, args=[0, 0, 0, 0]), job_id=job)
    assert r.ok
    assert r.handle_out != 0


def test_close_and_stale():
    ms = setup_ms()
    job = ms.create_job("job1")
    r = ms.gate(GateCall(gate_id=GATE_OBJECT, method=METHOD_OPEN, args=[0, 0, 0, 0]), job_id=job)
    h = r.handle_out
    r2 = ms.gate(GateCall(gate_id=GATE_OBJECT, method=METHOD_CLOSE, args=[h, 0, 0, 0]), job_id=job)
    assert r2.ok
    r3 = ms.gate(GateCall(gate_id=GATE_OBJECT, method=METHOD_LOOKUP, args=[h, 0, 0, 0]), job_id=job)
    assert r3.status == code_of(MsError.MS_E_STALE_HANDLE)


def test_notsup_gate():
    ms = setup_ms()
    ms.create_job("job1")
    r = ms.gate(GateCall(gate_id=999, method=0), job_id="job1")
    assert r.status == code_of(MsError.MS_E_NOTSUP)


def test_per_job_names_are_scoped_and_same_scope_duplicates_rejected():
    import pytest

    ms = Mainspace()
    job_a = ms.create_job("job-a")
    job_b = ms.create_job("job-b")
    a = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "same", job_id=job_a)
    b = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "same", job_id=job_b)

    assert a.obj_id != b.obj_id
    assert ms.find_object(Namespace.PER_JOB, "same", job_id=job_a).obj_id == a.obj_id
    assert ms.find_object(Namespace.PER_JOB, "same", job_id=job_b).obj_id == b.obj_id
    with pytest.raises(ValueError, match="already exists"):
        ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "same", job_id=job_a)
    assert ms.grant_handle(a.obj_id, job_b, RIGHT_READ) == 0


def test_per_job_creation_requires_existing_owner():
    import pytest

    ms = Mainspace()
    with pytest.raises(ValueError, match="existing owner job"):
        ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "orphan")


def test_per_tenant_scope_is_derived_from_trusted_job_metadata():
    ms = Mainspace()
    a = ms.create_job("a", tenant_id="tenant-1")
    b = ms.create_job("b", tenant_id="tenant-1")
    c = ms.create_job("c", tenant_id="tenant-2")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_TENANT, "shared", job_id=a)

    assert ms.find_object(Namespace.PER_TENANT, "shared", job_id=b).obj_id == obj.obj_id
    assert ms.find_object(Namespace.PER_TENANT, "shared", job_id=c) is None
    assert ms.grant_handle(obj.obj_id, b, RIGHT_READ) != 0
    assert ms.grant_handle(obj.obj_id, c, RIGHT_READ) == 0


def test_per_tenant_creation_without_tenant_fails_closed():
    import pytest

    ms = Mainspace()
    job = ms.create_job("job-without-tenant")
    with pytest.raises(ValueError, match="requires tenant_id"):
        ms.create_object(ObjectType.FILE, Namespace.PER_TENANT, "x", job_id=job)


def test_persona_private_scope_is_enforced():
    import pytest

    ms = Mainspace()
    a = ms.create_job("a", persona_id="persona-a")
    b = ms.create_job("b", persona_id="persona-b")
    obj = ms.create_object(ObjectType.FILE, Namespace.PERSONA_PRIVATE, "private", job_id=a)

    assert ms.find_object(Namespace.PERSONA_PRIVATE, "private", job_id=a).obj_id == obj.obj_id
    assert ms.find_object(Namespace.PERSONA_PRIVATE, "private", job_id=b) is None
    assert ms.grant_handle(obj.obj_id, b, RIGHT_READ) == 0
    with pytest.raises(ValueError, match="requires persona_id"):
        ms.create_object(ObjectType.FILE, Namespace.PERSONA_PRIVATE, "missing")


def test_global_ro_only_allows_read_grants():
    ms = Mainspace()
    job = ms.create_job("reader")
    obj = ms.create_object(ObjectType.FILE, Namespace.GLOBAL_RO, "catalog")
    assert ms.find_object(Namespace.GLOBAL_RO, "catalog").obj_id == obj.obj_id
    assert ms.grant_handle(obj.obj_id, job, RIGHT_READ) != 0
    assert ms.grant_handle(obj.obj_id, job, RIGHT_READ | RIGHT_WRITE) == 0
    assert ms.grant_handle(obj.obj_id, job, RIGHT_READ | (1 << 30)) == 0


def test_namespace_owner_is_immutable_and_job_metadata_is_stable():
    import pytest

    ms = Mainspace()
    job = ms.create_job("tenant-job", tenant_id="tenant-a", persona_id="cat")
    assert ms.create_job("tenant-job") == job
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_TENANT, "owned", job_id=job)
    with pytest.raises(AttributeError):
        obj.owner_id = "tenant-b"
    with pytest.raises(ValueError, match="tenant identity"):
        ms.create_job("tenant-job", tenant_id="tenant-b")
    with pytest.raises(ValueError, match="does not match"):
        ms.create_object(ObjectType.FILE, Namespace.PER_TENANT, "spoof", job_id=job,
                         tenant_id="tenant-b")


def test_shared_object_survives_one_handle_close_until_last_reference():
    ms = Mainspace()
    job_a = ms.create_job("a", tenant_id="tenant")
    job_b = ms.create_job("b", tenant_id="tenant")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_TENANT, "shared", job_id=job_a)
    handle_a = ms.grant_handle(obj.obj_id, job_a, RIGHT_READ)
    handle_b = ms.grant_handle(obj.obj_id, job_b, RIGHT_READ)
    assert handle_a and handle_b
    assert ms.object_refs[obj.obj_id] == {(job_a, handle_a), (job_b, handle_b)}

    assert ms.close_handle(handle_a, job_a).ok
    assert ms.get_object(obj.obj_id) is not None
    assert ms.handle_tables[job_b].inspect(handle_b).state == HandleState.VALID
    assert ms.find_object(Namespace.PER_TENANT, "shared", job_id=job_b).obj_id == obj.obj_id

    assert ms.close_handle(handle_b, job_b).ok
    assert ms.get_object(obj.obj_id) is None
    assert ms.find_object(Namespace.PER_TENANT, "shared", job_id=job_b) is None
    assert obj.obj_id not in ms.object_refs


def test_destroy_job_detaches_only_its_own_object_references():
    ms = Mainspace()
    job_a = ms.create_job("a", tenant_id="tenant")
    job_b = ms.create_job("b", tenant_id="tenant")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_TENANT, "shared", job_id=job_a)
    handle_a = ms.grant_handle(obj.obj_id, job_a, RIGHT_READ)
    handle_b = ms.grant_handle(obj.obj_id, job_b, RIGHT_READ)

    ms.destroy_job(job_a)
    assert job_a not in ms.jobs
    assert ms.get_object(obj.obj_id) is not None
    assert ms.handle_tables[job_b].inspect(handle_b).state == HandleState.VALID
    assert ms.object_refs[obj.obj_id] == {(job_b, handle_b)}


def test_destroy_job_waits_for_handle_reference_to_drain_before_finalizing():
    ms = Mainspace()
    job = ms.create_job("job")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "active", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    lease, err = ms.handle_tables[job].acquire(handle)
    assert err is None

    ms.destroy_job(job)
    assert job in ms.jobs
    assert job in ms.draining_jobs
    assert ms.get_object(obj.obj_id) is not None
    assert ms.grant_handle(obj.obj_id, job, RIGHT_READ) == 0

    assert ms.handle_tables[job].release(lease) is True
    assert ms.reap_job(job) is True
    assert job not in ms.jobs
    assert ms.get_object(obj.obj_id) is None


def test_gate_operation_lease_pins_object_until_handler_finishes():
    import threading

    ms = Mainspace()
    job = ms.create_job("lease-job")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "leased", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    entered = threading.Event()
    resume = threading.Event()

    def handler(call, ctx):
        assert ctx["handle_lease"].object_ref == obj.obj_id
        entered.set()
        assert resume.wait(2)
        return GateResult(status=0)

    ms.register_service(90, handler, {0: (0, RIGHT_READ)}, {0: ("PO_HANDLE_USE", "", 0)})
    result = []
    worker = threading.Thread(
        target=lambda: result.append(ms.gate(GateCall(gate_id=90, method=0,
                                                       args=[handle, 0, 0, 0]), job_id=job))
    )
    worker.start()
    assert entered.wait(2)

    closed = ms.close_handle(handle, job)
    assert closed.ok
    assert ms.get_object(obj.obj_id) is not None
    assert ms.handle_tables[job].inspect(handle).state == HandleState.CLOSING

    rejected = ms.gate(GateCall(gate_id=90, method=0, args=[handle, 0, 0, 0]), job_id=job)
    assert rejected.status == code_of(MsError.MS_E_STALE_HANDLE)

    resume.set()
    worker.join(2)
    assert not worker.is_alive()
    assert result and result[0].ok
    assert ms.get_object(obj.obj_id) is None


def test_gate_handler_exception_still_releases_operation_lease():
    ms = Mainspace()
    job = ms.create_job("exception-job")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "exception", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)

    def handler(_call, _ctx):
        raise RuntimeError("synthetic handler failure")

    ms.register_service(91, handler, {0: (0, RIGHT_READ)}, {0: ("PO_HANDLE_USE", "", 0)})
    result = ms.gate(GateCall(gate_id=91, method=0, args=[handle, 0, 0, 0]), job_id=job)
    assert result.status == code_of(MsError.MS_E_IO)
    view = ms.handle_tables[job].inspect(handle)
    assert view.refcount == 0
    assert view.state == HandleState.VALID
    assert ms.close_handle(handle, job).ok
    assert ms.get_object(obj.obj_id) is None


def test_gate_lease_release_completes_draining_job_automatically():
    import threading

    ms = Mainspace()
    job = ms.create_job("drain-gate-job")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "drain", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    entered = threading.Event()
    resume = threading.Event()

    def handler(_call, _ctx):
        entered.set()
        assert resume.wait(2)
        return GateResult(status=0)

    ms.register_service(92, handler, {0: (0, RIGHT_READ)}, {0: ("PO_HANDLE_USE", "", 0)})
    worker = threading.Thread(
        target=lambda: ms.gate(GateCall(gate_id=92, method=0,
                                        args=[handle, 0, 0, 0]), job_id=job)
    )
    worker.start()
    assert entered.wait(2)
    ms.destroy_job(job)
    assert job in ms.draining_jobs
    assert ms.get_object(obj.obj_id) is not None
    resume.set()
    worker.join(2)
    assert not worker.is_alive()
    assert job not in ms.jobs
    assert job not in ms.draining_jobs
    assert ms.get_object(obj.obj_id) is None


def test_destroy_job_timeout_keeps_draining_tombstone_and_is_idempotent():
    import threading

    ms = Mainspace()
    job = ms.create_job("timeout-job")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "timeout", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    entered = threading.Event()
    resume = threading.Event()

    def handler(_call, _ctx):
        entered.set()
        assert resume.wait(2)
        return GateResult(status=0)

    ms.register_service(93, handler, {0: (0, RIGHT_READ)}, {0: ("PO_HANDLE_USE", "", 0)})
    worker = threading.Thread(
        target=lambda: ms.gate(GateCall(gate_id=93, method=0,
                                        args=[handle, 0, 0, 0]), job_id=job)
    )
    worker.start()
    assert entered.wait(2)

    assert ms.destroy_job(job, timeout_s=0.02) is False
    assert ms.job_states[job] == "DRAINING"
    assert job in ms.jobs
    assert ms.get_object(obj.obj_id) is not None
    denied = ms.gate(GateCall(gate_id=93, method=0, args=[handle, 0, 0, 0]), job_id=job)
    assert denied.status == code_of(MsError.MS_E_BUSY)

    resume.set()
    worker.join(2)
    assert not worker.is_alive()
    assert ms.job_states[job] == "DESTROYED"
    assert ms.destroy_job(job) is True


def test_destroy_job_can_wait_for_lease_with_bounded_deadline():
    import threading

    ms = Mainspace()
    job = ms.create_job("wait-job")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "wait", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    entered = threading.Event()
    resume = threading.Event()
    destroy_result = []

    def handler(_call, _ctx):
        entered.set()
        assert resume.wait(2)
        return GateResult(status=0)

    ms.register_service(94, handler, {0: (0, RIGHT_READ)}, {0: ("PO_HANDLE_USE", "", 0)})
    worker = threading.Thread(
        target=lambda: ms.gate(GateCall(gate_id=94, method=0,
                                        args=[handle, 0, 0, 0]), job_id=job)
    )
    worker.start()
    assert entered.wait(2)

    destroyer = threading.Thread(
        target=lambda: destroy_result.append(ms.destroy_job(job, timeout_s=1.0))
    )
    destroyer.start()
    for _ in range(100):
        if ms.job_states.get(job) == "DRAINING":
            break
        threading.Event().wait(0.005)
    assert ms.job_states[job] == "DRAINING"
    resume.set()
    worker.join(2)
    destroyer.join(2)
    assert not worker.is_alive() and not destroyer.is_alive()
    assert destroy_result == [True]
    assert ms.job_states[job] == "DESTROYED"


def test_unbound_job_cannot_assert_tenant_namespace_identity():
    import pytest

    ms = Mainspace()
    job = ms.create_job("unbound-tenant")
    with pytest.raises(ValueError, match="requires tenant_id"):
        ms.create_object(ObjectType.FILE, Namespace.PER_TENANT, "squatted",
                         job_id=job, tenant_id="caller-selected-tenant")
    assert ms.find_object(Namespace.PER_TENANT, "squatted", job_id=job,
                          tenant_id="caller-selected-tenant") is None
    assert ms.objects == {}
    assert ms.name_index == {}


def test_unbound_job_cannot_assert_persona_private_namespace_identity():
    import pytest

    ms = Mainspace()
    job = ms.create_job("unbound-persona")
    with pytest.raises(ValueError, match="requires persona_id"):
        ms.create_object(ObjectType.FILE, Namespace.PERSONA_PRIVATE, "squatted",
                         job_id=job, persona_id="caller-selected-persona")
    assert ms.find_object(Namespace.PERSONA_PRIVATE, "squatted", job_id=job,
                          persona_id="caller-selected-persona") is None
    assert ms.objects == {}
    assert ms.name_index == {}
