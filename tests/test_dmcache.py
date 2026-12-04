import os, tempfile, time

from runtime.dmcache import DmCache, FAST, CAPACITY


def test_touch_promote():
    c = DmCache(fast_capacity=100, promote_threshold=2)
    c.touch("k", size=10)
    c.touch("k", size=10)
    assert c.tier_of("k") == FAST


def test_touch_no_promote_if_full():
    c = DmCache(fast_capacity=5, promote_threshold=2)
    c.touch("k", size=10)
    c.touch("k", size=10)
    assert c.tier_of("k") == CAPACITY


def test_demote_idle():
    c = DmCache(fast_capacity=100, promote_threshold=2, demote_idle_s=10)
    for _ in range(3):
        c.touch("k", size=10)
    assert c.tier_of("k") == FAST
    n = c.demote_idle(now=time.time() + 100)
    assert n == 1
    assert c.tier_of("k") == CAPACITY


def test_evict():
    c = DmCache(fast_capacity=100, promote_threshold=2)
    for _ in range(3):
        c.touch("k", size=10)
    assert c.evict("k") is True
    assert c.tier_of("k") is None
    assert c.evict("k") is False


def test_stats():
    c = DmCache(fast_capacity=100, promote_threshold=2)
    c.touch("a", size=10)
    c.touch("a", size=10)
    s = c.stats()
    assert s["capacity_count"] >= 1 or s["fast_count"] >= 1
    assert "promotions" in s
    assert "fast_hits" in s


def test_manifest_roundtrip(tmp_path):
    c = DmCache(fast_capacity=100, promote_threshold=2)
    for _ in range(3):
        c.touch("k", size=10)
    p = str(tmp_path / "m.json")
    c.save_manifest(p)
    c2 = DmCache.load_manifest(p)
    assert c2.tier_of("k") == c.tier_of("k")
    assert c2.stats()["fast_count"] == c.stats()["fast_count"]


def test_miss_count():
    c = DmCache(fast_capacity=100, promote_threshold=2)
    c.touch("new", size=5)
    assert c.stats()["misses"] == 1