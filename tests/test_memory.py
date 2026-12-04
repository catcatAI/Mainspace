from runtime.memory import MemorySubsystem, JobMem


def test_reserve_commit():
    m = MemorySubsystem(ram_bytes=1024)
    r = m.reserve("j1", 100)
    assert r["ok"] is True
    c = m.commit("j1", 40)
    assert c["ok"] is True
    assert m.job_mem("j1")["committed"] == 40


def test_overcommit_reject():
    m = MemorySubsystem(ram_bytes=100, overcommit_factor=1.0)
    m.reserve("j1", 100)
    r = m.reserve("j2", 1)
    assert r["ok"] is False


def test_commit_exceeds_reserved():
    m = MemorySubsystem(ram_bytes=1024)
    m.reserve("j1", 100)
    c = m.commit("j1", 200)
    assert c["ok"] is False


def test_release():
    m = MemorySubsystem(ram_bytes=1024)
    m.reserve("j1", 100)
    m.commit("j1", 40)
    r = m.release("j1", 20)
    assert r["ok"] is True
    assert m.job_mem("j1")["committed"] == 20


def test_free_job():
    m = MemorySubsystem(ram_bytes=1024)
    m.reserve("j1", 100)
    r = m.free_job("j1")
    assert r["ok"] is True
    assert m.job_mem("j1") is None


def test_reclaim_level():
    m = MemorySubsystem(ram_bytes=1024)
    r = m.reclaim_level(4)
    assert r["ok"] is True
    assert 4 in r["levels"]


def test_reclaim_swap_disabled():
    m = MemorySubsystem(ram_bytes=1024, swap_enabled=False)
    r = m.reclaim_level(5)
    assert 5 not in r["levels"]


def test_auto_reclaim_psi():
    m = MemorySubsystem(ram_bytes=1024)
    m.set_psi(some_10=15.0, full_10=0.0, full_60=0.0)
    r = m.auto_reclaim()
    assert len(r["triggered"]) >= 1


def test_oom_victim_background():
    m = MemorySubsystem(ram_bytes=1024)
    m.set_psi(some_10=70.0, full_10=10.0, full_60=15.0)
    j = JobMem(job_id="bg", rss=100, is_background=True, growth_rate=50.0)
    m.jobs["bg"] = j
    m._global_reserved += 0
    r = m.oom_candidate()
    assert r["ok"] is True
    assert r["action"] == "kill"
    assert r["job_id"] == "bg"


def test_oom_freeze_foreground_writing():
    m = MemorySubsystem(ram_bytes=1024)
    m.set_psi(some_10=70.0, full_10=10.0, full_60=15.0)
    j = JobMem(job_id="fg", rss=100, is_foreground=True, writing_data=True)
    m.jobs["fg"] = j
    r = m.oom_candidate()
    assert r["ok"] is True
    assert r["action"] == "freeze"


def test_oom_no_candidates():
    m = MemorySubsystem(ram_bytes=1024)
    m.set_psi(some_10=70.0, full_10=10.0, full_60=15.0)
    r = m.oom_candidate()
    assert r["ok"] is False


def test_oom_psi_not_critical():
    m = MemorySubsystem(ram_bytes=1024)
    m.set_psi(some_10=10.0, full_10=0.0, full_60=0.0)
    j = JobMem(job_id="bg", rss=100, is_background=True)
    m.jobs["bg"] = j
    r = m.oom_candidate()
    assert r["ok"] is False


def test_stats():
    m = MemorySubsystem(ram_bytes=1024)
    s = m.stats()
    assert "ram_bytes" in s
    assert "overcommit_limit" in s
    assert "job_count" in s


def test_zram_level_skipped():
    m = MemorySubsystem(ram_bytes=1024, zram_enabled=False)
    r = m.reclaim_level(4)
    assert 4 not in r["levels"]