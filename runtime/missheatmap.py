"""Phase 5 miss 熱圖：記錄與聚合 miss（軟體層）。

只記位址與計數，不記參數內容（隱私）。
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any


@dataclass
class MissEntry:
    image: str
    function: str
    trap: str
    count: int = 0
    args_shape: str = ""
    first_seen: float = 0.0
    sticky_rate: float = 0.0


class MissHeatmap:
    def __init__(self) -> None:
        self._entries: dict[tuple[str, str, str], MissEntry] = {}

    def record(self, *, image: str, function: str, trap: str,
              args_shape: str = "", now: float = 0.0, sticky_rate: float = 0.0) -> MissEntry:
        key = (image, function, trap)
        e = self._entries.get(key)
        if e is None:
            e = MissEntry(image=image, function=function, trap=trap,
                          args_shape=args_shape, first_seen=now, sticky_rate=sticky_rate)
            self._entries[key] = e
        e.count += 1
        if args_shape and not e.args_shape:
            e.args_shape = args_shape
        if sticky_rate:
            e.sticky_rate = sticky_rate
        if e.first_seen == 0.0 and now:
            e.first_seen = now
        return e

    def top(self, n: int = 10, *, by: str = "count") -> list[MissEntry]:
        items = list(self._entries.values())
        if by == "count":
            items.sort(key=lambda e: e.count, reverse=True)
        return items[:n]

    def to_list(self) -> list[dict[str, Any]]:
        return [
            {
                "image": e.image, "function": e.function, "trap": e.trap,
                "count": e.count, "args_shape": e.args_shape,
                "first_seen": e.first_seen, "sticky_rate": e.sticky_rate,
            }
            for e in self._entries.values()
        ]

    def by_image(self) -> dict[str, int]:
        agg: dict[str, int] = defaultdict(int)
        for e in self._entries.values():
            agg[e.image] += e.count
        return dict(agg)

    def by_trap(self) -> dict[str, int]:
        agg: dict[str, int] = defaultdict(int)
        for e in self._entries.values():
            agg[e.trap] += e.count
        return dict(agg)

    def total_misses(self) -> int:
        return sum(e.count for e in self._entries.values())

    def clear(self) -> None:
        self._entries.clear()

    def size(self) -> int:
        return len(self._entries)


__all__ = ["MissEntry", "MissHeatmap"]
