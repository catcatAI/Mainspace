"""Compatibility facade for the Graph-native CAS catalog implementation.

The implementation lives in :mod:`runtime.graph.catalog`; this legacy module
continues to own the historical import and qualified class paths.
"""
from __future__ import annotations

import runtime.graph.catalog as _catalog_implementation
from runtime.graph.catalog import (
    CASGraphCatalog,
    _canonical_bytes,
    _edge_to_dict,
    _node_from_dict,
    _node_to_dict,
    _shard_key,
    _valid_node_id,
    _validate_catalog_root,
    _validate_shard,
)

# Preserve the historical class path for introspection and pickle consumers.
CASGraphCatalog.__module__ = __name__

__all__ = ["CASGraphCatalog"]


def __getattr__(name: str):
    """Keep legacy implementation attributes available during migration."""
    try:
        return getattr(_catalog_implementation, name)
    except AttributeError as exc:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from exc


def __dir__() -> list[str]:
    return sorted(set(globals()).union(set(dir(_catalog_implementation))))
