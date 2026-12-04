import os

from runtime.zram import ZramPool, PagefileProjection


def test_compress_decompress():
    pool = ZramPool(max_bytes=1024 * 1024)
    data = b"hello world " * 100
    r = pool.compress("p1", data)
    assert r["ok"] is True
    r2 = pool.decompress("p1")
    assert r2["ok"] is True
    assert r2["data"] == data


def test_incompressible_rejected():
    pool = ZramPool(max_bytes=1024 * 1024, min_compress_ratio=0.3)
    data = os.urandom(1000)
    r = pool.compress("p1", data)
    assert r["ok"] is False
    assert r["reason"] == "insufficient_ratio"


def test_pool_full():
    pool = ZramPool(max_bytes=10, min_compress_ratio=0.0)
    data = b"a" * 100
    r = pool.compress("p1", data)
    # either ok (if fits) or pool_full
    if r["ok"]:
        r2 = pool.compress("p2", data)
        assert r2["ok"] is False


def test_evict():
    pool = ZramPool(max_bytes=1024 * 1024)
    data = b"hello " * 100
    pool.compress("p1", data)
    assert pool.evict("p1") is True
    assert pool.contains("p1") is False
    assert pool.evict("p1") is False


def test_stats():
    pool = ZramPool(max_bytes=1024 * 1024)
    data = b"hello world " * 100
    pool.compress("p1", data)
    s = pool.stats()
    assert s["total_pages"] == 1
    assert s["compression_ratio"] < 1.0
    assert s["savings_bytes"] > 0


def test_reset():
    pool = ZramPool(max_bytes=1024 * 1024)
    data = b"hello " * 100
    pool.compress("p1", data)
    pool.reset()
    assert pool.stats()["total_pages"] == 0
    assert pool.contains("p1") is False


def test_pagefile_projection_truncated():
    pf = PagefileProjection().project(64 * 1024 * 1024 * 1024, 4 * 1024 * 1024 * 1024)
    assert pf.truncated is True
    assert pf.actual_available == 4 * 1024 * 1024 * 1024


def test_pagefile_projection_not_truncated():
    pf = PagefileProjection().project(2 * 1024 * 1024 * 1024, 4 * 1024 * 1024 * 1024)
    assert pf.truncated is False
    assert pf.actual_available == 2 * 1024 * 1024 * 1024


def test_decompress_unknown():
    pool = ZramPool(max_bytes=1024 * 1024)
    r = pool.decompress("nonexistent")
    assert r["ok"] is False


def test_contains():
    pool = ZramPool(max_bytes=1024 * 1024)
    data = b"hello " * 100
    pool.compress("p1", data)
    assert pool.contains("p1") is True
    assert pool.contains("p2") is False


def test_free_bytes():
    pool = ZramPool(max_bytes=1024 * 1024)
    data = b"hello " * 100
    pool.compress("p1", data)
    assert pool.free_bytes() < pool.max_bytes
    assert pool.free_bytes() + pool.used_bytes() == pool.max_bytes


def test_smoke():
    from runtime.zram import smoke_zram
    res = smoke_zram()
    assert res["ok"] is True