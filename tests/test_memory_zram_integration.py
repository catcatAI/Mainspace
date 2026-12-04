from runtime.memory import MemorySubsystem


def test_evict_compress_faultback_roundtrip():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=True)
    data = b"hello world " * 1000
    # evict page into zram
    r1 = m.evict_page("job1:page1", data)
    assert r1["ok"] is True
    assert m.zram_contains("job1:page1") is True
    # fault back
    r2 = m.fault_back("job1:page1")
    assert r2["ok"] is True
    assert r2["data"] == data
    # no longer in pool after decompress? Actually pool still has it until evicted
    # but fault_back decompresses; pool entry remains until evicted
    # verify decompressed size
    assert r2["size"] == len(data)


def test_evict_page_disabled():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=False)
    data = b"hello " * 100
    r = m.evict_page("job1:p1", data)
    assert r["ok"] is False
    assert r["reason"] == "zram_disabled"


def test_fault_back_disabled():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=False)
    r = m.fault_back("job1:p1")
    assert r["ok"] is False


def test_pagefile_truncation_under_pressure():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=True)
    # guest claims 1TB, pool limit is zram max (~128MB)
    res = m.project_pagefile(1024 * 1024 * 1024 * 1024)
    assert res["ok"] is True
    assert res["truncated"] is True
    assert res["actual_available"] < res["guest_claimed_size"]


def test_pagefile_not_truncated():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=True)
    res = m.project_pagefile(1024 * 1024)  # small claim
    assert res["ok"] is True
    assert res["truncated"] is False


def test_zram_stats_in_memory_stats():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=True)
    data = b"hello " * 100
    m.evict_page("j1:p1", data)
    s = m.stats()
    assert "zram_pool" in s
    assert s["zram_pool"]["enabled"] is True
    assert s["zram_pool"]["total_pages"] == 1


def test_zram_disabled_stats():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=False)
    s = m.stats()
    assert s["zram_pool"]["enabled"] is False


def test_evict_from_zram():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=True)
    data = b"hello " * 100
    m.evict_page("j1:p1", data)
    assert m.evict_from_zram("j1:p1") is True
    assert m.zram_contains("j1:p1") is False


def test_job_zram_accounting():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=True)
    m.reserve("job1", 10 * 1024 * 1024)
    m.commit("job1", 5 * 1024 * 1024)
    data = b"hello " * 100
    m.evict_page("job1:page1", data)
    jm = m.job_mem("job1")
    assert jm is not None
    assert jm["zram"] >= 0


def test_backward_compat_reserve_commit():
    m = MemorySubsystem(ram_bytes=1024 * 1024 * 1024)
    r = m.reserve("job1", 100 * 1024 * 1024)
    assert r["ok"] is True
    c = m.commit("job1", 40 * 1024 * 1024)
    assert c["ok"] is True
    s = m.stats()
    assert "zram_pool" in s  # new field but doesn't break


def test_smoke_memory_still_ok():
    from runtime.memory import smoke_memory
    res = smoke_memory()
    assert res["ok"] is True

def test_reclaim_level_auto_selects_pages():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=True)
    m.reserve("job1", 10 * 1024 * 1024)
    m.commit("job1", 5 * 1024 * 1024)
    # job1 has RSS; reclaim level 4 should auto-compress some pages
    r = m.reclaim_level(4)
    assert r["ok"] is True
    assert 4 in r["levels"]
    assert r["zram_compression_count"] > 0
    assert m.zram_contains("job1:zram_auto_0") is True


def test_reclaim_level_auto_select_disabled():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=True)
    m.reserve("job1", 10 * 1024 * 1024)
    m.commit("job1", 5 * 1024 * 1024)
    r = m.reclaim_level(4, auto_select=False)
    assert r["ok"] is True
    assert r["zram_compression_count"] == 0


def test_reclaim_level_explicit_pages_override():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=True)
    data = b"hello " * 100
    r = m.reclaim_level(4, pages=[("explicit:page1", data)], auto_select=False)
    assert r["ok"] is True
    assert r["zram_compression_count"] == 1
    assert m.zram_contains("explicit:page1") is True


def test_select_zram_pages_empty_when_no_jobs():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=True)
    pages = m._select_zram_pages()
    assert pages == []


def test_select_zram_pages_respects_reclaim_priority():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024, zram_enabled=True)
    m.reserve("bg", 10 * 1024 * 1024)
    m.commit("bg", 5 * 1024 * 1024)
    m.jobs["bg"].is_background = True
    m.reserve("fg", 10 * 1024 * 1024)
    m.commit("fg", 5 * 1024 * 1024)
    m.jobs["fg"].latency_critical = True
    pages = m._select_zram_pages(max_bytes=8192)
    # bg (highest priority) should be selected first
    assert len(pages) > 0
    assert pages[0][0].startswith("bg:")
