from concurrent.futures import ThreadPoolExecutor
import threading

from runtime.contract.handle import HandleTable, RIGHT_READ
from runtime.contract.gate import GateCall, GateResult
from runtime.contract.errors import MsError, code_of
from runtime.mainspace import Mainspace, Namespace, ObjectType


def test_concurrent_grant_and_close_preserve_reference_ledger_and_finalize_once():
    ms = Mainspace()
    job = ms.create_job("concurrent-handles")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "shared", job_id=job)
    finalized = []
    ms.register_finalizer(ObjectType.FILE, lambda item: finalized.append(item.obj_id) or True)

    with ThreadPoolExecutor(max_workers=16) as pool:
        handles = list(pool.map(
            lambda _: ms.grant_handle(obj.obj_id, job, RIGHT_READ), range(128)
        ))
    assert all(handles)
    assert len(set(handles)) == 128
    assert len(ms.object_refs[obj.obj_id]) == 128

    barrier = threading.Barrier(16)
    def close(handle):
        barrier.wait()
        return ms.close_handle(handle, job).ok

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(close, handles))

    assert all(results)
    assert ms.get_object(obj.obj_id) is None
    assert obj.obj_id not in ms.object_refs
    assert finalized == [obj.obj_id]


def test_concurrent_job_destroy_and_gate_rejects_new_work_until_lease_drains():
    from runtime.contract.gate import GateCall, GateResult
    from runtime.mainspace import Mainspace, Namespace, ObjectType
    from runtime.contract.errors import MsError, code_of
    import threading

    ms = Mainspace()
    job = ms.create_job("destroy-race")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "f", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    entered = threading.Event()
    release = threading.Event()

    def handler(_call, _ctx):
        entered.set()
        release.wait(2)
        return GateResult(status=0)

    ms.register_service(88, handler, {0: (0, RIGHT_READ)},
                        {0: ("PO_HANDLE_USE", "", 0)})

    with ThreadPoolExecutor(max_workers=2) as pool:
        active = pool.submit(ms.gate, GateCall(gate_id=88, method=0,
                                               args=[handle, 0, 0, 0]), job)
        assert entered.wait(1)
        assert ms.destroy_job(job, timeout_s=0) is False
        rejected = ms.gate(GateCall(gate_id=88, method=0,
                                    args=[handle, 0, 0, 0]), job)
        assert rejected.status == code_of(MsError.MS_E_BUSY)
        release.set()
        assert active.result(timeout=2).ok

    assert ms.job_state(job) == "DESTROYED"
    assert ms.get_object(obj.obj_id) is None


def test_concurrent_same_scope_object_creation_has_one_winner():
    ms = Mainspace()
    job = ms.create_job("same-name-race")
    barrier = threading.Barrier(8)
    outcomes = []
    guard = threading.Lock()

    def creator():
        barrier.wait(timeout=2)
        try:
            obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "collision", job_id=job)
            outcome = ("ok", obj.obj_id)
        except ValueError:
            outcome = ("duplicate", "")
        with guard:
            outcomes.append(outcome)

    threads = [threading.Thread(target=creator) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(3)
    assert all(not thread.is_alive() for thread in threads)
    assert sum(kind == "ok" for kind, _ in outcomes) == 1
    assert sum(kind == "duplicate" for kind, _ in outcomes) == 7
    assert len(ms.objects) == 1 and len(ms.name_index) == 1


def test_two_final_handles_closed_concurrently_run_finalizer_once():
    ms = Mainspace()
    job = ms.create_job("two-final-handles")
    calls = []
    ms.register_finalizer(ObjectType.FILE, lambda _obj: calls.append(1) or True)
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "shared", job_id=job)
    handles = [ms.grant_handle(obj.obj_id, job, RIGHT_READ) for _ in range(2)]
    barrier = threading.Barrier(2)
    results = []

    def closer(handle):
        barrier.wait(timeout=2)
        results.append(ms.close_handle(handle, job).status)

    threads = [threading.Thread(target=closer, args=(h,)) for h in handles]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(3)
    assert all(not thread.is_alive() for thread in threads)
    assert results == [0, 0]
    assert calls == [1]
    assert ms.get_object(obj.obj_id) is None


def test_policy_callback_can_reenter_mainspace_without_metadata_lock_deadlock():
    from types import SimpleNamespace
    from runtime.contract.gate import GateCall, GateResult

    class ReentrantPolicy:
        mainspace = None
        def query(self, point, **kwargs):
            if point == "PO_HANDLE_USE":
                self.mainspace.get_object(kwargs["subject"])
            return SimpleNamespace(decision="ALLOW", policy_id="reentrant", ttl_ms=0)

    policy = ReentrantPolicy()
    ms = Mainspace(policy=policy)
    policy.mainspace = ms
    job = ms.create_job("policy-reentry")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "reentry", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    ms.register_service(104, lambda _call, _ctx: GateResult(status=0),
                       {0: (0, RIGHT_READ)}, {0: ("PO_HANDLE_USE", "", 0)})
    result = []
    worker = threading.Thread(
        target=lambda: result.append(ms.gate(GateCall(gate_id=104, method=0,
                                                       args=[handle, 0, 0, 0]), job_id=job))
    )
    worker.start()
    worker.join(2)
    assert not worker.is_alive()
    assert result and result[0].ok


def test_handle_table_concurrent_acquire_release_tokens_do_not_underflow():
    table = HandleTable()
    handles = []
    guard = threading.Lock()

    def worker(worker_id):
        local = []
        for index in range(100):
            handle = table.grant(f"{worker_id}-{index}", RIGHT_READ)
            lease, error = table.acquire(handle, RIGHT_READ)
            assert error is None and lease is not None
            assert table.release(lease)
            assert not table.release(lease)
            local.append(handle)
        with guard:
            handles.extend(local)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(worker, range(8)))
    assert len(handles) == 800
    assert len(set(handles)) == 800
    assert all(table.inspect(handle).refcount == 0 for handle in handles)


def test_gate_handlers_on_different_objects_run_in_parallel():
    ms = Mainspace()
    job = ms.create_job("parallel-handles")
    objects = [
        ms.create_object(ObjectType.FILE, Namespace.PER_JOB, f"file-{i}", job_id=job)
        for i in range(2)
    ]
    handles = [ms.grant_handle(obj.obj_id, job, RIGHT_READ) for obj in objects]
    barrier = threading.Barrier(2)

    def handler(_call, _ctx):
        barrier.wait(timeout=1)
        return GateResult(status=0)

    ms.register_service(105, handler, {0: (0, RIGHT_READ)},
                       {0: ("PO_HANDLE_USE", "", 0)})
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(
            lambda handle: ms.gate(GateCall(gate_id=105, method=0,
                                            args=[handle, 0, 0, 0]), job_id=job),
            handles,
        ))
    assert all(result.ok for result in results)


def test_finalizer_runs_outside_mainspace_metadata_lock():
    ms = Mainspace()
    job = ms.create_job("finalizer-reentry")
    completed = []

    def finalizer(obj):
        worker = threading.Thread(
            target=lambda: completed.append(
                ms.get_object(obj.obj_id) is not None
                and ms.get_object(obj.obj_id).obj_id == obj.obj_id
            )
        )
        worker.start()
        worker.join(1)
        assert not worker.is_alive(), "finalizer must not run under Mainspace metadata lock"
        return True

    ms.register_finalizer(ObjectType.FILE, finalizer)
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "f", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    assert ms.close_handle(handle, job).ok
    assert completed == [True]
    assert ms.get_object(obj.obj_id) is None
