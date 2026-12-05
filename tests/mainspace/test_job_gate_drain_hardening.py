"""Pure in-memory regression for complete Mainspace job drain semantics."""
from __future__ import annotations

import threading
from types import SimpleNamespace

from runtime.contract.errors import MsError, code_of
from runtime.contract.gate import GateCall, GateResult
from runtime.contract.handle import RIGHT_READ
from runtime.mainspace import Mainspace, Namespace, ObjectType


class AllowPolicy:
    def query(self, _point, **_kwargs):
        return SimpleNamespace(decision="ALLOW")


def test_destroy_job_waits_for_inflight_no_handle_gate_dispatch():
    ms = Mainspace(policy=AllowPolicy())
    job = ms.create_job("no-handle-drain")
    entered = threading.Event()
    release = threading.Event()
    calls = []

    def handler(_call, _ctx):
        entered.set()
        assert release.wait(2)
        return GateResult(status=0)

    ms.register_service(90, handler, {}, {1: ("PO_TEST_GATE", "", 0)})
    call = GateCall(gate_id=90, method=1, args=[0, 0, 0, 0])
    worker = threading.Thread(target=lambda: calls.append(ms.gate(call, job_id=job)))
    worker.start()
    assert entered.wait(1)
    assert ms.active_gate_calls[job] == 1

    assert ms.begin_job_drain(job) is True
    rejected = ms.gate(call, job_id=job)
    assert rejected.status == code_of(MsError.MS_E_BUSY)

    drained = []
    destroyer = threading.Thread(
        target=lambda: drained.append(ms.destroy_job(job, timeout_s=1.0))
    )
    destroyer.start()
    assert destroyer.is_alive()

    release.set()
    worker.join(1)
    destroyer.join(1)
    assert not worker.is_alive() and not destroyer.is_alive()
    assert calls and calls[0].ok
    assert drained == [True]
    assert ms.job_states[job] == "DESTROYED"
    assert job not in ms.jobs


def test_destroy_job_does_not_claim_clean_when_finalizer_fails():
    ms = Mainspace(policy=AllowPolicy())
    job = ms.create_job("finalizer-drain")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "owned", job_id=job)
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ)
    attempts = []

    def flaky_finalizer(_obj):
        attempts.append("called")
        if len(attempts) == 1:
            raise RuntimeError("injected finalizer failure")
        return True

    ms.register_finalizer(ObjectType.FILE, flaky_finalizer)
    assert ms.destroy_job(job, timeout_s=0) is False
    assert ms.job_states[job] == "FINALIZATION_FAILED"
    assert job in ms.jobs and job in ms.draining_jobs
    assert ms.get_object(obj.obj_id) is not None

    assert ms.destroy_job(job, timeout_s=0) is True
    assert attempts == ["called", "called"]
    assert ms.job_states[job] == "DESTROYED"
    assert ms.get_object(obj.obj_id) is None


def test_destroy_job_finalizes_unreferenced_per_job_objects():
    ms = Mainspace(policy=AllowPolicy())
    job = ms.create_job("orphan-drain")
    finalized = []
    ms.register_finalizer(ObjectType.FILE, lambda obj: finalized.append(obj.obj_id) or True)
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "without-handle", job_id=job)

    assert ms.destroy_job(job, timeout_s=0) is True
    assert finalized == [obj.obj_id]
    assert ms.get_object(obj.obj_id) is None
    assert ms.job_states[job] == "DESTROYED"


def test_draining_job_cannot_create_or_reactivate_owned_state():
    ms = Mainspace(policy=AllowPolicy())
    job = ms.create_job("draining-create")
    assert ms.begin_job_drain(job) is True
    try:
        ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "late", job_id=job)
    except ValueError as exc:
        assert "draining" in str(exc)
    else:
        raise AssertionError("object creation was admitted after drain barrier")
    try:
        ms.create_job(job)
    except ValueError as exc:
        assert "draining" in str(exc)
    else:
        raise AssertionError("draining job was reactivated")
