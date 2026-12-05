"""Compatibility facade for the Graph-native ApplicationRegistry."""
from __future__ import annotations

import runtime.graph.registry as _registry_implementation
from runtime.graph.registry import (
    ApplicationRegistry,
    ApplicationRegistryError,
    _serialize_snapshot,
)

# Preserve historical qualified paths for introspection/pickle consumers.
ApplicationRegistry.__module__ = __name__
ApplicationRegistryError.__module__ = __name__

__all__ = ["ApplicationRegistry", "ApplicationRegistryError"]


def __getattr__(name: str):
    """Retain legacy private implementation attributes during migration."""
    try:
        return getattr(_registry_implementation, name)
    except AttributeError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None


def __dir__() -> list[str]:
    return sorted(set(globals()).union(set(dir(_registry_implementation))))
