"""Phase 3 顯示整合：輸入路由（軟體層）。

顯示經紀的輸入路由：焦點管理、抓取（grab）、事件分派到 surface。
純軟體、無 evdev/DRM 依賴。
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Optional
import time
import uuid

from runtime.display import DisplayBroker


@dataclass
class InputEvent:
    event_id: str
    kind: str  # "key" | "mouse" | "touch" | "scroll"
    surface_id: str | None
    payload: dict[str, Any] = field(default_factory=dict)
    ts: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "kind": self.kind,
            "surface_id": self.surface_id,
            "payload": self.payload,
            "ts": self.ts,
        }


class InputRouter:
    """輸入路由器：焦點、抓取、事件分派。"""

    def __init__(self, broker: DisplayBroker, queue_size: int = 256) -> None:
        self.broker = broker
        self.queue_size = queue_size
        self._queues: dict[str, deque[InputEvent]] = {}
        self._grab: str | None = None  # grabbed surface_id
        self._focus: str | None = None
        self._event_count: int = 0

    def set_focus(self, surface_id: str | None) -> bool:
        if surface_id is not None and self.broker.get_surface(surface_id) is None:
            return False
        self._focus = surface_id
        self.broker.set_focus(surface_id)
        return True

    def focus(self) -> str | None:
        return self._focus

    def grab(self, surface_id: str) -> bool:
        if self.broker.get_surface(surface_id) is None:
            return False
        self._grab = surface_id
        return True

    def ungrab(self) -> None:
        self._grab = None

    def grabbed(self) -> str | None:
        return self._grab

    def _target_surface(self) -> str | None:
        if self._grab is not None:
            return self._grab
        return self._focus

    def dispatch(self, kind: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        target = self._target_surface()
        evt = InputEvent(
            event_id=str(uuid.uuid4()),
            kind=kind,
            surface_id=target,
            payload=payload or {},
        )
        if target is None:
            return {"ok": False, "reason": "no target surface", "event": evt.to_dict()}
        q = self._queues.setdefault(target, deque(maxlen=self.queue_size))
        q.append(evt)
        self._event_count += 1
        return {"ok": True, "event": evt.to_dict(), "queue_depth": len(q)}

    def poll(self, surface_id: str, n: int = 1) -> list[dict[str, Any]]:
        q = self._queues.get(surface_id)
        if not q:
            return []
        out = []
        for _ in range(min(n, len(q))):
            out.append(q.popleft().to_dict())
        return out

    def queue_depth(self, surface_id: str) -> int:
        q = self._queues.get(surface_id)
        return len(q) if q else 0

    def clear(self, surface_id: str | None = None) -> int:
        if surface_id is None:
            total = sum(len(q) for q in self._queues.values())
            self._queues.clear()
            return total
        q = self._queues.pop(surface_id, None)
        return len(q) if q else 0

    def recycle_surface(self, surface_id: str) -> int:
        """Surface destroyed: clear its queue, release grab/focus."""
        n = self.clear(surface_id)
        if self._grab == surface_id:
            self._grab = None
        if self._focus == surface_id:
            self._focus = None
            self.broker.set_focus(None)
        return n

    def stats(self) -> dict[str, Any]:
        return {
            "focus": self._focus,
            "grab": self._grab,
            "total_events": self._event_count,
            "queued_surfaces": len(self._queues),
            "queue_depths": {k: len(v) for k, v in self._queues.items()},
        }


def smoke_input(display: str = ":99") -> dict[str, Any]:
    """端到端 smoke：建立 surface → 設焦點 → 分派事件 → poll → 回收。"""
    from runtime.display import DisplayBroker
    broker = DisplayBroker()
    router = InputRouter(broker)
    s = broker.create_surface("job1", 4, 4)
    router.set_focus(s.surface_id)
    r1 = router.dispatch("key", {"code": "KeyA"})
    r2 = router.dispatch("mouse", {"x": 1, "y": 2})
    polled = router.poll(s.surface_id, 10)
    router.recycle_surface(s.surface_id)
    broker.destroy_surface(s.surface_id)
    return {
        "ok": r1.get("ok") and r2.get("ok") and len(polled) == 2,
        "focus_set": True,
        "dispatched": [r1, r2],
        "polled_count": len(polled),
        "stats": router.stats(),
    }


__all__ = ["InputEvent", "InputRouter", "smoke_input"]