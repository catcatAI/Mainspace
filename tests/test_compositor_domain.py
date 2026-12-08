import pytest
from runtime.composition_freshness import CompositionFreshnessConfig, CompositionFreshnessGate
from runtime.compositor_domain import CompositorDomain, CompositorDomainError

class Owner:
    def __init__(self, gate):
        self._freshness_gate = gate

def test_domain_requires_exact_shared_gate_and_distinct_owners():
    gate = CompositionFreshnessGate(CompositionFreshnessConfig(0.1, 1.0, 4))
    owners = [Owner(gate) for _ in range(4)]
    domain = CompositorDomain(gate, *owners)
    assert domain.gate is gate
    owners[2]._freshness_gate = CompositionFreshnessGate(CompositionFreshnessConfig(0.1, 1.0, 4))
    with pytest.raises(CompositorDomainError):
        CompositorDomain(gate, *owners)

def test_domain_rejects_duplicate_owner_instance():
    gate = CompositionFreshnessGate(CompositionFreshnessConfig(0.1, 1.0, 4))
    owner = Owner(gate)
    with pytest.raises(CompositorDomainError):
        CompositorDomain(gate, owner, owner, Owner(gate), Owner(gate))
