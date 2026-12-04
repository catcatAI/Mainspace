"""Phase 2 健康面：三態燈、升紅封閉清單、去抖（軟體層）。

軟體層健康監控：max severity（非平均）、去抖（訊號需持續 N 秒才升級）、
升紅時進入封閉清單（只允許安全操作）。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Optional


GREEN = 0
YELLOW = 1
RED = 2

LAMP_NAMES = {0: "green", 1: "yellow", 2: "red"}


@dataclass
class Signal:
    key: str
    severity: int  # 0/1/2
    first_seen: float
    last_seen: float
    count: int = 1


class HealthMonitor:
    """健康監控器：去抖 + 封閉清單。"""

    def __init__(self, *, debounce_s: float = 5.0, red_closed_actions: set[str] | None = None) -> None:
        self.debounce_s = debounce_s
        self._signals: dict[str, Signal] = {}
        self._max_severity: int = GREEN
        self._lamp: int = GREEN
        self._red_closed_actions = red_closed_actions or {"read", "status", "health"}
        self._escalation_history: list[dict[str, Any]] = []
        self._closed: bool = False

    def report(self, key: str, severity: int, *, now: float | None = None) -> None:
        now = now if now is not None else time.time()
        sev = max(0, min(2, int(severity)))
        if key in self._signals:
            s = self._signals[key]
            s.severity = max(s.severity, sev)
            s.last_seen = now
            s.count += 1
        else:
            self._signals[key] = Signal(key=key, severity=sev, first_seen=now, last_seen=now)

    def clear(self, key: str) -> None:
        self._signals.pop(key, None)

    def _effective_severity(self, sig: Signal, now: float) -> int:
        """去抖：訊號需持續 debounce_s 才取其 severity。"""
        duration = now - sig.first_seen
        if duration < self.debounce_s:
            # not yet debounced; treat as one level lower (min 0)
            return max(0, sig.severity - 1)
        return sig.severity

    def evaluate(self, *, now: float | None = None) -> dict[str, Any]:
        now = now if now is not None else time.time()
        max_sev = GREEN
        for sig in self._signals.values():
            eff = self._effective_severity(sig, now)
            if eff > max_sev:
                max_sev = eff
        prev = self._lamp
        self._lamp = max_sev
        self._max_severity = max_sev
        self._closed = (max_sev == RED)
        if max_sev != prev:
            self._escalation_history.append({
                "from": LAMP_NAMES[prev], "to": LAMP_NAMES[max_sev],
                "ts": now, "signals": len(self._signals),
            })
        return self.status(now=now)

    def status(self, *, now: float | None = None) -> dict[str, Any]:
        now = now if now is not None else time.time()
        return {
            "lamp": LAMP_NAMES[self._lamp],
            "level": self._lamp,
            "max_severity": self._max_severity,
            "closed": self._closed,
            "allowed_actions": sorted(self._red_closed_actions) if self._closed else None,
            "signal_count": len(self._signals),
            "signals": {k: {"severity": v.severity, "count": v.count,
                            "duration_s": round(now - v.first_seen, 2)}
                        for k, v in self._signals.items()},
            "escalations": len(self._escalation_history),
        }

    def is_allowed(self, action: str) -> bool:
        if not self._closed:
            return True
        return action in self._red_closed_actions

    def escalation_history(self) -> list[dict[str, Any]]:
        return list(self._escalation_history)

    def reset(self) -> None:
        self._signals.clear()
        self._lamp = GREEN
        self._max_severity = GREEN
        self._closed = False


def smoke_health() -> dict[str, Any]:
    h = HealthMonitor(debounce_s=2.0)
    now = 1000.0
    # report red signal
    h.report("disk.failure", RED, now=now)
    # immediate evaluate: debounced -> yellow (not yet 2s)
    s1 = h.evaluate(now=now)
    # after debounce
    s2 = h.evaluate(now=now + 3.0)
    # check closed list
    allowed_read = h.is_allowed("read")
    allowed_write = h.is_allowed("write")
    h.reset()
    return {
        "ok": s1["lamp"] == "yellow" and s2["lamp"] == "red"
              and allowed_read and not allowed_write,
        "immediate": s1, "after_debounce": s2,
        "allowed_read": allowed_read, "allowed_write": allowed_write,
    }


__all__ = ["HealthMonitor", "smoke_health", "GREEN", "YELLOW", "RED",
           "LAMP_NAMES"]