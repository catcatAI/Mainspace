import inspect

from runtime.resmgr import ResMgr, EIGHT_GIB


PUBLIC_METHODS = frozenset({
    "account", "acknowledge_event", "acknowledge_key_rotation", "acknowledge_operation_evidence_archive",
    "acknowledge_quarantine_item",
    "active_event_count", "available_bytes", "boot_check_update",
    "cancel_key_rotation", "cancel_migration", "capacity",
    "child_operation_history", "commit_update", "create_snapshot",
    "delete_snapshot", "early_delete_quarantine", "emit_event",
    "expire_quarantine", "explain_decision", "export_operation_evidence",
    "free_raw_bytes", "freeze", "gc_add_blob_to_root", "gc_add_root",
    "gc_collect", "gc_list_candidates", "gc_mark", "gc_migrations",
    "gc_register_blob", "gc_remove_blob_from_root", "gc_remove_root",
    "gc_status", "gc_sweep", "gc_unregister_blob", "get_event",
    "has_object", "health", "inflight_bytes", "key_rotation_capacity", "key_rotation_status",
    "list_events", "list_key_rotations", "list_snapshots", "list_updates",
    "migrate", "migration_capacity", "migration_status", "acknowledge_migration", "operation_evidence_can_release",
    "operation_evidence_capacity", "override", "pause_all_migrations",
    "pause_key_rotation", "pause_migration", "pin_operation_evidence",
    "place", "prune_snapshots", "quarantine_object", "quarantine_capacity", "quarantine_status",
    "raw_capacity", "reclaim", "reconcile_operation_lifecycle",
    "regenerable_bytes", "register_scrub_blob", "release_operation_evidence_pin",
    "release_reservation", "report_signal", "request_early_quarantine_delete",
    "reserve", "reserved_bytes", "restore_quarantine", "restore_snapshot",
    "resume_all_migrations", "resume_key_rotation", "resume_migration",
    "rollback_update", "rotate_keys", "run_key_rotation", "run_migration",
    "schedule_migration", "scrub_all", "scrub_status", "scrub_tick",
    "set_raw_capacity", "snapshot_status", "stage_update", "tick_key_rotation",
    "tick_migrations", "unregister_scrub_blob", "update_status", "used_bytes",
    "verify_conservation", "verify_update", "why",
})


def test_resmgr_public_method_surface_is_preserved():
    public = {
        name for name, member in inspect.getmembers(ResMgr, predicate=inspect.isfunction)
        if not name.startswith("_")
    }
    assert public == PUBLIC_METHODS


def test_constructor_keeps_original_positional_prefix_and_appends_optional_controls():
    signature = inspect.signature(ResMgr)
    params = list(signature.parameters.values())
    assert [item.name for item in params[:4]] == [
        "root", "raw_capacity_bytes", "migration_scheduler", "scrub_repair_stage_fn"
    ]
    assert all(item.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD for item in params[:4])
    assert [item.name for item in params[4:]] == [
        "decision_sink", "operation_evidence_limit", "operation_evidence_compensation_reserve",
        "key_rotation_max_active_jobs", "key_rotation_max_retained_jobs",
        "key_rotation_max_active_payload_bytes", "key_rotation_max_retained_objects",
        "key_rotation_max_objects_per_job", "migration_max_active_jobs",
        "migration_max_retained_jobs", "migration_max_job_payload_bytes",
        "migration_max_retained_payload_bytes", "quarantine_max_active_items",
        "quarantine_max_retained_items", "quarantine_max_journal_records",
        "quarantine_max_item_id_chars", "quarantine_max_object_id_chars",
        "quarantine_max_operation_id_chars", "quarantine_max_owner_chars",
        "quarantine_max_reason_chars", "quarantine_max_ttl_days"
    ]
    assert params[4].default is None
    assert params[5].default == 65536
    assert params[6].default is None
    assert [item.default for item in params[7:12]] == [16, 1024, 256 * 1024 * 1024, 65536, 4096]
    assert [item.default for item in params[12:16]] == [None, None, None, None]
    assert [item.default for item in params[16:19]] == [4096, 65536, 65536]
    assert [item.default for item in params[19:]] == [256, 256, 256, 256, 1024, 36500]


def test_locked_facade_methods_retain_introspectable_signatures():
    expected = {
        "place": ("self", "obj_id", "intent", "size", "hints"),
        "reserve": ("self", "size", "ttl", "actor"),
        "quarantine_object": ("self", "obj_id", "reason", "owner", "ttl_days",
                              "now", "operation_id", "item_id"),
        "restore_quarantine": ("self", "item_id", "now", "operation_id"),
        "acknowledge_quarantine_item": ("self", "item_id"),
        "emit_event": ("self", "event_type", "title", "detail", "dedup_key",
                       "decision_refs", "extra", "now"),
        "create_snapshot": ("self", "name", "manifests", "cost_bytes", "retention",
                            "owner", "now", "operation_id"),
        "stage_update": ("self", "roots", "data", "version_id", "size"),
    }
    for name, parameters in expected.items():
        assert tuple(inspect.signature(getattr(ResMgr, name)).parameters) == parameters


def test_module_constant_and_legacy_child_import_paths_remain_available():
    from runtime.migration import MigrationScheduler, MigrationJob
    from runtime.quarantine import QuarantineZone
    from runtime.update import UpdateManager
    from runtime.snapshot import SnapshotStore
    from runtime.scrub import Scrubber
    from runtime.gc import GCManager
    from runtime.keyrotation import KeyRotationManager
    from runtime.events import EventManager

    assert EIGHT_GIB == 8 * 1024 ** 3
    assert all(item is not None for item in (
        MigrationScheduler, MigrationJob, QuarantineZone, UpdateManager,
        SnapshotStore, Scrubber, GCManager, KeyRotationManager, EventManager,
    ))


def test_legacy_positional_constructor_and_result_shapes_are_preserved():
    from runtime.migration import MigrationScheduler

    supplied = MigrationScheduler(default_bytes_per_tick=17)
    mgr = ResMgr(None, 10_000, supplied, None)
    assert mgr.raw_capacity() == 10_000

    placed = mgr.place("compat-object", "DURABLE", 10)
    assert placed == {
        "ok": True, "obj": "compat-object", "tier": "reliable", "regenerable": False,
    }
    invalid = mgr.place("bad", "UNKNOWN", 1)
    assert invalid == {"ok": False, "reason": "unknown intent: UNKNOWN"}
    missing = mgr.migrate("missing", "fast")
    assert missing == {"ok": False, "reason": "unknown object"}
    negative = mgr.reserve(-1)
    assert negative == {"ok": False, "reason": "negative size"}

    capacity = mgr.capacity()
    assert {"available_bytes", "used_bytes", "reserved_bytes", "raw_capacity_bytes",
            "status", "note"}.issubset(capacity)


def test_read_only_child_views_keep_their_existing_shape_and_detachment():
    mgr = ResMgr(raw_capacity_bytes=10_000)
    assert mgr.place("view-object", "DURABLE", 10)["ok"]
    view = mgr.quarantine
    assert view.capacity_snapshot()["used_bytes"] == 0
    try:
        view.capacity_bytes = 999
    except AttributeError:
        pass
    else:
        raise AssertionError("child view must remain read-only")

    update_view = mgr.update_manager
    detached = update_view.current
    detached.generation = 999
    assert mgr.update_status()["current_generation"] == 0


def test_decision_and_event_jsonl_legacy_field_schemas_are_purely_inspectable(monkeypatch):
    from runtime import diag
    from runtime.resmgr_evidence import (
        DecisionRecord, EventRecord, JsonlDecisionSink, JsonlEventStore,
    )

    captured = {}

    def capture_append(_path, obj):
        captured["decision"] = dict(obj)
        return "record-1"

    monkeypatch.setattr(diag, "_append", capture_append)
    receipt = JsonlDecisionSink("unused/decisions.jsonl").append(
        DecisionRecord("resmgr", "place", "place", "none", "placed",
                       {"object_id": "o"}, "ok", True, policy_id="PO_RESOURCE")
    )
    assert receipt.record_id == "record-1"
    assert set(captured["decision"]) == {
        "ts", "record_id", "kind", "actor", "rule", "trigger", "from", "to",
        "policy_id", "decision", "inputs", "result", "reversible",
    }

    event = EventRecord("evt-1", "auto_handled", "done", "detail", "dedup",
                        1.0, ("record-1",))
    encoded = JsonlEventStore.encode(event)
    assert set(encoded) == {
        "event_id", "type", "title", "detail", "dedup_key", "created_at", "decision_refs",
    }
    assert encoded["decision_refs"] == ["record-1"]


def test_event_and_decision_failure_statuses_are_additive_to_legacy_result_shape():
    mgr = ResMgr(raw_capacity_bytes=10_000)
    result = mgr.emit_event(event_type="auto_handled", title="compat")
    assert result["ok"] is True
    assert result["deduped"] is False
    assert result["persistence"] == "not_configured"
    assert result["decision_persistence"] == "not_configured"
    assert mgr.list_events()[0]["title"] == "compat"
