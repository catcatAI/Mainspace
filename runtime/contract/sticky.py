"""Sticky binding（卷十 §3.4、§4.1）：快取路由決策，不快取資料結果。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
import threading
from functools import wraps


def _sticky_locked(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


@dataclass
class StickyEntry:
    cookie: int
    handle_generation: int
    gate_id: int
    method: int
    hits: int = 0


class StickyCache:
    def __init__(self, max_entries: int = 4096) -> None:
        self._lock = threading.RLock()
        self.max_entries = max_entries
        self._entries: dict[tuple[int, int], StickyEntry] = {}
        self.stats = {"hit": 0, "miss": 0, "evict": 0}

    @_sticky_locked
    def lookup(self, cookie: int, handle_generation: int) -> StickyEntry | None:
        key = (cookie, handle_generation)
        e = self._entries.get(key)
        if e is None:
            self.stats["miss"] += 1
            return None
        e.hits += 1
        self.stats["hit"] += 1
        return e

    @_sticky_locked
    def bind(self, cookie: int, handle_generation: int, gate_id: int, method: int) -> StickyEntry:
        key = (cookie, handle_generation)
        if key in self._entries:
            e = self._entries[key]
            e.gate_id = gate_id
            e.method = method
            return e
        if len(self._entries) >= self.max_entries:
            # evict least-used (minimal: pop first)
            self._entries.pop(next(iter(self._entries)))
            self.stats["evict"] += 1
        e = StickyEntry(cookie=cookie, handle_generation=handle_generation,
                        gate_id=gate_id, method=method)
        self._entries[key] = e
        return e

    @_sticky_locked
    def invalidate(self, cookie: int | None = None, handle_generation: int | None = None) -> int:
        if cookie is None and handle_generation is None:
            n = len(self._entries)
            self._entries.clear()
            return n
        removed = 0
        for key in list(self._entries.keys()):
            if (cookie is None or key[0] == cookie) and (handle_generation is None or key[1] == handle_generation):
                del self._entries[key]
                removed += 1
        return removed

    @_sticky_locked
    def size(self) -> int:
        return len(self._entries)