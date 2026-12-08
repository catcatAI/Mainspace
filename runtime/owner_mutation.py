"""Neutral bounded synchronization infrastructure for cross-owner mutations."""
from __future__ import annotations
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
import math
from threading import Condition, get_ident
from time import monotonic
from typing import ContextManager, Hashable, Iterator, Protocol


class OwnerMutationError(RuntimeError):
    """Invalid Gate operation or state transition."""


class OwnerMutationBusy(OwnerMutationError):
    """Ordinary work was rejected before owner mutation."""


class OwnerMutationState(str, Enum):
    OPEN = "OPEN"
    DRAINING = "DRAINING"
    CLOSED = "CLOSED"


@dataclass(frozen=True, slots=True)
class OwnerMutationConfig:
    acquisition_timeout_seconds: float
    hold_deadline_seconds: float
    max_waiters: int
    mandatory_intent_capacity: int = 33

    @property
    def ordinary_timeout_seconds(self) -> float:
        return self.acquisition_timeout_seconds

    @property
    def ordinary_waiter_capacity(self) -> int:
        return self.max_waiters

    def __post_init__(self) -> None:
        for name in ("acquisition_timeout_seconds", "hold_deadline_seconds"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise OwnerMutationError(f"{name} must be finite and positive")
        for name in ("max_waiters", "mandatory_intent_capacity"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise OwnerMutationError(f"{name} must be a positive integer")


@dataclass(slots=True)
class _Ticket:
    owner: int
    lane: str
    intent: Hashable | None = None
    started: float = 0.0


class OwnerMutationGate:
    """Non-reentrant FIFO ordinary lane plus priority mandatory lane.

    Duplicate mandatory intent keys coalesce while outstanding. Only the
    first caller receives True and executes the transition; duplicates wait
    for completion and receive False.
    """
    def __init__(self, config: OwnerMutationConfig):
        if not isinstance(config, OwnerMutationConfig):
            raise OwnerMutationError("config must be OwnerMutationConfig")
        self.config = config
        self._condition = Condition()
        self._state = OwnerMutationState.OPEN
        self._holder: _Ticket | None = None
        self._ordinary: deque[_Ticket] = deque()
        self._mandatory: deque[_Ticket] = deque()
        self._mandatory_intents: dict[Hashable, _Ticket] = {}
        # Both counters are guarded by _condition; these are lifecycle invariants.
        self._mandatory_admissions = 0
        self._mandatory_contexts = 0

    @property
    def state(self) -> OwnerMutationState:
        with self._condition:
            return self._state

    @property
    def is_closed(self) -> bool:
        with self._condition:
            return self._state is OwnerMutationState.CLOSED

    @property
    def is_held(self) -> bool:
        with self._condition:
            return self._holder is not None

    @property
    def mandatory_outstanding(self) -> int:
        with self._condition:
            return len(self._mandatory_intents)

    def begin_draining(self) -> None:
        with self._condition:
            if self._state is OwnerMutationState.CLOSED:
                raise OwnerMutationError("closed gate cannot enter draining")
            self._state = OwnerMutationState.DRAINING
            self._condition.notify_all()

    def _check_reentrant(self, ident: int) -> None:
        if self._holder is not None and self._holder.owner == ident:
            raise OwnerMutationError("OwnerMutationGate is non-reentrant")

    def acquire(self) -> None:
        ident = get_ident()
        deadline = monotonic() + self.config.ordinary_timeout_seconds
        ticket = _Ticket(ident, "ordinary")
        with self._condition:
            if self._state is not OwnerMutationState.OPEN:
                raise OwnerMutationBusy("ordinary work is not admitted")
            self._check_reentrant(ident)
            if len(self._ordinary) >= self.config.ordinary_waiter_capacity:
                raise OwnerMutationBusy("ordinary waiter capacity exhausted")
            self._ordinary.append(ticket)
            try:
                while True:
                    if self._state is not OwnerMutationState.OPEN:
                        raise OwnerMutationBusy("ordinary work admission is draining")
                    if self._holder is None and not self._mandatory and self._ordinary[0] is ticket:
                        self._ordinary.popleft()
                        ticket.started = monotonic()
                        self._holder = ticket
                        return
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise OwnerMutationBusy("ordinary acquisition timed out")
                    self._condition.wait(remaining)
            except BaseException:
                try:
                    self._ordinary.remove(ticket)
                except ValueError:
                    pass
                self._condition.notify_all()
                raise

    def acquire_mandatory(self, intent: Hashable) -> bool:
        try:
            hash(intent)
        except Exception as exc:
            raise OwnerMutationError("mandatory intent must be hashable") from exc
        ident = get_ident()
        with self._condition:
            if self._state is OwnerMutationState.CLOSED:
                raise OwnerMutationBusy("closed gate rejects mandatory work")
            self._mandatory_admissions += 1
            try:
                self._check_reentrant(ident)
                existing = self._mandatory_intents.get(intent)
                if existing is not None:
                    while self._mandatory_intents.get(intent) is existing:
                        self._condition.wait()
                    return False
                while len(self._mandatory_intents) >= self.config.mandatory_intent_capacity:
                    if self._state is OwnerMutationState.CLOSED:
                        raise OwnerMutationBusy("closed gate rejects mandatory work")
                    self._condition.wait()
                    existing = self._mandatory_intents.get(intent)
                    if existing is not None:
                        while self._mandatory_intents.get(intent) is existing:
                            self._condition.wait()
                        return False
                if self._state is OwnerMutationState.CLOSED:
                    raise OwnerMutationBusy("closed gate rejects mandatory work")
                ticket = _Ticket(ident, "mandatory", intent)
                try:
                    self._mandatory_intents[intent] = ticket
                    self._mandatory.append(ticket)
                    while True:
                        if self._state is OwnerMutationState.CLOSED:
                            raise OwnerMutationBusy("closed gate rejects mandatory work")
                        if self._holder is None and self._mandatory[0] is ticket:
                            self._mandatory.popleft()
                            ticket.started = monotonic()
                            self._holder = ticket
                            return True
                        self._condition.wait()
                except BaseException:
                    try:
                        self._mandatory.remove(ticket)
                    except ValueError:
                        pass
                    if self._mandatory_intents.get(intent) is ticket:
                        del self._mandatory_intents[intent]
                    self._condition.notify_all()
                    raise
            finally:
                self._mandatory_admissions -= 1
                self._condition.notify_all()

    def release(self) -> None:
        with self._condition:
            ticket = self._holder
            if ticket is None or ticket.owner != get_ident():
                raise OwnerMutationError("release must be performed by the owning thread")
            self._holder = None
            if ticket.lane == "mandatory" and self._mandatory_intents.get(ticket.intent) is ticket:
                del self._mandatory_intents[ticket.intent]
            self._condition.notify_all()

    def deadline_exceeded(self) -> bool:
        with self._condition:
            if self._holder is None or self._holder.owner != get_ident():
                raise OwnerMutationError("deadline check requires current Gate ownership")
            return monotonic() - self._holder.started > self.config.hold_deadline_seconds

    def close(self) -> None:
        with self._condition:
            if self._state is OwnerMutationState.OPEN:
                raise OwnerMutationError("Gate must enter DRAINING before CLOSED")
            if (self._holder is not None or self._ordinary or self._mandatory
                    or self._mandatory_intents or self._mandatory_admissions
                    or self._mandatory_contexts):
                raise OwnerMutationError(
                    "Gate can close only after holders, waiters, intents and mandatory scopes quiesce"
                )
            self._state = OwnerMutationState.CLOSED
            self._condition.notify_all()

    @contextmanager
    def hold(self) -> Iterator["OwnerMutationGate"]:
        self.acquire()
        try:
            yield self
        finally:
            self.release()

    @contextmanager
    def mandatory(self, intent: Hashable) -> Iterator[bool]:
        with self._condition:
            if self._state is OwnerMutationState.CLOSED:
                raise OwnerMutationBusy("closed gate rejects mandatory work")
            self._mandatory_contexts += 1
        execute = False
        acquired = False
        try:
            execute = self.acquire_mandatory(intent)
            acquired = execute
            yield execute
        finally:
            try:
                if acquired:
                    self.release()
            finally:
                with self._condition:
                    self._mandatory_contexts -= 1
                    self._condition.notify_all()


class OwnerMutationGateProtocol(Protocol):
    """Neutral caller-facing surface consumed by lifecycle/frame authorities."""

    def hold(self) -> ContextManager["OwnerMutationGateProtocol"]: ...
    def mandatory(self, intent: Hashable) -> ContextManager[bool]: ...
    def deadline_exceeded(self) -> bool: ...




def owner_mutation_serialized(method):
    from functools import wraps
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        gate = getattr(self, "_owner_mutation_gate", None)
        if gate is None:
            gate = getattr(self, "_freshness_gate", None)
        if gate is None:
            return method(self, *args, **kwargs)
        with gate.hold():
            return method(self, *args, **kwargs)
    return wrapped


__all__ = ["OwnerMutationError", "OwnerMutationBusy", "OwnerMutationState",
           "OwnerMutationConfig", "OwnerMutationGate", "OwnerMutationGateProtocol",
           "owner_mutation_serialized"]
