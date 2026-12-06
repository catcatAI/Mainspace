"""Pure-memory failure injection for child-manager/accounting transitions."""

from runtime.gc import GCManager
from runtime.snapshot import SnapshotStore


def _fail(_size):
    raise RuntimeError("injected accounting failure")


def test_snapshot_create_does_not_publish_when_parent_reservation_fails():
    store = SnapshotStore(capacity_bytes=1024, add_used_fn=_fail)
    result = store.create(name="s", manifests=["m"], cost_bytes=64)
    assert result["ok"] is False
    assert "accounting reserve failed" in result["reason"]
    assert store.list_snapshots() == []
    assert store.total_cost_bytes() == 0


def test_snapshot_delete_preserves_child_record_when_parent_release_fails():
    calls = []
    store = SnapshotStore(
        capacity_bytes=1024,
        add_used_fn=lambda size: calls.append(("add", size)),
        remove_used_fn=_fail,
    )
    created = store.create(name="s", manifests=["m"], cost_bytes=64)
    sid = created["snapshot_id"]
    deleted = store.delete(sid)
    assert deleted["ok"] is False
    assert "accounting release failed" in deleted["reason"]
    assert store.get(sid) is not None
    assert store.total_cost_bytes() == 64
    assert calls == [("add", 64)]


def test_gc_register_does_not_publish_blob_when_parent_reservation_fails():
    gc = GCManager(capacity_bytes=1024, add_used_fn=_fail)
    result = gc.register_blob(blob_id="b", size=64)
    assert result["ok"] is False
    assert "accounting reserve failed" in result["reason"]
    assert gc.status()["total_blobs"] == 0
    assert gc.status()["tracked_bytes"] == 0


def test_gc_unregister_preserves_blob_when_parent_release_fails():
    gc = GCManager(
        capacity_bytes=1024,
        add_used_fn=lambda _size: None,
        remove_used_fn=_fail,
    )
    assert gc.register_blob(blob_id="b", size=64)["ok"]
    assert gc.unregister_blob("b") is False
    assert gc.status()["total_blobs"] == 1
    assert gc.status()["tracked_bytes"] == 64


def test_gc_sweep_publishes_pending_candidate_when_capacity_credit_fails():
    gc = GCManager(
        capacity_bytes=1024,
        add_used_fn=lambda _size: None,
        remove_used_fn=_fail,
        now_fn=lambda: 100.0,
    )
    assert gc.register_blob(blob_id="orphan", size=64)["ok"]
    swept = gc.sweep()
    assert swept == []
    assert gc.status()["candidates"] == 1
    assert gc.status()["tracked_bytes"] == 64
    assert len(gc.list_candidates()) == 1
    assert gc.list_candidates()[0]["accounting_released"] is False


def _raise_once_after_apply(owner, method_name):
    port = owner.accounting_port
    original = port.execute
    state = {"raised": False}

    def wrapped(command):
        result = original(command)
        if not state["raised"]:
            state["raised"] = True
            raise RuntimeError("injected response loss after accounting commit")
        return result

    port.execute = wrapped
    return state


def test_resmgr_snapshot_accounting_retry_is_idempotent_after_effect_then_raise():
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=1024 * 1024 * 1024)
    _raise_once_after_apply(mgr._snapshot_store, "accounting_operation_fn")
    first = mgr.create_snapshot(name="s", manifests=["m"], cost_bytes=64,
                                operation_id="request:snapshot-create-1")
    assert first["ok"] is False
    assert first["operation_id"] == "request:snapshot-create-1"
    assert mgr.snapshot_status()["snapshot_bytes"] == 64

    retry = mgr.create_snapshot(name="s", manifests=["m"], cost_bytes=64,
                                 operation_id="request:snapshot-create-1")
    assert retry["ok"] is True
    assert mgr.snapshot_status()["snapshot_bytes"] == 64
    sid = retry["snapshot_id"]

    _raise_once_after_apply(mgr._snapshot_store, "accounting_operation_fn")
    deleted = mgr.delete_snapshot(sid)
    assert deleted["ok"] is False
    assert mgr.snapshot_status()["snapshot_bytes"] == 0
    assert mgr.list_snapshots()
    assert mgr.delete_snapshot(sid)["ok"] is True
    assert mgr.snapshot_status()["snapshot_bytes"] == 0


def test_resmgr_gc_accounting_retry_is_idempotent_after_effect_then_raise():
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=1024 * 1024 * 1024)
    _raise_once_after_apply(mgr._gc, "accounting_operation_fn")
    first = mgr.gc_register_blob(blob_id="blob-1", size=96)
    assert first["ok"] is False
    assert mgr.gc_status()["tracked_bytes"] == 0
    assert mgr._gc_bytes == 96

    retry = mgr.gc_register_blob(blob_id="blob-1", size=96)
    assert retry["ok"] is True
    assert mgr._gc_bytes == 96
    assert mgr.gc_remove_root("missing")["ok"] is False

    # Candidate publication is separate from accounting confirmation. The
    # capacity credit is applied once (effect-then-raise), but the candidate
    # stays pending (accounting_released=False) because the response was lost;
    # re-sweep does not re-run or re-publish it.
    _raise_once_after_apply(mgr._gc, "accounting_operation_fn")
    assert mgr.gc_sweep() == []
    assert mgr._gc_bytes == 0
    assert mgr.gc_status()["candidates"] == 1
    assert mgr.gc_list_candidates()[0]["accounting_released"] is False
    assert mgr.gc_sweep() == []
    assert mgr.gc_status()["candidates"] == 1


def test_snapshot_create_and_delete_success_replays_are_idempotent():
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=1024 * 1024 * 1024)
    kwargs = dict(name="s", manifests=["m"], cost_bytes=64,
                  operation_id="snapshot-create-idempotency")
    first = mgr.create_snapshot(**kwargs)
    replay = mgr.create_snapshot(**kwargs)
    assert replay["snapshot_id"] == first["snapshot_id"]
    assert replay["idempotent_replay"] is True
    mismatch = mgr.create_snapshot(name="different", manifests=["m"], cost_bytes=64,
                                   operation_id="snapshot-create-idempotency")
    assert mismatch["ok"] is False
    assert len(mgr.list_snapshots()) == 1
    assert mgr.snapshot_status()["snapshot_bytes"] == 64
    assert mgr.delete_snapshot(first["snapshot_id"])["ok"] is True
    assert mgr.delete_snapshot(first["snapshot_id"])["already_deleted"] is True
    assert mgr.snapshot_status()["snapshot_bytes"] == 0


def test_gc_register_success_replay_does_not_double_account():
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=1024 * 1024 * 1024)
    assert mgr.gc_register_blob(blob_id="blob-replay", size=32)["ok"] is True
    replay = mgr.gc_register_blob(blob_id="blob-replay", size=32)
    assert replay["idempotent_replay"] is True
    assert mgr._gc_bytes == 32
    assert mgr.gc_register_blob(blob_id="blob-replay", size=33)["ok"] is False


def _wrap_effect_then_raise(owner, attribute, action_filter=None):
    port = owner.accounting_port
    original = port.execute
    state = {"raised": False}

    def wrapped(command):
        result = original(command)
        action = command.action.value
        if action == "apply_delta" and command.domain.value == "update_committed":
            action = "commit"
        if action == "compensate":
            action = "rollback_commit"
        if not state["raised"] and (action_filter is None or action == action_filter):
            state["raised"] = True
            raise RuntimeError("injected accounting response loss")
        return result

    port.execute = wrapped
    return state


def test_update_stage_reserve_retry_does_not_double_reserve_after_response_loss():
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=4096)
    baseline_reserved = mgr.inflight_bytes()
    _wrap_effect_then_raise(mgr._update_manager, "accounting_operation_fn", "reserve")
    first = mgr.stage_update(roots={"system": "v1"}, data=b"x" * 64,
                             version_id="update-stage-retry")
    assert first["ok"] is False
    assert mgr.inflight_bytes() - baseline_reserved == 64
    retry = mgr.stage_update(roots={"system": "v1"}, data=b"x" * 64,
                             version_id="update-stage-retry")
    assert retry["ok"] is True
    assert mgr.inflight_bytes() - baseline_reserved == 64


def test_update_commit_effect_then_raise_compensates_parent_accounting():
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=4096)
    baseline_reserved = mgr.inflight_bytes()
    staged = mgr.stage_update(roots={"system": "v1"}, data=b"x" * 64,
                              version_id="update-commit-retry")
    assert staged["ok"] is True
    assert mgr.verify_update("update-commit-retry")["ok"] is True
    _wrap_effect_then_raise(mgr._update_manager, "accounting_operation_fn", "commit")
    committed = mgr.commit_update("update-commit-retry")
    assert committed["ok"] is False
    assert mgr.update_status()["current_generation"] == 0
    assert mgr._committed_update_bytes == 0
    assert mgr.inflight_bytes() == baseline_reserved
    assert mgr.verify_conservation() is True



def test_migration_commit_effect_then_raise_rolls_object_tier_back():
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=1024 * 1024)
    assert mgr.place("migration-object", "DURABLE", 16)["ok"] is True
    original_tier = mgr._objects["migration-object"]["tier"]
    original_record = mgr._record
    state = {"raised": False}

    def record_then_raise(*args, **kwargs):
        result = original_record(*args, **kwargs)
        if kwargs.get("trigger") == "migrate_commit" and not state["raised"]:
            state["raised"] = True
            raise RuntimeError("injected response loss after tier commit")
        return result

    mgr._record = record_then_raise
    scheduled = mgr.schedule_migration("migration-object", "capacity", b"m" * 64,
                                       bytes_per_tick=128)
    assert scheduled["ok"] is True
    jid = scheduled["job_id"]
    assert mgr.run_migration(jid) == "failed"
    assert mgr._objects["migration-object"]["tier"] == original_tier
    status = mgr.migration_status(jid)
    assert status["rolled_back"] is True
    assert status["committed"] is False
    assert status["rollback_callback_applied"] is True


def test_migration_rollback_callback_failure_remains_retryable():
    from runtime.migration import MigrationScheduler, MigrationState

    scheduler = MigrationScheduler(default_bytes_per_tick=128)
    state = {"applied": False, "raised": False}

    def commit(job, operation_id):
        state["applied"] = True

    def rollback(job, operation_id):
        assert operation_id == f"migration:{job.job_id}:g{job.generation}:rollback"
        state["applied"] = False
        if not state["raised"]:
            state["raised"] = True
            raise RuntimeError("injected rollback response loss")

    job = scheduler.create_job(obj_id="o", from_tier="a", to_tier="b",
                               data=b"x" * 64, on_commit_operation=commit,
                               on_rollback_operation=rollback)
    scheduler.tick(now=10.0)
    assert job.state == MigrationState.COMPLETED
    assert job.committed is True
    # Explicit cancellation of a completed job is rejected; exercise rollback
    # via a fresh pending job with a failed verification instead.
    job2 = scheduler.create_job(obj_id="o2", from_tier="a", to_tier="b",
                                data=b"y" * 64, verify_ok=False,
                                on_rollback_operation=rollback)
    scheduler.tick(now=11.0)
    assert job2.state == MigrationState.ROLLING_BACK
    assert job2.rollback_error == "injected rollback response loss"
    assert job2.rolled_back is False
    scheduler.tick(now=12.0)
    assert job2.state == MigrationState.FAILED
    assert job2.rolled_back is True
    assert job2.rollback_callback_applied is True


def test_migration_cancel_replay_and_job_generations_are_stable():
    from runtime.migration import MigrationScheduler, MigrationState

    scheduler = MigrationScheduler(default_bytes_per_tick=8)
    first = scheduler.create_job(obj_id="a", from_tier="x", to_tier="y", data=b"a" * 64)
    second = scheduler.create_job(obj_id="b", from_tier="x", to_tier="y", data=b"b" * 64)
    assert second.generation > first.generation
    assert scheduler.cancel(first.job_id) is True
    assert first.state == MigrationState.CANCELLED
    assert scheduler.cancel(first.job_id) is True
    assert first.rollback_callback_applied is True
    assert first.rolled_back is True


def test_migration_global_pause_does_not_starve_rollback_recovery():
    from runtime.migration import MigrationScheduler, MigrationState

    scheduler = MigrationScheduler(default_bytes_per_tick=128)
    attempts = {"count": 0}

    def rollback(job, operation_id):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("temporary rollback callback failure")

    job = scheduler.create_job(obj_id="o", from_tier="a", to_tier="b",
                               data=b"z" * 32, verify_ok=False,
                               on_rollback_operation=rollback)
    scheduler.tick(now=20.0)
    assert job.state == MigrationState.ROLLING_BACK
    scheduler.pause_all("ordinary work paused")
    progressed = scheduler.tick(now=21.0)
    assert job.job_id in progressed
    assert job.state == MigrationState.FAILED
    assert attempts["count"] == 2



def test_resmgr_migration_extension_callback_runs_outside_parent_lock():
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=1024 * 1024)
    mgr.place("lock-check", "DURABLE", 8)
    scheduled = mgr.schedule_migration("lock-check", "capacity", b"q" * 32,
                                       bytes_per_tick=64)
    job = mgr._migration_scheduler.jobs[scheduled["job_id"]]
    observed = {"called": False}

    def callback(snapshot, operation_id):
        observed["called"] = True
        assert not mgr._lock._is_owned()
        snapshot.error = "extension mutation must not touch live job"

    job.on_commit_operation = callback
    assert mgr.run_migration(job.job_id) == "completed"
    assert observed["called"] is True
    assert job.error is None
    assert mgr._objects["lock-check"]["tier"] == "capacity"


def test_migration_stale_commit_result_is_compensated_after_cancel():
    from runtime.migration import MigrationScheduler, MigrationState

    scheduler = MigrationScheduler(default_bytes_per_tick=128)
    effects = {"commit": 0, "rollback": 0}
    job = scheduler.create_job(
        obj_id="stale", from_tier="a", to_tier="b", data=b"s" * 16,
        on_commit_operation=lambda snapshot, op: effects.__setitem__("commit", effects["commit"] + 1),
        on_rollback_operation=lambda snapshot, op: effects.__setitem__("rollback", effects["rollback"] + 1),
    )
    scheduler.tick(now=30.0, defer_callbacks=True)
    commit_action = scheduler.take_pending_callbacks()[0]
    assert commit_action["phase"] == "commit"
    assert scheduler.cancel(job.job_id, defer_callbacks=True) is True
    assert job.state == MigrationState.ROLLING_BACK
    error = scheduler.execute_callback(commit_action)
    assert scheduler.finalize_callback(commit_action, error) is True
    assert job.state == MigrationState.ROLLING_BACK
    rollback_action = scheduler.take_pending_callbacks()[0]
    assert rollback_action["phase"] == "rollback"
    error = scheduler.execute_callback(rollback_action)
    assert scheduler.finalize_callback(rollback_action, error) is True
    assert job.state == MigrationState.CANCELLED
    assert job.committed is False
    assert effects == {"commit": 1, "rollback": 1}


def test_migration_callback_action_rejects_replaced_job_generation():
    from runtime.migration import MigrationScheduler

    scheduler = MigrationScheduler(default_bytes_per_tick=128)
    first = scheduler.create_job(obj_id="a", from_tier="x", to_tier="y", data=b"a" * 8)
    scheduler.tick(now=40.0, defer_callbacks=True)
    action = scheduler.take_pending_callbacks()[0]
    replacement = scheduler.create_job(obj_id="b", from_tier="x", to_tier="y", data=b"b" * 8,
                                       job_id="replacement")
    scheduler.jobs[first.job_id] = replacement
    # The callback action is detached at prepare time; execute never re-reads
    # the live job. The generation mismatch is rejected at locked finalize.
    assert scheduler.execute_callback(action) is None
    assert scheduler.finalize_callback(action, "stale") is False


def test_resmgr_rollback_extension_callback_runs_outside_parent_lock():
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=1024 * 1024)
    mgr.place("rollback-lock-check", "DURABLE", 8)
    original_tier = mgr._objects["rollback-lock-check"]["tier"]
    scheduled = mgr.schedule_migration("rollback-lock-check", "capacity", b"r" * 32,
                                       bytes_per_tick=64, verify_ok=False)
    job = mgr._migration_scheduler.jobs[scheduled["job_id"]]
    observed = {"called": False}

    def callback(snapshot, operation_id):
        observed["called"] = True
        assert not mgr._lock._is_owned()

    job.on_rollback_operation = callback
    assert mgr.run_migration(job.job_id) == "failed"
    assert observed["called"] is True
    assert mgr._objects["rollback-lock-check"]["tier"] == original_tier


def test_update_ambiguous_commit_retains_reservation_until_reconciliation():
    from runtime.operation_lifecycle import OperationState
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=4096)
    staged = mgr.stage_update(roots={"system": "v1"}, data=b"x" * 64,
                              version_id="update-ambiguous-commit")
    assert staged["ok"]
    assert mgr.verify_update("update-ambiguous-commit")["ok"]
    baseline = mgr.inflight_bytes()

    original = mgr._ledger.apply_accounting_delta
    def fail_before_effect(domain, delta):
        if domain == "update_committed" and delta > 0:
            raise RuntimeError("injected failure before capacity effect")
        return original(domain, delta)
    mgr._ledger.apply_accounting_delta = fail_before_effect

    result = mgr.commit_update("update-ambiguous-commit")
    assert not result["ok"]
    assert mgr.update_status()["current_generation"] == 0
    assert mgr._committed_update_bytes == 0
    assert mgr.inflight_bytes() == baseline  # do not release P while APPLYING is ambiguous
    assert mgr._operation_lifecycle.get("update:update-ambiguous-commit:commit").state == OperationState.APPLYING
    assert mgr.verify_conservation() is True
