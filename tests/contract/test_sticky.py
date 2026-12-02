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
