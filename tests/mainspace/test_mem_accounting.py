from runtime.contract.errors import MsError, code_of
from runtime.contract.gate import GateCall
from runtime.contract.handle import RIGHT_READ, RIGHT_WRITE, RIGHT_MAP
from runtime.mainspace import Mainspace, Namespace, ObjectType
from runtime.resmgr import ResMgr
from runtime.services.mem import (
    MemService, ResMgrMemoryAccountingPort, GATE_MEM, ALLOC, FREE,
)


def test_mem_finalizer_releases_slot_and_resmgr_accounting_after_last_handle(tmp_path):
    resmgr = ResMgr(tmp_path / "resmgr", raw_capacity_bytes=10000)
    ms = Mainspace()
    mem = MemService(max_total_bytes=1024,
                     accounting=ResMgrMemoryAccountingPort(resmgr))
    ms.register_service(GATE_MEM, mem.make_handler(ms))
    job = ms.create_job("mem-job")

    allocated = ms.gate(GateCall(gate_id=GATE_MEM, method=ALLOC,
                                 args=[32, 0, 0, 0]), job_id=job)
    assert allocated.ok
    handle_a = allocated.handle_out
    obj = ms.handle_tables[job].inspect(handle_a).object_ref
    handle_b = ms.grant_handle(obj, job, RIGHT_READ | RIGHT_WRITE | RIGHT_MAP)
    assert handle_b
    assert mem.used == 32
    assert resmgr.regenerable_bytes() == 32
    assert resmgr.verify_conservation()

    freed_a = ms.gate(GateCall(gate_id=GATE_MEM, method=FREE,
                               args=[handle_a, 0, 0, 0]), job_id=job)
    assert freed_a.ok
    assert mem.used == 32
    assert len(mem.slots) == 1
    assert ms.get_object(obj) is not None

    assert ms.close_handle(handle_b, job).ok
    assert mem.used == 0
    assert mem.slots == {}
    assert resmgr.regenerable_bytes() == 0
    assert resmgr.verify_conservation()
    assert ms.get_object(obj) is None


class RejectAllocation:
    def allocate(self, _object_id, _size):
        return False

    def release(self, _object_id):
        return True


def test_mem_accounting_allocation_failure_leaves_no_object_or_slot(tmp_path):
    ms = Mainspace()
    mem = MemService(max_total_bytes=1024, accounting=RejectAllocation())
    ms.register_service(GATE_MEM, mem.make_handler(ms))
    job = ms.create_job("mem-reject")

    result = ms.gate(GateCall(gate_id=GATE_MEM, method=ALLOC,
                              args=[64, 0, 0, 0]), job_id=job)
    assert result.status == code_of(MsError.MS_E_NOMEM)
    assert mem.used == 0
    assert mem.slots == {}
    assert ms.objects == {}


def test_mem_handle_grant_policy_failure_rolls_back_local_and_system_accounting(tmp_path):
    from types import SimpleNamespace

    class Policy:
        def query(self, point, **_kwargs):
            decision = "DENY" if point == "PO_HANDLE_GRANT" else "ALLOW"
            return SimpleNamespace(decision=decision, policy_id="test", ttl_ms=0)

    resmgr = ResMgr(tmp_path / "resmgr", raw_capacity_bytes=10000)
    ms = Mainspace(policy=Policy())
    mem = MemService(accounting=ResMgrMemoryAccountingPort(resmgr))
    ms.register_service(GATE_MEM, mem.make_handler(ms))
    job = ms.create_job("mem-policy-deny")

    result = ms.gate(GateCall(gate_id=GATE_MEM, method=ALLOC,
                              args=[48, 0, 0, 0]), job_id=job)
    assert result.status == code_of(MsError.MS_E_POLICY)
    assert mem.used == 0
    assert mem.slots == {}
    assert ms.objects == {}
    assert resmgr.regenerable_bytes() == 0
    assert resmgr.verify_conservation()


def test_finalizer_failure_preserves_object_for_explicit_retry():
    ms = Mainspace()
    job = ms.create_job("finalizer-job")
    attempts = []
    should_fail = [True]

    def finalizer(_obj):
        attempts.append("called")
        if should_fail[0]:
            raise RuntimeError("synthetic release failure")
        return True

    ms.register_finalizer(ObjectType.FILE, finalizer)
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "f", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    assert ms.close_handle(handle, job).ok

    assert ms.get_object(obj.obj_id) is not None
    assert obj.obj_id in ms.finalization_errors
    assert ms.grant_handle(obj.obj_id, job, RIGHT_READ) == 0

    should_fail[0] = False
    assert ms.retry_finalize_object(obj.obj_id) is True
    assert ms.get_object(obj.obj_id) is None
    assert obj.obj_id not in ms.finalization_errors
    assert attempts == ["called", "called"]


def test_successful_finalizer_is_not_called_again_after_object_removal():
    ms = Mainspace()
    job = ms.create_job("once-finalizer")
    calls = []
    ms.register_finalizer(ObjectType.FILE, lambda _obj: calls.append(1) or True)
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "once", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    assert ms.close_handle(handle, job).ok
    assert ms.retry_finalize_object(obj.obj_id) is False
    assert calls == [1]


class RaisingAllocation:
    def allocate(self, _object_id, _size):
        raise RuntimeError("synthetic accounting provider failure")

    def release(self, _object_id):
        return True


def test_mem_accounting_provider_exception_rolls_back_unpublished_object():
    ms = Mainspace()
    mem = MemService(accounting=RaisingAllocation())
    ms.register_service(GATE_MEM, mem.make_handler(ms))
    job = ms.create_job("mem-provider-raises")
    result = ms.gate(GateCall(gate_id=GATE_MEM, method=ALLOC,
                              args=[64, 0, 0, 0]), job_id=job)
    assert result.status == code_of(MsError.MS_E_NOMEM)
    assert ms.objects == {}
    assert mem.slots == {} and mem.used == 0


class ToggleRelease:
    def __init__(self):
        self.fail = True

    def allocate(self, _object_id, _size):
        return True

    def release(self, _object_id):
        return not self.fail


def test_mem_finalizer_release_failure_preserves_slot_for_retry():
    accounting = ToggleRelease()
    ms = Mainspace()
    mem = MemService(accounting=accounting)
    ms.register_service(GATE_MEM, mem.make_handler(ms))
    job = ms.create_job("mem-release-fails")
    result = ms.gate(GateCall(gate_id=GATE_MEM, method=ALLOC,
                              args=[32, 0, 0, 0]), job_id=job)
    assert result.ok
    handle = result.handle_out
    object_id = ms.handle_tables[job].inspect(handle).object_ref

    assert ms.close_handle(handle, job).ok
    assert object_id in ms.finalization_errors
    assert mem.used == 32 and len(mem.slots) == 1
    assert ms.get_object(object_id) is not None

    accounting.fail = False
    assert ms.retry_finalize_object(object_id) is True
    assert mem.used == 0 and mem.slots == {}
    assert ms.get_object(object_id) is None


def test_resmgr_adapter_does_not_treat_nonregenerable_skip_as_success(tmp_path):
    resmgr = ResMgr(tmp_path / "resmgr", raw_capacity_bytes=10000)
    # Register a durable object with the same identifier through the public API.
    assert resmgr.place("durable-id", "DURABLE", 32)["ok"]
    port = ResMgrMemoryAccountingPort(resmgr)
    assert port.release("durable-id") is False
    assert resmgr.has_object("durable-id")
    assert resmgr.verify_conservation()


def test_resmgr_adapter_release_is_idempotent_after_successful_reclaim(tmp_path):
    resmgr = ResMgr(tmp_path / "resmgr", raw_capacity_bytes=10000)
    assert resmgr.place("ephemeral-id", "LATENCY", 32, regenerable=True)["ok"]
    port = ResMgrMemoryAccountingPort(resmgr)
    assert port.release("ephemeral-id") is True
    assert port.release("ephemeral-id") is True
    assert not resmgr.has_object("ephemeral-id")
    assert resmgr.verify_conservation()
