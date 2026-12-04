from runtime.memory import MemorySubsystem, MemPool, MEM_POOL_NAMES


def test_pool_names():
    assert "anon" in MEM_POOL_NAMES
    assert "file_cache" in MEM_POOL_NAMES
    assert "exec" in MEM_POOL_NAMES
    assert "shared" in MEM_POOL_NAMES
    assert "gpu" in MEM_POOL_NAMES
    assert "kernel" in MEM_POOL_NAMES
    assert len(MEM_POOL_NAMES) == 6


def test_charge_discharge_pool():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024)
    m.reserve("job1", 10 * 1024 * 1024)
    m.commit("job1", 5 * 1024 * 1024)
    r = m.charge_pool("job1", "anon", 1024)
    assert r["ok"] is True
    assert r["pool_bytes"] == 1024
    r2 = m.discharge_pool("job1", "anon", 512)
    assert r2["ok"] is True
    assert r2["pool_bytes"] == 512
    jm = m.job_mem("job1")
    assert jm["pool_bytes"]["anon"] == 512


def test_charge_unknown_pool():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024)
    m.reserve("job1", 1024)
    r = m.charge_pool("job1", "nonexistent", 1024)
    assert r["ok"] is False


def test_charge_unknown_job():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024)
    r = m.charge_pool("nojob", "anon", 1024)
    assert r["ok"] is False


def test_pool_usage_aggregate():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024)
    m.reserve("job1", 1024)
    m.reserve("job2", 1024)
    m.charge_pool("job1", "anon", 100)
    m.charge_pool("job2", "anon", 200)
    m.charge_pool("job1", "gpu", 50)
    pu = m.pool_usage()
    assert pu["anon"] == 300
    assert pu["gpu"] == 50


def test_pool_in_stats():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024)
    s = m.stats()
    assert "memory_pools" in s
    assert "anon" in s["memory_pools"]


def test_tail_latency_mlock():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024)
    m.reserve("job1", 10 * 1024 * 1024)
    j = m.jobs["job1"]
    j.latency_critical = True
    r = m.set_mlock_quota("job1", 4096)
    assert r["ok"] is True
    r2 = m.mlock("job1", 2048)
    assert r2["ok"] is True
    assert r2["mlocked_bytes"] == 2048
    r3 = m.mlock("job1", 4096)  # exceeds quota
    assert r3["ok"] is False
    assert r3["reason"] == "mlock quota exceeded"


def test_mlock_non_lc():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024)
    m.reserve("job1", 1024)
    r = m.mlock("job1", 512)
    assert r["ok"] is False
    assert r["reason"] == "not latency critical"


def test_munlock():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024)
    m.reserve("job1", 1024)
    m.jobs["job1"].latency_critical = True
    m.set_mlock_quota("job1", 4096)
    m.mlock("job1", 2048)
    r = m.munlock("job1", 1024)
    assert r["ok"] is True
    assert r["mlocked_bytes"] == 1024


def test_reclaim_priority():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024)
    m.reserve("bg", 1024)
    m.reserve("fg", 1024)
    m.reserve("lc", 1024)
    m.jobs["bg"].is_background = True
    m.jobs["lc"].latency_critical = True
    # bg has highest priority (reclaim first), lc lowest
    rp_bg = m.reclaim_priority("bg")
    rp_lc = m.reclaim_priority("lc")
    rp_fg = m.reclaim_priority("fg")
    assert rp_bg > rp_fg > rp_lc


def test_reclaimable_jobs():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024)
    m.reserve("bg", 1024)
    m.reserve("lc", 1024)
    m.jobs["bg"].is_background = True
    m.jobs["lc"].latency_critical = True
    order = m.reclaimable_jobs()
    assert order[0] == "bg"  # highest priority first
    assert order[-1] == "lc"  # lowest priority last


def test_oom_skips_lc():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024)
    m.reserve("lc", 1024)
    m.reserve("bg", 1024)
    m.jobs["lc"].latency_critical = True
    m.jobs["lc"].rss = 100
    m.jobs["bg"].rss = 200
    m.jobs["bg"].is_background = True
    m.jobs["bg"].growth_rate = 1000.0
    m.set_psi(some_10=70.0, full_10=10.0, full_60=15.0)
    m._global_reserved += m.jobs["lc"].reserved + m.jobs["bg"].reserved
    # make bg the victim (non-lc preferred)
    res = m.oom_candidate()
    assert res["ok"] is True
    # lc should not be killed if non-lc available
    if res["action"] == "kill":
        assert res["job_id"] != "lc"


def test_job_mem_pools():
    m = MemorySubsystem(ram_bytes=256 * 1024 * 1024)
    m.reserve("job1", 1024)
    m.charge_pool("job1", "anon", 512)
    jm = m.job_mem("job1")
    assert "pool_bytes" in jm
    assert jm["pool_bytes"]["anon"] == 512
    assert "latency_critical" in jm
    assert "mlock_quota_bytes" in jm
    assert "mlocked_bytes" in jm


def test_backward_compat_memory_pools():
    from runtime.memory import smoke_memory
    res = smoke_memory()
    assert res["ok"] is True