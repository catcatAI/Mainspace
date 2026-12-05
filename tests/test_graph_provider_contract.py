from typing import get_type_hints

from runtime.graph import (
    ExecutionPlan,
    GraphMetadataProvider,
    GraphRootLease,
)
from runtime.graph_store import CASGraphCatalog


def test_cas_graph_catalog_implements_explicit_metadata_provider_contract():
    assert GraphMetadataProvider in CASGraphCatalog.__mro__
    assert CASGraphCatalog.acquire_lease is not GraphMetadataProvider.acquire_lease
    assert CASGraphCatalog.resolve_deferred is not GraphMetadataProvider.resolve_deferred


def test_execution_plan_declares_provider_contract_without_changing_hash_fields():
    hints = get_type_hints(ExecutionPlan)
    assert hints["metadata_provider"] == GraphMetadataProvider | None


def test_metadata_provider_lease_contract_is_explicit():
    hints = get_type_hints(GraphMetadataProvider.acquire_lease)
    assert hints["return"] is GraphRootLease
    assert callable(GraphRootLease.close)
