"""Stable public facade for Mainspace's Graph-native runtime package.

The implementation is decomposed into focused modules behind this import
boundary. Keep public exports, in-repository compatibility names and
qualified public class paths stable.
"""
from __future__ import annotations

from . import application_graph as _application_graph_implementation
from . import model as _model_implementation
from . import plan as _plan_implementation
from . import resolver as _resolver_implementation
from . import runtime as _runtime_implementation
from .application_graph import ApplicationGraph
from .model import (
    DEFAULT_MAX_ARTIFACT_BYTES,
    RESOLUTION_RELATIONS,
    CapabilityError,
    DependencyCycleError,
    DeferredDependency,
    GraphEdge,
    GraphError,
    GraphMetadataProvider,
    GraphNode,
    GraphRootLease,
    GraphSnapshot,
    MissingNodeError,
    NodeKind,
    Relation,
    VersionConflictError,
)
from .plan import ExecutionPlan
from .runtime import GraphRuntime, NodeHandle

# Keep implementation globals available for get_type_hints(), legacy
# introspection and internal attributes after public classes are rebound to
# this compatibility module's historical qualified name.
_implementation_modules = (
    _model_implementation,
    _plan_implementation,
    _resolver_implementation,
    _application_graph_implementation,
    _runtime_implementation,
)
for _source_module in _implementation_modules:
    for _source_name, _source_value in vars(_source_module).items():
        if not (_source_name.startswith("__") and _source_name.endswith("__")):
            globals().setdefault(_source_name, _source_value)

# This ordered list is the stable public import contract. Do not derive it
# from implementation-module internals or a compatibility aggregator.
__all__ = [
    "NodeKind",
    "Relation",
    "GraphError",
    "MissingNodeError",
    "DependencyCycleError",
    "VersionConflictError",
    "CapabilityError",
    "GraphNode",
    "GraphEdge",
    "GraphSnapshot",
    "ApplicationGraph",
    "DeferredDependency",
    "ExecutionPlan",
    "NodeHandle",
    "GraphRuntime",
    "GraphRootLease",
    "GraphMetadataProvider",
    "DEFAULT_MAX_ARTIFACT_BYTES",
]

for _name in __all__:
    _value = globals()[_name]
    # Preserve the historical qualified names used by introspection and
    # pickle while implementation classes live in submodules.
    if isinstance(_value, type) and _value.__module__.startswith(__name__ + "."):
        _value.__module__ = __name__


def __getattr__(name: str):
    """Retain legacy implementation attributes through focused modules."""
    for _source in _implementation_modules:
        try:
            return getattr(_source, name)
        except AttributeError:
            pass
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()).union(*(set(dir(_source)) for _source in _implementation_modules)))
