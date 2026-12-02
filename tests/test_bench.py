"""Gate 量測與壓測工具測試（小規模，避免測試變慢）。"""

from pathlib import Path

from runtime.bench import (
    run_report, measure_stat, measure_read, stress_handles, stress_sticky, soak,
)
from runtime.mainspace import Mainspace
from runtime.services.fs import FsService, GATE_FS


def _ms(tmp_path: Path) -> tuple[Mainspace, str]:
    ms = Mainspace()
    ms.register_service(GATE_FS, FsService(tmp_path).make_handler(ms))
    return ms, ms.create_job("bench")


def test_measure_stat_reports_latency_and_no_cycles(tmp_path):
    ms, job = _ms(tmp_path)
    r = measure_stat(ms, job, iterations=20)
    assert r["ok"] is True
    assert r["iterations"] == 20
    assert r["p50_us"] >= 0
    assert r["cycles_available"] is False
    assert "cycles" in r["cycles_note"]


def test_measure_read_opens_and_closes_handle(tmp_path):
    ms, job = _ms(tmp_path)
    r = measure_read(ms, job, iterations=20)
    assert r["ok"] is True
    assert r["cycles_available"] is False
    # handle 已被關閉（FREED 條目留在 freelist 供重用，但不得有 live 條目）
    live = [e for e in ms.handle_tables[job].all_entries()
            if e.state.value != "FREED"]
    assert live == []


def test_stress_handles_no_leak(tmp_path):
    ms, job = _ms(tmp_path)
    base = len(ms.objects)
    r = stress_handles(ms, job, rounds=200)
    assert r["opened"] == r["closed"] == 200
    assert r["handle_entries"] == 0
    assert r["objects_delta"] == 0
    assert r["leaked"] is False
    assert len(ms.objects) == base


def test_stress_sticky_invalidates(tmp_path):
    ms, job = _ms(tmp_path)
    r = stress_sticky(ms, job, rounds=50)
    assert r["rounds"] == 50
    # 每輪的 (cookie, handle generation) 項目必須在 close 時失效
    assert r["invalidated"] == 50
    # 固定 cookie：OPEN 路由項目 (cookie,0) 一筆 + 當輪 handle 項目一筆；
    # 不隨輪數成長（上限 2）
    assert r["max_size"] <= 2
    assert r["sticky_size"] <= 1
    assert r["bounded"] is True
    assert r["leaked"] is False


def test_soak_short_duration_is_bounded_and_clean(tmp_path):
    import io
    buf = io.StringIO()
    summary = soak(tmp_path, 0.5, chunk_rounds=20, report_interval_s=0.1, out=buf)
    assert summary["leaked"] is False
    assert summary["opened"] == summary["closed"]
    assert summary["live_handles"] == 0
    assert summary["sticky_size"] == 0
    assert summary["objects"] == 0
    assert "soak_done" in buf.getvalue()


def test_run_report_ok(tmp_path):
    rep = run_report(tmp_path, iterations=10, stress_rounds=20, sticky_rounds=10)
    assert rep["ok"] is True
    assert rep["stress_handles"]["leaked"] is False
    assert rep["stress_sticky"]["leaked"] is False
