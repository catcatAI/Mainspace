"""Session manager (vol 12 §1): boot/user/kiosk sessions.

Software-level: tracks session type, per-session resource limits, job tree root.
No cgroup mount or OS integration.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum


class SessionType(str, Enum):
    BOOT = "boot"
    USER = "user"
    KIOSK = "kiosk"


@dataclass
class Session:
    session_id: str
    session_type: SessionType = SessionType.USER
    created_ts: float = field(default_factory=time.time)
    job_root: str | None = None  # root job id for this session
    memory_quota_bytes: int = 0   # 0 = unlimited
    cpu_weight: int = 100
    active: bool = True
    display_instance: str | None = None  # display broker instance id

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "session_type": self.session_type.value,
            "created_ts": self.created_ts,
            "job_root": self.job_root,
            "memory_quota_bytes": self.memory_quota_bytes,
            "cpu_weight": self.cpu_weight,
            "active": self.active,
            "display_instance": self.display_instance,
        }


class SessionManager:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._order: list[str] = []

    def open(self, session_id: str, session_type: str | SessionType = SessionType.USER,
             *, memory_quota_bytes: int = 0, cpu_weight: int = 100,
             job_root: str | None = None, display_instance: str | None = None) -> Session:
        if isinstance(session_type, str):
            session_type = SessionType(session_type)
        if session_id in self._sessions:
            return self._sessions[session_id]
        s = Session(
            session_id=session_id,
            session_type=session_type,
            memory_quota_bytes=memory_quota_bytes,
            cpu_weight=cpu_weight,
            job_root=job_root,
            display_instance=display_instance,
        )
        self._sessions[session_id] = s
        self._order.append(session_id)
        return s

    def close(self, session_id: str) -> bool:
        s = self._sessions.get(session_id)
        if s is None:
            return False
        s.active = False
        return True

    def remove(self, session_id: str) -> bool:
        if session_id not in self._sessions:
            return False
        del self._sessions[session_id]
        if session_id in self._order:
            self._order.remove(session_id)
        return True

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def list(self, active_only: bool = False) -> list[Session]:
        out = []
        for sid in self._order:
            s = self._sessions.get(sid)
            if s is None:
                continue
            if active_only and not s.active:
                continue
            out.append(s)
        return out

    def list_ids(self, active_only: bool = False) -> list[str]:
        return [s.session_id for s in self.list(active_only=active_only)]

    def active_count(self) -> int:
        return sum(1 for s in self._sessions.values() if s.active)

    def by_type(self, session_type: str | SessionType) -> list[Session]:
        if isinstance(session_type, str):
            session_type = SessionType(session_type)
        return [s for s in self._sessions.values() if s.session_type == session_type]

    def stats(self) -> dict[str, Any]:
        return {
            "total": len(self._sessions),
            "active": self.active_count(),
            "by_type": {
                t.value: len(self.by_type(t)) for t in SessionType
            },
        }

    def to_dict(self) -> dict[str, Any]:
        return {sid: s.to_dict() for sid, s in self._sessions.items()}


def smoke_session() -> dict[str, Any]:
    sm = SessionManager()
    b = sm.open("boot", SessionType.BOOT)
    u = sm.open("user1", SessionType.USER, memory_quota_bytes=1024 * 1024 * 1024)
    k = sm.open("kiosk1", SessionType.KIOSK)
    sm.close("kiosk1")
    return {
        "ok": True,
        "boot": b.to_dict(),
        "user": u.to_dict(),
        "kiosk_closed": not sm.get("kiosk1").active,
        "stats": sm.stats(),
        "list_ids": sm.list_ids(),
    }


__all__ = ["Session", "SessionManager", "SessionType", "smoke_session"]