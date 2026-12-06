"""Typed PolicyModule adapter for WindowManager and Workspace capability decisions.

The adapter translates requests and replies only. PolicyModule remains the
single mutable policy/grant authority; consumers remain the decision owners.
"""
from __future__ import annotations

from dataclasses import dataclass

from runtime.policy import PolicyModule, PolicyReply
from runtime.window_manager_model import (
    CapabilityDecision, CapabilityDecisionKind, CapabilityId, RequestRef,
)
from runtime.workspace_service import (
    WorkspaceCapabilityId, WorkspaceDecision, WorkspaceDecisionKind,
    WorkspaceRequestRef,
)
from runtime.spatial_contracts import WindowRef, WorkspaceRef


class PolicyCapabilityError(ValueError):
    """Malformed or unsupported typed capability request."""


@dataclass(frozen=True, slots=True)
class PolicyCapabilityAdapter:
    policy: PolicyModule

    def __post_init__(self) -> None:
        if not isinstance(self.policy, PolicyModule):
            raise PolicyCapabilityError("policy must be the canonical PolicyModule")

    def decide_window(self, request: RequestRef, capability_id: CapabilityId,
                      subject: WindowRef) -> CapabilityDecision:
        if not isinstance(request, RequestRef):
            raise PolicyCapabilityError("request must be a WindowManager RequestRef")
        if not isinstance(capability_id, CapabilityId):
            raise PolicyCapabilityError("capability_id must be a registered WindowManager CapabilityId")
        if not isinstance(subject, WindowRef):
            raise PolicyCapabilityError("subject must be a shared WindowRef")
        if request.contract_version != "wm-model/2":
            raise PolicyCapabilityError("unsupported WindowManager request contract")
        if request.target_owner != subject.owner_id:
            raise PolicyCapabilityError("request target and WindowRef owner differ")
        reply = self._query(
            capability_id.value, request.request_id, request.fingerprint,
            request.source_owner, request.source_generation,
            subject.owner_id, subject.window_id, subject.generation,
        )
        outcome = self._window_outcome(reply.decision)
        return CapabilityDecision(
            policy_owner=reply.policy_owner,
            capability_generation=reply.policy_generation,
            decision_id=reply.decision_id,
            request_id=request.request_id,
            request_fingerprint=request.fingerprint,
            requester_owner=request.source_owner,
            requester_generation=request.source_generation,
            capability_id=capability_id,
            subject_owner=subject.owner_id,
            subject_id=subject.window_id,
            subject_generation=subject.generation,
            outcome=outcome,
            reason_code=reply.policy_id,
        )

    def decide_workspace(self, request: WorkspaceRequestRef,
                         capability_id: WorkspaceCapabilityId,
                         subject: WorkspaceRef) -> WorkspaceDecision:
        if not isinstance(request, WorkspaceRequestRef):
            raise PolicyCapabilityError("request must be a WorkspaceRequestRef")
        if not isinstance(capability_id, WorkspaceCapabilityId):
            raise PolicyCapabilityError("capability_id must be a registered WorkspaceCapabilityId")
        if not isinstance(subject, WorkspaceRef):
            raise PolicyCapabilityError("subject must be a shared WorkspaceRef")
        if request.contract_version != "workspace-model/1":
            raise PolicyCapabilityError("unsupported Workspace request contract")
        if request.target_owner != subject.owner_id:
            raise PolicyCapabilityError("request target and WorkspaceRef owner differ")
        reply = self._query(
            capability_id.value, request.request_id, request.fingerprint,
            request.source_owner, request.source_generation,
            subject.owner_id, subject.workspace_id, subject.generation,
        )
        outcome = self._workspace_outcome(reply.decision)
        return WorkspaceDecision(
            issuer_owner=reply.policy_owner,
            issuer_generation=reply.policy_generation,
            decision_id=reply.decision_id,
            request_id=request.request_id,
            request_fingerprint=request.fingerprint,
            requester_owner=request.source_owner,
            requester_generation=request.source_generation,
            capability_id=capability_id,
            subject_owner=subject.owner_id,
            subject_id=subject.workspace_id,
            subject_generation=subject.generation,
            outcome=outcome,
            reason_code=reply.policy_id,
        )

    def _query(self, point: str, request_id: str, fingerprint: str,
               requester_owner: str, requester_generation: int,
               subject_owner: str, subject_id: str,
               subject_generation: int):
        # All callers supply enum values; this extra guard protects future adapters.
        if not point.startswith(("PO_WINDOW_", "PO_WORKSPACE_")):
            raise PolicyCapabilityError("adapter refuses non-capability policy points")
        inputs = {
            "request_id": request_id,
            "request_fingerprint": fingerprint,
            "requester_owner": requester_owner,
            "requester_generation": requester_generation,
            "subject_owner": subject_owner,
            "subject_id": subject_id,
            "subject_generation": subject_generation,
        }
        try:
            reply = self.policy.query(point, subject=subject_id, inputs=inputs)
            if not isinstance(reply, PolicyReply):
                raise PolicyCapabilityError("PolicyModule returned an untyped PolicyReply")
            reply_is_bound = (reply.policy_owner == self.policy.owner_id and bool(reply.decision_id))
            return PolicyReply(
                reply.decision, reply.policy_id, reply.ttl_ms, reply.reason,
                reply.policy_generation if reply_is_bound else self.policy.policy_generation,
                reply.decision_id or f"decision:{request_id}",
                reply.policy_owner if reply_is_bound else self.policy.owner_id,
            )
        except Exception:
            # Query/evidence exceptions never become authorization.
            return PolicyReply(
                "DEFER", "policy.adapter.query_failed", 0,
                "PolicyModule query failed; authorization deferred",
                self.policy.policy_generation, f"deferred:{request_id}", self.policy.owner_id,
            )

    @staticmethod
    def _window_outcome(value: str) -> CapabilityDecisionKind:
        if value == "ALLOW":
            return CapabilityDecisionKind.ALLOW
        if value == "DENY":
            return CapabilityDecisionKind.DENY
        # DEFER, ALLOW_ONCE and unknown future values fail closed.
        return CapabilityDecisionKind.DEFER

    @staticmethod
    def _workspace_outcome(value: str) -> WorkspaceDecisionKind:
        if value == "ALLOW":
            return WorkspaceDecisionKind.ALLOW
        if value == "DENY":
            return WorkspaceDecisionKind.DENY
        return WorkspaceDecisionKind.DEFER


__all__ = ["PolicyCapabilityAdapter", "PolicyCapabilityError"]
