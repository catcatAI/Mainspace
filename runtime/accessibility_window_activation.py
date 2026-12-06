"""Trusted in-process WindowManager ACTIVATE ports for W4.12-A5.3.

The resolver returns only a WindowRef already present in the canonical
WindowManager snapshot. Policy is queried through PolicyCapabilityAdapter;
WindowManagerService remains the final mutation/revalidation authority.
"""
from __future__ import annotations

from runtime.accessibility_action_bridge import (
    ActionBridgeError, ActionBridgeStatus, ActionBridgeRequest,
    ActionPolicyDecision, ActionTargetAck, PolicyOutcome,
    ResolvedActionTarget,
)
from runtime.accessibility_semantic_tree import SemanticActionKind, SemanticActionRef
from runtime.policy_capability import PolicyCapabilityAdapter
from runtime.spatial_contracts import WindowRef
from runtime.window_manager import WindowManagerService
from runtime.window_manager_model import (
    CapabilityDecision, CapabilityDecisionKind, CapabilityId,
    RequestRef, TransitionStatus,
)


class WindowManagerActivationAdapter:
    """One trusted composition-root adapter implementing all three bridge ports."""

    def __init__(self, window_manager: WindowManagerService,
                 policy: PolicyCapabilityAdapter) -> None:
        if not isinstance(window_manager, WindowManagerService):
            raise ActionBridgeError("canonical WindowManagerService is required")
        if not isinstance(policy, PolicyCapabilityAdapter):
            raise ActionBridgeError("canonical PolicyCapabilityAdapter is required")
        self._window_manager = window_manager
        self._policy = policy

    def resolve_exact(self, action: SemanticActionRef) -> ResolvedActionTarget | None:
        if not isinstance(action, SemanticActionRef) or action.action_kind is not SemanticActionKind.ACTIVATE:
            return None
        if action.parameters:
            return None
        state = self._window_manager.snapshot()
        if action.target_owner != state.window_owner:
            return None
        matches = tuple(
            record for record in state.windows
            if record.ref.owner_id == action.target_owner
            and record.ref.window_id == action.target_object_id
            and record.ref.generation == action.target_generation
        )
        if len(matches) != 1:
            return None
        ref = matches[0].ref
        return ResolvedActionTarget(ref.owner_id, ref.window_id, ref.generation, ref)

    def decide(self, request: ActionBridgeRequest,
               target: ResolvedActionTarget) -> ActionPolicyDecision:
        if not isinstance(request, ActionBridgeRequest) or not isinstance(target, ResolvedActionTarget):
            raise ActionBridgeError("typed action request and resolved target are required")
        if (request.action.action_kind is not SemanticActionKind.ACTIVATE or request.action.parameters
                or request.target_owner != target.owner_id
                or request.action.target_object_id != target.object_id
                or request.action.target_generation != target.generation):
            raise ActionBridgeError("request is not an exact parameter-free WindowManager ACTIVATE")
        state = self._window_manager.snapshot()
        if state.window_owner != target.owner_id or state.window(target.typed_ref) is None:
            raise ActionBridgeError("WindowManager target became stale before policy query")
        wm_request = self._wm_request(request, state.window_owner_generation)
        decision = self._policy.decide_window(
            wm_request, CapabilityId.WINDOW_ACTIVATE, target.typed_ref,
        )
        outcome = {
            CapabilityDecisionKind.ALLOW: PolicyOutcome.ALLOW,
            CapabilityDecisionKind.DENY: PolicyOutcome.DENY,
            CapabilityDecisionKind.DEFER: PolicyOutcome.DEFER,
        }[decision.outcome]
        return ActionPolicyDecision(
            outcome=outcome,
            request_id=decision.request_id,
            fingerprint=decision.request_fingerprint,
            requester_owner=decision.requester_owner,
            requester_generation=decision.requester_generation,
            target_owner=decision.subject_owner,
            target_object_id=decision.subject_id,
            target_generation=decision.subject_generation,
            capability_id=decision.capability_id.value,
            policy_owner=decision.policy_owner,
            policy_generation=decision.capability_generation,
            decision_id=decision.decision_id,
            target_owner_generation=wm_request.target_generation,
            reason_code=decision.reason_code,
        )

    def execute(self, request: ActionBridgeRequest, target: ResolvedActionTarget,
                decision: ActionPolicyDecision) -> ActionTargetAck:
        if not isinstance(request, ActionBridgeRequest) or not isinstance(target, ResolvedActionTarget):
            raise ActionBridgeError("typed action request and resolved target are required")
        if (request.action.action_kind is not SemanticActionKind.ACTIVATE or request.action.parameters
                or request.target_owner != target.owner_id
                or request.action.target_object_id != target.object_id
                or request.action.target_generation != target.generation):
            raise ActionBridgeError("request is not an exact parameter-free WindowManager ACTIVATE")
        if not isinstance(decision, ActionPolicyDecision):
            raise ActionBridgeError("typed policy decision is required")
        if decision.outcome is not PolicyOutcome.ALLOW:
            raise ActionBridgeError("WindowManager target adapter refuses non-ALLOW decisions")
        if decision.capability_id != CapabilityId.WINDOW_ACTIVATE.value:
            raise ActionBridgeError("WindowManager target adapter refuses non-ACTIVATE capability")
        if (decision.request_id != request.request_id
                or decision.fingerprint != request.fingerprint
                or decision.requester_owner != request.requester_owner
                or decision.requester_generation != request.requester_generation
                or decision.target_owner != target.owner_id
                or decision.target_object_id != target.object_id
                or decision.target_generation != target.generation):
            raise ActionBridgeError("policy decision does not bind the exact action request and target")
        wm_request = self._wm_request(request, decision.target_owner_generation)
        capability = CapabilityDecision(
            policy_owner=decision.policy_owner,
            capability_generation=decision.policy_generation,
            decision_id=decision.decision_id,
            request_id=decision.request_id,
            request_fingerprint=decision.fingerprint,
            requester_owner=decision.requester_owner,
            requester_generation=decision.requester_generation,
            capability_id=CapabilityId.WINDOW_ACTIVATE,
            subject_owner=decision.target_owner,
            subject_id=decision.target_object_id,
            subject_generation=decision.target_generation,
            outcome=CapabilityDecisionKind.ALLOW,
            reason_code=decision.reason_code,
        )
        result = self._window_manager.activate_window(wm_request, capability, target.typed_ref)
        transition = result.transition
        status = {
            TransitionStatus.ACCEPTED: ActionBridgeStatus.ACCEPTED,
            TransitionStatus.DUPLICATE: ActionBridgeStatus.DUPLICATE,
            TransitionStatus.REJECTED: ActionBridgeStatus.REJECTED,
            TransitionStatus.DEFERRED: ActionBridgeStatus.DEFERRED,
        }[transition.status]
        return ActionTargetAck(
            status=status,
            request_id=request.request_id,
            idempotency_key=request.idempotency_key,
            fingerprint=request.fingerprint,
            target_owner=target.owner_id,
            target_generation=target.generation,
            reason=transition.reason,
            workspace_request=transition.workspace_request,
            focus_request=transition.focus_request,
            target_revision=transition.state.revision,
        )

    @staticmethod
    def _wm_request(request: ActionBridgeRequest, owner_generation: int) -> RequestRef:
        return RequestRef(
            request_id=request.request_id,
            source_owner=request.requester_owner,
            target_owner=request.target_owner,
            idempotency_key=request.idempotency_key,
            fingerprint=request.fingerprint,
            target_generation=owner_generation,
            contract_version="wm-model/2",
            source_generation=request.requester_generation,
            request_sequence=request.sequence,
        )


__all__ = ["WindowManagerActivationAdapter"]
