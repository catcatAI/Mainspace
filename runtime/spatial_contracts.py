"""Neutral immutable identity and projection values shared by spatial owners.

This module defines data contracts only. It imports no WindowManager, Graph,
Policy, Input, Display or Presentation implementation.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math


SPATIAL_CONTRACT_VERSION = "spatial/1"


class SpatialContractError(ValueError):
    """Invalid shared spatial identity, geometry or owner projection value."""


def _required(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise SpatialContractError(f"{name} must be a non-empty string")
    if len(value.encode("utf-8")) > 256:
        raise SpatialContractError(f"{name} exceeds the 256-byte model limit")


def _positive_generation(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise SpatialContractError(f"{name} must be a positive integer")


@dataclass(frozen=True, slots=True)
class AppDefinitionRef:
    owner_id: str
    application_id: str
    application_version: str
    catalog_hash: str

    def __post_init__(self) -> None:
        for name, value in (("App definition owner", self.owner_id), ("application id", self.application_id),
                            ("application version", self.application_version), ("catalog hash", self.catalog_hash)):
            _required(value, name)


@dataclass(frozen=True, slots=True)
class AppInstanceRef:
    owner_id: str
    instance_id: str
    generation: int
    application_id: str
    application_version: str

    def __post_init__(self) -> None:
        for name, value in (("App runtime owner", self.owner_id), ("App instance id", self.instance_id),
                            ("application id", self.application_id), ("application version", self.application_version)):
            _required(value, name)
        _positive_generation(self.generation, "App instance generation")


class AppRuntimeState(str, Enum):
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    SUSPENDED = "suspended"
    FAILED = "failed"
    STOPPED = "stopped"


@dataclass(frozen=True, slots=True)
class WindowRef:
    owner_id: str
    window_id: str
    generation: int

    def __post_init__(self) -> None:
        _required(self.owner_id, "window owner")
        _required(self.window_id, "window id")
        _positive_generation(self.generation, "window generation")


class WindowLifecycle(str, Enum):
    PREPARING = "preparing"
    READY = "ready"
    CLOSING = "closing"
    CLOSED = "closed"
    FAILED = "failed"


class WindowVisibility(str, Enum):
    VISIBLE = "visible"
    HIDDEN = "hidden"
    MINIMIZED = "minimized"


@dataclass(frozen=True, slots=True)
class WorkspaceRef:
    owner_id: str
    workspace_id: str
    generation: int

    def __post_init__(self) -> None:
        _required(self.owner_id, "workspace owner")
        _required(self.workspace_id, "workspace id")
        _positive_generation(self.generation, "workspace generation")


@dataclass(frozen=True, slots=True)
class DisplayMappingRef:
    owner_id: str
    display_id: str
    generation: int

    def __post_init__(self) -> None:
        _required(self.owner_id, "display mapping owner")
        _required(self.display_id, "display id")
        _positive_generation(self.generation, "display mapping generation")


@dataclass(frozen=True, slots=True)
class LogicalRect:
    space_id: str
    x: float
    y: float
    width: float
    height: float
    mapping: DisplayMappingRef

    def __post_init__(self) -> None:
        _required(self.space_id, "logical coordinate space")
        values = (self.x, self.y, self.width, self.height)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
            raise SpatialContractError("logical geometry values must be finite numbers")
        if self.width <= 0 or self.height <= 0:
            raise SpatialContractError("logical width and height must be positive")
        if any(abs(value) > 1_000_000_000 for value in values):
            raise SpatialContractError("logical geometry exceeds the bounded model coordinate range")


@dataclass(frozen=True, slots=True)
class FocusRequest:
    target: WindowRef
    reason: str
    source_revision: int


class FocusOutcomeKind(str, Enum):
    GRANTED = "granted"
    DENIED = "denied"
    DEFERRED = "deferred"
    PREEMPTED = "preempted"
    STALE = "stale"


@dataclass(frozen=True, slots=True)
class FocusOutcome:
    policy_owner: str
    focus_generation: int
    target: WindowRef
    source_revision: int
    outcome: FocusOutcomeKind
    reason: str

    def __post_init__(self) -> None:
        _required(self.policy_owner, "focus policy owner")
        _positive_generation(self.focus_generation, "focus policy generation")
        _positive_generation(self.source_revision, "focus source revision")
        _required(self.reason, "focus outcome reason")
        if not isinstance(self.outcome, FocusOutcomeKind):
            raise SpatialContractError("invalid focus outcome")


@dataclass(frozen=True, slots=True)
class WorkspaceSelectionRequest:
    target: WorkspaceRef
    reason: str


class PresentationOutcomeKind(str, Enum):
    PENDING = "pending"
    COMPOSED = "composed"
    UNAVAILABLE = "unavailable"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class PresentationOutcome:
    presentation_owner: str
    target: WindowRef
    source_revision: int
    outcome: PresentationOutcomeKind
    reason: str

    def __post_init__(self) -> None:
        _required(self.presentation_owner, "presentation owner")
        _positive_generation(self.source_revision, "presentation source revision")
        _required(self.reason, "presentation outcome reason")
        if not isinstance(self.outcome, PresentationOutcomeKind):
            raise SpatialContractError("invalid Presentation outcome kind")


class WindowProjectionOutcome(str, Enum):
    ACCEPTED = "accepted"
    UNAVAILABLE = "unavailable"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class WindowProjection:
    """Immutable WindowManager-to-Shell projection; not a compositor command."""
    shell_owner: str
    window_owner: str
    window_owner_generation: int
    target: WindowRef
    source_revision: int
    app_instance: AppInstanceRef
    workspace: WorkspaceRef
    geometry: LogicalRect
    lifecycle: WindowLifecycle
    visibility: WindowVisibility
    app_runtime_state: AppRuntimeState
    composition_eligible: bool

    def __post_init__(self) -> None:
        for name, value in (("Shell owner", self.shell_owner), ("WindowManager owner", self.window_owner)):
            if not isinstance(value, str) or not value.strip():
                raise SpatialContractError(f"{name} must be a non-empty string")
        if isinstance(self.window_owner_generation, bool) or not isinstance(self.window_owner_generation, int) or self.window_owner_generation < 1:
            raise SpatialContractError("WindowManager owner generation must be positive")
        if isinstance(self.source_revision, bool) or not isinstance(self.source_revision, int) or self.source_revision < 1:
            raise SpatialContractError("WindowProjection source revision must be positive")
        if not isinstance(self.target, WindowRef):
            raise SpatialContractError("WindowProjection target must be a WindowRef")
        if not isinstance(self.app_instance, AppInstanceRef):
            raise SpatialContractError("WindowProjection App identity must be an AppInstanceRef")
        if not isinstance(self.workspace, WorkspaceRef):
            raise SpatialContractError("WindowProjection workspace must be a WorkspaceRef")
        if not isinstance(self.geometry, LogicalRect):
            raise SpatialContractError("WindowProjection geometry must be a LogicalRect")
        if not isinstance(self.lifecycle, WindowLifecycle):
            raise SpatialContractError("WindowProjection lifecycle must be typed")
        if not isinstance(self.visibility, WindowVisibility):
            raise SpatialContractError("WindowProjection visibility must be typed")
        if not isinstance(self.app_runtime_state, AppRuntimeState):
            raise SpatialContractError("WindowProjection App runtime state must be typed")
        if not isinstance(self.composition_eligible, bool):
            raise SpatialContractError("composition_eligible must be boolean")


@dataclass(frozen=True, slots=True)
class WindowProjectionAck:
    shell_owner: str
    target: WindowRef
    source_revision: int
    outcome: WindowProjectionOutcome
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.shell_owner, str) or not self.shell_owner.strip():
            raise SpatialContractError("Shell acknowledgement owner must be non-empty")
        if not isinstance(self.target, WindowRef):
            raise SpatialContractError("Shell acknowledgement target must be a WindowRef")
        if isinstance(self.source_revision, bool) or not isinstance(self.source_revision, int) or self.source_revision < 1:
            raise SpatialContractError("Shell acknowledgement revision must be positive")
        if not isinstance(self.outcome, WindowProjectionOutcome):
            raise SpatialContractError("Shell acknowledgement outcome must be typed")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise SpatialContractError("Shell acknowledgement reason must be non-empty")


__all__ = [
    "AppDefinitionRef", "AppInstanceRef", "AppRuntimeState", "DisplayMappingRef",
    "FocusOutcome", "FocusOutcomeKind", "FocusRequest", "LogicalRect",
    "PresentationOutcome", "PresentationOutcomeKind", "SPATIAL_CONTRACT_VERSION",
    "SpatialContractError", "WindowLifecycle", "WindowProjection",
    "WindowProjectionAck", "WindowProjectionOutcome", "WindowRef", "WindowVisibility",
    "WorkspaceRef", "WorkspaceSelectionRequest",
]
