"""Gate 延遲量測與 handle/sticky 壓測（軟體層）。

用途：把「一般 gate < 5µs、快路徑 10–30 cycles」與「sticky/handle 壓測」
變成可重跑的證據，而不是口頭宣稱。

誠實邊界：
- `cycles` 需要硬體 counter（perf_event / rdtsc / PMU），Python 軟體層不提供，
  一律回報 `cycles_available: False`，不以 µs 反推 cycles。
- 量到的 µs 含 Python 直譯器與 gate 分發開銷，不是 C/Rust 目標值。
"""

from __future__ import annotations

import os
import statistics
import time
from pathlib import Path

from runtime.contract.gate import GateCall
from runtime.contract.handle import HandleState
from runtime.services.fs import (
    GATE_FS, OPEN, READ, CLOSE, STAT, FSTAT, F_READ, F_WRITE, F_CREATE,
)


def _percentile(samples: list[int], q: float) -> float:
    if not samples:
        return 0.0
    s = sorted(samples)
    idx = min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))
    return s[idx] / 1000.0  # ns -> µs


def _summarize(samples: list[int], label: str, ok: bool = True) -> dict:
    return {
        "label": label,
        "ok": ok,
        "iterations": len(samples),
        "p50_us": round(_percentile(samples, 0.50), 3),
        "p95_us": round(_percentile(samples, 0.95), 3),
        "p99_us": round(_percentile(samples, 0.99), 3),
        "mean_us": round(statistics.mean(samples) / 1000.0, 3) if samples else 0.0,
        "total_ms": round(sum(samples) / 1_000_000, 3),
        "cycles_available": False,
        "cycles_note": "需要硬體 counter（perf_event/rdtsc），軟體層不提供；不以 µs 反推 cycles",
    }


def _open_job_file(ms, job: str, name: bytes = b"bench.txt") -> int:
    op = ms.gate(GateCall(gate_id=GATE_FS, method=OPEN,
                          args=[F_READ | F_WRITE | F_CREATE, 0, 0, 0],
                          payload=name), job_id=job)
    return op.handle_out


def measure_stat(ms, job: str, iterations: int = 1000) -> dict:
    """量 STAT gate（路徑解析 + 檔案 stat）延遲；先開一個真實檔案。"""
    sample_path = b"bench.txt"
    h = _open_job_file(ms, job)
    if not h:
        return _summarize([], "gate STAT", ok=False)
    samples: list[int] = []
    try:
        for _ in range(max(1, iterations)):
            call = GateCall(gate_id=GATE_FS, method=STAT, args=[0, 0, 0, 0],
                            payload=sample_path)
            t0 = time.perf_counter_ns()
            ms.gate(call, job_id=job)
            samples.append(time.perf_counter_ns() - t0)
    finally:
        # 量測用的 handle 必須回收，否則報告會誤報 handle 洩漏。
        ms.close_handle(h, job)
    return _summarize(samples, "gate STAT")


def measure_read(ms, job: str, iterations: int = 1000) -> dict:
    """量 READ gate（handle 查找 + rights 檢查 + 真實讀取）延遲。"""
    h = _open_job_file(ms, job)
    if not h:
        return _summarize([], "gate READ", ok=False)
    samples: list[int] = []
    try:
        for _ in range(max(1, iterations)):
            call = GateCall(gate_id=GATE_FS, method=READ, args=[h, 64, 0, 0])
            t0 = time.perf_counter_ns()
            ms.gate(call, job_id=job)
            samples.append(time.perf_counter_ns() - t0)
    finally:
        ms.gate(GateCall(gate_id=GATE_FS, method=CLOSE, args=[h, 0, 0, 0]), job_id=job)
    return _summarize(samples, "gate READ")


def _live_entries(ms, job: str) -> int:
    """未回收的 handle 條目數。

    HandleTable 以 freelist 重用索引，FREED 條目仍留在字典裡，
    因此「洩漏」必須只算 VALID/CLOSING/REVOKING。
    """
    ht = ms.handle_tables.get(job)
    if ht is None:
        return 0
    return sum(1 for e in ht.all_entries() if e.state != HandleState.FREED)


def stress_handles(ms, job: str, rounds: int = 10000) -> dict:
    """open/close 迴圈壓測：handle 表與物件表必須回收（無洩漏）。"""
    start_objects = len(ms.objects)
    opened = 0
    closed = 0
    for i in range(max(1, rounds)):
        h = _open_job_file(ms, job, f"s{i}.txt".encode())
        if not h:
            continue
        opened += 1
        res = ms.gate(GateCall(gate_id=GATE_FS, method=CLOSE, args=[h, 0, 0, 0]),
                      job_id=job)
        if res.status == 0:
            closed += 1
    entries = _live_entries(ms, job)
    objects_delta = len(ms.objects) - start_objects
    return {
        "label": "handle open/close",
        "rounds": rounds,
        "opened": opened,
        "closed": closed,
        "handle_entries": entries,
        "objects_delta": objects_delta,
        "leaked": entries != 0 or objects_delta != 0 or opened != closed,
    }


def stress_sticky(ms, job: str, rounds: int = 2000, cookie: int = 7) -> dict:
    """sticky 路由 + handle 失效壓測。

    語意（對齊真實用法）：
    - Sticky key includes trusted job ID and HandleTable lifetime identity,
      plus cookie and handle generation; cookies are not cross-job identities.
    - Each handle-bearing FSTAT call binds the generation at its declared
      contract argument index; close invalidates only that job/table/generation.
    """
    hits = 0
    misses = 0
    invalidated = 0
    leaked_rounds = 0
    max_size = 0
    for i in range(max(1, rounds)):
        h = _open_job_file(ms, job, f"st{i}.txt".encode())
        if not h:
            leaked_rounds += 1
            continue
        before_hits = ms.sticky.snapshot_stats().get("hit", 0)
        before_misses = ms.sticky.snapshot_stats().get("miss", 0)
        ms.gate(GateCall(gate_id=GATE_FS, method=FSTAT, args=[h, 0, 0, 0],
                          cookie=cookie), job_id=job)
        if ms.sticky.snapshot_stats().get("hit", 0) > before_hits:
            hits += 1
        if ms.sticky.snapshot_stats().get("miss", 0) > before_misses:
            misses += 1
        size_before = ms.sticky.size()
        ms.gate(GateCall(gate_id=GATE_FS, method=CLOSE, args=[h, 0, 0, 0]), job_id=job)
        if ms.sticky.size() < size_before:
            invalidated += 1
        else:
            leaked_rounds += 1
        max_size = max(max_size, size_before, ms.sticky.size())
    return {
        "label": "sticky routing + invalidation",
        "rounds": rounds,
        "hits": hits,
        "misses": misses,
        "invalidated": invalidated,
        "sticky_size": ms.sticky.size(),
        "max_size": max_size,
        # The per-job/table cache remains bounded across repeated handle generations.
        "bounded": max_size <= 2,
        "leaked": leaked_rounds != 0 or max_size > 1,
    }


def soak(sandbox: Path, duration_s: float, chunk_rounds: int = 2000,
         report_interval_s: float = 30.0, out=None) -> dict:
    """長時間跑 handle/sticky（預設 1 小時），每 chunk 回報一次。

    以 wall clock 為準（duration_s），不是固定輪數；任一 chunk 洩漏即中止。
    out 可傳一個 file-like 物件（預設 stdout）以寫 JSON lines。
    """
    import json as _json
    import sys as _sys
    from runtime.mainspace import Mainspace
    from runtime.services.fs import FsService

    sink = out or _sys.stdout
    sandbox.mkdir(parents=True, exist_ok=True)
    ms = Mainspace()
    ms.register_service(GATE_FS, FsService(sandbox).make_handler(ms))
    job = ms.create_job("soak")
    start = time.monotonic()
    opened = closed = invalidated = 0
    chunks = 0
    leaked = False
    next_report = start
    while True:
        now = time.monotonic()
        if now - start >= duration_s:
            break
        h = stress_handles(ms, job, chunk_rounds)
        s = stress_sticky(ms, job, chunk_rounds)
        opened += h["opened"]
        closed += h["closed"]
        invalidated += s["invalidated"]
        chunks += 1
        if h["leaked"] or s["leaked"]:
            leaked = True
        if not leaked and time.monotonic() >= next_report:
            sink.write(_json.dumps({
                "elapsed_s": round(time.monotonic() - start, 1),
                "chunks": chunks,
                "opened": opened,
                "closed": closed,
                "invalidated": invalidated,
                "live_handles": _live_entries(ms, job),
                "sticky_size": ms.sticky.size(),
                "objects": len(ms.objects),
                "leaked": leaked,
            }, ensure_ascii=False) + "\n")
            sink.flush()
            next_report = time.monotonic() + report_interval_s
        if leaked:
            break
    summary = {
        "duration_s": round(time.monotonic() - start, 1),
        "chunks": chunks,
        "opened": opened,
        "closed": closed,
        "invalidated": invalidated,
        "live_handles": _live_entries(ms, job),
        "sticky_size": ms.sticky.size(),
        "objects": len(ms.objects),
        "leaked": leaked,
    }
    sink.write(_json.dumps({"soak_done": summary}, ensure_ascii=False) + "\n")
    sink.flush()
    return summary


def run_report(sandbox: Path, iterations: int = 1000, stress_rounds: int = 10000,
               sticky_rounds: int = 2000) -> dict:
    """建立獨立 Mainspace + FsService，跑完整量測/壓測報告。"""
    from runtime.mainspace import Mainspace
    from runtime.services.fs import FsService

    sandbox.mkdir(parents=True, exist_ok=True)
    ms = Mainspace()
    ms.register_service(GATE_FS, FsService(sandbox).make_handler(ms))
    job = ms.create_job("bench")
    report = {
        "sandbox": str(sandbox),
        "py_pid": os.getpid(),
        "stat": measure_stat(ms, job, iterations),
        "read": measure_read(ms, job, iterations),
        "stress_handles": stress_handles(ms, job, stress_rounds),
        "stress_sticky": stress_sticky(ms, job, sticky_rounds),
    }
    report["ok"] = bool(
        report["stat"]["ok"] and report["read"]["ok"]
        and not report["stress_handles"]["leaked"]
        and not report["stress_sticky"]["leaked"]
    )
    return report
