"""Handle 生命週期（卷四 §2.2、卷十 §5）。

handle = (generation:u32 << 32) | index:u32
rights 不在 handle 裡，在表項裡。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import uuid
import threading
from functools import wraps

from runtime.contract.errors import MsError


class HandleState(str, Enum):
    VALID = "VALID"
    CLOSING = "CLOSING"
    REVOKING = "REVOKING"
    FREED = "FREED"


# rights bits
RIGHT_READ = 1 << 0
RIGHT_WRITE = 1 << 1
RIGHT_EXEC = 1 << 2
RIGHT_MAP = 1 << 3
RIGHT_GRANT = 1 << 4
RIGHT_SEND = 1 << 5
RIGHT_WAIT = 1 << 6
RIGHT_SIGNAL = 1 << 7
RIGHT_ADMIN = 1 << 8
RIGHT_PIN = 1 << 9


@dataclass(frozen=True)
class HandleView:
    index: int
    generation: int
    object_ref: str
    rights: int
    scope: int
    flags: int
    refcount: int
    state: HandleState

    def encode(self) -> int:
        return (self.generation << 32) | (self.index & 0xFFFFFFFF)


@dataclass(frozen=True)
class HandleLease:
    lease_id: str
    handle: int
    view: HandleView

    @property
    def object_ref(self) -> str:
        return self.view.object_ref

    @property
    def rights(self) -> int:
        return self.view.rights

    @property
    def state(self) -> HandleState:
        return self.view.state


@dataclass
class HandleEntry:
    index: int
    generation: int = 1
    object_ref: str = ""  # 主空間內部物件 id（字串化）
    rights: int = 0
    scope: int = 0  # job/tenant/global
    flags: int = 0
    refcount: int = 0
    state: HandleState = HandleState.VALID

    def encode(self) -> int:
        return (self.generation << 32) | (self.index & 0xFFFFFFFF)

    @staticmethod
    def decode(handle: int) -> tuple[int, int]:
        return (handle >> 32) & 0xFFFFFFFF, handle & 0xFFFFFFFF


def _handle_table_locked(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


class HandleTable:
    """Per-process handle table with atomic state/refcount transitions."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        # Unique lifetime identity prevents stale sticky entries from matching
        # a newly created HandleTable even if job IDs/handle generations recur.
        self._identity = uuid.uuid4().hex
        self._entries: dict[int, HandleEntry] = {}
        self._next_index: int = 1
        self._freelist: list[int] = []
        self._active_leases: dict[str, int] = {}

    @property
    def identity(self) -> str:
        """Stable immutable identity for this HandleTable lifetime."""
        return self._identity

    @_handle_table_locked
    def grant(self, object_ref: str, rights: int, scope: int = 0) -> int:
        if self._freelist:
            idx = self._freelist.pop()
            entry = self._entries[idx]
            entry.generation += 1
            entry.object_ref = object_ref
            entry.rights = rights
            entry.scope = scope
            entry.flags = 0
            entry.refcount = 0
            entry.state = HandleState.VALID
        else:
            idx = self._next_index
            self._next_index += 1
            entry = HandleEntry(index=idx, object_ref=object_ref, rights=rights, scope=scope)
            self._entries[idx] = entry
        return entry.encode()

    def _lookup_entry(self, handle: int) -> HandleEntry | None:
        """Return the owner-held entry; caller must hold ``_lock``."""
        gen, idx = HandleEntry.decode(handle)
        entry = self._entries.get(idx)
        if entry is None or entry.generation != gen:
            return None
        return entry

    @_handle_table_locked
    def lookup(self, handle: int) -> HandleEntry | None:
        """Legacy mutable-shaped lookup returning a detached entry copy.

        The return type and readable fields remain compatible, but mutating the
        returned value no longer mutates HandleTable-owned lifecycle state.
        New observers should prefer the frozen HandleView from inspect().
        """
        entry = self._lookup_entry(handle)
        if entry is None:
            return None
        return HandleEntry(
            index=entry.index, generation=entry.generation,
            object_ref=entry.object_ref, rights=entry.rights, scope=entry.scope,
            flags=entry.flags, refcount=entry.refcount, state=entry.state,
        )

    @staticmethod
    def _view(entry: HandleEntry) -> HandleView:
        return HandleView(
            index=entry.index, generation=entry.generation,
            object_ref=entry.object_ref, rights=entry.rights,
            scope=entry.scope, flags=entry.flags,
            refcount=entry.refcount, state=entry.state,
        )

    @_handle_table_locked
    def inspect(self, handle: int) -> HandleView | None:
        """Return an immutable snapshot; never expose the mutable table entry."""
        entry = self._lookup_entry(handle)
        return self._view(entry) if entry is not None else None

    @_handle_table_locked
    def snapshot(self) -> tuple[HandleView, ...]:
        """Immutable snapshot of all slots, including FREED generations."""
        return tuple(self._view(entry) for entry in self._entries.values())

    @_handle_table_locked
    def close(self, handle: int) -> tuple[bool, MsError | None]:
        """自願釋放。"""
        entry = self._lookup_entry(handle)
        if entry is None:
            # 區分「從未存在」vs「曾經存在但已回收」
            gen, idx = HandleEntry.decode(handle)
            if idx in self._entries:
                return False, MsError.MS_E_STALE_HANDLE
            return False, MsError.MS_E_BAD_HANDLE
        if entry.state == HandleState.FREED:
            return False, MsError.MS_E_STALE_HANDLE
        if entry.state == HandleState.REVOKING:
            return False, MsError.MS_E_REVOKING
        # VALID or CLOSING
        entry.state = HandleState.CLOSING
        if entry.refcount == 0:
            entry.state = HandleState.FREED
            self._freelist.append(entry.index)
            return True, None
        # grace: 等 refcount 歸零
        return True, None

    @_handle_table_locked
    def revoke(self, handle: int) -> tuple[bool, MsError | None]:
        """強制回收。"""
        entry = self._lookup_entry(handle)
        if entry is None:
            gen, idx = HandleEntry.decode(handle)
            if idx in self._entries:
                return False, MsError.MS_E_STALE_HANDLE
            return False, MsError.MS_E_BAD_HANDLE
        if entry.state == HandleState.FREED:
            return False, MsError.MS_E_STALE_HANDLE
        entry.state = HandleState.REVOKING
        if entry.refcount == 0:
            entry.state = HandleState.FREED
            self._freelist.append(entry.index)
        return True, None

    @_handle_table_locked
    def acquire(self, handle: int, required_rights: int = 0) -> tuple[HandleLease | None, MsError | None]:
        """Admit one operation and return a unique lease token."""
        entry = self._lookup_entry(handle)
        if entry is None:
            gen, idx = HandleEntry.decode(handle)
            if idx in self._entries:
                return None, MsError.MS_E_STALE_HANDLE
            return None, MsError.MS_E_BAD_HANDLE
        if entry.state == HandleState.FREED:
            return None, MsError.MS_E_STALE_HANDLE
        if entry.state == HandleState.REVOKING:
            return None, MsError.MS_E_REVOKING
        if entry.state == HandleState.CLOSING:
            return None, MsError.MS_E_STALE_HANDLE
        if (entry.rights & required_rights) != required_rights:
            return None, MsError.MS_E_RIGHTS
        entry.refcount += 1
        lease_id = uuid.uuid4().hex
        self._active_leases[lease_id] = handle
        return HandleLease(lease_id, handle, self._view(entry)), None

    @_handle_table_locked
    def release(self, lease: HandleLease) -> bool:
        """Release exactly the acquired operation token; duplicate release is rejected."""
        if not isinstance(lease, HandleLease):
            return False
        active_handle = self._active_leases.get(lease.lease_id)
        if active_handle != lease.handle:
            return False
        del self._active_leases[lease.lease_id]
        entry = self._lookup_entry(lease.handle)
        if entry is None or entry.refcount <= 0:
            return False
        entry.refcount -= 1
        if entry.refcount == 0 and entry.state in (HandleState.CLOSING, HandleState.REVOKING):
            entry.state = HandleState.FREED
            if entry.index not in self._freelist:
                self._freelist.append(entry.index)
        return True

    @_handle_table_locked
    def check_rights(self, handle: int, required: int) -> bool:
        entry = self._lookup_entry(handle)
        if entry is None or entry.state != HandleState.VALID:
            return False
        return (entry.rights & required) == required

    @_handle_table_locked
    def all_entries(self) -> list[HandleView]:
        """Compatibility enumeration returning immutable copies."""
        return list(self.snapshot())
