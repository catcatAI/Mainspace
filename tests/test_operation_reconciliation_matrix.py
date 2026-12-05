from dataclasses import replace

import pytest

from runtime.operation_reconciliation import ReconciliationStatus
from runtime.resmgr import ResMgr


def populated_resmgr():
    mgr = ResMgr(raw_capacity_bytes=2_000_000)
    assert mgr.create_snapshot(name="matrix", manifests=["m"], cost_bytes=7,
                               operation_id="snapshot:matrix:create")["ok"]
    assert mgr.gc_register_blob(blob_id="matrix-blob", size=11)["ok"]
    assert mgr.stage_update(roots={"system": "v2"}, data=b"v2",
                            version_id="matrix-update")["ok"]
    assert mgr.verify_update("matrix-update")["ok"]
    assert mgr.commit_update("matrix-update")["ok"]
    assert mgr.place("matrix-object", "DURABLE", 13)["ok"]
    assert mgr.schedule_migration("matrix-object", "capacity", b"data",
                                  job_id="matrix-migration", bytes_per_tick=16)["ok"]
    assert mgr.run_migration("matrix-migration") == "completed"
    journals = (
        mgr._snapshot_store.operation_journal,
        mgr._gc.operation_journal,
        mgr._update_manager.operation_journal,
        mgr._migration_operation_journal,
    )
    observations = tuple(item for journal in journals for item in journal.observations())
    return mgr, observations


@pytest.mark.parametrize("domain", ["snapshot", "gc", "update", "migration"])
def test_missing_evidence_from_each_child_subsystem_fails_closed(domain):
    mgr, observations = populated_resmgr()
    partial = tuple(item for item in observations if item.domain != domain)
    report = mgr.reconcile_operation_lifecycle(child_observations=partial)
    assert not report.safe_to_continue
    assert report.by_status(ReconciliationStatus.MISSING_CHILD_EVIDENCE)


@pytest.mark.parametrize("domain", ["snapshot", "gc", "update", "migration"])
def test_payload_mismatch_from_each_child_subsystem_fails_closed(domain):
    mgr, observations = populated_resmgr()
    changed = False
    tampered = []
    for item in observations:
        if item.domain == domain and not changed:
            tampered.append(replace(item, amount=item.amount + 1))
            changed = True
        else:
            tampered.append(item)
    assert changed
    report = mgr.reconcile_operation_lifecycle(child_observations=tuple(tampered))
    assert not report.safe_to_continue
    assert report.by_status(ReconciliationStatus.CHILD_PAYLOAD_MISMATCH)


def test_missing_original_or_compensation_evidence_is_not_hidden_by_rollback():
    mgr = ResMgr(raw_capacity_bytes=2_000_000)
    assert mgr.stage_update(roots={"system": "v2"}, data=b"v2",
                            version_id="rollback-matrix")["ok"]
    assert mgr.verify_update("rollback-matrix")["ok"]
    assert mgr.commit_update("rollback-matrix")["ok"]
    assert mgr.rollback_update("rollback-matrix")["ok"]
    observations = mgr._update_manager.operation_journal.observations()
    commit_id = "update:rollback-matrix:commit"
    compensation_id = "update:rollback-matrix:rollback-commit"

    without_original = tuple(item for item in observations if item.operation_id != commit_id)
    original_report = mgr.reconcile_operation_lifecycle(child_observations=without_original)
    assert original_report.by_status(ReconciliationStatus.MISSING_CHILD_EVIDENCE)

    without_compensation = tuple(item for item in observations if item.operation_id != compensation_id)
    compensation_report = mgr.reconcile_operation_lifecycle(child_observations=without_compensation)
    assert compensation_report.by_status(ReconciliationStatus.MISSING_COMPENSATION)


def test_orphan_child_evidence_is_not_ignored():
    mgr, observations = populated_resmgr()
    from runtime.operation_reconciliation import ChildOperationObservation, ObservationState

    orphan = ChildOperationObservation("orphan:operation", "snapshot", "delta", 1,
                                       ObservationState.APPLIED)
    report = mgr.reconcile_operation_lifecycle(child_observations=observations + (orphan,))
    assert report.by_status(ReconciliationStatus.ORPHAN_CHILD_EVIDENCE)
