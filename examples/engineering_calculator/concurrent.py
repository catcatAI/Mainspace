"""Bounded concurrent multi-domain calculator demonstration.

Each task owns an independent GraphRuntime/CAS workspace. The demo uses
threads (not separate OS processes) to avoid uncontrolled host process tests.
"""
from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, asdict
from pathlib import Path

from .app import build_calculator


@dataclass
class WorkerState:
    task_id: str
    domain: str
    formula: str
    status: str = "queued"
    started_at: float | None = None
    finished_at: float | None = None
    duration_ms: float | None = None
    result: float | None = None
    unit: str = ""
    error: str | None = None
    os_pid: int | None = None
    plan_hash: str | None = None
    loaded_nodes: int = 0
    cas_bytes_before_cleanup: int = 0
    process_rss_kb_start: int | None = None
    process_rss_kb_end: int | None = None
    process_threads_start: int | None = None
    process_threads_end: int | None = None


def _process_snapshot() -> dict[str, int | None]:
    """Read-only Linux process observation; no procfs writes or controls."""
    values: dict[str, int | None] = {"rss_kb": None, "threads": None}
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                values["rss_kb"] = int(line.split()[1])
            elif line.startswith("Threads:"):
                values["threads"] = int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return values


TASKS: tuple[tuple[str, str, tuple[object, ...], str], ...] = (
    ("physics-force", "physics", "mechanics.force", (12.0, 9.81), "N"),
    ("physics-pressure", "physics", "mechanics.pressure", (117.72, 0.01), "Pa"),
    ("chemistry-gas", "chemistry", "chemistry.ideal_gas", (1.0, 298.15, 0.024465), "Pa"),
    ("chemistry-molarity", "chemistry", "chemistry.molarity", (0.5, 2.0), "mol/L"),
    ("electrical-power", "electrical", "electrical.power", (12.0, 2.0), "W"),
    ("unit-conversion", "metrology", "units.convert", (2500.0, "mm", "m"), "m"),
)


class CalculatorMonitor:
    """Thread-safe task lifecycle monitor; OS PID is reported honestly."""

    def __init__(self, task_specs=TASKS) -> None:
        self._lock = threading.RLock()
        self.states = {
            task_id: WorkerState(task_id, domain, formula, unit=unit)
            for task_id, domain, formula, _, unit in task_specs
        }

    def update(self, task_id: str, **changes) -> None:
        with self._lock:
            state = self.states[task_id]
            for key, value in changes.items():
                setattr(state, key, value)

    def snapshot(self) -> list[dict]:
        with self._lock:
            return [asdict(self.states[key]) for key in sorted(self.states)]


def _run_one(monitor: CalculatorMonitor, task) -> WorkerState:
    task_id, domain, formula, args, unit = task
    started = time.monotonic()
    process_start = _process_snapshot()
    monitor.update(
        task_id, status="running", started_at=time.time(), os_pid=os.getpid(),
        process_rss_kb_start=process_start["rss_kb"],
        process_threads_start=process_start["threads"],
    )
    calculator = None
    try:
        calculator = build_calculator()
        record = calculator.calculate_record(formula, *args)
        stats = calculator.cas.stats()
        process_end = _process_snapshot()
        loaded = sum(1 for node_id in calculator.nodes.values()
                     if calculator.runtime.is_loaded(node_id.node_id))
        finished = time.monotonic()
        monitor.update(
            task_id, status="completed", finished_at=time.time(),
            duration_ms=(finished - started) * 1000,
            result=record.result, plan_hash=record.plan_hash,
            loaded_nodes=loaded, cas_bytes_before_cleanup=stats["total_bytes"],
            process_rss_kb_end=process_end["rss_kb"],
            process_threads_end=process_end["threads"],
        )
    except Exception as exc:
        finished = time.monotonic()
        monitor.update(
            task_id, status="failed", finished_at=time.time(),
            duration_ms=(finished - started) * 1000,
            error=f"{type(exc).__name__}: {exc}",
        )
    finally:
        if calculator is not None:
            calculator.close()
    return next(item for item in monitor.snapshot() if item["task_id"] == task_id)


def run_concurrent(max_workers: int = 3) -> dict:
    if not isinstance(max_workers, int) or not 1 <= max_workers <= 4:
        raise ValueError("max_workers must be between 1 and 4")
    monitor = CalculatorMonitor()
    with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="mainspace-calc") as pool:
        futures = [pool.submit(_run_one, monitor, task) for task in TASKS]
        for future in as_completed(futures):
            future.result()
    states = monitor.snapshot()
    return {
        "execution_mode": "bounded-thread-pool",
        "os_processes": 1,
        "worker_threads_limit": max_workers,
        "task_count": len(states),
        "completed": sum(item["status"] == "completed" for item in states),
        "failed": sum(item["status"] == "failed" for item in states),
        "tasks": states,
    }


def main() -> int:
    report = run_concurrent()
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
