"""Read-only decision-log query service used by the ResMgr compatibility facade.

The service owns no lock and performs no writes. Callers that require a
consistent in-process view must hold their existing owner lock while invoking it.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable

from runtime.diag import read_decisions


class DecisionQueryService:
    def __init__(self, decisions_path: Path | None, *,
                 reader: Callable[..., list[dict[str, Any]]] | None = None) -> None:
        self.decisions_path = decisions_path
        self._reader = reader or read_decisions

    def _read(self, **filters: Any) -> list[dict[str, Any]]:
        # Preserve the legacy reader's behavior for a missing path argument.
        return self._reader(self.decisions_path, **filters)

    def why(self, *, range_seconds: float = 86400.0, now: float | None = None,
            actor: str | None = None, rule: str | None = None,
            limit: int = 200) -> dict[str, Any]:
        now = now if now is not None else time.time()
        since = now - range_seconds
        records = self._read(since=since, actor=actor, rule=rule)
        records = records[-limit:]
        by_actor: dict[str, int] = {}
        by_rule: dict[str, int] = {}
        reversible = 0
        for record in records:
            actor_name = record.get("actor", "?")
            rule_name = record.get("rule", "?")
            by_actor[actor_name] = by_actor.get(actor_name, 0) + 1
            by_rule[rule_name] = by_rule.get(rule_name, 0) + 1
            if record.get("reversible"):
                reversible += 1
        return {
            "ok": True,
            "range_seconds": range_seconds,
            "since": since,
            "now": now,
            "count": len(records),
            "reversible_count": reversible,
            "by_actor": by_actor,
            "by_rule": by_rule,
            "records": records,
        }

    def explain_decision(self, record_id: str) -> dict[str, Any]:
        for record in self._read():
            if record.get("record_id") == record_id:
                return {"ok": True, "record": record}
        return {"ok": False, "reason": "unknown record"}
