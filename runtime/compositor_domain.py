"""Non-canonical wiring validator for the single-window compositor slice."""
from __future__ import annotations
from dataclasses import dataclass
from runtime.composition_freshness import CompositionFreshnessGate


class CompositorDomainError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class CompositorDomain:
    gate: CompositionFreshnessGate
    window_manager: object
    shell_composition: object
    display_mapping: object
    presentation: object

    def __post_init__(self) -> None:
        if not isinstance(self.gate, CompositionFreshnessGate) or self.gate.is_closed:
            raise CompositorDomainError("an open CompositionFreshnessGate is required")
        owners = (self.window_manager, self.shell_composition,
                  self.display_mapping, self.presentation)
        if any(owner is None for owner in owners):
            raise CompositorDomainError("all four compositor owners are required")
        if len({id(owner) for owner in owners}) != 4:
            raise CompositorDomainError("compositor owner instances must be distinct")
        for owner in owners:
            if getattr(owner, "_freshness_gate", None) is not self.gate:
                raise CompositorDomainError("all owners must be injected with the exact same freshness gate")


__all__ = ["CompositorDomain", "CompositorDomainError"]
