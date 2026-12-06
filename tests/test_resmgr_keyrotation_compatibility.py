import pytest

from runtime.keyrotation import KeyedObject
from runtime.resmgr import ResMgr


def test_success_uses_detached_manager_state_and_mirrors_terminal_result():
    mgr = ResMgr(raw_capacity_bytes=1000)
    original = KeyedObject(obj_id="kr-success", data=b"secret", key_id="old")
    caller_list = [original]
    result = mgr.rotate_keys(scope="fscrypt", old_key="old", new_key="new",
                             objects=caller_list, bytes_per_tick=1)
    job_id = result["job_id"]
    caller_list.clear()
    original.data = b"caller-mutated"
    original.key_id = "caller-key"

    owned = mgr._key_rotation.jobs[job_id].objects[0]
    assert owned is not original
    assert owned.data == b"secret"
    assert owned.key_id == "old"
    assert mgr._key_rotation_compat_targets[job_id] == (original,)

    assert mgr.run_key_rotation(job_id) == "completed"
    assert original.key_id == "new"
    assert original.rotated and original.verified
    assert job_id not in mgr._key_rotation_compat_targets


def test_failed_verification_mirrors_rollback_to_caller_object():
    mgr = ResMgr(raw_capacity_bytes=1000)
    original = KeyedObject(obj_id="kr-rollback", data=b"secret", key_id="old")
    result = mgr.rotate_keys(scope="fscrypt", old_key="old", new_key="new",
                             objects=[original], verify_ok=False)
    job_id = result["job_id"]
    assert mgr.run_key_rotation(job_id) == "failed"
    assert original.key_id == "old"
    assert original.rotated is False
    assert original.rotated_bytes == 0
    assert original.verified is False
    assert job_id not in mgr._key_rotation_compat_targets


def test_cancel_mirrors_rollback_and_releases_caller_reference():
    mgr = ResMgr(raw_capacity_bytes=1000)
    original = KeyedObject(obj_id="kr-cancel", data=b"x" * 100, key_id="old")
    result = mgr.rotate_keys(scope="luks2", old_key="old", new_key="new",
                             objects=[original], bytes_per_tick=1)
    job_id = result["job_id"]
    assert mgr.tick_key_rotation() == [job_id]
    assert original.key_id == "old"  # caller object is not live job state
    assert mgr.cancel_key_rotation(job_id)
    assert mgr.key_rotation_status(job_id)["state"] == "cancelled"
    assert original.key_id == "old"
    assert original.rotated is False and original.verified is False
    assert job_id not in mgr._key_rotation_compat_targets


def test_duplicate_identity_ids_and_subclasses_are_rejected_before_submission():
    mgr = ResMgr(raw_capacity_bytes=1000)
    first = KeyedObject(obj_id="same", data=b"a")
    with pytest.raises(ValueError, match="same KeyedObject"):
        mgr.rotate_keys(scope="fscrypt", old_key="old", new_key="new",
                        objects=[first, first])
    with pytest.raises(ValueError, match="obj_id values must be unique"):
        mgr.rotate_keys(scope="fscrypt", old_key="old", new_key="new",
                        objects=[KeyedObject("same", b"a"), KeyedObject("same", b"b")])

    class DerivedKeyedObject(KeyedObject):
        pass

    with pytest.raises(TypeError, match="list of KeyedObject"):
        mgr.rotate_keys(scope="fscrypt", old_key="old", new_key="new",
                        objects=[DerivedKeyedObject("derived", b"x")])
    assert mgr.list_key_rotations() == []


def test_terminal_job_history_is_retained_and_read_only_view_hides_mutable_jobs():
    mgr = ResMgr(raw_capacity_bytes=1000)
    obj = KeyedObject(obj_id="kr-retain", data=b"x", key_id="old")
    result = mgr.rotate_keys(scope="fscrypt", old_key="old", new_key="new", objects=[obj])
    job_id = result["job_id"]
    assert mgr.run_key_rotation(job_id) == "completed"
    assert job_id in mgr.list_key_rotations()
    assert mgr.key_rotation.status(job_id)["state"] == "completed"
    try:
        _ = mgr.key_rotation.jobs
    except AttributeError:
        pass
    else:
        raise AssertionError("read-only child view exposed mutable jobs")


def test_keyrotation_internal_commit_callback_runs_under_parent_lock():
    mgr = ResMgr(raw_capacity_bytes=1000)
    original_record = mgr._record
    callback_lock_states = []

    def record(rule, **kwargs):
        if rule == "keyrotation.commit":
            callback_lock_states.append(mgr._lock._is_owned())
        return original_record(rule, **kwargs)

    mgr._record = record
    result = mgr.rotate_keys(
        scope="fscrypt", old_key="old", new_key="new",
        objects=[KeyedObject(obj_id="kr-lock", data=b"x")],
    )
    assert mgr.run_key_rotation(result["job_id"]) == "completed"
    assert callback_lock_states == [True]


def test_keyrotation_status_result_shape_remains_stable():
    mgr = ResMgr(raw_capacity_bytes=1000)
    result = mgr.rotate_keys(
        scope="fscrypt", old_key="old", new_key="new",
        objects=[KeyedObject(obj_id="kr-status", data=b"x" * 4)],
        bytes_per_tick=1,
    )
    status = mgr.key_rotation_status(result["job_id"])
    assert set(status) == {
        "ok", "job_id", "scope", "state", "old_key", "new_key",
        "rotated_bytes", "total_bytes", "progress", "paused", "cancelled",
        "error", "objects", "rotated_objects",
    }
    assert status["state"] == "pending"
    assert mgr.pause_key_rotation(result["job_id"])
    assert mgr.key_rotation_status(result["job_id"])["paused"] is True
    assert mgr.resume_key_rotation(result["job_id"])


def test_keyrotation_active_admission_backpressures_before_job_publication():
    from runtime.keyrotation import KeyRotationCapacityError, KeyRotationManager

    manager = KeyRotationManager(max_active_jobs=1, max_retained_jobs=3)
    first = manager.submit_job(
        scope="fscrypt", old_key="old", new_key="new",
        objects=[KeyedObject("admit-1", b"payload")],
    )
    assert manager.pause(first)
    before = manager.list_jobs()
    try:
        manager.submit_job(
            scope="fscrypt", old_key="old", new_key="new",
            objects=[KeyedObject("admit-2", b"payload")],
        )
    except KeyRotationCapacityError as exc:
        assert "active" in str(exc)
    else:
        raise AssertionError("active job limit must reject before publication")
    assert manager.list_jobs() == before
    assert manager.capacity()["active"] == 1
    assert manager.resume(first)
    assert manager.cancel(first)
    assert manager.capacity()["active"] == 0


def test_keyrotation_terminal_payload_released_but_status_and_result_retained():
    from runtime.keyrotation import KeyRotationManager

    manager = KeyRotationManager(max_active_jobs=2, max_retained_jobs=2)
    owned_input = KeyedObject("payload-release", b"sensitive-payload")
    job_id = manager.submit_job(
        scope="fscrypt", old_key="old", new_key="new", objects=[owned_input],
    )
    job = manager.jobs[job_id]
    assert job.objects[0].data == b"sensitive-payload"
    assert manager.run_to_completion(job_id).value == "completed"
    assert job.objects[0].data == b""
    assert manager.status(job_id)["state"] == "completed"
    result = manager.terminal_object_results(job_id)
    assert result is not None
    assert result[0].obj_id == "payload-release"
    assert result[0].key_id == "new"
    assert manager.list_jobs() == [job_id]


def test_keyrotation_retained_history_requires_explicit_terminal_acknowledgement():
    from runtime.keyrotation import KeyRotationCapacityError, KeyRotationManager

    manager = KeyRotationManager(max_active_jobs=1, max_retained_jobs=1)
    first = manager.submit_job(
        scope="fscrypt", old_key="old", new_key="new",
        objects=[KeyedObject("history-1", b"x")],
    )
    assert manager.run_to_completion(first).value == "completed"
    try:
        manager.submit_job(
            scope="fscrypt", old_key="old", new_key="new",
            objects=[KeyedObject("history-2", b"y")],
        )
    except KeyRotationCapacityError as exc:
        assert "retained" in str(exc)
    else:
        raise AssertionError("retained history must not be silently evicted")
    assert manager.status(first)["state"] == "completed"
    assert manager.acknowledge_terminal(first)
    assert manager.status(first) == {"ok": False, "reason": "unknown job"}
    second = manager.submit_job(
        scope="fscrypt", old_key="old", new_key="new",
        objects=[KeyedObject("history-2", b"y")],
    )
    assert second != first


def test_resmgr_keyrotation_coordinator_admission_and_acknowledgement():
    mgr = ResMgr(
        raw_capacity_bytes=1000,
        key_rotation_max_active_jobs=1,
        key_rotation_max_retained_jobs=1,
        key_rotation_max_active_payload_bytes=64,
        key_rotation_max_retained_objects=4,
        key_rotation_max_objects_per_job=2,
    )
    original = KeyedObject("coordinator-cap", b"payload")
    first = mgr.rotate_keys(
        scope="fscrypt", old_key="old", new_key="new", objects=[original],
    )
    assert first["ok"]
    job_id = first["job_id"]
    assert mgr.run_key_rotation(job_id) == "completed"
    assert original.key_id == "new"
    assert original.data == b"payload"
    assert mgr._key_rotation.jobs[job_id].objects[0].data == b""
    second = mgr.rotate_keys(
        scope="fscrypt", old_key="old", new_key="new",
        objects=[KeyedObject("coordinator-cap-2", b"payload")],
    )
    assert second["ok"] is False
    assert "retained" in second["reason"]
    assert mgr.key_rotation_status(job_id)["state"] == "completed"
    assert mgr.acknowledge_key_rotation(job_id)
    assert not mgr.acknowledge_key_rotation(job_id)
    assert mgr.rotate_keys(
        scope="fscrypt", old_key="old", new_key="new",
        objects=[KeyedObject("coordinator-cap-2", b"payload")],
    )["ok"]


def test_keyrotation_payload_and_object_limits_backpressure_before_publication():
    from runtime.keyrotation import KeyRotationCapacityError, KeyRotationManager

    manager = KeyRotationManager(
        max_active_jobs=2, max_retained_jobs=4,
        max_active_payload_bytes=4, max_retained_objects=3,
        max_objects_per_job=2,
    )
    first = manager.submit_job(
        scope="fscrypt", old_key="old", new_key="new",
        objects=[KeyedObject("payload-limit-1", b"1234")],
    )
    before = manager.list_jobs()
    for objects, expected in (([KeyedObject("payload-limit-2", b"x")], "payload"),
                              ([KeyedObject("a", b""), KeyedObject("b", b""), KeyedObject("c", b"")], "per-job")):
        try:
            manager.submit_job(scope="fscrypt", old_key="old", new_key="new", objects=objects)
        except KeyRotationCapacityError as exc:
            assert expected in str(exc)
        else:
            raise AssertionError("payload/object limits must reject before publication")
        assert manager.list_jobs() == before
    assert manager.capacity()["active_payload_bytes"] == 4
    assert manager.cancel(first)
    assert manager.capacity()["active_payload_bytes"] == 0


def test_keyrotation_retained_object_budget_and_active_ack_fail_closed():
    from runtime.keyrotation import KeyRotationCapacityError, KeyRotationManager

    manager = KeyRotationManager(
        max_active_jobs=2, max_retained_jobs=4,
        max_active_payload_bytes=16, max_retained_objects=1,
        max_objects_per_job=1,
    )
    first = manager.submit_job(
        scope="fscrypt", old_key="old", new_key="new",
        objects=[KeyedObject("retained-object-1", b"x")],
    )
    assert not manager.acknowledge_terminal(first)  # active jobs cannot be forgotten
    assert manager.run_to_completion(first).value == "completed"
    try:
        manager.submit_job(
            scope="fscrypt", old_key="old", new_key="new",
            objects=[KeyedObject("retained-object-2", b"y")],
        )
    except KeyRotationCapacityError as exc:
        assert "object history" in str(exc)
    else:
        raise AssertionError("retained object metadata budget must backpressure")
    assert manager.acknowledge_terminal(first)
    assert manager.capacity()["retained_objects"] == 0
