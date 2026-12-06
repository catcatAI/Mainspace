from runtime.events import EventManager, EventType
from runtime.resmgr import ResMgr
from runtime.resmgr_evidence import (
    AppendReceipt, AppendStatus, BoundedEvidenceBuffer, DecisionRecord,
    EventRecord, JsonlDecisionSink, JsonlEventStore,
)


class RecordingDecisionSink:
    def __init__(self, receipt=None):
        self.receipt = receipt or AppendReceipt(AppendStatus.APPENDED, "decision-1")
        self.records = []

    def append(self, record):
        self.records.append(record)
        return self.receipt


class RecordingEventStore:
    def __init__(self, receipt=None):
        self.receipt = receipt or AppendReceipt(AppendStatus.APPENDED, "event-1")
        self.records = []

    def append(self, record):
        self.records.append(record)
        return self.receipt


def test_typed_decision_record_is_immutable_and_validated():
    inputs = {"object_id": "o1"}
    record = DecisionRecord("resmgr", "place", "place", "none", "placed",
                            inputs, "ok", True)
    inputs["object_id"] = "mutated"
    assert record.inputs["object_id"] == "o1"
    nested = {"items": [1, {"x": 2}]}
    nested_record = DecisionRecord("resmgr", "rule", "trigger", "a", "b",
                                   nested, "ok", True)
    nested["items"][1]["x"] = 9
    assert nested_record.inputs["items"][1]["x"] == 2
    try:
        DecisionRecord("", "rule", "trigger", "a", "b", {}, "ok", True)
    except ValueError:
        pass
    else:
        raise AssertionError("empty actor must be rejected")


def test_jsonl_adapters_report_not_configured_without_claiming_persistence():
    assert JsonlDecisionSink(None).append(
        DecisionRecord("a", "r", "t", "x", "y", {}, "ok", True)
    ).status is AppendStatus.NOT_CONFIGURED
    assert JsonlEventStore(None).append(
        EventRecord("e1", "auto_handled", "title", "", "k", 1.0)
    ).status is AppendStatus.NOT_CONFIGURED


def test_jsonl_decision_sink_surfaces_append_failure(monkeypatch):
    from runtime import diag

    def fail(*args, **kwargs):
        raise OSError("read-only target")

    monkeypatch.setattr(diag, "decision_record", fail)
    receipt = JsonlDecisionSink("unused/decisions.jsonl").append(
        DecisionRecord("a", "r", "t", "x", "y", {}, "ok", True)
    )
    assert receipt.status is AppendStatus.FAILED
    assert "read-only target" in receipt.error


def test_resmgr_decision_append_failure_does_not_reverse_or_mask_effect():
    mgr = ResMgr(raw_capacity_bytes=1000)
    mgr._decision_sink = RecordingDecisionSink(
        AppendReceipt(AppendStatus.FAILED, error="append failed")
    )
    result = mgr.place("evidence-object", "DURABLE", 20)
    assert result["ok"]
    assert mgr.has_object("evidence-object")
    assert mgr._last_decision_append.status is AppendStatus.FAILED


def test_event_store_failure_is_visible_but_event_remains_published():
    store = RecordingEventStore(AppendReceipt(AppendStatus.FAILED, error="disk full"))
    decisions = RecordingDecisionSink()
    manager = EventManager(event_store=store, decision_sink=decisions)
    result = manager.emit(event_type=EventType.AUTO_HANDLED, title="finished")
    assert result["ok"]
    assert result["persistence"] == "failed"
    assert result["persistence_error"] == "disk full"
    assert len(manager.list_events()) == 1
    assert len(store.records) == 1
    assert isinstance(store.records[0], EventRecord)
    assert len(decisions.records) == 1


def test_event_dedup_does_not_claim_second_persistence_append():
    store = RecordingEventStore()
    manager = EventManager(event_store=store)
    first = manager.emit(event_type="auto_handled", title="same", dedup_key="stable")
    second = manager.emit(event_type="auto_handled", title="same", dedup_key="stable")
    assert not first["deduped"] and second["deduped"]
    assert len(store.records) == 1


def test_event_capacity_refuses_new_events_without_evicting_existing_evidence():
    manager = EventManager(max_events=1)
    first = manager.emit(event_type="needs_action", title="first")
    second = manager.emit(event_type="needs_action", title="second")
    assert first["ok"]
    assert not second["ok"]
    assert second["persistence"] == "rejected"
    assert [item["title"] for item in manager.list_events()] == ["first"]
    assert manager.acknowledge(first["event_id"])["ok"]
    assert manager.prune_acknowledged(older_than=float("inf")) == [first["event_id"]]
    assert manager.emit(event_type="needs_action", title="second")["ok"]


def test_bounded_evidence_buffer_rejects_instead_of_evicting():
    buffer = BoundedEvidenceBuffer(max_records=2)
    assert buffer.append("a").status is AppendStatus.APPENDED
    assert buffer.append("b").status is AppendStatus.APPENDED
    receipt = buffer.append("c")
    assert receipt.status is AppendStatus.REJECTED
    assert buffer.snapshot() == ("a", "b")
    assert buffer.remaining == 0 and buffer.rejected == 1


def test_injected_event_store_exception_is_converted_to_failed_receipt():
    class RaisingStore:
        def append(self, _record):
            raise OSError("store raised after publication")

    manager = EventManager(event_store=RaisingStore())
    result = manager.emit(event_type="auto_handled", title="published")
    assert result["ok"]
    assert result["persistence"] == "failed"
    assert "store raised" in result["persistence_error"]
    assert len(manager.list_events()) == 1


def test_injected_decision_sink_exception_is_converted_to_failed_receipt():
    class RaisingSink:
        def append(self, _record):
            raise OSError("decision sink unavailable")

    manager = EventManager(decision_sink=RaisingSink())
    result = manager.emit(event_type="auto_handled", title="published")
    assert result["ok"]
    assert result["decision_persistence"] == "failed"
    assert "decision sink unavailable" in result["decision_persistence_error"]


def test_resmgr_injected_decision_sink_exception_does_not_mask_effect():
    class RaisingSink:
        def append(self, _record):
            raise OSError("decision sink unavailable")

    mgr = ResMgr(raw_capacity_bytes=1000)
    mgr._decision_sink = RaisingSink()
    assert mgr.place("sink-exception-object", "DURABLE", 12)["ok"]
    assert mgr.has_object("sink-exception-object")
    assert mgr._last_decision_append.status is AppendStatus.FAILED


def test_resmgr_injects_one_shared_decision_sink_into_all_child_owners():
    sink = RecordingDecisionSink()
    mgr = ResMgr(raw_capacity_bytes=1000, decision_sink=sink)
    children = (
        mgr._quarantine, mgr._update_manager, mgr._snapshot_store,
        mgr._scrubber, mgr._gc, mgr._key_rotation, mgr._events,
    )
    assert all(child.decision_sink is sink for child in children)


def test_policy_module_uses_typed_sink_and_preserves_decision_fields():
    from runtime.policy import PolicyModule, PolicyReply

    sink = RecordingDecisionSink()
    policy = PolicyModule(decision_sink=sink)
    policy._record("exec", PolicyReply("DENY", "POLICY.TEST", 100, "blocked"),
                   {"subject": "app"})
    assert len(sink.records) == 1
    record = sink.records[0]
    assert record.actor == "policy.module"
    assert record.rule == "POLICY.TEST"
    assert record.trigger == "exec"
    assert record.to_state == "DENY"
    assert record.policy_id == "POLICY.TEST"


def test_operation_evidence_export_is_detached_and_content_addressed():
    mgr = ResMgr(raw_capacity_bytes=1000)
    assert mgr.create_snapshot(name="export", manifests=["m"], cost_bytes=10,
                               operation_id="snapshot:export:create")["ok"]
    first = mgr.export_operation_evidence()
    second = mgr.export_operation_evidence()
    assert first.export_id == second.export_id
    assert first.content_digest == second.content_digest
    assert first.lifecycle_records
    assert first.child_events["migration"] == ()
    assert first.reconciliation.safe_to_continue
    # Subsequent state changes cannot mutate an already exported bundle.
    assert mgr.create_snapshot(name="later", manifests=["m2"], cost_bytes=20,
                               operation_id="snapshot:later:create")["ok"]
    assert len(first.lifecycle_records) == 1
    assert len(mgr.export_operation_evidence().lifecycle_records) == 2


def test_operation_evidence_pin_blocks_release_until_unpinned_and_durably_archived():
    from runtime.resmgr_evidence import (
        ArchiveReceiptStatus, EvidenceArchiveReceipt,
    )

    mgr = ResMgr(raw_capacity_bytes=1000)
    assert mgr.place("pinned-object", "DURABLE", 10)["ok"]
    bundle = mgr.export_operation_evidence()
    token = mgr.pin_operation_evidence(bundle)
    receipt = EvidenceArchiveReceipt(
        export_id=bundle.export_id, content_digest=bundle.content_digest,
        status=ArchiveReceiptStatus.ACCEPTED, durable=True, archive_ref="archive:1",
    )
    assert mgr.acknowledge_operation_evidence_archive(receipt)
    assert not mgr.operation_evidence_can_release(bundle)
    assert mgr.release_operation_evidence_pin(token)
    assert mgr.operation_evidence_can_release(bundle)
    assert not mgr.release_operation_evidence_pin(token)


def test_non_durable_or_mismatched_archive_receipt_never_authorizes_release():
    from runtime.resmgr_evidence import (
        ArchiveReceiptStatus, EvidenceArchiveReceipt,
    )

    mgr = ResMgr(raw_capacity_bytes=1000)
    assert mgr.place("archive-object", "DURABLE", 10)["ok"]
    bundle = mgr.export_operation_evidence()
    pin = mgr.pin_operation_evidence(bundle)
    non_durable = EvidenceArchiveReceipt(
        bundle.export_id, bundle.content_digest, ArchiveReceiptStatus.ACCEPTED,
        durable=False,
    )
    mismatch = EvidenceArchiveReceipt(
        bundle.export_id, "0" * 64, ArchiveReceiptStatus.ACCEPTED,
        durable=True,
    )
    assert not mgr.acknowledge_operation_evidence_archive(non_durable)
    assert not mgr.acknowledge_operation_evidence_archive(mismatch)
    assert not mgr.operation_evidence_can_release(bundle)
    assert mgr.release_operation_evidence_pin(pin)


def test_evidence_pin_capacity_backpressures_without_dropping_existing_pins():
    from runtime.resmgr_evidence import EvidencePinRegistry

    mgr = ResMgr(raw_capacity_bytes=1000)
    assert mgr.place("pin-capacity", "DURABLE", 10)["ok"]
    bundle = mgr.export_operation_evidence()
    pins = EvidencePinRegistry(max_pins=1)
    token = pins.pin(bundle)
    try:
        pins.pin(bundle)
    except RuntimeError as exc:
        assert "capacity" in str(exc)
    else:
        raise AssertionError("pin capacity must reject overflow")
    assert pins.pin_count(bundle.export_id) == 1
    assert pins.release_pin(token)


def test_operation_lifecycle_capacity_backpressures_before_effect_and_reserves_compensation():
    from runtime.operation_lifecycle import EvidenceCapacityError, OperationLifecycleLedger

    ledger = OperationLifecycleLedger(max_records=3, compensation_reserve=1)
    effects = []
    assert ledger.apply_once("normal:1", "test", "apply", 1,
                             lambda: effects.append("normal:1"))
    assert ledger.apply_once("normal:2", "test", "apply", 1,
                             lambda: effects.append("normal:2"))
    assert not ledger.apply_once("normal:1", "test", "apply", 1,
                                 lambda: effects.append("replay"))
    try:
        ledger.apply_once("normal:3", "test", "apply", 1,
                          lambda: effects.append("must-not-run"))
    except EvidenceCapacityError:
        pass
    else:
        raise AssertionError("normal operation must be backpressured")
    assert effects == ["normal:1", "normal:2"]
    assert ledger.capacity_snapshot()["normal_available"] == 0
    assert ledger.capacity_snapshot()["compensation_available"] == 1
    assert ledger.apply_once("comp:1", "test", "compensate", -1,
                             lambda: effects.append("comp:1"),
                             evidence_class="compensation")
    assert effects[-1] == "comp:1"
    try:
        ledger.apply_once("comp:2", "test", "compensate", -1,
                          lambda: effects.append("must-not-run"),
                          evidence_class="compensation")
    except EvidenceCapacityError:
        pass
    else:
        raise AssertionError("compensation reserve must also be bounded")


def test_compensation_capacity_failure_does_not_mutate_original_lifecycle():
    from runtime.capacity_ledger import CapacityLedger
    from runtime.operation_lifecycle import OperationLifecycleLedger, OperationState
    from runtime.resmgr_accounting import ResMgrAccountingPort
    from runtime.resmgr_contracts import (
        AccountingAction, AccountingCommand, AccountingDomain,
        AccountingErrorCode,
    )

    ledger = OperationLifecycleLedger(max_records=1, compensation_reserve=0)
    capacity = CapacityLedger(100)
    port = ResMgrAccountingPort(capacity, ledger, lambda: 0)
    original = AccountingCommand(
        operation_id="original:update", action=AccountingAction.APPLY_DELTA,
        amount_bytes=5, domain=AccountingDomain.UPDATE_COMMITTED,
    )
    assert port.execute(original).ok
    compensation = AccountingCommand(
        operation_id="compensate:update", action=AccountingAction.COMPENSATE,
        amount_bytes=-5, domain=AccountingDomain.UPDATE_COMMITTED,
        related_operation_id="original:update",
    )
    result = port.execute(compensation)
    assert not result.ok
    assert result.error_code is AccountingErrorCode.EVIDENCE_CAPACITY
    assert ledger.get("original:update").state is OperationState.APPLIED
    assert ledger.get("compensate:update") is None
    assert capacity.committed_update_bytes == 5


def test_resmgr_exposes_operation_evidence_capacity_configuration():
    mgr = ResMgr(raw_capacity_bytes=1000, operation_evidence_limit=4,
                 operation_evidence_compensation_reserve=1)
    capacity = mgr.operation_evidence_capacity()
    assert capacity == {
        "max_records": 4,
        "compensation_reserve": 1,
        "used_records": 0,
        "normal_available": 3,
        "compensation_available": 4,
    }


def test_resmgr_accounting_operation_is_backpressured_before_child_publication():
    mgr = ResMgr(raw_capacity_bytes=1000, operation_evidence_limit=3,
                 operation_evidence_compensation_reserve=1)
    assert mgr.gc_register_blob(blob_id="bounded-a", size=1)["ok"]
    assert mgr.gc_register_blob(blob_id="bounded-b", size=1)["ok"]
    before = mgr.account()
    rejected = mgr.gc_register_blob(blob_id="bounded-c", size=1)
    assert not rejected["ok"]
    assert "evidence capacity exhausted" in rejected["reason"]
    assert mgr._gc.blob_snapshot("bounded-c") is None
    assert mgr._gc_bytes == 2
    assert mgr.operation_evidence_capacity()["normal_available"] == 0
    assert mgr.operation_evidence_capacity()["compensation_available"] == 1


def test_migration_commit_evidence_backpressure_uses_reserved_rollback_slot():
    mgr = ResMgr(raw_capacity_bytes=1000, operation_evidence_limit=1,
                 operation_evidence_compensation_reserve=1)
    assert mgr.place("bounded-migration", "DURABLE", 4)["ok"]
    scheduled = mgr.schedule_migration("bounded-migration", "fast", b"data",
                                       job_id="bounded-migration-job", bytes_per_tick=16)
    assert scheduled["ok"]
    result = mgr.run_migration("bounded-migration-job")
    assert result == "failed"
    assert mgr._ledger.get_object("bounded-migration").tier == "reliable"
    capacity = mgr.operation_evidence_capacity()
    assert capacity["used_records"] == 1
    assert capacity["normal_available"] == 0
    assert capacity["compensation_available"] == 0
