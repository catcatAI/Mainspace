"""Pure Graph identity, immutable value and provider contract types."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Protocol

from runtime.graph_codec import canonical_json as _canonical


class NodeKind(str, Enum):
    APPLICATION = "application"
    EXECUTABLE = "executable"
    LIBRARY = "library"
    RUNTIME = "runtime"
    DATA = "data"
    CONFIG = "config"
    RESOURCE = "resource"
    CAPABILITY = "capability"
    SERVICE = "service"
    PRESENTATION_APP = "presentation_app"
    WINDOW = "window"
    WORKSPACE = "workspace"
    SCENE = "scene"
    WIDGET = "widget"
    SEMANTIC_NODE = "semantic_node"
    THEME = "theme"
    DESIGN_TOKEN = "design_token"
    ART_ASSET = "art_asset"
    FONT = "font"
    MATERIAL = "material"
    MODEL_ASSET = "model_asset"
    ANIMATION = "animation"
    TIMELINE = "timeline"
    AUDIO_ASSET = "audio_asset"
    AUDIO_SCENE = "audio_scene"
    AUDIO_POLICY = "audio_policy"
    INPUT_PROFILE = "input_profile"
    GESTURE_MAP = "gesture_map"
    RENDERER = "renderer"
    AUDIO_BACKEND = "audio_backend"
    ACCESSIBILITY_PROFILE = "accessibility_profile"

class Relation(str, Enum):
    REQUIRES = "requires"
    USES = "uses"
    CALLS = "calls"
    LOADS = "loads"
    PROVIDES = "provides"
    OWNS = "owns"
    GRANTS = "grants"
    VERSION_OF = "version_of"
    CONTAINS = "contains"
    RENDERS = "renders"
    STYLES = "styles"
    REFERENCES = "references"
    ANIMATES = "animates"
    EMITS = "emits"
    SPATIALIZES = "spatializes"
    RECEIVES_INPUT = "receives_input"
    EXPOSES_SEMANTICS = "exposes_semantics"
    SUBSTITUTES_FOR = "substitutes_for"
    LOCALIZED_AS = "localized_as"
    REQUIRES_CAPABILITY = "requires_capability"
    USES_BACKEND = "uses_backend"
    AUTHORED_BY = "authored_by"
    LICENSED_UNDER = "licensed_under"

DEFAULT_MAX_ARTIFACT_BYTES = 64 * 1024 * 1024

RESOLUTION_RELATIONS = frozenset({
    Relation.REQUIRES, Relation.USES, Relation.CALLS, Relation.LOADS,
})

class GraphError(ValueError):
    """Invalid or unresolvable application graph."""

class MissingNodeError(GraphError):
    pass

class DependencyCycleError(GraphError):
    pass

class VersionConflictError(GraphError):
    pass

class CapabilityError(PermissionError):
    pass

@dataclass(frozen=True, slots=True)
class GraphNode:
    node_id: str
    kind: NodeKind
    name: str
    version: str
    content_hash: str
    abi: str = "mainspace/1"
    trust: str = "untrusted"
    metadata: tuple[tuple[str, str], ...] = ()

    @classmethod
    def create(
        cls, kind: NodeKind | str, name: str, version: str, *,
        content_hash: str | None = None, abi: str = "mainspace/1",
        trust: str = "untrusted", metadata: Mapping[str, Any] | None = None,
    ) -> "GraphNode":
        kind = NodeKind(kind)
        if not name or not version:
            raise GraphError("node name and version must be non-empty")
        meta = tuple(sorted((str(k), str(v)) for k, v in (metadata or {}).items()))
        # Without an artifact payload, this is a deterministic descriptor digest,
        # not proof of the implementation bytes. Production callers must supply
        # the CAS/blob digest and verify it before binding executable code.
        digest = content_hash or hashlib.sha256(
            _canonical({"kind": kind.value, "name": name, "version": version,
                        "abi": abi, "metadata": meta}).encode()
        ).hexdigest()
        if not isinstance(digest, str) or len(digest) != 64 or any(
            c not in "0123456789abcdef" for c in digest
        ):
            raise GraphError("content_hash must be a lowercase SHA-256 hex digest")
        identity = hashlib.sha256(
            _canonical([kind.value, name, version, digest, abi, trust]).encode()
        ).hexdigest()
        return cls(f"node:{identity}", kind, name, version, digest, abi, trust, meta)

    def meta(self, key: str, default: str | None = None) -> str | None:
        return dict(self.metadata).get(key, default)

@dataclass(frozen=True, slots=True)
class GraphEdge:
    source: str
    target: str
    relation: Relation
    constraint: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "relation", Relation(self.relation))
        if self.source == self.target and self.relation in RESOLUTION_RELATIONS:
            raise DependencyCycleError("self-dependency is not allowed")

@dataclass(frozen=True, slots=True)
class GraphSnapshot:
    """Shared immutable registry revision retained by all plans using it."""
    revision: int
    snapshot_hash: str
    nodes: Mapping[str, GraphNode] = field(repr=False, compare=False)
    edges: tuple[GraphEdge, ...] = field(repr=False, compare=False)
    outgoing: Mapping[str, tuple[GraphEdge, ...]] = field(repr=False, compare=False)

@dataclass(frozen=True, slots=True)
class DeferredDependency:
    edge: GraphEdge
    ancestry: tuple[str, ...]

class GraphRootLease(Protocol):
    """Process-lifetime retention handle for an immutable graph root."""

    def close(self) -> None:
        """Release the root lease; repeated close calls should be harmless."""

class GraphMetadataProvider(Protocol):
    """Storage-independent contract used by GraphRuntime for lazy expansion.

    Implementations must keep the metadata addressed by an ExecutionPlan
    immutable for the lifetime of an acquired lease. This is a software
    lifecycle contract, not a process or kernel isolation boundary.
    """

    def acquire_lease(self) -> GraphRootLease:
        """Retain the plan's immutable metadata root for a runtime lifetime."""

    def resolve_deferred(
        self, node_id: str, dependencies: tuple[DeferredDependency, ...]
    ) -> list["ExecutionPlan"]:
        """Resolve the declared deferred dependency paths."""

__all__ = [
    "NodeKind", "Relation", "GraphError", "MissingNodeError",
    "DependencyCycleError", "VersionConflictError", "CapabilityError",
    "GraphNode", "GraphEdge", "GraphSnapshot", "DeferredDependency",
    "GraphRootLease", "GraphMetadataProvider", "DEFAULT_MAX_ARTIFACT_BYTES",
]
