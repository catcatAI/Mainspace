"""Placement rules (vol 6 §3.3): pure functions, no hardware.

Given an object's intent/traits/observations, decide which tier (fast/capacity)
it should be placed on, and which rule fired. FAST-space pressure is an input,
not a hardware probe.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


ONE_GIB = 1 * 1024 ** 3

TIER_FAST = "fast"
TIER_CAPACITY = "capacity"


@dataclass
class PlacementInput:
    intent: str = "DURABLE"
    size: int = 0
    is_metadata: bool = False          # journal/index/mediadata
    regenerable: bool = False
    access_30d: int = 0                # accesses in last 30 days
    sequential_ratio: float = 0.0      # 0..1
    durability: int = 1
    has_fast_redundancy: bool = False  # SSD redundancy group available
    fast_space_available: bool = True


@dataclass
class PlacementDecision:
    tier: str
    rule: str      # "R1".."R7" or "R6_full" / "fast_full"
    reason: str


def classify(p: PlacementInput) -> PlacementDecision:
    """Apply R1..R7 in order; first hit decides."""
    intent = (p.intent or "").upper()

    # R1: metadata/journal/index -> FAST (always)
    if p.is_metadata:
        return PlacementDecision(TIER_FAST, "R1", "metadata/journal/index always FAST")

    # R2: LATENCY intent -> FAST
    if intent == "LATENCY":
        return PlacementDecision(TIER_FAST, "R2", "LATENCY intent -> FAST")

    # R3: regenerable and unused 30 days -> CAPACITY (recycle candidate)
    if p.regenerable and p.access_30d == 0:
        return PlacementDecision(TIER_CAPACITY, "R3", "regenerable unused 30d -> CAPACITY")

    # R4: BULK or large sequential -> CAPACITY
    if intent == "BULK" or (p.size > ONE_GIB and p.sequential_ratio > 0.8):
        return PlacementDecision(TIER_CAPACITY, "R4", "BULK or large sequential -> CAPACITY")

    # R5: DURABLE with durability>=2 -> redundant layer; FAST if SSD redundancy
    if intent == "DURABLE" and p.durability >= 2:
        if p.has_fast_redundancy:
            return PlacementDecision(TIER_FAST, "R5", "DURABLE dur>=2 with fast redundancy -> FAST")
        return PlacementDecision(TIER_CAPACITY, "R5", "DURABLE dur>=2 -> redundant (capacity) layer")

    # R6: hot (>=3 accesses/30d) -> FAST if space, else CAPACITY
    if p.access_30d >= 3:
        if p.fast_space_available:
            return PlacementDecision(TIER_FAST, "R6", "hot data -> FAST")
        return PlacementDecision(TIER_CAPACITY, "R6_full", "hot but FAST full -> CAPACITY")

    # R7: default -> CAPACITY
    return PlacementDecision(TIER_CAPACITY, "R7", "default -> CAPACITY")


def classify_dict(d: dict[str, Any]) -> PlacementDecision:
    return classify(PlacementInput(
        intent=d.get("intent", "DURABLE"),
        size=int(d.get("size", 0)),
        is_metadata=bool(d.get("is_metadata", False)),
        regenerable=bool(d.get("regenerable", False)),
        access_30d=int(d.get("access_30d", 0)),
        sequential_ratio=float(d.get("sequential_ratio", 0.0)),
        durability=int(d.get("durability", 1)),
        has_fast_redundancy=bool(d.get("has_fast_redundancy", False)),
        fast_space_available=bool(d.get("fast_space_available", True)),
    ))
