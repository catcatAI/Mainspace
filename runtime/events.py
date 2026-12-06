"""Event face — vol 5 §6 / vol 14 §5.

The only proactive user-facing interface: notifications appear only when needed
(conflict, auto-handled, red-light action, system limited). Stable IDs,
24-hour dedup, acknowledge, and a "view reason" link to decision records.
Not a second control panel.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from runtime.resmgr_evidence import (
    AppendReceipt, AppendStatus, DecisionRecord, EventRecord,
    JsonlDecisionSink, JsonlEventStore,
)


class EventType(str, Enum):
    NEEDS_DECISION = "needs_decision"
    AUTO_HANDLED = "auto_handled"
    NEEDS_ACTION = "needs_action"
    SYSTEM_LIMITED = "system_limited"


DEDUP_WINDOW_SECONDS = 24 * 3600.0


@dataclass
class Event:
    event_id: str
    event_type: EventType
    title: str
    detail: str
    dedup_key: str
    created_at: float
    acknowledged: bool = False
    acknowledged_at: Optional[float] = None
    decision_refs: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


class EventManager:
    def __init__(self, *, decisions_path: Any = None,
                 events_path: Any = None,
                 now_fn: Optional[Any] = None,
                 decision_sink: Any = None, event_store: Any = None,
                 max_events: int = 2048) -> None:
        self.decisions_path = decisions_path
        self.events_path = events_path
        self.now_fn = now_fn or (lambda: time.time())
        if isinstance(max_events, bool) or not isinstance(max_events, int) or max_events < 1:
            raise ValueError("max_events must be a positive integer")
        self.max_events = max_events
        self.decision_sink = decision_sink or JsonlDecisionSink(decisions_path)
        self.event_store = event_store or JsonlEventStore(events_path)
        self.last_event_append = AppendReceipt(AppendStatus.NOT_CONFIGURED)
        self.last_decision_append = AppendReceipt(AppendStatus.NOT_CONFIGURED)
        self.events: dict[str, Event] = {}
        self._order: list[str] = []
        # dedup index: dedup_key -> event_id
        self._dedup: dict[str, str] = {}

    def _prune_dedup(self, now: float) -> None:
        # remove dedup entries older than window
        stale = []
        for key, eid in self._dedup.items():
            ev = self.events.get(eid)
            if ev is None or (now - ev.created_at) > DEDUP_WINDOW_SECONDS:
                stale.append(key)
        for key in stale:
            del self._dedup[key]

    def emit(self, *, event_type: EventType | str, title: str, detail: str = "",
             dedup_key: Optional[str] = None, decision_refs: Optional[list[str]] = None,
             extra: Optional[dict[str, Any]] = None, now: Optional[float] = None) -> dict[str, Any]:
        now = now if now is not None else self.now_fn()
        et = event_type if isinstance(event_type, EventType) else EventType(event_type)
        dk = dedup_key if dedup_key is not None else f"{et.value}:{title}"
        self._prune_dedup(now)
        # dedup within 24h
        if dk in self._dedup:
            existing_id = self._dedup[dk]
            ev = self.events.get(existing_id)
            if ev is not None and (now - ev.created_at) <= DEDUP_WINDOW_SECONDS:
                return {"ok": True, "event_id": existing_id, "deduped": True,
                        "created_at": ev.created_at}
        if len(self.events) >= self.max_events:
            return {"ok": False, "reason": "event evidence capacity reached; prune acknowledged events",
                    "event_id": None, "deduped": False, "persistence": "rejected"}
        eid = f"evt-{uuid.uuid4().hex[:8]}"
        ev = Event(event_id=eid, event_type=et, title=title, detail=detail,
                   dedup_key=dk, created_at=now,
                   decision_refs=list(decision_refs or []),
                   extra=dict(extra or {}))
        self.events[eid] = ev
        self._order.append(eid)
        self._dedup[dk] = eid
        try:
            self.last_event_append = self.event_store.append(EventRecord(
                event_id=eid, event_type=et.value, title=title, detail=detail,
                dedup_key=dk, created_at=now, decision_refs=tuple(ev.decision_refs),
            ))
        except Exception as exc:  # in-memory event publication remains observable
            self.last_event_append = AppendReceipt(
                AppendStatus.FAILED, eid, f"{type(exc).__name__}: {exc}")
        self._record("event.emit", trigger="emit", inputs={
            "event_id": eid, "type": et.value, "title": title, "dedup_key": dk,
        }, from_state="none", to_state="emitted", result="emitted", reversible=True)
        return {"ok": True, "event_id": eid, "deduped": False, "created_at": now,
                "persistence": self.last_event_append.status.value,
                "persistence_error": self.last_event_append.error,
                "decision_persistence": self.last_decision_append.status.value,
                "decision_persistence_error": self.last_decision_append.error}

    def acknowledge(self, event_id: str, now: Optional[float] = None) -> dict[str, Any]:
        ev = self.events.get(event_id)
        if ev is None:
            return {"ok": False, "reason": "unknown event"}
        if ev.acknowledged:
            return {"ok": True, "event_id": event_id, "already": True}
        now = now if now is not None else self.now_fn()
        ev.acknowledged = True
        ev.acknowledged_at = now
        self._record("event.ack", trigger="acknowledge", inputs={
            "event_id": event_id, "type": ev.event_type.value,
        }, from_state="emitted", to_state="acknowledged", result="ok", reversible=True)
        return {"ok": True, "event_id": event_id, "acknowledged_at": now,
                "decision_persistence": self.last_decision_append.status.value,
                "decision_persistence_error": self.last_decision_append.error}

    def list_events(self, *, acknowledged: Optional[bool] = None,
                    event_type: Optional[str] = None) -> list[dict[str, Any]]:
        out = []
        for eid in self._order:
            ev = self.events[eid]
            if acknowledged is not None and ev.acknowledged != acknowledged:
                continue
            if event_type is not None and ev.event_type.value != event_type:
                continue
            out.append({
                "event_id": ev.event_id,
                "type": ev.event_type.value,
                "title": ev.title,
                "detail": ev.detail,
                "created_at": ev.created_at,
                "acknowledged": ev.acknowledged,
                "acknowledged_at": ev.acknowledged_at,
                "decision_refs": list(ev.decision_refs),
                "extra": dict(ev.extra),
            })
        return out

    def get(self, event_id: str) -> Optional[Event]:
        return self.events.get(event_id)

    def active_count(self) -> int:
        return sum(1 for ev in self.events.values() if not ev.acknowledged)

    def prune_acknowledged(self, older_than: float) -> list[str]:
        removed = []
        now = self.now_fn()
        for eid in list(self._order):
            ev = self.events[eid]
            if ev.acknowledged and ev.acknowledged_at is not None \
                    and ev.acknowledged_at < older_than:
                del self.events[eid]
                self._order.remove(eid)
                removed.append(eid)
        return removed

    def _record(self, rule: str, *, trigger: str, inputs: dict[str, Any],
                from_state: str, to_state: str, result: str, reversible: bool) -> None:
        try:
            self.last_decision_append = self.decision_sink.append(DecisionRecord(
                actor="events", rule=rule, trigger=trigger,
                from_state=from_state, to_state=to_state, inputs=inputs,
                result=result, reversible=reversible, policy_id="PO_RESOURCE",
            ))
        except Exception as exc:  # diagnostic append failure is explicitly observable
            self.last_decision_append = AppendReceipt(
                AppendStatus.FAILED, error=f"{type(exc).__name__}: {exc}")
