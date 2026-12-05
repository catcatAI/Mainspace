"""Pure software multi-resource budget allocator.

All capacities and demands are synthetic caller-supplied units per accounting
window. No host metrics, cgroups, block devices, network interfaces or scheduler
APIs are accessed.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from types import MappingProxyType
from typing import Mapping


class ResourceBudgetError(ValueError):
    pass


class InfeasibleResourceBudget(ResourceBudgetError):
    pass


class ResourceDimension(str, Enum):
    CPU_TIME = "cpu_time"
    MEMORY_CAPACITY = "memory_capacity"
    MEMORY_BANDWIDTH = "memory_bandwidth"
    STORAGE_BANDWIDTH = "storage_bandwidth"
    STORAGE_IOPS = "storage_iops"
    STORAGE_QUEUE_SLOTS = "storage_queue_slots"
    NETWORK_BANDWIDTH = "network_bandwidth"


class ResourceOwner(str, Enum):
    OS_CRITICAL = "os_critical"
    PRESENTATION_CONTROL = "presentation_control"
    APP_INTERACTIVE = "app_interactive"
    APP_BACKGROUND = "app_background"


_OWNER_ORDER = {
    ResourceOwner.OS_CRITICAL: 0,
    ResourceOwner.PRESENTATION_CONTROL: 1,
    ResourceOwner.APP_INTERACTIVE: 2,
    ResourceOwner.APP_BACKGROUND: 3,
}


def _quantity(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ResourceBudgetError(f"{name} must be a non-negative integer")


@dataclass(frozen=True)
class ResourceCapacity:
    dimension: ResourceDimension
    domain_id: str
    units_per_window: int

    def __post_init__(self) -> None:
        if not isinstance(self.dimension, ResourceDimension):
            raise ResourceBudgetError("dimension must be ResourceDimension")
        if not isinstance(self.domain_id, str) or not self.domain_id.strip():
            raise ResourceBudgetError("domain_id is required")
        if isinstance(self.units_per_window, bool) or not isinstance(self.units_per_window, int) or self.units_per_window <= 0:
            raise ResourceBudgetError("capacity must be a positive integer")


@dataclass(frozen=True)
class ResourceDemand:
    owner: ResourceOwner
    consumer_id: str
    dimension: ResourceDimension
    domain_id: str
    minimum: int
    desired: int

    def __post_init__(self) -> None:
        if not isinstance(self.owner, ResourceOwner):
            raise ResourceBudgetError("owner must be ResourceOwner")
        if not isinstance(self.dimension, ResourceDimension):
            raise ResourceBudgetError("dimension must be ResourceDimension")
        if not isinstance(self.consumer_id, str) or not self.consumer_id.strip():
            raise ResourceBudgetError("consumer_id is required")
        if not isinstance(self.domain_id, str) or not self.domain_id.strip():
            raise ResourceBudgetError("domain_id is required")
        _quantity("minimum", self.minimum)
        _quantity("desired", self.desired)
        if self.minimum > self.desired:
            raise ResourceBudgetError("minimum cannot exceed desired")


@dataclass(frozen=True)
class ResourceAllocation:
    owner: ResourceOwner
    consumer_id: str
    dimension: ResourceDimension
    domain_id: str
    minimum: int
    allocated: int
    desired: int
    throttled: bool


@dataclass(frozen=True)
class ResourceBudgetPlan:
    allocations: tuple[ResourceAllocation, ...]
    capacities: Mapping[tuple[ResourceDimension, str], int]

    def __post_init__(self) -> None:
        object.__setattr__(self, "capacities", MappingProxyType(dict(self.capacities)))

    def allocation_for(self, consumer_id: str, dimension: ResourceDimension,
                       domain_id: str) -> ResourceAllocation:
        for allocation in self.allocations:
            if (allocation.consumer_id == consumer_id
                    and allocation.dimension is dimension
                    and allocation.domain_id == domain_id):
                return allocation
        raise KeyError((consumer_id, dimension, domain_id))

    def used(self, dimension: ResourceDimension, domain_id: str) -> int:
        return sum(a.allocated for a in self.allocations
                   if a.dimension is dimension and a.domain_id == domain_id)


class ResourceBudgetArbiter:
    """Allocate shared resource domains by priority, minima first, then demand."""

    def allocate(self, capacities: tuple[ResourceCapacity, ...],
                 demands: tuple[ResourceDemand, ...]) -> ResourceBudgetPlan:
        if not isinstance(capacities, tuple) or not isinstance(demands, tuple):
            raise ResourceBudgetError("capacities and demands must be tuples")
        capacity_map: dict[tuple[ResourceDimension, str], int] = {}
        for capacity in capacities:
            if not isinstance(capacity, ResourceCapacity):
                raise ResourceBudgetError("invalid capacity entry")
            key = (capacity.dimension, capacity.domain_id)
            if key in capacity_map:
                raise ResourceBudgetError("duplicate resource capacity domain")
            capacity_map[key] = capacity.units_per_window

        seen: set[tuple[str, ResourceDimension, str]] = set()
        grouped: dict[tuple[ResourceDimension, str], list[ResourceDemand]] = {}
        for demand in demands:
            if not isinstance(demand, ResourceDemand):
                raise ResourceBudgetError("invalid demand entry")
            key = (demand.dimension, demand.domain_id)
            if key not in capacity_map:
                raise ResourceBudgetError("demand references unknown capacity domain")
            identity = (demand.consumer_id, demand.dimension, demand.domain_id)
            if identity in seen:
                raise ResourceBudgetError("duplicate consumer demand for resource domain")
            seen.add(identity)
            grouped.setdefault(key, []).append(demand)

        results: list[ResourceAllocation] = []
        for key, entries in grouped.items():
            remaining = capacity_map[key]
            ordered = sorted(entries, key=lambda d: (_OWNER_ORDER[d.owner], d.consumer_id))
            minimum_total = sum(d.minimum for d in ordered)
            if minimum_total > remaining:
                raise InfeasibleResourceBudget(
                    f"minimum reservations exceed capacity for {key[0].value}:{key[1]}"
                )
            assigned: dict[str, int] = {}
            # Reserve all declared minimums before distributing any surplus.
            for demand in ordered:
                assigned[demand.consumer_id] = demand.minimum
                remaining -= demand.minimum
            # Priority classes receive surplus in order. Within one class,
            # iteratively water-fill remaining demand so one consumer cannot win
            # merely because its identifier sorts first.
            for owner in ResourceOwner:
                peers = [d for d in ordered if d.owner is owner]
                active = [d for d in peers
                          if assigned[d.consumer_id] < d.desired]
                while remaining > 0 and active:
                    share = max(1, (remaining + len(active) - 1) // len(active))
                    progressed = 0
                    for demand in active:
                        extra = min(demand.desired - assigned[demand.consumer_id],
                                    share, remaining)
                        assigned[demand.consumer_id] += extra
                        remaining -= extra
                        progressed += extra
                        if remaining == 0:
                            break
                    if progressed == 0:
                        break
                    active = [d for d in active
                              if assigned[d.consumer_id] < d.desired]
            for demand in ordered:
                amount = assigned[demand.consumer_id]
                results.append(ResourceAllocation(
                    owner=demand.owner, consumer_id=demand.consumer_id,
                    dimension=demand.dimension, domain_id=demand.domain_id,
                    minimum=demand.minimum, allocated=amount,
                    desired=demand.desired, throttled=amount < demand.desired,
                ))

        results.sort(key=lambda a: (a.dimension.value, a.domain_id,
                                   _OWNER_ORDER[a.owner], a.consumer_id))
        return ResourceBudgetPlan(tuple(results), capacity_map)


__all__ = [
    "ResourceBudgetError", "InfeasibleResourceBudget", "ResourceDimension",
    "ResourceOwner", "ResourceCapacity", "ResourceDemand",
    "ResourceAllocation", "ResourceBudgetPlan", "ResourceBudgetArbiter",
]
