"""Backward-compatible names for the neutral OwnerMutationGate."""
from runtime.owner_mutation import (
    OwnerMutationError as CompositionFreshnessError,
    OwnerMutationBusy as CompositionFreshnessBusy,
    OwnerMutationConfig as CompositionFreshnessConfig,
    OwnerMutationGate as CompositionFreshnessGate,
    owner_mutation_serialized as freshness_serialized,
)
__all__ = ["CompositionFreshnessError", "CompositionFreshnessBusy",
           "CompositionFreshnessConfig", "CompositionFreshnessGate", "freshness_serialized"]
