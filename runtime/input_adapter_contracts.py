"""Explicit, versioned input/2 -> InputRouter A2.1 compatibility projection.

This module defines immutable projection evidence only. It performs no routing,
provider authentication, owner callbacks, hit testing, or platform I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite

from runtime.input_contracts import (
    CoordinateSpace, DeviceRef, InputEventEnvelopeV2, InputKind, InputPhase, InputRoutingDecisionV2,
    MonotonicStamp, OwnerIdentityStamp, OwnerRevisionStamp, ProviderRef, RoutingOutcomeV2,
)
from runtime.input_router import (
    DecisionOutcome, InputRoutingDecision, InteractionTargetRef as LegacyTargetRef,
    RouteClass,
)
from runtime.spatial_contracts import (
    FocusScopeSnapshot, FocusTargetKind, HitTestOutcome, HitTestResult,
    DisplayMappingRef, InteractionTargetKind, InteractionTargetRef,
)
from runtime.shell_composition import ShellCompositionSnapshot


INPUT_ROUTER_PROJECTION_VERSION = "input-router-projection/1"
MAX_WHEEL_POINTER_SAMPLE_AGE_NS = 100_000_000


class InputProjectionError(ValueError):
    """Invalid or incoherent Input/2 to A2.1 compatibility projection."""


def _required(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip() or len(value.encode("utf-8")) > 256:
        raise InputProjectionError(f"{name} must be a non-empty string within 256 bytes")



class InputRouteSemantic(str, Enum):
    KEYBOARD_FOCUS = "keyboard_focus"
    POINTER_HIT = "pointer_hit"
    CAPTURED_POINTER = "captured_pointer"
    WHEEL_HIT = "wheel_hit"
    TOUCH_HIT = "touch_hit"


class ProjectionCancellationReason(str, Enum):
    UPSTREAM_STATE_LOSS = "upstream_state_loss"
    DEVICE_DISCONNECTED = "device_disconnected"
    DEVICE_REPLACED = "device_replaced"
    OWNER_LOST = "owner_lost"
    MAPPING_CHANGED = "mapping_changed"
    MODAL_PREEMPTION = "modal_preemption"
    OS_CRITICAL = "os_critical"
    EXPLICIT = "explicit"
    SHUTDOWN = "shutdown"


@dataclass(frozen=True, slots=True)
class ProjectionCancellation:
    """Preserves v2 cancellation meaning without inventing an input/1 reason."""
    reason: ProjectionCancellationReason

    def __post_init__(self) -> None:
        if not isinstance(self.reason, ProjectionCancellationReason):
            raise InputProjectionError("projection cancellation reason must be typed")

    def to_input1_reason(self):
        from runtime.input_contracts import CancellationReason
        if self.reason is ProjectionCancellationReason.UPSTREAM_STATE_LOSS:
            return None
        return CancellationReason(self.reason.value)


@dataclass(frozen=True, slots=True)
class SpatialPointEvidence:
    """Seat-scoped pointer position used to anchor a spatial hit test.

    POINTER/TOUCH must bind to the exact event coordinates. WHEEL may use a
    recent pointer sample from the same seat; the bounded age is explicit.
    """
    provider: ProviderRef
    device: DeviceRef
    seat_id: str
    event_id: str
    sequence: int
    stamp: MonotonicStamp
    mapping: DisplayMappingRef
    coordinate_space: str
    x: float
    y: float
    state_owner: OwnerRevisionStamp
    state_owner_instance_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.provider, ProviderRef) or self.device.provider != self.provider:
            raise InputProjectionError("spatial point provider must match its typed device")
        if not isinstance(self.device, DeviceRef):
            raise InputProjectionError("spatial point device must be DeviceRef")
        _required(self.seat_id, "spatial point seat")
        if self.device.seat_id != self.seat_id:
            raise InputProjectionError("spatial point device belongs to another seat")
        _required(self.event_id, "spatial point source event id")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 1:
            raise InputProjectionError("spatial point source sequence must be positive")
        if not isinstance(self.stamp, MonotonicStamp):
            raise InputProjectionError("spatial point timestamp must be MonotonicStamp")
        if not isinstance(self.mapping, DisplayMappingRef):
            raise InputProjectionError("spatial point requires exact DisplayMappingRef")
        if self.coordinate_space not in {CoordinateSpace.DISPLAY_LOGICAL.value, CoordinateSpace.NORMALIZED.value}:
            raise InputProjectionError("unsupported spatial point coordinate space")
        for name, value in (("x", self.x), ("y", self.y)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
                raise InputProjectionError(f"spatial point {name} must be finite")
            if abs(value) > 1_000_000_000:
                raise InputProjectionError(f"spatial point {name} exceeds bounded coordinates")
        if not isinstance(self.state_owner, OwnerRevisionStamp):
            raise InputProjectionError("spatial point requires pointer-state owner revision")
        if self.state_owner_instance_id is not None:
            _required(self.state_owner_instance_id, "spatial point state-owner instance id")


@dataclass(frozen=True, slots=True)
class InputRouterCompatibilityProjection:
    """Full input/2 evidence plus an explicit validated A2.1 projection.

    InteractionTargetRef.generation remains the target-object generation.
    target_owner.generation is the distinct owner generation projected into
    the legacy A2.1 target; target_owner.revision becomes source_revision.
    """
    envelope: InputEventEnvelopeV2
    decision: InputRoutingDecisionV2
    route: InputRouteSemantic
    shell_snapshot: ShellCompositionSnapshot
    target_owner: OwnerRevisionStamp | None
    hit_test: HitTestResult | None = None
    spatial_point: SpatialPointEvidence | None = None
    projection_version: str = INPUT_ROUTER_PROJECTION_VERSION

    def __post_init__(self) -> None:
        from runtime.spatial_contracts import DisplayMappingRef
        if self.projection_version != INPUT_ROUTER_PROJECTION_VERSION:
            raise InputProjectionError("unsupported compatibility projection version")
        if not isinstance(self.envelope, InputEventEnvelopeV2) or not isinstance(self.decision, InputRoutingDecisionV2):
            raise InputProjectionError("projection requires exact input/2 envelope and decision")
        if not isinstance(self.route, InputRouteSemantic):
            raise InputProjectionError("route semantic must be typed")
        if not isinstance(self.shell_snapshot, ShellCompositionSnapshot):
            raise InputProjectionError("projection requires the exact immutable Shell composition snapshot")

        event = self.envelope.event
        provenance = self.envelope.provenance
        if (self.decision.event_id, self.decision.event_sequence) != (event.event_id, event.sequence):
            raise InputProjectionError("decision does not bind the exact envelope event")
        if self.decision.provenance != provenance or self.decision.seat != self.envelope.seat:
            raise InputProjectionError("decision provenance/seat differs from event envelope")
        if (self.decision.provider_id, self.decision.device_id,
                self.decision.provider_generation, self.decision.device_generation) != (
                event.provider.provider_id, event.device.device_id,
                event.provider.generation, event.device.generation):
            raise InputProjectionError("decision provider/device identity differs from envelope")

        shell = self.shell_snapshot
        if (shell.latest_transaction != provenance.shell_transaction
                or shell.focus_scope.owner_id != provenance.shell_owner_id
                or shell.focus_scope.owner_generation != provenance.shell_generation):
            raise InputProjectionError("Shell snapshot is not the exact provenance transaction/scope bundle")
        scope = shell.focus_scope
        scope_stamp = provenance.focus_scope
        if (scope.owner_id, scope.owner_generation, scope.revision) != (
                scope_stamp.owner_id, scope_stamp.generation, scope_stamp.revision):
            raise InputProjectionError("inner Shell FocusScope revision differs from provenance")

        tx = shell.latest_transaction
        if tx != provenance.shell_transaction:
            raise InputProjectionError("Shell transaction mismatch")
        display = next((d for d in shell.displays if d.mapping == provenance.display_mapping), None)
        if display is None or (display.mapping_owner_generation, display.mapping_revision) != (
                provenance.display_owner_generation, provenance.display_revision):
            raise InputProjectionError("Shell display snapshot does not match exact DisplayMapping provenance")

        expected_route = {
            InputRouteSemantic.KEYBOARD_FOCUS: InputKind.KEY,
            InputRouteSemantic.POINTER_HIT: InputKind.POINTER,
            InputRouteSemantic.CAPTURED_POINTER: InputKind.POINTER,
            InputRouteSemantic.WHEEL_HIT: InputKind.WHEEL,
            InputRouteSemantic.TOUCH_HIT: InputKind.TOUCH,
        }
        if event.kind != expected_route[self.route]:
            raise InputProjectionError("route semantic is incompatible with input modality")
        if event.kind in {InputKind.GESTURE, InputKind.TEXT_COMPOSITION, InputKind.ASSISTIVE}:
            raise InputProjectionError("deferred modality cannot be projected through first-wave routes")
        if self.route is InputRouteSemantic.CAPTURED_POINTER:
            if event.stream is None or event.phase not in {InputPhase.UPDATE, InputPhase.END, InputPhase.CANCEL}:
                raise InputProjectionError("captured pointer requires exact stream and UPDATE/END/CANCEL phase")
        elif self.route is InputRouteSemantic.TOUCH_HIT and event.stream is None:
            raise InputProjectionError("basic touch route requires exact contact stream")
        elif self.route is InputRouteSemantic.POINTER_HIT and event.stream is not None and event.phase in {
                InputPhase.UPDATE, InputPhase.END, InputPhase.CANCEL}:
            raise InputProjectionError("active pointer stream must use CAPTURED_POINTER route")

        if self.decision.outcome is RoutingOutcomeV2.ACCEPTED:
            if not isinstance(self.decision.target, InteractionTargetRef):
                raise InputProjectionError("accepted decision requires generic interaction target")
            if not isinstance(self.target_owner, OwnerRevisionStamp):
                raise InputProjectionError("accepted projection requires target-owner revision stamp")
            if self.target_owner.owner_id != self.decision.target.owner_id:
                raise InputProjectionError("target-owner identity differs from the generic target owner ID")
            if self.decision.target.kind is InteractionTargetKind.WINDOW:
                expected_target_owner = provenance.window_manager
            elif self.decision.target.kind in {
                InteractionTargetKind.SHELL_SURFACE,
                InteractionTargetKind.COMPOSER_REGION,
            }:
                expected_target_owner = OwnerRevisionStamp(
                    provenance.shell_owner_id,
                    provenance.shell_generation,
                    shell.composition_revision,
                )
            else:
                raise InputProjectionError("generic target kind has no first-wave target-owner projection")
            if self.target_owner != expected_target_owner:
                raise InputProjectionError(
                    "target-owner generation/revision differs from the exact owner snapshot"
                )
            if self.route is InputRouteSemantic.KEYBOARD_FOCUS:
                focus = self._focus_target_for(self.decision.target)
                if focus not in scope.allowed_targets:
                    raise InputProjectionError("keyboard target is not allowed by exact Shell FocusScope")
                if (focus.owner_id, focus.target_id, focus.generation) != (
                        self.decision.target.owner_id, self.decision.target.target_id,
                        self.decision.target.generation):
                    raise InputProjectionError("keyboard target identity differs from FocusScope target")
                if self.decision.target.kind is InteractionTargetKind.COMPOSER_REGION:
                    raise InputProjectionError("Composer subregions are not keyboard focus targets")
                if self.hit_test is not None or self.spatial_point is not None:
                    raise InputProjectionError("keyboard focus route cannot carry spatial hit-test evidence")
            else:
                self._validate_spatial_hit()
        else:
            if self.decision.target is not None or self.target_owner is not None:
                raise InputProjectionError("non-accepted projection cannot carry target or target-owner revision")
            if self.hit_test is not None and self.hit_test.outcome is HitTestOutcome.HIT:
                raise InputProjectionError("non-accepted projection cannot retain an eligible hit target")
            if self.spatial_point is not None and self.hit_test is None:
                raise InputProjectionError("spatial point evidence without hit-test result is ambiguous")

    @staticmethod
    def _focus_target_for(target: InteractionTargetRef):
        from runtime.spatial_contracts import FocusTargetRef
        kind = {
            InteractionTargetKind.WINDOW: FocusTargetKind.WINDOW,
            InteractionTargetKind.SHELL_SURFACE: FocusTargetKind.SHELL_SURFACE,
        }.get(target.kind)
        if kind is None:
            raise InputProjectionError("interaction target kind cannot be represented as keyboard focus")
        return FocusTargetRef(target.owner_id, target.target_id, target.generation, kind)

    def _validate_spatial_hit(self) -> None:
        from runtime.input_contracts import PointerPayload, TouchPayload
        from runtime.input_contracts import CoordinateSpace
        event = self.envelope.event
        provenance = self.envelope.provenance
        hit, point = self.hit_test, self.spatial_point
        if not isinstance(hit, HitTestResult) or hit.outcome is not HitTestOutcome.HIT:
            raise InputProjectionError("accepted spatial route requires an exact HIT result")
        if not isinstance(point, SpatialPointEvidence):
            raise InputProjectionError("accepted spatial route requires typed seat pointer-position evidence")
        scene = hit.scene
        if (scene.owner_id, scene.owner_generation, scene.revision, scene.policy_revision) != (
                provenance.interaction_scene.owner_id, provenance.interaction_scene.generation,
                provenance.interaction_scene.revision, provenance.hit_test_policy_revision):
            raise InputProjectionError("hit-test scene revision differs from input/2 provenance")
        if scene.shell_transaction != provenance.shell_transaction:
            raise InputProjectionError("hit-test scene was built from another Shell transaction")
        if (hit.display_mapping != provenance.display_mapping or point.mapping != provenance.display_mapping
                or event.mapping != provenance.display_mapping):
            raise InputProjectionError("hit-test, point, event and provenance mapping must be identical")
        if (hit.coordinate_space, hit.x, hit.y) != (point.coordinate_space, point.x, point.y):
            raise InputProjectionError("hit-test point differs from exact spatial point evidence")
        if hit.modality != self.route.value.removesuffix("_hit") and hit.modality != self.route.value:
            # CAPTURED_POINTER is still a pointer modality.
            if not (self.route is InputRouteSemantic.CAPTURED_POINTER and hit.modality == "pointer"):
                raise InputProjectionError("hit-test modality differs from route semantic")
        if hit.target != self.decision.target:
            raise InputProjectionError("hit-test target differs from routing decision target")
        if hit.coordinate_space != event.coordinate_space.value:
            raise InputProjectionError("hit-test coordinate space differs from input event")
        owner_identity = provenance.seat_state_owner
        if (not isinstance(owner_identity, OwnerIdentityStamp)
                or point.seat_id != self.envelope.seat.seat_id
                or (point.state_owner.owner_id, point.state_owner.generation) !=
                   (owner_identity.owner_id, owner_identity.generation)
                or point.state_owner_instance_id != owner_identity.instance_id):
            raise InputProjectionError("spatial point is not bound to the exact seat-state owner instance")
        if event.kind is InputKind.POINTER:
            payload = event.payload
            assert isinstance(payload, PointerPayload)
            if (point.device != event.device or point.event_id != event.event_id
                    or point.sequence != event.sequence or point.stamp != event.stamp
                    or (point.x, point.y) != (payload.x, payload.y)):
                raise InputProjectionError("pointer point must match exact pointer event identity and coordinates")
        elif event.kind is InputKind.TOUCH:
            payload = event.payload
            assert isinstance(payload, TouchPayload)
            if (point.device != event.device or point.event_id != event.event_id
                    or point.sequence != event.sequence or point.stamp != event.stamp
                    or (point.x, point.y) != (payload.x, payload.y)):
                raise InputProjectionError("touch point must match exact touch event identity and coordinates")
        elif event.kind is InputKind.WHEEL:
            if (point.event_id == event.event_id
                    or point.stamp.clock_domain_id != event.stamp.clock_domain_id
                    or point.stamp.monotonic_ns >= event.stamp.monotonic_ns
                    or event.stamp.monotonic_ns - point.stamp.monotonic_ns > MAX_WHEEL_POINTER_SAMPLE_AGE_NS
                    or (point.device == event.device and point.sequence >= event.sequence)):
                raise InputProjectionError("wheel hit-test requires a recent prior seat pointer-position sample")

    def to_legacy_decision(self) -> InputRoutingDecision:
        """Build the unchanged A2.1 decision; target source_revision is never guessed."""
        route = {
            InputRouteSemantic.KEYBOARD_FOCUS: RouteClass.KEYBOARD_FOCUS,
            InputRouteSemantic.POINTER_HIT: RouteClass.POINTER_HIT,
            InputRouteSemantic.CAPTURED_POINTER: RouteClass.CAPTURED_POINTER,
            InputRouteSemantic.WHEEL_HIT: RouteClass.WHEEL_HIT,
            InputRouteSemantic.TOUCH_HIT: RouteClass.TOUCH_HIT,
        }[self.route]
        outcome = {
            RoutingOutcomeV2.ACCEPTED: DecisionOutcome.ACCEPT,
            RoutingOutcomeV2.NEUTRAL: DecisionOutcome.NEUTRAL,
            RoutingOutcomeV2.DEFERRED: DecisionOutcome.DEFER,
            RoutingOutcomeV2.STALE: DecisionOutcome.REJECT,
            RoutingOutcomeV2.REJECTED: DecisionOutcome.REJECT,
        }[self.decision.outcome]
        generic = self.decision.target
        legacy_target = None if generic is None else LegacyTargetRef(
            generic.owner_id, generic.target_id, self.target_owner.generation,
        )
        mapping = self.envelope.event.mapping
        return InputRoutingDecision(
            self.envelope.event.device, self.envelope.event.event_id,
            self.envelope.event.sequence, route, outcome, legacy_target,
            mapping, self.envelope.provenance.display_revision if mapping is not None else 0,
            self.shell_snapshot.focus_scope.scope_id,
            self.shell_snapshot.focus_scope.scope_generation,
            self.target_owner.revision if self.target_owner is not None else 0,
            self.decision.reason,
        )


__all__ = [
    "INPUT_ROUTER_PROJECTION_VERSION", "MAX_WHEEL_POINTER_SAMPLE_AGE_NS",
    "InputProjectionError", "InputRouteSemantic", "ProjectionCancellationReason",
    "ProjectionCancellation", "SpatialPointEvidence", "InputRouterCompatibilityProjection",
]
