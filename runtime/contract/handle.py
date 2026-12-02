"""Handle 生命週期（卷四 §2.2、卷十 §5）。

handle = (generation:u32 << 32) | index:u32
rights 不在 handle 裡，在表項裡。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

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


class HandleTable:
    """Per-process handle table."""

    def __init__(self) -> None:
        self._entries: dict[int, HandleEntry] = {}
        self._next_index: int = 1
        self._freelist: list[int] = []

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

    def lookup(self, handle: int) -> HandleEntry | None:
        gen, idx = HandleEntry.decode(handle)
        entry = self._entries.get(idx)
        if entry is None:
            return None
        if entry.generation != gen:
            return None
        return entry

    def close(self, handle: int) -> tuple[bool, MsError | None]:
        """自願釋放。"""
        entry = self.lookup(handle)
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

    def revoke(self, handle: int) -> tuple[bool, MsError | None]:
        """強制回收。"""
        entry = self.lookup(handle)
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

    def acquire(self, handle: int) -> tuple[HandleEntry | None, MsError | None]:
        """呼叫進入：檢查狀態，遞增 refcount。"""
        entry = self.lookup(handle)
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
            # grace：已進入的呼叫允許完成，但新呼叫拒絕
            # 這裡簡化：CLOSING 拒絕新 acquire
            return None, MsError.MS_E_STALE_HANDLE
        entry.refcount += 1
        return entry, None

    def release(self, handle: int) -> None:
        entry = self.lookup(handle)
        if entry is None:
            return
        if entry.refcount > 0:
            entry.refcount -= 1
        if entry.refcount == 0 and entry.state in (HandleState.CLOSING, HandleState.REVOKING):
            entry.state = HandleState.FREED
            if entry.index not in self._freelist:
                self._freelist.append(entry.index)

    def check_rights(self, handle: int, required: int) -> bool:
        entry = self.lookup(handle)
        if entry is None:
            return False
        return (entry.rights & required) == required

    def all_entries(self) -> list[HandleEntry]:
        return list(self._entries.values())
