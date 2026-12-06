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
    assert ms.job_state(job) == "DESTROYED"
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
    assert ms.job_state(job) == "DESTROYED"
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
    assert ms.job_state(job) == "DESTROYED"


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


def test_job_ids_are_permanently_non_reusable_after_tombstone_eviction():
    import pytest

    ms = Mainspace(policy=AllowPolicy(), max_job_ids=2, max_job_tombstones=1)
    first = ms.create_job("permanent-id-a")
    second = ms.create_job("permanent-id-b")
    assert ms.destroy_job(first) is True
    assert ms.job_state(first) == "DESTROYED"
    assert ms.job_states[first] == "DESTROYED"  # legacy state lookup retained while tombstone lives
    assert ms.destroy_job(second) is True
    assert ms.job_state(first) is None  # diagnostic tombstone was evicted
    assert first not in ms.job_states
    assert len(ms.observe().job_tombstones) == 1

    with pytest.raises(ValueError, match="permanently non-reusable"):
        ms.create_job(first)
    with pytest.raises(RuntimeError, match="capacity exhausted"):
        ms.create_job("permanent-id-c")
    assert ms.destroy_job(first) is True  # stale destroy remains idempotent


def test_job_tombstone_and_event_retention_are_bounded_across_cycles():
    ms = Mainspace(policy=AllowPolicy(), max_job_ids=8, max_job_tombstones=2)
    job_ids = []
    for index in range(8):
        job = ms.create_job(f"bounded-cycle-{index}")
        job_ids.append(job)
        assert job in ms._job_drain_events
        assert ms.destroy_job(job) is True
        assert job not in ms._job_drain_events
        assert job not in ms._job_drain_waiters

    assert len(ms._used_job_ids) == 8
    assert len(ms.observe().job_tombstones) == 2
    assert [t.job_id for t in ms.observe().job_tombstones] == job_ids[-2:]
    assert not ms._job_drain_events
    assert not ms._job_drain_waiters
    assert set(ms.job_states) == set(job_ids[-2:])
    assert ms.job_state(job_ids[-1]) == "DESTROYED"
    assert ms.job_state(job_ids[0]) is None


def test_multiple_destroy_waiters_share_completion_then_release_event():
    ms = Mainspace(policy=AllowPolicy())
    job = ms.create_job("multiple-drain-waiters")
    entered = threading.Event()
    release = threading.Event()
    calls = []
    results = []

    def handler(_call, _ctx):
        entered.set()
        assert release.wait(2)
        return GateResult(status=0)

    ms.register_service(95, handler, {}, {1: ("PO_TEST_GATE", "", 0)})
    worker = threading.Thread(
        target=lambda: calls.append(ms.gate(GateCall(gate_id=95, method=1), job_id=job))
    )
    worker.start()
    assert entered.wait(1)

    destroyers = [
        threading.Thread(target=lambda: results.append(ms.destroy_job(job, timeout_s=1.0)))
        for _ in range(2)
    ]
    for thread in destroyers:
        thread.start()
    for _ in range(200):
        with ms._lock:
            waiters = ms._job_drain_waiters.get(job, 0)
        if waiters == 2:
            break
        threading.Event().wait(0.005)
    assert waiters == 2

    release.set()
    worker.join(2)
    for thread in destroyers:
        thread.join(2)
    assert not worker.is_alive()
    assert all(not thread.is_alive() for thread in destroyers)
    assert calls and calls[0].ok
    assert results == [True, True]
    assert ms.job_state(job) == "DESTROYED"
    assert job not in ms._job_drain_events
    assert job not in ms._job_drain_waiters


def test_zero_tombstone_capacity_still_prevents_job_id_reuse():
    import pytest

    ms = Mainspace(policy=AllowPolicy(), max_job_ids=2, max_job_tombstones=0)
    job = ms.create_job("zero-tombstone")
    assert ms.destroy_job(job) is True
    assert ms.job_state(job) is None
    assert not ms.observe().job_tombstones
    assert job not in ms._job_drain_events
    with pytest.raises(ValueError, match="permanently non-reusable"):
        ms.create_job(job)


def test_job_id_length_and_registry_configuration_are_bounded():
    import pytest

    with pytest.raises(ValueError, match="max_job_ids"):
        Mainspace(max_job_ids=0)
    with pytest.raises(ValueError, match="max_job_tombstones"):
        Mainspace(max_job_tombstones=-1)

    ms = Mainspace(policy=AllowPolicy(), max_job_ids=2, max_job_tombstones=1)
    with pytest.raises(ValueError, match="UTF-8 bytes"):
        ms.create_job("x" * 257)
    assert not ms._used_job_ids
