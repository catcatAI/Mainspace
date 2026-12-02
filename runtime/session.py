"""Minimal session manager (boot/user)."""

from __future__ import annotations


class SessionManager:
    def __init__(self) -> None:
        self.sessions: list[str] = []

    def open(self, session_id: str) -> None:
        if session_id not in self.sessions:
            self.sessions.append(session_id)

    def close(self, session_id: str) -> None:
        if session_id in self.sessions:
            self.sessions.remove(session_id)

    def list(self) -> list[str]:
        return list(self.sessions)
