"""Decision records and events (I12: every automatic decision leaves a record)."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any


def _append(path: Path, obj: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    rid = obj.setdefault("record_id", str(uuid.uuid4()))
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    return rid


def decision_record(path: Path, *, actor: str, rule: str, trigger: str,
                    from_state: str, to_state: str, inputs: dict[str, Any],
                    result: str, reversible: bool, policy_id: str = "",
                    decision: str = "recorded") -> str:
    obj = {
        "ts": time.time(),
        "record_id": None,
        "kind": "decision",
        "actor": actor,
        "rule": rule,
        "trigger": trigger,
        "from": from_state,
        "to": to_state,
        "policy_id": policy_id,
        "decision": decision,
        "inputs": inputs,
        "result": result,
        "reversible": reversible,
    }
    return _append(path, obj)


def read_decisions(path: Path, *, since: float | None = None,
                    until: float | None = None, actor: str | None = None,
                    rule: str | None = None) -> list[dict[str, Any]]:
    """Read decision records from append-only log, optionally filtered."""
    if not path.exists():
        return []
    out: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("kind") != "decision":
                continue
            ts = obj.get("ts", 0)
            if since is not None and ts < since:
                continue
            if until is not None and ts > until:
                continue
            if actor is not None and obj.get("actor") != actor:
                continue
            if rule is not None and obj.get("rule") != rule:
                continue
            out.append(obj)
    return out


def event(path: Path, *, event_id: str, summary: str, severity: str = "info",
          details: dict[str, Any] | None = None) -> str:
    obj = {
        "ts": time.time(),
        "record_id": None,
        "kind": "event",
        "event_id": event_id,
        "summary": summary,
        "severity": severity,
        "details": details or {},
    }
    return _append(path, obj)
