"""Deterministic, model-free DSDC container simulation for L3-C.

This is an experimental harness, not a production memory service. It uses the
existing trigger contracts for DCCC admission and never mutates canonical
memory. Token accounting is delegated to an injected tokenizer so experiments
cannot silently substitute character counts for model tokens.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable, Mapping

from .trigger_contracts import (
    AdmissionDecision, Decision, MemoryRequest, RequestStatus,
    apply_decision, admit,
)


@dataclass(frozen=True)
class MemoryItem:
    key: str
    value: str
    category: str
    version: int = 1
    valid: bool = True

    def __post_init__(self) -> None:
        if not all(isinstance(x, str) and x for x in (self.key, self.value, self.category)):
            raise ValueError("memory item key/value/category must be non-empty strings")
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version < 0:
            raise ValueError("memory item version must be a non-negative integer")


@dataclass(frozen=True)
class ReadResult:
    arm: str
    items: tuple[MemoryItem, ...]
    admitted: bool
    decision: str
    token_count: int
    reason: str | None = None
    token_budget: int = 0


class MemoryContainer:
    """Read-only deterministic container with stable insertion order."""

    def __init__(self, items: Iterable[MemoryItem] = ()) -> None:
        self._items = tuple(items)

    def read(self, *, keys: Iterable[str] | None = None) -> tuple[MemoryItem, ...]:
        wanted = None if keys is None else frozenset(keys)
        return tuple(item for item in self._items if wanted is None or item.key in wanted)

    def snapshot(self) -> tuple[MemoryItem, ...]:
        return self._items


class SimulatedIMC(MemoryContainer):
    """Small state-like container."""


class SimulatedEMC(MemoryContainer):
    """Document/KV-like episodic container."""


class SimulatedSingleContainer(MemoryContainer):
    """B arm: same logical records flattened into one container."""


def _bounded(
    items: Iterable[MemoryItem], *, token_budget: int,
    token_counter: Callable[[str], int],
) -> tuple[tuple[MemoryItem, ...], int]:
    if isinstance(token_budget, bool) or not isinstance(token_budget, int) or token_budget < 0:
        raise ValueError("token_budget must be a non-negative integer")
    chosen: list[MemoryItem] = []
    used = 0
    for item in items:
        serialized = f"{item.key}\n{item.value}\n{item.category}"
        cost = token_counter(serialized)
        if isinstance(cost, bool) or not isinstance(cost, int) or cost < 0:
            raise ValueError("token_counter must return a non-negative integer")
        if used + cost <= token_budget:
            chosen.append(item)
            used += cost
    return tuple(chosen), used


def run_arm(
    arm: str, *, imc: SimulatedIMC, emc: SimulatedEMC,
    request: MemoryRequest, current_state_version: int,
    token_budget: int, token_counter: Callable[[str], int],
    keys: Iterable[str] | None = None,
    memory_available: bool = True,
    admission_budget_items: int = 16,
    decided_at: str = "2026-12-14T00:00:00+00:00",
) -> ReadResult:
    """Run one read-only arm under a shared tokenizer and memory budget.

    A: no memory. B: flattened IMC+EMC. C: direct dual-container reads.
    D: same dual-container contents, gated by the existing DCCC contract.
    """
    if arm not in {"A", "B", "C", "D"}:
        raise ValueError("arm must be A, B, C, or D")
    if arm == "A":
        return ReadResult(arm, (), False, "no_memory", 0, "memory disabled", token_budget)

    if arm == "B":
        source: tuple[MemoryItem, ...] = (
            SimulatedSingleContainer((*imc.snapshot(), *emc.snapshot())).read(keys=keys)
        )[:request.budget_items]
        selected, used = _bounded(source, token_budget=token_budget, token_counter=token_counter)
        return ReadResult(arm, selected, True, "direct_read", used, token_budget=token_budget)

    source = (*imc.read(keys=keys), *emc.read(keys=keys))
    if arm == "C":
        selected, used = _bounded(source[:request.budget_items], token_budget=token_budget, token_counter=token_counter)
        return ReadResult(arm, selected, True, "direct_read", used, token_budget=token_budget)

    decision: AdmissionDecision = admit(
        request, current_state_version=current_state_version,
        memory_available=memory_available, budget_items=admission_budget_items,
        decided_at=decided_at,
    )
    status = apply_decision(request, decision, RequestStatus.PROPOSED)
    if decision.decision is not Decision.ALLOW or status is not RequestStatus.ALLOWED:
        return ReadResult(arm, (), False, decision.decision.value, 0, decision.reason, token_budget)
    selected, used = _bounded(source[:decision.budget_items], token_budget=token_budget, token_counter=token_counter)
    return ReadResult(arm, selected, True, decision.decision.value, used, token_budget=token_budget)


def assert_equal_information_budget(
    results: Mapping[str, ReadResult], token_budget: int
) -> None:
    """Verify equal configured ceilings, not equal realized token consumption."""
    active = [result for result in results.values() if result.arm != "A"]
    if any(result.token_budget != token_budget for result in active):
        raise AssertionError("comparison arms were not given the same token ceiling")
    if any(result.token_count > token_budget for result in active):
        raise AssertionError("an arm exceeded the shared token ceiling")
