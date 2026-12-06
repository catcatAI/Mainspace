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


class FocusTargetKind(str, Enum):
    WINDOW = "window"
    SHELL_SURFACE = "shell_surface"


@dataclass(frozen=True, slots=True)
class FocusTargetRef:
    """Owner-scoped keyboard focus target; not a permission or visibility claim."""
    owner_id: str
    target_id: str
    generation: int
    kind: FocusTargetKind

    def __post_init__(self) -> None:
        _required(self.owner_id, "focus target owner")
        _required(self.target_id, "focus target ID")
        _positive_generation(self.generation, "focus target generation")
        if not isinstance(self.kind, FocusTargetKind):
            raise SpatialContractError("focus target kind must be typed")

    @classmethod
    def from_window_ref(cls, target: WindowRef) -> "FocusTargetRef":
        if not isinstance(target, WindowRef):
            raise SpatialContractError("Window focus adapter requires a WindowRef")
        return cls(target.owner_id, target.window_id, target.generation, FocusTargetKind.WINDOW)

    def to_window_ref(self) -> WindowRef:
        if self.kind != FocusTargetKind.WINDOW:
            raise SpatialContractError("only WINDOW FocusTargetRef can convert to WindowRef")
        return WindowRef(self.owner_id, self.target_id, self.generation)


class FocusScopeKind(str, Enum):
    ROOT = "root"
    APP_MODAL = "app_modal"
    OS_MODAL = "os_modal"
    OS_CRITICAL = "os_critical"


@dataclass(frozen=True, slots=True)
class FocusScopeSnapshot:
    """Immutable OS Shell focus-scope input; FocusPolicy does not own this state."""
    owner_id: str
    owner_generation: int
    revision: int
    scope_id: str
    scope_generation: int
    kind: FocusScopeKind
    blocks_background: bool
    shell_targets: tuple[FocusTargetRef, ...]
    allowed_targets: tuple[FocusTargetRef, ...]
    preempt_target: FocusTargetRef | None
    safe_anchor: FocusTargetRef

    def __post_init__(self) -> None:
        _required(self.owner_id, "focus scope owner")
        _positive_generation(self.owner_generation, "focus scope owner generation")
        _required(self.scope_id, "focus scope ID")
        _positive_generation(self.scope_generation, "focus scope generation")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 0:
            raise SpatialContractError("focus scope revision must be a non-negative integer")
        if not isinstance(self.kind, FocusScopeKind):
            raise SpatialContractError("focus scope kind must be typed")
        if not isinstance(self.blocks_background, bool):
            raise SpatialContractError("blocks_background must be boolean")
        for name, items in (("shell_targets", self.shell_targets),
                            ("allowed_targets", self.allowed_targets)):
            if not isinstance(items, tuple) or any(not isinstance(item, FocusTargetRef) for item in items):
                raise SpatialContractError(f"{name} must be an immutable tuple of FocusTargetRef")
            if len(items) != len(set(items)):
                raise SpatialContractError(f"{name} contains duplicate focus target identities")
        if any(item.kind != FocusTargetKind.SHELL_SURFACE or item.owner_id != self.owner_id
               for item in self.shell_targets):
            raise SpatialContractError("shell_targets must be owned Shell surface references")
        if not isinstance(self.safe_anchor, FocusTargetRef):
            raise SpatialContractError("safe_anchor must be a FocusTargetRef")
        if self.safe_anchor.kind != FocusTargetKind.SHELL_SURFACE or self.safe_anchor.owner_id != self.owner_id:
            raise SpatialContractError("safe_anchor must be owned by the OS Shell focus-scope owner")
        if self.safe_anchor not in self.shell_targets:
            raise SpatialContractError("safe_anchor must exist in the current Shell target snapshot")
        if any(item.kind == FocusTargetKind.SHELL_SURFACE and item not in self.shell_targets
               for item in self.allowed_targets):
            raise SpatialContractError("allowed Shell focus targets must exist in the current Shell target snapshot")
        if self.preempt_target is not None:
            if not isinstance(self.preempt_target, FocusTargetRef):
                raise SpatialContractError("preempt_target must be a FocusTargetRef or None")
            if self.preempt_target not in self.shell_targets:
                raise SpatialContractError("preempt_target must exist in the current Shell target snapshot")
        modal = self.kind in {FocusScopeKind.APP_MODAL, FocusScopeKind.OS_MODAL, FocusScopeKind.OS_CRITICAL}
        if modal != self.blocks_background:
            raise SpatialContractError("modal scope kinds must block background; ROOT must not")
        if self.blocks_background:
            if self.preempt_target is None:
                raise SpatialContractError("blocking focus scope requires an explicit Shell preemption target")
            if self.preempt_target not in self.allowed_targets:
                raise SpatialContractError("preemption target must be included in allowed_targets")
        elif self.preempt_target is not None:
            raise SpatialContractError("ROOT scope cannot declare a preemption target")


class FocusTransitionIntent(str, Enum):
    EXPLICIT = "explicit"
    RESTORE = "restore"
    AUTOMATIC = "automatic"
    OS_PREEMPT = "os_preempt"


@dataclass(frozen=True, slots=True)
class FocusTransitionRequest:
    request_id: str
    requester_owner: str
    requester_generation: int
    source_revision: int
    target: FocusTargetRef
    intent: FocusTransitionIntent
    reason: str
    idempotency_key: str
    fingerprint: str
    scope_owner: str
    scope_generation: int
    scope_revision: int

    def __post_init__(self) -> None:
        for name, value in (
            ("focus request ID", self.request_id),
            ("focus requester owner", self.requester_owner),
            ("focus request reason", self.reason),
            ("focus request idempotency key", self.idempotency_key),
            ("focus request fingerprint", self.fingerprint),
            ("focus request scope owner", self.scope_owner),
        ):
            _required(value, name)
        _positive_generation(self.requester_generation, "focus requester generation")
        if isinstance(self.source_revision, bool) or not isinstance(self.source_revision, int) or self.source_revision < 0:
            raise SpatialContractError("focus request source revision must be a non-negative integer")
        if not isinstance(self.target, FocusTargetRef):
            raise SpatialContractError("focus request target must be a FocusTargetRef")
        if not isinstance(self.intent, FocusTransitionIntent):
            raise SpatialContractError("focus request intent must be typed")
        _positive_generation(self.scope_generation, "focus request scope generation")
        if isinstance(self.scope_revision, bool) or not isinstance(self.scope_revision, int) or self.scope_revision < 0:
            raise SpatialContractError("focus request scope revision must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class FocusTransitionOutcome:
    policy_owner: str
    focus_generation: int
    request_id: str
    request_fingerprint: str
    requester_owner: str
    requester_generation: int
    target: FocusTargetRef
    source_revision: int
    scope_owner: str
    scope_generation: int
    scope_revision: int
    outcome: FocusOutcomeKind
    reason: str

    def __post_init__(self) -> None:
        for name, value in (
            ("focus policy owner", self.policy_owner),
            ("focus transition request ID", self.request_id),
            ("focus transition request fingerprint", self.request_fingerprint),
            ("focus transition requester owner", self.requester_owner),
            ("focus transition scope owner", self.scope_owner),
            ("focus transition reason", self.reason),
        ):
            _required(value, name)
        _positive_generation(self.focus_generation, "focus transition generation")
        _positive_generation(self.requester_generation, "focus transition requester generation")
        if not isinstance(self.target, FocusTargetRef):
            raise SpatialContractError("focus transition target must be a FocusTargetRef")
        if isinstance(self.source_revision, bool) or not isinstance(self.source_revision, int) or self.source_revision < 0:
            raise SpatialContractError("focus transition source revision must be non-negative")
        _positive_generation(self.scope_generation, "focus transition scope generation")
        if isinstance(self.scope_revision, bool) or not isinstance(self.scope_revision, int) or self.scope_revision < 0:
            raise SpatialContractError("focus transition scope revision must be non-negative")
        if not isinstance(self.outcome, FocusOutcomeKind):
            raise SpatialContractError("focus transition outcome must use FocusOutcomeKind")

    def to_window_outcome(self) -> FocusOutcome:
        """Compatibility projection; generic Shell targets can never become WindowRef."""
        return FocusOutcome(
            self.policy_owner, self.focus_generation, self.target.to_window_ref(),
            self.source_revision, self.outcome, self.reason,
        )


@dataclass(frozen=True, slots=True)
class FocusRestorationToken:
    """Identifier-only restoration hint; never a capability or content snapshot."""
    token_id: str
    focus_owner: str
    focus_generation: int
    previous_target: FocusTargetRef
    previous_workspace: WorkspaceRef | None
    scope_owner: str
    scope_id: str
    scope_generation: int
    source_revision: int

    def __post_init__(self) -> None:
        for name, value in (("focus restoration token ID", self.token_id),
                            ("focus restoration owner", self.focus_owner),
                            ("focus restoration scope owner", self.scope_owner),
                            ("focus restoration scope ID", self.scope_id)):
            _required(value, name)
        _positive_generation(self.focus_generation, "focus restoration generation")
        if not isinstance(self.previous_target, FocusTargetRef):
            raise SpatialContractError("restoration target must be a FocusTargetRef")
        if self.previous_workspace is not None and not isinstance(self.previous_workspace, WorkspaceRef):
            raise SpatialContractError("previous_workspace must be a WorkspaceRef or None")
        if self.previous_target.kind == FocusTargetKind.SHELL_SURFACE and self.previous_workspace is not None:
            raise SpatialContractError("Shell surface restoration target cannot carry App Workspace identity")
        _positive_generation(self.scope_generation, "focus restoration scope generation")
        if isinstance(self.source_revision, bool) or not isinstance(self.source_revision, int) or self.source_revision < 0:
            raise SpatialContractError("focus restoration source revision must be non-negative")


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


SHELL_COMPOSITION_CONTRACT_VERSION = "shell-composition/1"


class ShellCompositionOutcome(str, Enum):
    COMMITTED = "committed"
    DUPLICATE = "duplicate"
    REJECTED = "rejected"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    BACKPRESSURE = "backpressure"


@dataclass(frozen=True, slots=True)
class ShellCompositionTransactionRef:
    """Immutable identity and freshness bindings for one Shell composition transaction."""
    contract_version: str
    transaction_id: str
    transaction_sequence: int
    idempotency_key: str
    fingerprint: str
    shell_owner: str
    shell_owner_generation: int
    window_owner: str
    window_owner_generation: int
    source_revision: int
    display_mapping: DisplayMappingRef
    display_mapping_owner_generation: int
    display_mapping_revision: int
    active_workspace: WorkspaceRef | None
    surface_catalog_revision: int
    composition_policy_revision: int

    def __post_init__(self) -> None:
        if self.contract_version != SHELL_COMPOSITION_CONTRACT_VERSION:
            raise SpatialContractError("unsupported Shell composition contract version")
        for name, value in (
            ("transaction ID", self.transaction_id),
            ("idempotency key", self.idempotency_key),
            ("Shell owner", self.shell_owner),
            ("WindowManager owner", self.window_owner),
        ):
            _required(value, name)
        for name, value in (
            ("transaction sequence", self.transaction_sequence),
            ("Shell owner generation", self.shell_owner_generation),
            ("WindowManager owner generation", self.window_owner_generation),
            ("DisplayMapping owner generation", self.display_mapping_owner_generation),
            ("DisplayMapping revision", self.display_mapping_revision),
            ("surface catalog revision", self.surface_catalog_revision),
            ("composition policy revision", self.composition_policy_revision),
        ):
            _positive_generation(value, name)
        if (isinstance(self.source_revision, bool) or not isinstance(self.source_revision, int)
                or self.source_revision < 0):
            raise SpatialContractError("WindowManager source revision must be a non-negative integer")
        if not isinstance(self.fingerprint, str) or len(self.fingerprint) != 64 or any(
            char not in "0123456789abcdef" for char in self.fingerprint
        ):
            raise SpatialContractError("fingerprint must be a lowercase SHA-256 hex digest")
        if not isinstance(self.display_mapping, DisplayMappingRef):
            raise SpatialContractError("display_mapping must be a DisplayMappingRef")
        if self.active_workspace is not None and not isinstance(self.active_workspace, WorkspaceRef):
            raise SpatialContractError("active_workspace must be a WorkspaceRef or None")


@dataclass(frozen=True, slots=True)
class ShellCompositionAck:
    """Shell-owned transaction receipt; does not claim physical presentation."""
    transaction: ShellCompositionTransactionRef
    composition_revision: int
    outcome: ShellCompositionOutcome
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.transaction, ShellCompositionTransactionRef):
            raise SpatialContractError("transaction must be a ShellCompositionTransactionRef")
        if (isinstance(self.composition_revision, bool) or not isinstance(self.composition_revision, int)
                or self.composition_revision < 0):
            raise SpatialContractError("composition revision must be a non-negative integer")
        if not isinstance(self.outcome, ShellCompositionOutcome):
            raise SpatialContractError("Shell composition outcome must be typed")
        if self.outcome in {ShellCompositionOutcome.COMMITTED, ShellCompositionOutcome.DUPLICATE}:
            if self.composition_revision < 1:
                raise SpatialContractError("committed/duplicate acknowledgement requires a positive revision")
        _required(self.reason, "Shell composition acknowledgement reason")


__all__ = [
    "AppDefinitionRef", "AppInstanceRef", "AppRuntimeState", "DisplayMappingRef",
    "FocusOutcome", "FocusOutcomeKind", "FocusRequest", "FocusRestorationToken",
    "FocusScopeKind", "FocusScopeSnapshot", "FocusTargetKind", "FocusTargetRef",
    "FocusTransitionIntent", "FocusTransitionOutcome", "FocusTransitionRequest", "LogicalRect",
    "PresentationOutcome", "PresentationOutcomeKind", "SPATIAL_CONTRACT_VERSION",
    "SpatialContractError", "SHELL_COMPOSITION_CONTRACT_VERSION",
    "ShellCompositionAck", "ShellCompositionOutcome", "ShellCompositionTransactionRef",
    "WindowLifecycle", "WindowProjection",
    "WindowProjectionAck", "WindowProjectionOutcome", "WindowRef", "WindowVisibility",
    "WorkspaceRef", "WorkspaceSelectionRequest",
]


# Generic interaction geometry contracts; authority and hit-test algorithm live elsewhere.
class InteractionTargetKind(str, Enum):
    WINDOW = "window"
    SHELL_SURFACE = "shell_surface"
    COMPOSER_REGION = "composer_region"


@dataclass(frozen=True, slots=True)
class InteractionTargetRef:
    owner_id: str
    target_id: str
    generation: int
    kind: InteractionTargetKind

    def __post_init__(self) -> None:
        _required(self.owner_id, "interaction target owner")
        _required(self.target_id, "interaction target id")
        _positive_generation(self.generation, "interaction target generation")
        if not isinstance(self.kind, InteractionTargetKind):
            raise SpatialContractError("interaction target kind must be typed")


class HitTestOutcome(str, Enum):
    HIT = "hit"
    NO_TARGET = "no_target"
    DEFERRED = "deferred"
    STALE = "stale"


@dataclass(frozen=True, slots=True)
class InteractionSceneSnapshot:
    owner_id: str
    owner_generation: int
    revision: int
    policy_revision: int
    shell_transaction: ShellCompositionTransactionRef
    display_mapping: DisplayMappingRef

    def __post_init__(self) -> None:
        _required(self.owner_id, "interaction scene owner")
        _positive_generation(self.owner_generation, "interaction scene generation")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 0:
            raise SpatialContractError("interaction scene revision must be non-negative")
        _positive_generation(self.policy_revision, "interaction scene policy revision")
        if not isinstance(self.shell_transaction, ShellCompositionTransactionRef):
            raise SpatialContractError("scene requires exact Shell composition transaction")
        if self.display_mapping != self.shell_transaction.display_mapping:
            raise SpatialContractError("scene mapping must match exact Shell transaction mapping")


@dataclass(frozen=True, slots=True)
class HitTestResult:
    scene: InteractionSceneSnapshot
    outcome: HitTestOutcome
    target: InteractionTargetRef | None
    display_mapping: DisplayMappingRef
    coordinate_space: str
    x: float
    y: float
    modality: str
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.scene, InteractionSceneSnapshot):
            raise SpatialContractError("hit-test result requires exact scene snapshot")
        if not isinstance(self.outcome, HitTestOutcome):
            raise SpatialContractError("hit-test outcome must be typed")
        if self.display_mapping != self.scene.display_mapping:
            raise SpatialContractError("hit-test mapping differs from scene mapping")
        _required(self.coordinate_space, "hit-test coordinate space")
        _required(self.modality, "hit-test modality")
        _required(self.reason, "hit-test reason")
        values = (self.x, self.y)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
               or abs(v) > 1_000_000_000 for v in values):
            raise SpatialContractError("hit-test point must be finite and bounded")
        if self.outcome == HitTestOutcome.HIT:
            if not isinstance(self.target, InteractionTargetRef):
                raise SpatialContractError("HIT result requires a typed target")
        elif self.target is not None:
            raise SpatialContractError("non-HIT result cannot carry a target")
