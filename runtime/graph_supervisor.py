"""Compatibility facade for the in-process Graph application supervisor."""
from __future__ import annotations

import runtime.graph.application_supervisor as _implementation
from runtime.graph.application_supervisor import (
    GraphApplicationSupervisor,
    InstanceNotFoundError,
    InstanceState,
    InstanceUnavailableError,
    SupervisorError,
)

# Preserve the established module path for public and private class objects.
for _name, _value in vars(_implementation).items():
    if isinstance(_value, type) and _value.__module__ == _implementation.__name__:
        _value.__module__ = __name__

__all__ = [
    "InstanceState", "SupervisorError", "InstanceNotFoundError",
    "InstanceUnavailableError", "GraphApplicationSupervisor",
]


def __getattr__(name: str):
    try:
        return getattr(_implementation, name)
    except AttributeError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None


def __dir__() -> list[str]:
    return sorted(set(globals()).union(set(dir(_implementation))))
