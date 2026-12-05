import threading

from runtime.scrub import Scrubber


def _corrupt(scrubber, blob_id="b"):
    scrubber.register(blob_id=blob_id, data=b"good", replicas=["rep"])
    scrubber.blobs[blob_id].data = b"bad"


def test_repair_callback_runs_without_coordination_lock():
    lock = threading.RLock()
    scrubber = Scrubber(repair_fn=lambda _blob, _rep: True)
    _corrupt(scrubber)
    observed = []

    def repair(blob_id, replica_id):
        acquired = []
        worker = threading.Thread(target=lambda: (lock.acquire(), acquired.append(True), lock.release()))
        worker.start()
        worker.join(timeout=1)
        observed.append(not worker.is_alive() and acquired == [True])
        return True

    scrubber.repair_fn = repair
    with lock:
        result = scrubber.tick(coordination_lock=lock)
    assert result == [{"blob_id": "b", "result": "repaired"}]
    assert observed == [True]

def test_stale_repair_result_is_discarded_after_unregister():
    scrubber = Scrubber()
    _corrupt(scrubber)

    def repair(blob_id, _replica):
        assert scrubber.unregister(blob_id)
        return True

    scrubber.repair_fn = repair
    lock = threading.RLock()
    with lock:
        result = scrubber.tick(coordination_lock=lock)
    assert result == [{"blob_id": "b", "result": "stale"}]
    assert scrubber.status()["total_blobs"] == 0
    assert scrubber.stats["repaired"] == 0

def test_duplicate_tick_does_not_process_inflight_blob():
    scrubber = Scrubber(repair_fn=lambda _blob, _rep: True)
    _corrupt(scrubber)
    # A callback re-enters tick while the first generation is reserved.
    nested = []
    def repair(_blob, _rep):
        nested.extend(scrubber.tick())
        return True
    scrubber.repair_fn = repair
    assert scrubber.tick() == [{"blob_id": "b", "result": "repaired"}]
    assert nested == []
    assert scrubber.stats["scrubbed"] == 1


def test_resmgr_scrub_callback_runs_outside_parent_lock():
    from runtime.resmgr import ResMgr

    manager = ResMgr(raw_capacity_bytes=10000)
    manager.register_scrub_blob(blob_id="b", data=b"good", replicas=["rep"])
    manager._scrubber.blobs["b"].data = b"bad"
    lock_was_available = []

    def repair(_blob, _replica):
        result = []
        worker = threading.Thread(target=lambda: result.append(manager.raw_capacity()))
        worker.start()
        worker.join(timeout=1)
        lock_was_available.append(not worker.is_alive() and result == [10000])
        return True

    manager._scrubber.repair_fn = repair
    assert manager.scrub_tick() == [{"blob_id": "b", "result": "repaired"}]
    assert lock_was_available == [True]


def test_resmgr_discards_repair_after_facade_unregister():
    from runtime.resmgr import ResMgr

    manager = ResMgr(raw_capacity_bytes=10000)
    manager.register_scrub_blob(blob_id="b", data=b"good", replicas=["rep"])
    manager._scrubber.blobs["b"].data = b"bad"

    def repair(blob_id, _replica):
        assert manager.unregister_scrub_blob(blob_id)
        return True

    manager._scrubber.repair_fn = repair
    assert manager.scrub_tick() == [{"blob_id": "b", "result": "stale"}]
    assert manager.scrub_status()["stats"]["repaired"] == 0


def test_resmgr_scrub_all_releases_lock_between_callback_phases():
    from runtime.resmgr import ResMgr

    manager = ResMgr(raw_capacity_bytes=10000)
    manager.register_scrub_blob(blob_id="b", data=b"good", replicas=["rep"])
    manager._scrubber.blobs["b"].data = b"bad"
    observed = []

    def repair(_blob, _replica):
        values = []
        worker = threading.Thread(target=lambda: values.append(manager.health()["level"]))
        worker.start()
        worker.join(timeout=1)
        observed.append(not worker.is_alive() and len(values) == 1)
        return True

    manager._scrubber.repair_fn = repair
    stats = manager.scrub_all(max_ticks=4)
    assert stats["repaired"] == 1
    assert observed == [True]


def test_staged_repair_applies_only_after_generation_validation():
    import hashlib
    from runtime.scrub import RepairProposal

    scrubber = Scrubber()
    scrubber.register(blob_id="b", data=b"good", replicas=["rep"])
    scrubber.register(blob_id="rep", data=b"good")
    scrubber.blobs["b"].data = b"bad"
    observed_before_commit = []

    def stage(target_snapshot, replica_snapshot):
        assert target_snapshot.data == b"bad"
        assert replica_snapshot.data == b"good"
        observed_before_commit.append(scrubber.blobs["b"].data)
        return RepairProposal(
            source_replica_id=replica_snapshot.blob_id,
            data=bytes(replica_snapshot.data),
            expected_hash=hashlib.sha256(replica_snapshot.data).hexdigest(),
        )

    scrubber.repair_stage_fn = stage
    assert scrubber.tick() == [{"blob_id": "b", "result": "repaired"},
                               {"blob_id": "rep", "result": "ok"}]
    assert observed_before_commit == [b"bad"]
    assert scrubber.blobs["b"].data == b"good"
    assert scrubber.stats["repaired"] == 1


def test_staged_repair_proposal_is_discarded_when_target_turns_stale():
    import hashlib
    from runtime.scrub import RepairProposal

    scrubber = Scrubber()
    _corrupt(scrubber)
    scrubber.register(blob_id="rep", data=b"good")

    def stage(target_snapshot, _replica_snapshot):
        assert scrubber.unregister(target_snapshot.blob_id)
        return RepairProposal(
            source_replica_id="rep",
            data=b"replacement",
            expected_hash=hashlib.sha256(b"replacement").hexdigest(),
        )

    scrubber.repair_stage_fn = stage
    assert scrubber.tick() == [{"blob_id": "b", "result": "stale"},
                               {"blob_id": "rep", "result": "ok"}]
    assert "b" not in scrubber.blobs
    assert scrubber.stats["repaired"] == 0


def test_repair_proposal_rejects_hash_mismatch():
    import pytest
    from runtime.scrub import RepairProposal

    with pytest.raises(ValueError, match="hash does not match"):
        RepairProposal(source_replica_id="rep", data=b"bytes", expected_hash="wrong")


def test_staged_repair_is_rejected_if_source_replica_generation_changes():
    import hashlib
    from runtime.scrub import RepairProposal

    scrubber = Scrubber()
    scrubber.register(blob_id="b", data=b"good", replicas=["rep"])
    scrubber.register(blob_id="rep", data=b"good")
    scrubber.blobs["b"].data = b"bad"

    def stage(_target_snapshot, replica_snapshot):
        assert scrubber.unregister("rep")
        scrubber.register(blob_id="rep", data=b"evil")
        return RepairProposal(
            source_replica_id="rep", data=replica_snapshot.data,
            expected_hash=hashlib.sha256(replica_snapshot.data).hexdigest(),
        )

    scrubber.repair_stage_fn = stage
    results = scrubber.tick()
    assert results[0] == {"blob_id": "b", "result": "stale"}
    assert scrubber.blobs["b"].data == b"bad"
    assert scrubber.stats["repaired"] == 0


def test_staged_repair_rejects_wrong_source():
    import hashlib
    from runtime.scrub import RepairProposal

    scrubber = Scrubber()
    scrubber.register(blob_id="b", data=b"good", replicas=["rep"])
    scrubber.register(blob_id="rep", data=b"good")
    scrubber.blobs["b"].data = b"bad!"
    scrubber.repair_stage_fn = lambda _target, _replica: RepairProposal(
        source_replica_id="other", data=b"evil",
        expected_hash=hashlib.sha256(b"evil").hexdigest(),
    )
    results = scrubber.tick()
    assert results[0] == {"blob_id": "b", "result": "isolated"}
    assert scrubber.blobs["b"].data == b"bad!"


def test_resmgr_accepts_staged_repair_callback_at_construction():
    import hashlib
    from runtime.resmgr import ResMgr
    from runtime.scrub import RepairProposal

    def stage(_target_snapshot, replica_snapshot):
        return RepairProposal(
            source_replica_id=replica_snapshot.blob_id,
            data=replica_snapshot.data,
            expected_hash=hashlib.sha256(replica_snapshot.data).hexdigest(),
        )

    manager = ResMgr(raw_capacity_bytes=10000, scrub_repair_stage_fn=stage)
    manager.register_scrub_blob(blob_id="b", data=b"good", replicas=["rep"])
    manager.register_scrub_blob(blob_id="rep", data=b"good")
    manager._scrubber.blobs["b"].data = b"bad"
    result = manager.scrub_tick()
    assert result[0] == {"blob_id": "b", "result": "repaired"}
    assert manager._scrubber.blobs["b"].data == b"good"


def test_staged_repair_must_match_the_valid_replica_payload():
    import hashlib
    from runtime.scrub import RepairProposal

    scrubber = Scrubber()
    scrubber.register(blob_id="b", data=b"good", replicas=["rep"])
    scrubber.register(blob_id="rep", data=b"good")
    scrubber.blobs["b"].data = b"bad!"
    scrubber.repair_stage_fn = lambda _target, _replica: RepairProposal(
        source_replica_id="rep", data=b"evil",
        expected_hash=hashlib.sha256(b"evil").hexdigest(),
    )
    results = scrubber.tick()
    assert results[0] == {"blob_id": "b", "result": "isolated"}
    assert scrubber.blobs["b"].data == b"bad!"
