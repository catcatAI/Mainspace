import pytest

from runtime.app_lifecycle_adapter import (
    AdapterApplyStatus, AppLifecycleAdapter, AppLifecycleAdapterError,
)
from runtime.graph.application_supervisor import (
    AppLifecycleEvent, AppLifecycleEventBatch, AppLifecycleRecord,
    AppLifecycleSnapshot, GraphApplicationSupervisor, InstanceState,
    LifecycleReadStatus,
)
from runtime.spatial_contracts import AppInstanceRef, AppRuntimeState


def _app():
    return AppInstanceRef("apps", "instance-a", 1, "calculator", "1")


def test_adapter_requires_full_snapshot_then_maps_exact_instance_identity():
    supervisor = GraphApplicationSupervisor(owner_id="apps", owner_generation=4)
    instance = supervisor.start("calculator", lambda: type("App", (), {
        "runtime": object(), "plan": type("Plan", (), {"plan_hash": "h"})(),
        "close": lambda self: None,
    })(), lambda *args: None, application_version="1")
    adapter = AppLifecycleAdapter()
    snapshot = supervisor.lifecycle_snapshot()
    assert adapter.apply_snapshot(snapshot) == AdapterApplyStatus.APPLIED
    adapted = adapter.snapshot()
    assert adapted.records[0].app_instance.instance_id == instance
    assert adapted.records[0].runtime_state == AppRuntimeState.RUNNING
    assert adapted.owner_generation == 4


def test_adapter_applies_contiguous_events_and_exact_replay_is_idempotent():
    supervisor = GraphApplicationSupervisor(owner_id="apps")
    instance = supervisor.start("calculator", lambda: type("App", (), {
        "runtime": object(), "plan": type("Plan", (), {"plan_hash": "h"})(),
        "close": lambda self: None,
    })(), lambda *args: None)
    adapter = AppLifecycleAdapter()
    adapter.apply_snapshot(AppLifecycleSnapshot("apps", 1, 0, ()))
    batch = supervisor.lifecycle_events_since(0)
    assert adapter.apply_events(batch) == AdapterApplyStatus.APPLIED
    assert adapter.snapshot().records[0].app_instance.instance_id == instance
    assert adapter.snapshot().records[0].runtime_state == AppRuntimeState.RUNNING
    assert adapter.apply_events(batch) == AdapterApplyStatus.DUPLICATE


def test_gap_requires_authoritative_snapshot_reset():
    adapter = AppLifecycleAdapter()
    adapter.apply_snapshot(AppLifecycleSnapshot("apps", 1, 0, ()))
    gap = AppLifecycleEventBatch("apps", 1, 0, 3, LifecycleReadStatus.GAP, ())
    assert adapter.apply_events(gap) == AdapterApplyStatus.RESET_REQUIRED
    fresh = AppLifecycleSnapshot("apps", 1, 3, ())
    assert adapter.apply_snapshot(fresh) == AdapterApplyStatus.APPLIED


def test_adapter_rejects_foreign_owner_generation_and_conflicting_replay():
    adapter = AppLifecycleAdapter()
    adapter.apply_snapshot(AppLifecycleSnapshot("apps", 1, 0, ()))
    foreign = AppLifecycleEventBatch("apps", 2, 0, 0, LifecycleReadStatus.OK, ())
    with pytest.raises(AppLifecycleAdapterError, match="foreign"):
        adapter.apply_events(foreign)

    ref = _app()
    event = AppLifecycleEvent("apps", 1, ref, InstanceState.RUNNING, 1)
    batch = AppLifecycleEventBatch("apps", 1, 0, 1, LifecycleReadStatus.OK, (event,))
    assert adapter.apply_events(batch) == AdapterApplyStatus.APPLIED
    conflict = AppLifecycleEventBatch("apps", 1, 0, 1, LifecycleReadStatus.OK, (
        AppLifecycleEvent("apps", 1, ref, InstanceState.FAILED, 1),
    ))
    with pytest.raises(AppLifecycleAdapterError, match="replay"):
        adapter.apply_events(conflict)


def test_adapter_rejects_malformed_foreign_ref_and_duplicate_snapshot_records():
    adapter = AppLifecycleAdapter()
    foreign_ref = AppInstanceRef("other", "x", 1, "app", "1")
    snap = AppLifecycleSnapshot("apps", 1, 1, (
        AppLifecycleRecord(foreign_ref, InstanceState.RUNNING, 1),
    ))
    with pytest.raises(AppLifecycleAdapterError, match="foreign"):
        adapter.apply_snapshot(snap)
    ref = _app()
    duplicate = AppLifecycleSnapshot("apps", 1, 1, (
        AppLifecycleRecord(ref, InstanceState.RUNNING, 1),
        AppLifecycleRecord(ref, InstanceState.RUNNING, 1),
    ))
    with pytest.raises(AppLifecycleAdapterError, match="duplicate"):
        adapter.apply_snapshot(duplicate)


def test_adapter_rejects_noncontiguous_events_and_revision_regression():
    adapter = AppLifecycleAdapter()
    adapter.apply_snapshot(AppLifecycleSnapshot("apps", 1, 0, ()))
    event = AppLifecycleEvent("apps", 1, _app(), InstanceState.RUNNING, 2)
    batch = AppLifecycleEventBatch("apps", 1, 0, 2, LifecycleReadStatus.OK, (event,))
    assert adapter.apply_events(batch) == AdapterApplyStatus.RESET_REQUIRED
    adapter.apply_snapshot(AppLifecycleSnapshot("apps", 1, 1, ()))
    with pytest.raises(AppLifecycleAdapterError, match="stale"):
        adapter.apply_snapshot(AppLifecycleSnapshot("apps", 1, 0, ()))


def test_adapter_rejects_mutable_snapshot_and_conflicting_instance_metadata():
    adapter = AppLifecycleAdapter()
    with pytest.raises(AppLifecycleAdapterError, match="mutable"):
        adapter.apply_snapshot(AppLifecycleSnapshot("apps", 1, 0, []))
    adapter.apply_snapshot(AppLifecycleSnapshot("apps", 1, 0, ()))
    ref = _app()
    first = AppLifecycleEvent("apps", 1, ref, InstanceState.STARTING, 1)
    assert adapter.apply_events(AppLifecycleEventBatch("apps", 1, 0, 1, LifecycleReadStatus.OK, (first,))) == AdapterApplyStatus.APPLIED
    changed = AppInstanceRef("apps", "instance-a", 1, "different-app", "1")
    conflicting = AppLifecycleEvent("apps", 1, changed, InstanceState.RUNNING, 2)
    with pytest.raises(AppLifecycleAdapterError, match="conflicting AppInstanceRef"):
        adapter.apply_events(AppLifecycleEventBatch("apps", 1, 1, 2, LifecycleReadStatus.OK, (conflicting,)))


def test_adapter_rejects_incomplete_ok_batch_even_when_gap_is_before_current_cursor():
    adapter = AppLifecycleAdapter()
    adapter.apply_snapshot(AppLifecycleSnapshot("apps", 1, 1, ()))
    # The adapter knows revision 1, but the batch claims to start at 0 and omits it.
    event = AppLifecycleEvent("apps", 1, _app(), InstanceState.RUNNING, 2)
    incomplete = AppLifecycleEventBatch("apps", 1, 0, 2, LifecycleReadStatus.OK, (event,))
    assert adapter.apply_events(incomplete) == AdapterApplyStatus.RESET_REQUIRED
