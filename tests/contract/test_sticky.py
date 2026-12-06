from runtime.contract.sticky import StickyCache


def test_bind_lookup_invalidate():
    sc = StickyCache()
    sc.bind(123, 1, gate_id=10, method=0)
    e = sc.lookup(123, 1)
    assert e is not None and e.gate_id == 10
    assert sc.stats["hit"] == 1
    assert sc.lookup(999, 1) is None
    assert sc.stats["miss"] == 1
    assert sc.invalidate(cookie=123) == 1
    assert sc.size() == 0


def test_same_cookie_and_generation_are_scoped_by_job_and_table_identity():
    sc = StickyCache()
    sc.bind(77, 1, gate_id=10, method=2, job_id="job-a", table_id="table-a")
    sc.bind(77, 1, gate_id=20, method=3, job_id="job-b", table_id="table-b")

    a = sc.lookup(77, 1, job_id="job-a", table_id="table-a")
    b = sc.lookup(77, 1, job_id="job-b", table_id="table-b")
    assert a is not None and a.gate_id == 10 and a.method == 2
    assert b is not None and b.gate_id == 20 and b.method == 3
    assert sc.size() == 2


def test_invalidation_can_be_limited_to_exact_job_and_table():
    sc = StickyCache()
    sc.bind(9, 4, 1, 1, job_id="job-a", table_id="table-a")
    sc.bind(9, 4, 2, 2, job_id="job-b", table_id="table-b")
    assert sc.invalidate(handle_generation=4, job_id="job-a", table_id="table-a") == 1
    assert sc.lookup(9, 4, job_id="job-a", table_id="table-a") is None
    assert sc.lookup(9, 4, job_id="job-b", table_id="table-b") is not None


def test_sticky_entries_and_stats_are_immutable_snapshots():
    from dataclasses import FrozenInstanceError
    import pytest

    sc = StickyCache()
    sc.bind(1, 2, 3, 4, job_id="job", table_id="table")
    entry = sc.lookup(1, 2, job_id="job", table_id="table")
    with pytest.raises(FrozenInstanceError):
        entry.gate_id = 999
    stats = sc.stats
    with pytest.raises(TypeError):
        stats["hit"] = 999
    copied = sc.snapshot_stats()
    copied["hit"] = 999
    assert sc.stats["hit"] == 1
