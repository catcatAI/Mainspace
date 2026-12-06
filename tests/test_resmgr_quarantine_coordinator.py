from runtime.resmgr import ResMgr
from runtime.resmgr_quarantine import ResMgrQuarantineCoordinator


def test_quarantine_coordinator_uses_existing_parent_lock_and_child_owners():
    mgr = ResMgr(raw_capacity_bytes=100_000)
    coordinator = mgr._quarantine_coordinator
    assert isinstance(coordinator, ResMgrQuarantineCoordinator)
    assert coordinator._parent_lock is mgr._lock
    assert not hasattr(coordinator, "_lock")
    assert coordinator._ledger is mgr._ledger
    assert coordinator._quarantine is mgr._quarantine
    assert coordinator._gc is mgr._gc


def test_accounting_port_transfer_effect_is_late_bound_to_coordinator():
    mgr = ResMgr(raw_capacity_bytes=100_000)
    assert mgr.place("late-bound", "DURABLE", 19)["ok"]
    coordinator = mgr._quarantine_coordinator
    original = coordinator.apply_transfer
    calls = []

    def observed(command):
        assert mgr._lock._is_owned()
        calls.append(command.operation_id)
        return original(command)

    coordinator.apply_transfer = observed
    moved = mgr.quarantine_object(
        "late-bound", "late-binding", operation_id="late-bound:to-r",
    )
    assert moved["ok"]
    assert calls == ["late-bound:to-r"]
    assert mgr._ledger.get_object("late-bound") is None


def test_gc_handoff_is_delegated_under_parent_lock_and_private_wrapper_remains():
    mgr = ResMgr(raw_capacity_bytes=100_000)
    assert mgr.place("handoff", "DURABLE", 23)["ok"]
    moved = mgr.quarantine_object(
        "handoff", "handoff", ttl_days=1, now=1000.0,
        operation_id="handoff:to-r",
    )
    assert moved["ok"]
    coordinator = mgr._quarantine_coordinator
    original = coordinator.handoff_item
    calls = []

    def observed(item_id):
        assert mgr._lock._is_owned()
        calls.append(item_id)
        return original(item_id)

    coordinator.handoff_item = observed
    expired = mgr.expire_quarantine(now=moved["expires_at"] + 1)
    assert expired == [moved["item_id"]]
    assert calls == [moved["item_id"]]
    with mgr._lock:
        assert mgr._handoff_quarantine_item(moved["item_id"]) is False


def test_legacy_private_transfer_and_handoff_methods_remain_delegates():
    mgr = ResMgr(raw_capacity_bytes=100_000)
    seen = []
    mgr._quarantine_coordinator.apply_transfer = lambda command: seen.append(("transfer", command))
    mgr._quarantine_coordinator.handoff_item = lambda item_id: seen.append(("handoff", item_id)) or True
    marker = object()
    assert mgr._apply_quarantine_transfer(marker) is None
    assert mgr._handoff_quarantine_item("q-compat") is True
    assert seen == [("transfer", marker), ("handoff", "q-compat")]


def test_expiry_early_delete_and_acknowledgement_wrappers_delegate_under_parent_lock():
    mgr = ResMgr(raw_capacity_bytes=100_000)
    assert mgr.place("ack-coordinator", "DURABLE", 17)["ok"]
    moved = mgr.quarantine_object(
        "ack-coordinator", "coordinator", operation_id="ack-coordinator:in",
    )
    assert moved["ok"]
    assert mgr.restore_quarantine(
        moved["item_id"], operation_id="ack-coordinator:out",
    )["ok"]
    coordinator = mgr._quarantine_coordinator
    original = coordinator.acknowledge_terminal
    calls = []

    def observed(item_id):
        assert mgr._lock._is_owned()
        calls.append(item_id)
        return original(item_id)

    coordinator.acknowledge_terminal = observed
    assert mgr.acknowledge_quarantine_item(moved["item_id"])
    assert calls == [moved["item_id"]]


def test_early_delete_facade_delegates_protocol_to_coordinator_under_parent_lock():
    mgr = ResMgr(raw_capacity_bytes=100_000)
    assert mgr.place("early-delete-coordinator", "DURABLE", 13)["ok"]
    moved = mgr.quarantine_object(
        "early-delete-coordinator", "early", now=1000.0,
        operation_id="early-delete-coordinator:in",
    )
    assert moved["ok"]
    requested = mgr.request_early_quarantine_delete(moved["item_id"], now=1000.0)
    assert requested["ok"]
    coordinator = mgr._quarantine_coordinator
    original = coordinator.early_delete_item
    calls = []

    def observed(item_id, now=None):
        assert mgr._lock._is_owned()
        calls.append((item_id, now))
        return original(item_id, now)

    coordinator.early_delete_item = observed
    result = mgr.early_delete_quarantine(moved["item_id"], now=87400.0)
    assert result == {"ok": True, "item_id": moved["item_id"], "gc_candidate": True}
    assert calls == [(moved["item_id"], 87400.0)]


def test_public_transfer_wrappers_delegate_to_coordinator_under_parent_lock():
    mgr = ResMgr(raw_capacity_bytes=100_000)
    assert mgr.place("wrapper-delegate", "DURABLE", 29)["ok"]
    coordinator = mgr._quarantine_coordinator
    original_submit = coordinator.quarantine_object
    original_restore = coordinator.restore_quarantine
    calls = []

    def observed_submit(*args, **kwargs):
        assert mgr._lock._is_owned()
        calls.append("submit")
        return original_submit(*args, **kwargs)

    def observed_restore(*args, **kwargs):
        assert mgr._lock._is_owned()
        calls.append("restore")
        return original_restore(*args, **kwargs)

    coordinator.quarantine_object = observed_submit
    coordinator.restore_quarantine = observed_restore
    moved = mgr.quarantine_object(
        "wrapper-delegate", "delegate", operation_id="wrapper-delegate:in",
    )
    assert moved["ok"]
    restored = mgr.restore_quarantine(
        moved["item_id"], operation_id="wrapper-delegate:out",
    )
    assert restored["ok"]
    assert calls == ["submit", "restore"]


def test_resmgr_transfer_wrappers_contain_no_transfer_or_gc_implementation():
    import inspect
    from runtime.resmgr import ResMgr

    submit = inspect.getsource(ResMgr.quarantine_object)
    restore = inspect.getsource(ResMgr.restore_quarantine)
    transfer = inspect.getsource(ResMgr._apply_quarantine_transfer)
    handoff = inspect.getsource(ResMgr._handoff_quarantine_item)
    assert "_quarantine_coordinator.quarantine_object" in submit
    assert "_quarantine_coordinator.restore_quarantine" in restore
    assert "AccountingCommand" not in submit + restore
    assert "preflight_transfer" not in submit + restore
    assert "_quarantine_coordinator.apply_transfer" in transfer
    assert "_quarantine_coordinator.handoff_item" in handoff
