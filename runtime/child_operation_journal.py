"""Immutable in-process child-operation evidence; not a durable journal."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from runtime.operation_reconciliation import ChildOperationObservation, ObservationState


@dataclass(frozen=True)
class ChildLifecycleEvent:
    sequence: int
    operation_id: str
    domain: str
    action: str
    amount: int
    from_state: str
    to_state: str
    related_operation_id: Optional[str] = None


class ChildOperationJournal:
    """Append-only evidence retained independently of current child objects."""
    def __init__(self, domain: str) -> None:
        if not isinstance(domain, str) or not domain or len(domain) > 128:
            raise ValueError("domain must be a non-empty bounded string")
        self.domain = domain
        self._events: list[ChildLifecycleEvent] = []
        self._latest: dict[str, ChildOperationObservation] = {}
        self._by_id: dict[str, ChildLifecycleEvent] = {}

    def append(self, operation_id: str, action: str, amount: int, *,
               from_state: str, to_state: str,
               related_operation_id: Optional[str] = None) -> ChildLifecycleEvent:
        if (not isinstance(operation_id, str) or not operation_id or len(operation_id) > 256
                or not isinstance(action, str) or not action or len(action) > 128
                or isinstance(amount, bool) or not isinstance(amount, int)
                or not isinstance(from_state, str) or len(from_state) > 128
                or not isinstance(to_state, str) or len(to_state) > 128
                or (related_operation_id is not None and
                    (not isinstance(related_operation_id, str) or len(related_operation_id) > 256))):
            raise ValueError("invalid or overlong child operation evidence")
        prior = self._by_id.get(operation_id)
        identity = (self.domain, action, amount, related_operation_id)
        if prior is not None:
            prior_identity = (prior.domain, prior.action, prior.amount, prior.related_operation_id)
            if (prior_identity != identity
                    or prior.from_state != from_state or prior.to_state != to_state):
                raise ValueError("child operation ID reused with different payload")
            return prior
        event = ChildLifecycleEvent(len(self._events) + 1, operation_id,
                                    self.domain, action, amount, from_state,
                                    to_state, related_operation_id)
        self._events.append(event)
        self._by_id[operation_id] = event
        state = ObservationState.COMPENSATED if to_state == "compensated" else ObservationState.APPLIED
        self._latest[operation_id] = ChildOperationObservation(
            operation_id, self.domain, action, amount, state, related_operation_id)
        return event

    def events(self) -> tuple[ChildLifecycleEvent, ...]:
        return tuple(self._events)

    def observations(self) -> tuple[ChildOperationObservation, ...]:
        return tuple(self._latest[key] for key in sorted(self._latest))
