"""Append-only journal + checkpoint for authoritative runtime state."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


def append(journal_path: Path, entry: dict[str, Any]) -> None:
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    e = dict(entry)
    e.setdefault("ts", time.time())
    with journal_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")


def read_all(journal_path: Path) -> list[dict[str, Any]]:
    """Read every valid entry. A torn line from a crash is skipped, not fatal."""
    if not journal_path.exists():
        return []
    out: list[dict[str, Any]] = []
    with journal_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                # Append-only writes can leave one partial line after a power cut.
                continue
            if isinstance(entry, dict):
                out.append(entry)
    return out


def write_checkpoint(checkpoint_path: Path, state: dict[str, Any]) -> None:
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = checkpoint_path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
        f.write("\n")
    tmp.replace(checkpoint_path)


def _quarantine_corrupt(path: Path) -> Path:
    """Keep the damaged file as evidence; never delete it silently."""
    stamp = int(time.time())
    for attempt in range(1000):
        target = path.with_name(f"{path.name}.corrupt-{stamp}-{attempt}")
        if not target.exists():
            path.replace(target)
            return target
    return path


def read_checkpoint(checkpoint_path: Path) -> dict[str, Any] | None:
    """Read the checkpoint. A damaged file is set aside and treated as absent."""
    if not checkpoint_path.exists():
        return None
    try:
        with checkpoint_path.open("r", encoding="utf-8") as f:
            state = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError):
        state = None
    if not isinstance(state, dict):
        _quarantine_corrupt(checkpoint_path)
        return None
    return state


def replay(root_state: dict[str, Any] | None, entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Replay journal entries onto a base state. Minimal deterministic reducer."""
    state = dict(root_state or {})
    state.setdefault("sessions", [])
    state.setdefault("jobs", [])
    state.setdefault("last_seq", 0)
    for e in entries:
        seq = e.get("seq", state["last_seq"] + 1)
        state["last_seq"] = max(state["last_seq"], seq)
        kind = e.get("kind")
        if kind == "session_open":
            if e.get("session_id") not in state["sessions"]:
                state["sessions"].append(e["session_id"])
        elif kind == "session_close":
            sid = e.get("session_id")
            if sid in state["sessions"]:
                state["sessions"].remove(sid)
        elif kind == "job_start":
            if e.get("job_id") not in state["jobs"]:
                state["jobs"].append(e["job_id"])
        elif kind == "job_end":
            jid = e.get("job_id")
            if jid in state["jobs"]:
                state["jobs"].remove(jid)
        # unknown kinds are recorded but do not mutate (conservative)
    return state
