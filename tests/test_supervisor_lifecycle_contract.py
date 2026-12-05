"""Pure/fake Supervisor shutdown and restart lifecycle contract tests."""

from types import MethodType, SimpleNamespace

from runtime.contract.errors import MsError, code_of
from runtime.contract.gate import GateCall, GateResult
from runtime.contract.handle import RIGHT_READ
from runtime.mainspace import Mainspace, Namespace, ObjectType
from runtime.session import SessionManager
from runtime.state import RuntimeState
from runtime.supervisor import Supervisor


class FakeWireHost:
    def __init__(self, events=None, stopped=True):
        self.events = events if events is not None else []
        self.stopped = stopped
        self.timeouts = []

    def stop(self, *, timeout_s):
        self.events.append("wire_stop")
        self.timeouts.append(timeout_s)
        return self.stopped


def make_supervisor(monkeypatch, *, wire_stopped=True):
    events = []
    sup = Supervisor.__new__(Supervisor)
    sup.state = RuntimeState.READY
    sup.mainspace = Mainspace()
    sup.mainspace.create_job("boot")
    sup.session_mgr = SessionManager()
    sup.session_mgr.open("boot")
    sup.wire_host = FakeWireHost(events, stopped=wire_stopped)
    sup.paths = {"decisions": object(), "checkpoint": object(),
                 "journal": object(), "events": object(), "status": object()}
    sup._lock_fd = 123
    sup._lock_identity = (1, 2)
    sup._release_lock = lambda: events.append("release_lock") or True

    def transition(self, dst, **_kwargs):
        events.append(f"transition:{dst.value}")
        self.state = dst
        return True

    sup._transition = MethodType(transition, sup)
    monkeypatch.setattr("runtime.supervisor.read_checkpoint", lambda _path: {})
    monkeypatch.setattr("runtime.supervisor.write_checkpoint",
                        lambda _path, _value: events.append("checkpoint"))
    monkeypatch.setattr("runtime.supervisor.append",
                        lambda _path, _value: events.append("journal"))
    monkeypatch.setattr("runtime.supervisor.event",
                        lambda _path, **_kwargs: events.append("event"))
    return sup, events


def test_stop_closes_mainspace_admission_before_wire_and_checkpoint(monkeypatch):
    sup, events = make_supervisor(monkeypatch)
    result = sup.stop(mode="drain", timeout_ms=500)

    assert result["clean"] is True
    assert sup.state == RuntimeState.STOPPED
    assert "boot" not in sup.mainspace.jobs
    assert events.index("transition:DRAINING") < events.index("wire_stop")
    assert events.index("wire_stop") < events.index("checkpoint")
    assert events.index("checkpoint") < events.index("transition:STOPPED")
    assert events[-1] == "release_lock"


def test_stop_with_held_handle_lease_is_unclean_until_lease_releases(monkeypatch):
    sup, events = make_supervisor(monkeypatch)
    ms = sup.mainspace
    finalized = []
    ms.register_finalizer(ObjectType.FILE, lambda value: finalized.append(value.obj_id) or True)
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "held", job_id="boot")
    handle = ms.grant_handle(obj.obj_id, "boot", RIGHT_READ)
    lease, error = ms.handle_tables["boot"].acquire(handle, RIGHT_READ)
    assert error is None and lease is not None

    first = sup.stop(mode="soft", timeout_ms=250)
    assert first["clean"] is False
    assert first["job_drained"] is False
    assert sup.state == RuntimeState.STOPPED_UNCLEAN
    assert "release_lock" not in events
    assert "boot" in ms.draining_jobs

    ms.handle_tables["boot"].release(lease)
    second = sup.stop(mode="drain", timeout_ms=250)
    assert second["clean"] is True
    assert sup.state == RuntimeState.STOPPED
    assert "boot" not in ms.jobs
    assert ms.get_object(obj.obj_id) is None
    assert finalized == [obj.obj_id]
    assert events.count("release_lock") == 1


def test_force_mode_is_always_reported_unclean(monkeypatch):
    sup, events = make_supervisor(monkeypatch)
    result = sup.stop(mode="force", timeout_ms=100)
    assert result["clean"] is False
    assert sup.state == RuntimeState.STOPPED_UNCLEAN
    assert "release_lock" not in events


def test_wire_worker_failure_prevents_clean_stop_and_retains_lock(monkeypatch):
    sup, events = make_supervisor(monkeypatch, wire_stopped=False)
    result = sup.stop(mode="drain", timeout_ms=100)
    assert result["wire_stopped"] is False
    assert result["clean"] is False
    assert sup.state == RuntimeState.STOPPED_UNCLEAN
    assert sup.wire_host is not None
    assert "release_lock" not in events


def test_stop_rejects_invalid_timeout_without_changing_state(monkeypatch):
    sup, _events = make_supervisor(monkeypatch)
    for timeout in (-1, True, 1.5, 30001, float("inf")):
        result = sup.stop(timeout_ms=timeout)
        assert result["ok"] is False
        assert sup.state == RuntimeState.READY


def test_restart_refuses_unclean_previous_generation(monkeypatch):
    sup, _events = make_supervisor(monkeypatch)
    sup.stop = lambda **_kwargs: {"ok": True, "clean": False,
                                  "state": RuntimeState.STOPPED_UNCLEAN.value}
    called = []
    sup.start = lambda **_kwargs: called.append(True) or {"ok": True}
    result = sup.restart()
    assert result["start"]["ok"] is False
    assert not called


def test_restart_builds_fresh_mainspace_policy_metrics_and_sessions(monkeypatch):
    sup, _events = make_supervisor(monkeypatch)
    old_mainspace, old_policy, old_metrics, old_sessions = (
        sup.mainspace, sup.policy if hasattr(sup, "policy") else None,
        sup.metrics if hasattr(sup, "metrics") else None, sup.session_mgr,
    )
    sup.stop = lambda **_kwargs: {"ok": True, "clean": True,
                                  "state": RuntimeState.STOPPED.value}
    started = []

    def fake_start(**_kwargs):
        started.append((sup.mainspace, sup.policy, sup.metrics, sup.session_mgr))
        return {"ok": True, "state": RuntimeState.READY.value}

    sup.start = fake_start
    result = sup.restart()
    assert result["start"]["ok"] is True
    assert started
    new_mainspace, new_policy, new_metrics, new_sessions = started[0]
    assert new_mainspace is not old_mainspace
    assert new_policy is not old_policy
    assert new_metrics is not old_metrics
    assert new_sessions is not old_sessions
    assert new_mainspace.policy is new_policy
    assert new_metrics.sticky_cache is new_mainspace.sticky


def test_start_refuses_unclean_generation_without_reopening_admission():
    sup = Supervisor.__new__(Supervisor)
    sup.state = RuntimeState.STOPPED_UNCLEAN
    result = sup.start()
    assert result["ok"] is False
    assert "recovery" in result["reason"]


def test_begin_job_drain_closes_gate_admission_before_handler_dispatch():
    ms = Mainspace()
    job = ms.create_job("boot")
    calls = []
    ms.register_service(91, lambda _call, _ctx: calls.append(True) or GateResult())
    assert ms.begin_job_drain(job) is True
    result = ms.gate(GateCall(gate_id=91, method=0), job_id=job)
    assert result.status == code_of(MsError.MS_E_BUSY)
    assert not calls


def test_drain_timeout_keeps_unclean_state_until_late_lease_release(monkeypatch):
    sup, events = make_supervisor(monkeypatch)
    ms = sup.mainspace
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "timeout", job_id="boot")
    handle = ms.grant_handle(obj.obj_id, "boot", RIGHT_READ)
    lease, error = ms.handle_tables["boot"].acquire(handle, RIGHT_READ)
    assert error is None and lease is not None

    result = sup.stop(mode="drain", timeout_ms=5)
    assert result["clean"] is False
    assert result["job_drained"] is False
    assert sup.state == RuntimeState.STOPPED_UNCLEAN
    assert "release_lock" not in events

    ms.handle_tables["boot"].release(lease)
    recovered = sup.stop(mode="drain", timeout_ms=100)
    assert recovered["clean"] is True
    assert sup.state == RuntimeState.STOPPED


def test_clean_stop_is_idempotent(monkeypatch):
    sup, events = make_supervisor(monkeypatch)
    first = sup.stop(mode="drain", timeout_ms=100)
    count = len(events)
    second = sup.stop(mode="drain", timeout_ms=100)
    assert first["clean"] is True and second["clean"] is True
    assert len(events) == count


def test_checkpoint_failure_forces_unclean_state_and_retains_lock(monkeypatch):
    sup, events = make_supervisor(monkeypatch)

    def fail_checkpoint(_path, _value):
        raise OSError("synthetic checkpoint failure")

    monkeypatch.setattr("runtime.supervisor.write_checkpoint", fail_checkpoint)
    result = sup.stop(mode="drain", timeout_ms=100)
    assert result["job_drained"] is True
    assert result["persistence_ok"] is False
    assert result["clean"] is False
    assert sup.state == RuntimeState.STOPPED_UNCLEAN
    assert "release_lock" not in events


def test_draining_status_failure_is_not_reported_as_clean(monkeypatch):
    sup, events = make_supervisor(monkeypatch)
    original = sup._transition

    def fail_first_transition(self, dst, **kwargs):
        if dst == RuntimeState.DRAINING:
            self.state = RuntimeState.DRAINING
            raise OSError("synthetic DRAINING status failure")
        return original(dst, **kwargs)

    sup._transition = MethodType(fail_first_transition, sup)
    result = sup.stop(mode="drain", timeout_ms=100)
    assert result["job_drained"] is True
    assert result["clean"] is False
    assert sup.state == RuntimeState.STOPPED_UNCLEAN
    assert "release_lock" not in events


def test_lock_release_failure_downgrades_clean_candidate(monkeypatch):
    sup, _events = make_supervisor(monkeypatch)
    sup._release_lock = lambda: False
    result = sup.stop(mode="drain", timeout_ms=100)
    assert result["job_drained"] is True
    assert result["persistence_ok"] is True
    assert result["clean"] is False
    assert sup.state == RuntimeState.STOPPED_UNCLEAN


def test_drain_waits_for_late_lease_release_within_shared_deadline(monkeypatch):
    import threading
    import time

    sup, events = make_supervisor(monkeypatch)
    ms = sup.mainspace
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, "late-release", job_id="boot")
    handle = ms.grant_handle(obj.obj_id, "boot", RIGHT_READ)
    lease, error = ms.handle_tables["boot"].acquire(handle, RIGHT_READ)
    assert error is None and lease is not None

    releaser = threading.Thread(
        target=lambda: (time.sleep(0.01), ms.handle_tables["boot"].release(lease)),
        daemon=True,
    )
    releaser.start()
    result = sup.stop(mode="drain", timeout_ms=250)
    releaser.join(timeout=0.5)
    assert result["clean"] is True
    assert result["job_drained"] is True
    assert sup.state == RuntimeState.STOPPED
    assert not releaser.is_alive()
