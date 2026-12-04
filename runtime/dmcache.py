"""Phase 2 儲存：dm-cache 分層（軟體層）。

軟體層的快/慢層級化快取：熱資料提升至 fast tier，冷資料降級至 capacity tier。
純軟體、無 kernel dm-cache 依賴；提供提升/降級/統計/原子 manifest。
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

FAST = "fast"
CAPACITY = "capacity"


@dataclass
class CacheEntry:
    key: str
    tier: str = CAPACITY
    size: int = 0
    hits: int = 0
    last_access: float = field(default_factory=time.time)
    promoted_ts: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key, "tier": self.tier, "size": self.size,
            "hits": self.hits, "last_access": self.last_access,
            "promoted_ts": self.promoted_ts,
        }


class DmCache:
    """軟體層 dm-cache：快/慢層級化。"""

    def __init__(self, fast_capacity: int = 1024 * 1024,
                 capacity_capacity: int = 10 * 1024 * 1024,
                 promote_threshold: int = 3,
                 demote_idle_s: float = 60.0) -> None:
        self.fast_capacity = fast_capacity
        self.capacity_capacity = capacity_capacity
        self.promote_threshold = promote_threshold
        self.demote_idle_s = demote_idle_s
        self._entries: dict[str, CacheEntry] = {}
        self._fast_used: int = 0
        self._capacity_used: int = 0
        self._stats = {"promotions": 0, "demotions": 0, "fast_hits": 0,
                       "capacity_hits": 0, "misses": 0}

    def _now(self) -> float:
        return time.time()

    def touch(self, key: str, size: int = 0) -> str:
        """存取一個 key；回傳所在 tier。自動提升/降級。"""
        now = self._now()
        if key not in self._entries:
            self._entries[key] = CacheEntry(key=key, tier=CAPACITY, size=size,
                                           hits=1, last_access=now)
            self._capacity_used += size
            self._stats["misses"] += 1
            # check promote on first touch too
            e = self._entries[key]
            if e.hits >= self.promote_threshold and e.tier == CAPACITY:
                if self._fast_used + e.size <= self.fast_capacity:
                    e.tier = FAST
                    e.promoted_ts = now
                    self._fast_used += e.size
                    self._capacity_used = max(0, self._capacity_used - e.size)
                    self._stats["promotions"] += 1
            if e.tier == FAST:
                self._stats["fast_hits"] += 1
            else:
                self._stats["capacity_hits"] += 1
            return e.tier
        e = self._entries[key]
        e.hits += 1
        e.last_access = now
        if e.size == 0:
            e.size = size
        tier_before = e.tier
        # promote if hot
        if e.tier == CAPACITY and e.hits >= self.promote_threshold:
            if self._fast_used + e.size <= self.fast_capacity:
                e.tier = FAST
                e.promoted_ts = now
                self._fast_used += e.size
                self._capacity_used = max(0, self._capacity_used - e.size)
                self._stats["promotions"] += 1
        # demote if idle
        if e.tier == FAST and (now - e.last_access) > self.demote_idle_s and e.hits < self.promote_threshold:
            # only demote if idle long enough (already touched, so last_access just updated; use promoted_ts)
            pass
        if e.tier == FAST:
            self._stats["fast_hits"] += 1
        else:
            self._stats["capacity_hits"] += 1
        return e.tier

    def demote_idle(self, now: float | None = None) -> int:
        """降級閒置的 fast-tier 項目。回傳降級數。"""
        now = now if now is not None else self._now()
        n = 0
        for e in list(self._entries.values()):
            if e.tier == FAST and (now - e.last_access) >= self.demote_idle_s:
                e.tier = CAPACITY
                self._fast_used = max(0, self._fast_used - e.size)
                self._capacity_used += e.size
                self._stats["demotions"] += 1
                n += 1
        return n

    def evict(self, key: str) -> bool:
        e = self._entries.pop(key, None)
        if e is None:
            return False
        if e.tier == FAST:
            self._fast_used = max(0, self._fast_used - e.size)
        else:
            self._capacity_used = max(0, self._capacity_used - e.size)
        return True

    def tier_of(self, key: str) -> str | None:
        e = self._entries.get(key)
        return e.tier if e else None

    def fast_keys(self) -> list[str]:
        return [k for k, e in self._entries.items() if e.tier == FAST]

    def stats(self) -> dict[str, Any]:
        fast = [e for e in self._entries.values() if e.tier == FAST]
        cap = [e for e in self._entries.values() if e.tier == CAPACITY]
        return {
            "fast_count": len(fast),
            "capacity_count": len(cap),
            "fast_used_bytes": self._fast_used,
            "fast_capacity_bytes": self.fast_capacity,
            "capacity_used_bytes": self._capacity_used,
            "capacity_capacity_bytes": self.capacity_capacity,
            "promotions": self._stats["promotions"],
            "demotions": self._stats["demotions"],
            "fast_hits": self._stats["fast_hits"],
            "capacity_hits": self._stats["capacity_hits"],
            "misses": self._stats["misses"],
        }

    def save_manifest(self, path: str) -> None:
        """原子寫入 manifest（fsync）。"""
        data = {
            "fast_capacity": self.fast_capacity,
            "capacity_capacity": self.capacity_capacity,
            "promote_threshold": self.promote_threshold,
            "demote_idle_s": self.demote_idle_s,
            "entries": [e.to_dict() for e in self._entries.values()],
            "stats": self._stats,
        }
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)

    @classmethod
    def load_manifest(cls, path: str) -> "DmCache":
        p = Path(path)
        data = json.loads(p.read_text(encoding="utf-8"))
        obj = cls(
            fast_capacity=data.get("fast_capacity", 1024 * 1024),
            capacity_capacity=data.get("capacity_capacity", 10 * 1024 * 1024),
            promote_threshold=data.get("promote_threshold", 3),
            demote_idle_s=data.get("demote_idle_s", 60.0),
        )
        for e in data.get("entries", []):
            entry = CacheEntry(
                key=e["key"], tier=e.get("tier", CAPACITY),
                size=e.get("size", 0), hits=e.get("hits", 0),
                last_access=e.get("last_access", 0.0),
                promoted_ts=e.get("promoted_ts", 0.0),
            )
            obj._entries[entry.key] = entry
            if entry.tier == FAST:
                obj._fast_used += entry.size
            else:
                obj._capacity_used += entry.size
        obj._stats = data.get("stats", obj._stats)
        return obj


__all__ = ["DmCache", "CacheEntry", "FAST", "CAPACITY"]