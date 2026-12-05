"""Phase 1/14 L3 可觀測性：計數器與統計（軟體層）。

卷十四 §2：每個 gate 的呼叫數/錯誤率、sticky 命中率、MS_E 分佈。
純軟體，不碰硬體；可選接線進 Mainspace.gate。
"""

from __future__ import annotations

import time
import threading
from functools import wraps
from collections import defaultdict, deque
from typing import Any, Deque


def _metrics_locked(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


class MetricsCollector:
    def __init__(self, *, sticky_cache: Any = None, latency_window: int = 1024) -> None:
        self._lock = threading.RLock()
        self.sticky_cache = sticky_cache
        self.latency_window = latency_window
        # per-gate counters
        self.gate_calls: dict[int, int] = defaultdict(int)
        self.gate_errors: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        self.gate_methods: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        # MS_E distribution (by name)
        self.error_distribution: dict[str, int] = defaultdict(int)
        # latency samples per gate (bounded ring)
        self._latency: dict[int, Deque[int]] = defaultdict(lambda: deque(maxlen=latency_window))
        self.started_at: float = time.time()
        self.total_calls: int = 0
        self.total_errors: int = 0

    @_metrics_locked
    def record_gate_call(self, gate_id: int, method: int, status: int,
                         duration_ns: int = 0, error_name: str | None = None) -> None:
        self.gate_calls[gate_id] += 1
        self.gate_methods[gate_id][method] += 1
        self.total_calls += 1
        if status != 0:
            self.gate_errors[gate_id][status] += 1
            self.total_errors += 1
            if error_name:
                self.error_distribution[error_name] += 1
        if duration_ns and duration_ns > 0:
            self._latency[gate_id].append(duration_ns)

    @_metrics_locked
    def record_sticky(self, kind: str) -> None:
        # sticky stats are read from sticky_cache at snapshot; this is a no-op hook
        # kept for explicit callers.
        pass

    @_metrics_locked
    def sticky_stats(self) -> dict[str, int]:
        if self.sticky_cache is not None and hasattr(self.sticky_cache, "snapshot_stats"):
            return self.sticky_cache.snapshot_stats()
        if self.sticky_cache is not None and hasattr(self.sticky_cache, "stats"):
            return dict(self.sticky_cache.stats)
        return {"hit": 0, "miss": 0, "evict": 0}

    @_metrics_locked
    def sticky_size(self) -> int:
        if self.sticky_cache is not None and hasattr(self.sticky_cache, "size"):
            try:
                return self.sticky_cache.size()
            except Exception:  # noqa: BLE001
                return 0
        return 0

    @_metrics_locked
    def latency_percentile(self, gate_id: int, q: float) -> float:
        samples = sorted(self._latency.get(gate_id, ()))
        if not samples:
            return 0.0
        idx = min(len(samples) - 1, max(0, int(round(q * (len(samples) - 1)))))
        return samples[idx] / 1000.0  # ns -> us

    @_metrics_locked
    def snapshot(self) -> dict[str, Any]:
        gates = {}
        for gid in sorted(self.gate_calls.keys()):
            gates[gid] = {
                "calls": self.gate_calls[gid],
                "errors": dict(self.gate_errors.get(gid, {})),
                "methods": dict(self.gate_methods.get(gid, {})),
                "p50_us": round(self.latency_percentile(gid, 0.5), 3),
                "p99_us": round(self.latency_percentile(gid, 0.99), 3),
            }
        return {
            "started_at": self.started_at,
            "uptime_s": round(time.time() - self.started_at, 3),
            "total_calls": self.total_calls,
            "total_errors": self.total_errors,
            "error_rate": (self.total_errors / self.total_calls) if self.total_calls else 0.0,
            "gates": gates,
            "sticky": self.sticky_stats(),
            "sticky_size": self.sticky_size(),
            "error_distribution": dict(self.error_distribution),
        }

    @_metrics_locked
    def reset(self) -> None:
        self.gate_calls.clear()
        self.gate_errors.clear()
        self.gate_methods.clear()
        self.error_distribution.clear()
        for d in self._latency.values():
            d.clear()
        self._latency.clear()
        self.total_calls = 0
        self.total_errors = 0
        self.started_at = time.time()

    @_metrics_locked
    def to_dict(self) -> dict[str, Any]:
        return self.snapshot()


__all__ = ["MetricsCollector"]
