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
