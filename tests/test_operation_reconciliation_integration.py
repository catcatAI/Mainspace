from runtime.resmgr import ResMgr


def test_resmgr_collects_snapshot_gc_and_update_child_history_automatically():
    mgr = ResMgr(raw_capacity_bytes=1_000_000)
    snap = mgr.create_snapshot(name="s", manifests=["m1"], cost_bytes=11,
                               operation_id="snapshot:s:create")
    assert snap["ok"]
    assert mgr.delete_snapshot(snap["snapshot_id"])["ok"]

    assert mgr.gc_register_blob(blob_id="blob1", size=17)["ok"]
    assert mgr.gc_sweep() == ["blob1"]
    assert mgr.gc_collect(now=10**12) == ["blob1"]

    assert mgr.stage_update(roots={"system": "v2"}, data=b"abc", version_id="v2")["ok"]
    assert mgr.verify_update("v2")["ok"]
    assert mgr.commit_update("v2")["ok"]

    report = mgr.reconcile_operation_lifecycle()
    assert report.safe_to_continue, report.findings
    history = mgr.child_operation_history()
    assert history["snapshot"]
    assert history["gc"]
    assert any(event.to_state == "physically_collected" for event in history["gc"])
    assert history["update"]


def test_resmgr_collects_migration_commit_history_automatically():
    mgr = ResMgr(raw_capacity_bytes=1_000_000)
    assert mgr.place("obj", "DURABLE", 8)["ok"]
    assert mgr.schedule_migration("obj", "capacity", b"abc", job_id="job-history",
                                  bytes_per_tick=8)["ok"]
    assert mgr.run_migration("job-history") == "completed"
    report = mgr.reconcile_operation_lifecycle()
    assert report.safe_to_continue, report.findings
    history = mgr.child_operation_history()["migration"]
    assert len(history) == 1
    assert history[0].operation_id == "migration:job-history:g1:commit"


def test_snapshot_create_replay_after_delete_does_not_resurrect_snapshot():
    mgr = ResMgr(raw_capacity_bytes=1_000_000)
    args = dict(name="s", manifests=["m"], cost_bytes=5,
                operation_id="snapshot:stable-create")
    created = mgr.create_snapshot(**args)
    assert created["ok"]
    assert mgr.delete_snapshot(created["snapshot_id"])["ok"]
    replay = mgr.create_snapshot(**args)
    assert not replay["ok"]
    assert mgr.snapshot_status()["snapshots"] == []


def test_update_compensation_is_visible_to_automatic_reconciliation():
    mgr = ResMgr(raw_capacity_bytes=1_000_000)
    assert mgr.stage_update(roots={"system": "v2"}, data=b"abc", version_id="v2")["ok"]
    assert mgr.verify_update("v2")["ok"]
    assert mgr.commit_update("v2")["ok"]
    assert mgr.rollback_update("v2")["ok"]
    report = mgr.reconcile_operation_lifecycle()
    assert report.safe_to_continue, report.findings
    history = mgr.child_operation_history()["update"]
    compensation = [event for event in history if event.action == "rollback_commit"]
    assert len(compensation) == 1
    assert compensation[0].related_operation_id == "update:v2:commit"


def test_migration_compensation_history_is_reconciled_after_commit_finalize_failure():
    mgr = ResMgr(raw_capacity_bytes=1_000_000)
    assert mgr.place("obj", "DURABLE", 8)["ok"]
    assert mgr.schedule_migration("obj", "capacity", b"abc", job_id="job-comp",
                                  bytes_per_tick=8)["ok"]
    journal = mgr._migration_operation_journal
    append = journal.append

    def fail_commit_evidence(operation_id, action, amount, **kwargs):
        if action == "commit":
            raise RuntimeError("injected evidence publication failure")
        return append(operation_id, action, amount, **kwargs)

    journal.append = fail_commit_evidence
    result = mgr.run_migration("job-comp")
    assert result in ("failed", "rolled_back")
    journal.append = append
    report = mgr.reconcile_operation_lifecycle()
    from runtime.operation_reconciliation import ReconciliationStatus
    assert not report.safe_to_continue
    assert report.by_status(ReconciliationStatus.MISSING_CHILD_EVIDENCE)
    history = mgr.child_operation_history()["migration"]
    assert any(event.action == "rollback" and
               event.related_operation_id == "migration:job-comp:g1:commit"
               for event in history)


def _transaction_journal():
    from runtime.resmgr_lease import InMemoryLeaseBackend
    from runtime.resmgr_transaction import InMemoryTransactionJournal

    leases = InMemoryLeaseBackend(clock=lambda: 1.0)
    grant = leases.acquire("resmgr/accounting", "test-owner", 60)
    assert grant is not None
    return grant, InMemoryTransactionJournal(lease_backend=leases)


def test_transaction_journal_prepare_is_automatically_reported_as_pending():
    from runtime.operation_reconciliation import ReconciliationStatus

    mgr = ResMgr(raw_capacity_bytes=1_000_000)
    created = mgr.create_snapshot(name="tx", manifests=["m"], cost_bytes=9,
                                  operation_id="snapshot:tx-create")
    assert created["ok"]
    grant, journal = _transaction_journal()
    journal.prepare(grant, "tx-prepare", {
        "operation_id": "snapshot:tx-create", "domain": "snapshot",
        "action": "delta", "amount": 9,
    })
    report = mgr.reconcile_operation_lifecycle(
        transaction_journal=journal, transaction_resource_id="resmgr/accounting")
    assert not report.safe_to_continue
    assert report.by_status(ReconciliationStatus.TRANSACTION_PENDING)


def test_transaction_journal_terminal_commit_is_automatically_reconciled():
    mgr = ResMgr(raw_capacity_bytes=1_000_000)
    created = mgr.create_snapshot(name="tx", manifests=["m"], cost_bytes=9,
                                  operation_id="snapshot:tx-create")
    assert created["ok"]
    grant, journal = _transaction_journal()
    journal.prepare(grant, "tx-commit", {
        "operation_id": "snapshot:tx-create", "domain": "snapshot",
        "action": "delta", "amount": 9,
    })
    journal.commit(grant, "tx-commit")
    report = mgr.reconcile_operation_lifecycle(
        transaction_journal=journal, transaction_resource_id="resmgr/accounting")
    assert report.safe_to_continue, report.findings


def test_transaction_journal_payload_mismatch_and_orphan_fail_closed():
    from runtime.operation_reconciliation import ReconciliationStatus

    mgr = ResMgr(raw_capacity_bytes=1_000_000)
    created = mgr.create_snapshot(name="tx", manifests=["m"], cost_bytes=9,
                                  operation_id="snapshot:tx-create")
    assert created["ok"]
    grant, journal = _transaction_journal()
    journal.prepare(grant, "tx-bad", {
        "operation_id": "snapshot:tx-create", "domain": "snapshot",
        "action": "delta", "amount": 10,
    })
    journal.commit(grant, "tx-bad")
    report = mgr.reconcile_operation_lifecycle(
        transaction_journal=journal, transaction_resource_id="resmgr/accounting")
    assert not report.safe_to_continue
    assert report.by_status(ReconciliationStatus.TRANSACTION_CONFLICT)

    grant2, orphan_journal = _transaction_journal()
    orphan_journal.prepare(grant2, "tx-orphan", {
        "operation_id": "no-such-operation", "domain": "snapshot",
        "action": "delta", "amount": 1,
    })
    orphan_journal.commit(grant2, "tx-orphan")
    orphan = mgr.reconcile_operation_lifecycle(
        transaction_journal=orphan_journal, transaction_resource_id="resmgr/accounting")
    assert orphan.by_status(ReconciliationStatus.TRANSACTION_CONFLICT)


def test_transaction_abort_conflicts_with_an_applied_child_operation():
    from runtime.operation_reconciliation import ReconciliationStatus

    mgr = ResMgr(raw_capacity_bytes=1_000_000)
    created = mgr.create_snapshot(name="tx", manifests=["m"], cost_bytes=9,
                                  operation_id="snapshot:tx-create")
    assert created["ok"]
    grant, journal = _transaction_journal()
    journal.prepare(grant, "tx-abort", {
        "operation_id": "snapshot:tx-create", "domain": "snapshot",
        "action": "delta", "amount": 9,
    })
    journal.abort(grant, "tx-abort")
    report = mgr.reconcile_operation_lifecycle(
        transaction_journal=journal, transaction_resource_id="resmgr/accounting")
    assert report.by_status(ReconciliationStatus.TRANSACTION_CONFLICT)


def test_two_transactions_cannot_claim_the_same_lifecycle_operation():
    from runtime.operation_reconciliation import ReconciliationStatus

    mgr = ResMgr(raw_capacity_bytes=1_000_000)
    created = mgr.create_snapshot(name="tx", manifests=["m"], cost_bytes=9,
                                  operation_id="snapshot:tx-create")
    assert created["ok"]
    grant, journal = _transaction_journal()
    payload = {"operation_id": "snapshot:tx-create", "domain": "snapshot",
               "action": "delta", "amount": 9}
    journal.prepare(grant, "tx-one", payload)
    journal.commit(grant, "tx-one")
    journal.prepare(grant, "tx-two", payload)
    journal.commit(grant, "tx-two")
    report = mgr.reconcile_operation_lifecycle(
        transaction_journal=journal, transaction_resource_id="resmgr/accounting")
    assert report.by_status(ReconciliationStatus.TRANSACTION_CONFLICT)
