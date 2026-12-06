"""Sticky routing metadata scoped to trusted job and HandleTable identity."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping
import threading
from functools import wraps


def _sticky_locked(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


@dataclass(frozen=True)
class StickyEntry:
    job_id: str
    table_id: str
    cookie: int
    handle_generation: int
    gate_id: int
    method: int
    hits: int = 0


class StickyCache:
    def __init__(self, max_entries: int = 4096) -> None:
        if isinstance(max_entries, bool) or not isinstance(max_entries, int) or max_entries < 1:
            raise ValueError("max_entries must be a positive integer")
        self._lock = threading.RLock()
        self.max_entries = max_entries
        self._entries: dict[tuple[str, str, int, int], StickyEntry] = {}
        self._stats = {"hit": 0, "miss": 0, "evict": 0}

    @property
    @_sticky_locked
    def stats(self) -> Mapping[str, int]:
        """Detached read-only stats compatibility view."""
        return MappingProxyType(dict(self._stats))

    @_sticky_locked
    def snapshot_stats(self) -> dict[str, int]:
        return dict(self._stats)

    @_sticky_locked
    def snapshot_entries(self) -> tuple[StickyEntry, ...]:
        return tuple(self._entries.values())

    @_sticky_locked
    def lookup(self, cookie: int, handle_generation: int, *,
               job_id: str = "", table_id: str = "") -> StickyEntry | None:
        key = (job_id, table_id, cookie, handle_generation)
        entry = self._entries.get(key)
        if entry is None:
            self._stats["miss"] += 1
            return None
        updated = StickyEntry(
            job_id=entry.job_id, table_id=entry.table_id, cookie=entry.cookie,
            handle_generation=entry.handle_generation, gate_id=entry.gate_id,
            method=entry.method, hits=entry.hits + 1,
        )
        self._entries[key] = updated
        self._stats["hit"] += 1
        return updated

    @_sticky_locked
    def bind(self, cookie: int, handle_generation: int, gate_id: int, method: int, *,
             job_id: str = "", table_id: str = "") -> StickyEntry:
        key = (job_id, table_id, cookie, handle_generation)
        existing = self._entries.get(key)
        if existing is not None:
            entry = StickyEntry(
                job_id=job_id, table_id=table_id, cookie=cookie,
                handle_generation=handle_generation, gate_id=gate_id,
                method=method, hits=existing.hits,
            )
            self._entries[key] = entry
            return entry
        if len(self._entries) >= self.max_entries:
            self._entries.pop(next(iter(self._entries)))
            self._stats["evict"] += 1
        entry = StickyEntry(
            job_id=job_id, table_id=table_id, cookie=cookie,
            handle_generation=handle_generation, gate_id=gate_id, method=method,
        )
        self._entries[key] = entry
        return entry

    @_sticky_locked
    def invalidate(self, cookie: int | None = None,
                   handle_generation: int | None = None, *,
                   job_id: str | None = None,
                   table_id: str | None = None) -> int:
        if (cookie is None and handle_generation is None
                and job_id is None and table_id is None):
            count = len(self._entries)
            self._entries.clear()
            return count
        removed = 0
        for key in tuple(self._entries):
            entry_job, entry_table, entry_cookie, entry_generation = key
            if (cookie is not None and entry_cookie != cookie):
                continue
            if (handle_generation is not None and entry_generation != handle_generation):
                continue
            if (job_id is not None and entry_job != job_id):
                continue
            if (table_id is not None and entry_table != table_id):
                continue
            del self._entries[key]
            removed += 1
        return removed

    @_sticky_locked
    def size(self) -> int:
        return len(self._entries)
