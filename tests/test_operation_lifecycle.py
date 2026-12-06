from __future__ import annotations

import pytest

from runtime.operation_lifecycle import OperationLifecycleLedger, OperationState


def test_apply_once_is_idempotent_and_payload_bound():
    ledger = OperationLifecycleLedger()
    effects = []
    assert ledger.apply_once("snapshot:s1:create", "snapshot", "delta", 12,
                             lambda: effects.append(12)) is True
    assert ledger.apply_once("snapshot:s1:create", "snapshot", "delta", 12,
                             lambda: effects.append(12)) is False
    assert effects == [12]
    assert ledger.get("snapshot:s1:create").state == OperationState.APPLIED
    with pytest.raises(ValueError):
        ledger.apply_once("snapshot:s1:create", "snapshot", "delta", 13,
                          lambda: effects.append(13))
    assert effects == [12]


def test_failed_effect_is_marked_ambiguous_and_never_blindly_replayed():
    ledger = OperationLifecycleLedger()
    effects = []
    def effect_then_raise():
        effects.append("side effect")
        raise RuntimeError("response lost after effect")
    with pytest.raises(RuntimeError):
        ledger.apply_once("gc:b1:reserve", "gc", "delta", 8, effect_then_raise)
    record = ledger.get("gc:b1:reserve")
    assert record.state == OperationState.APPLYING
    assert record.error == "response lost after effect"
    with pytest.raises(RuntimeError, match="not safely replayable"):
        ledger.apply_once("gc:b1:reserve", "gc", "delta", 8,
                          lambda: effects.append("duplicate"))
    assert effects == ["side effect"]


def test_compensation_has_explicit_retryable_lifecycle():
    ledger = OperationLifecycleLedger()
    ledger.apply_once("update:v1:commit", "update", "commit", 20, lambda: None)
    required = ledger.require_compensation("update:v1:commit", "update:v1:rollback-commit")
    assert required.state == OperationState.COMPENSATION_REQUIRED
    ledger.begin_compensation("update:v1:commit")
    failed = ledger.compensation_failed("update:v1:commit", "parent accounting unavailable")
    assert failed.state == OperationState.COMPENSATION_REQUIRED
    assert failed.error == "parent accounting unavailable"
    ledger.begin_compensation("update:v1:commit")
    done = ledger.finish_compensation("update:v1:commit")
    assert done.state == OperationState.COMPENSATED
    assert done.compensation_operation_id == "update:v1:rollback-commit"
    assert ledger.finish_compensation("update:v1:commit") == done


def test_compensation_identity_cannot_be_replaced():
    ledger = OperationLifecycleLedger()
    ledger.apply_once("migration:j1:g1:commit", "migration", "commit", 4, lambda: None)
    ledger.require_compensation("migration:j1:g1:commit", "migration:j1:g1:rollback")
    with pytest.raises(ValueError):
        ledger.require_compensation("migration:j1:g1:commit", "migration:j1:g2:rollback")


def test_resmgr_update_commit_and_rollback_share_compensation_authority():
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=4096)
    staged = mgr.stage_update(roots={"system": "v2"}, data=b"payload", version_id="v2")
    assert staged["ok"]
    assert mgr.verify_update("v2")["ok"]
    assert mgr.commit_update("v2")["ok"]
    commit_id = "update:v2:commit"
    assert mgr._operation_lifecycle.get(commit_id).state == OperationState.APPLIED
    assert mgr.rollback_update("v2")["ok"]
    record = mgr._operation_lifecycle.get(commit_id)
    assert record.state == OperationState.COMPENSATED
    assert record.compensation_operation_id == "update:v2:rollback-commit"


def test_resmgr_migration_commit_uses_shared_operation_authority():
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=4096)
    assert mgr.place("obj", "DURABLE", 8)["ok"]
    scheduled = mgr.schedule_migration("obj", "capacity", b"abc", job_id="job1",
                                       bytes_per_tick=8)
    assert scheduled["ok"]
    assert mgr.run_migration("job1") == "completed"
    commit_id = "migration:job1:g1:commit"
    assert mgr._operation_lifecycle.get(commit_id).state == OperationState.APPLIED


def test_resmgr_migration_rollback_uses_shared_operation_authority():
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=4096)
    assert mgr.place("obj", "DURABLE", 8)["ok"]
    scheduled = mgr.schedule_migration("obj", "capacity", b"abc", job_id="job2",
                                       bytes_per_tick=8, verify_ok=False)
    assert scheduled["ok"]
    assert mgr.run_migration("job2") == "failed"
    rollback_id = "migration:job2:g1:rollback"
    assert mgr._operation_lifecycle.get(rollback_id).state == OperationState.APPLIED


def test_reconciliation_requires_matching_child_evidence_and_transaction_terminal():
    from runtime.operation_reconciliation import (
        ChildOperationObservation, ObservationState,
        OperationReconciliationCoordinator, ReconciliationStatus,
    )

    ledger = OperationLifecycleLedger()
    ledger.apply_once("snapshot:s1:create", "snapshot", "delta", 12, lambda: None)
    coordinator = OperationReconciliationCoordinator()
    missing = coordinator.reconcile(ledger.records(), [])
    assert missing.by_status(ReconciliationStatus.MISSING_CHILD_EVIDENCE)
    pending = coordinator.reconcile(ledger.records(), [], {"snapshot:s1:create": "prepare"})
    assert pending.by_status(ReconciliationStatus.TRANSACTION_PENDING)
    matched = coordinator.reconcile(ledger.records(), [ChildOperationObservation(
        "snapshot:s1:create", "snapshot", "delta", 12, ObservationState.APPLIED,
    )], {"snapshot:s1:create": "commit"})
    assert matched.consistent and matched.safe_to_continue


def test_reconciliation_fails_closed_on_ambiguous_apply_and_conflicting_abort():
    from runtime.operation_reconciliation import (
        ChildOperationObservation, ObservationState,
        OperationReconciliationCoordinator, ReconciliationStatus,
    )

    ledger = OperationLifecycleLedger()
    with pytest.raises(RuntimeError):
        ledger.apply_once("gc:b1:release", "gc", "delta", -8,
                          lambda: (_ for _ in ()).throw(RuntimeError("uncertain")))
    coordinator = OperationReconciliationCoordinator()
    unresolved = coordinator.reconcile(ledger.records(), [])
    assert unresolved.by_status(ReconciliationStatus.UNRESOLVED_APPLY)

    applied = OperationLifecycleLedger()
    applied.apply_once("gc:b2:reserve", "gc", "delta", 8, lambda: None)
    child = ChildOperationObservation("gc:b2:reserve", "gc", "delta", 8,
                                      ObservationState.APPLIED)
    conflict = coordinator.reconcile(applied.records(), [child], {"gc:b2:reserve": "abort"})
    assert conflict.by_status(ReconciliationStatus.TRANSACTION_CONFLICT)
    assert not conflict.safe_to_continue


def test_reconciliation_detects_orphan_and_payload_mismatch():
    from runtime.operation_reconciliation import (
        ChildOperationObservation, ObservationState,
        OperationReconciliationCoordinator, ReconciliationStatus,
    )

    ledger = OperationLifecycleLedger()
    ledger.apply_once("gc:b3:reserve", "gc", "delta", 8, lambda: None)
    observations = [
        ChildOperationObservation("gc:b3:reserve", "gc", "delta", 9,
                                  ObservationState.APPLIED),
        ChildOperationObservation("gc:orphan:reserve", "gc", "delta", 1,
                                  ObservationState.APPLIED),
    ]
    report = OperationReconciliationCoordinator().reconcile(ledger.records(), observations)
    assert report.by_status(ReconciliationStatus.CHILD_PAYLOAD_MISMATCH)
    assert report.by_status(ReconciliationStatus.ORPHAN_CHILD_EVIDENCE)


def test_reconciliation_validates_compensation_link_and_terminal_publication():
    from runtime.operation_reconciliation import (
        ChildOperationObservation, ObservationState,
        OperationReconciliationCoordinator, ReconciliationStatus,
    )

    ledger = OperationLifecycleLedger()
    ledger.apply_once("update:v1:commit", "update", "commit", 20, lambda: None)
    ledger.require_compensation("update:v1:commit", "update:v1:rollback")
    ledger.begin_compensation("update:v1:commit")
    ledger.apply_once("update:v1:rollback", "update", "rollback_commit", 20, lambda: None)
    original_child = ChildOperationObservation(
        "update:v1:commit", "update", "commit", 20, ObservationState.APPLIED)
    compensation_child = ChildOperationObservation(
        "update:v1:rollback", "update", "rollback_commit", 20,
        ObservationState.APPLIED, related_operation_id="update:v1:commit")
    report = OperationReconciliationCoordinator().reconcile(
        ledger.records(), [original_child, compensation_child])
    assert report.by_status(ReconciliationStatus.COMPENSATION_MISMATCH)

    ledger.finish_compensation("update:v1:commit")
    report = OperationReconciliationCoordinator().reconcile(
        ledger.records(), [original_child, compensation_child])
    assert report.consistent


def test_resmgr_exposes_read_only_operation_reconciliation_entrypoint():
    from runtime.operation_reconciliation import (
        ChildOperationObservation, ObservationState, ReconciliationStatus,
    )
    from runtime.resmgr import ResMgr

    mgr = ResMgr(raw_capacity_bytes=4096)
    assert mgr.create_snapshot(name="s", manifests=["m"], cost_bytes=12,
                               operation_id="snapshot:create:1")["ok"]
    missing = mgr.reconcile_operation_lifecycle([])
    assert missing.by_status(ReconciliationStatus.MISSING_CHILD_EVIDENCE)
    matched = mgr.reconcile_operation_lifecycle([
        ChildOperationObservation("snapshot:create:1", "snapshot", "delta", 12,
                                  ObservationState.APPLIED)
    ])
    assert matched.consistent


def test_payload_identity_binds_reservation_and_compensation_links():
    ledger = OperationLifecycleLedger()
    first_identity = ("reserve", "reservation", 64, "update:v1", None, None, None)
    ledger.apply_once(
        "update:v1:reserve", "reservation", "reserve", 64, lambda: None,
        payload_identity=first_identity,
    )
    assert ledger.apply_once(
        "update:v1:reserve", "reservation", "reserve", 64, lambda: None,
        payload_identity=first_identity,
    ) is False
    different_reservation = ("reserve", "reservation", 64, "update:v2", None, None, None)
    with pytest.raises(ValueError, match="different payload"):
        ledger.apply_once(
            "update:v1:reserve", "reservation", "reserve", 64, lambda: None,
            payload_identity=different_reservation,
        )


def test_ambiguous_applying_operation_cannot_be_compensated_blindly():
    ledger = OperationLifecycleLedger()
    with pytest.raises(RuntimeError):
        ledger.apply_once(
            "update:v2:commit", "update_committed", "apply_delta", 8,
            lambda: (_ for _ in ()).throw(RuntimeError("uncertain effect")),
            payload_identity=("apply_delta", "update_committed", 8, None, None, None, None),
        )
    with pytest.raises(RuntimeError, match="cannot compensate"):
        ledger.require_compensation("update:v2:commit", "update:v2:rollback", allow_applying=False)


def test_payload_identity_survives_compensation_state_transitions():
    ledger = OperationLifecycleLedger()
    identity = ("apply_delta", "update_committed", 20, None, None, None, None)
    ledger.apply_once("update:v3:commit", "update_committed", "apply_delta", 20,
                      lambda: None, payload_identity=identity)
    ledger.require_compensation("update:v3:commit", "update:v3:rollback")
    ledger.begin_compensation("update:v3:commit")
    ledger.apply_once("update:v3:rollback", "update_committed", "compensate", -20,
                      lambda: None,
                      payload_identity=("compensate", "update_committed", -20, None,
                                        "update:v3:commit", None, None))
    ledger.finish_compensation("update:v3:commit")
    assert ledger.get("update:v3:commit").payload_identity == identity
    assert ledger.get("update:v3:rollback").state == OperationState.APPLIED
