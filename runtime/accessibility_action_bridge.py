"""Bounded in-process bridge for exact semantic actions.

This module defines routing contracts only. No production target resolver or
WindowManager activation adapter is registered here; absent ports fail closed.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
from threading import RLock
from typing import Protocol, runtime_checkable

from runtime.accessibility_tree_owner import SemanticTreeOwner
from runtime.spatial_contracts import FocusRequest, WindowRef, WorkspaceSelectionRequest
from runtime.accessibility_semantic_tree import (
    SemanticActionKind, SemanticActionRef, SemanticNodeRef, SemanticTreeRef,
    SemanticTreeSnapshot,
)


BRIDGE_CONTRACT_VERSION = "assistive-action/2"
MAX_ID = 128
MAX_RECEIPTS = 256


class ActionBridgeError(ValueError):
    pass


class ActionBridgeStatus(str, Enum):
    ACCEPTED = "accepted"
    DUPLICATE = "duplicate"
    REJECTED = "rejected"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    BACKPRESSURE = "backpressure"
    DEFERRED = "deferred"


class PolicyOutcome(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    DEFER = "defer"


@dataclass(frozen=True, slots=True)
class ActionBridgeRequest:
    contract_version: str
    request_id: str
    idempotency_key: str
    fingerprint: str
    sequence: int
    requester_owner: str
    requester_generation: int
    tree: SemanticTreeRef
    tree_revision: int
    node: SemanticNodeRef
    action: SemanticActionRef
    target_owner: str
    target_generation: int
    deadline_budget_ms: int = 1000

    def __post_init__(self) -> None:
        for name, value in (("contract_version", self.contract_version),
                            ("request_id", self.request_id),
                            ("idempotency_key", self.idempotency_key),
                            ("fingerprint", self.fingerprint),
                            ("requester_owner", self.requester_owner),
                            ("target_owner", self.target_owner)):
            _bounded_id(name, value)
        if self.contract_version != BRIDGE_CONTRACT_VERSION:
            raise ActionBridgeError("unsupported bridge contract")
        for name, value in (("sequence", self.sequence),
                            ("requester_generation", self.requester_generation),
                            ("tree_revision", self.tree_revision),
                            ("target_generation", self.target_generation)):
            if isinstance(value, bool) or not isinstance(value, int) or value < (0 if name == "tree_revision" else 1):
                raise ActionBridgeError(f"{name} is outside its permitted range")
        if not isinstance(self.tree, SemanticTreeRef) or not isinstance(self.node, SemanticNodeRef):
            raise ActionBridgeError("exact tree and node refs are required")
        if not isinstance(self.action, SemanticActionRef):
            raise ActionBridgeError("exact SemanticActionRef is required")
        if self.action.target_owner != self.target_owner or self.action.target_generation != self.target_generation:
            raise ActionBridgeError("request target differs from the exact action descriptor")
        if isinstance(self.deadline_budget_ms, bool) or not isinstance(self.deadline_budget_ms, int) or not 1 <= self.deadline_budget_ms <= 5000:
            raise ActionBridgeError("deadline budget must be in 1..5000 ms")


@dataclass(frozen=True, slots=True)
class ActionPolicyDecision:
    outcome: PolicyOutcome
    request_id: str
    fingerprint: str
    requester_owner: str
    requester_generation: int
    target_owner: str
    target_object_id: str
    target_generation: int
    capability_id: str
    policy_owner: str
    policy_generation: int
    decision_id: str
    target_owner_generation: int
    reason_code: str

    def __post_init__(self) -> None:
        if not isinstance(self.outcome, PolicyOutcome):
            raise ActionBridgeError("typed policy outcome is required")
        for name, value in (("request_id", self.request_id), ("fingerprint", self.fingerprint),
                            ("requester_owner", self.requester_owner), ("target_owner", self.target_owner),
                            ("target_object_id", self.target_object_id), ("capability_id", self.capability_id),
                            ("policy_owner", self.policy_owner), ("decision_id", self.decision_id),
                            ("reason_code", self.reason_code)):
            _bounded_id(name, value)
        for name, value in (("requester_generation", self.requester_generation),
                            ("target_generation", self.target_generation), ("policy_generation", self.policy_generation),
                            ("target_owner_generation", self.target_owner_generation)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ActionBridgeError(f"{name} must be positive")


@dataclass(frozen=True, slots=True)
class ActionTargetAck:
    status: ActionBridgeStatus
    request_id: str
    idempotency_key: str
    fingerprint: str
    target_owner: str
    target_generation: int
    reason: str
    target_receipt_id: str = ""
    workspace_request: WorkspaceSelectionRequest | None = None
    focus_request: FocusRequest | None = None
    target_revision: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, ActionBridgeStatus):
            raise ActionBridgeError("typed target status is required")
        for name, value in (("request_id", self.request_id), ("idempotency_key", self.idempotency_key),
                            ("fingerprint", self.fingerprint), ("target_owner", self.target_owner),
                            ("reason", self.reason)):
            if not isinstance(value, str) or len(value) > 256 or not value:
                raise ActionBridgeError(f"{name} must be a non-empty bounded string")
        if isinstance(self.target_generation, bool) or not isinstance(self.target_generation, int) or self.target_generation < 1:
            raise ActionBridgeError("target generation must be positive")
        if not isinstance(self.target_receipt_id, str) or len(self.target_receipt_id) > MAX_ID:
            raise ActionBridgeError("target receipt id exceeds bound")
        if self.workspace_request is not None and not isinstance(self.workspace_request, WorkspaceSelectionRequest):
            raise ActionBridgeError("workspace prerequisite must be a typed WorkspaceSelectionRequest")
        if self.focus_request is not None and not isinstance(self.focus_request, FocusRequest):
            raise ActionBridgeError("focus follow-up must be a typed FocusRequest")
        if self.workspace_request is not None and self.focus_request is not None:
            raise ActionBridgeError("one WindowManager transition cannot emit both follow-up request kinds")
        if self.workspace_request is not None and self.status is not ActionBridgeStatus.DEFERRED:
            raise ActionBridgeError("Workspace prerequisite requires a deferred action acknowledgement")
        if self.focus_request is not None and self.status is not ActionBridgeStatus.ACCEPTED:
            raise ActionBridgeError("FocusRequest is only valid on an accepted activation")
        if self.focus_request is not None and (
                self.focus_request.target.owner_id != self.target_owner
                or self.focus_request.target.generation != self.target_generation):
            raise ActionBridgeError("FocusRequest target differs from the acknowledged WindowRef")
        if self.target_revision is not None and (
                isinstance(self.target_revision, bool) or not isinstance(self.target_revision, int)
                or self.target_revision < 0):
            raise ActionBridgeError("target revision must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class ActionBridgeAck:
    status: ActionBridgeStatus
    request: ActionBridgeRequest | None
    target_ack: ActionTargetAck | None
    reason: str


@dataclass(frozen=True, slots=True)
class ResolvedActionTarget:
    owner_id: str
    object_id: str
    generation: int
    typed_ref: WindowRef

    def __post_init__(self) -> None:
        _bounded_id("target owner", self.owner_id)
        _bounded_id("target object", self.object_id)
        if isinstance(self.generation, bool) or not isinstance(self.generation, int) or self.generation < 1:
            raise ActionBridgeError("target generation must be positive")
        if not isinstance(self.typed_ref, WindowRef):
            raise ActionBridgeError("A5.1 supports only an exact typed WindowRef target")
        if (self.typed_ref.owner_id != self.owner_id or self.typed_ref.window_id != self.object_id
                or self.typed_ref.generation != self.generation):
            raise ActionBridgeError("typed WindowRef differs from resolved target identity")


@runtime_checkable
class ActionTargetResolver(Protocol):
    def resolve_exact(self, action: SemanticActionRef) -> ResolvedActionTarget | None: ...


@runtime_checkable
class ActionPolicyPort(Protocol):
    def decide(self, request: ActionBridgeRequest,
               target: ResolvedActionTarget) -> ActionPolicyDecision: ...


@runtime_checkable
class ActionTargetPort(Protocol):
    def execute(self, request: ActionBridgeRequest, target: ResolvedActionTarget,
                decision: ActionPolicyDecision) -> ActionTargetAck: ...


@dataclass(frozen=True, slots=True)
class _Receipt:
    fingerprint: str
    ack: ActionBridgeAck


class SemanticActionBridge:
    """One requester/session identity with bounded sequence and replay state."""

    def __init__(self, requester_owner: str, requester_generation: int, *,
                 tree_owner: SemanticTreeOwner | None = None, resolver: ActionTargetResolver | None = None,
                 policy: ActionPolicyPort | None = None,
                 targets: tuple[tuple[str, ActionTargetPort], ...] = (),
                 receipt_limit: int = 128) -> None:
        _bounded_id("requester owner", requester_owner)
        if isinstance(requester_generation, bool) or not isinstance(requester_generation, int) or requester_generation < 1:
            raise ActionBridgeError("requester generation must be positive")
        if isinstance(receipt_limit, bool) or not isinstance(receipt_limit, int) or not 1 <= receipt_limit <= MAX_RECEIPTS:
            raise ActionBridgeError("receipt_limit must be in 1..256")
        if not isinstance(targets, tuple) or len(targets) > 16:
            raise ActionBridgeError("target registry must be a tuple of at most 16 entries")
        owners = [x[0] for x in targets]
        if len(set(owners)) != len(owners):
            raise ActionBridgeError("duplicate target owner registration")
        if any(not isinstance(owner, str) or not owner or not isinstance(port, ActionTargetPort)
               for owner, port in targets):
            raise ActionBridgeError("invalid typed target port registration")
        if resolver is not None and not isinstance(resolver, ActionTargetResolver):
            raise ActionBridgeError("resolver must implement resolve_exact")
        if policy is not None and not isinstance(policy, ActionPolicyPort):
            raise ActionBridgeError("policy must implement decide")
        if tree_owner is not None and not isinstance(tree_owner, SemanticTreeOwner):
            raise ActionBridgeError("tree_owner must be the canonical SemanticTreeOwner")
        self._tree_owner = tree_owner
        self.requester_owner = requester_owner
        self.requester_generation = requester_generation
        self._resolver, self._policy = resolver, policy
        self._targets = dict(targets)
        self._receipt_limit = receipt_limit
        self._receipts: dict[str, _Receipt] = {}
        self._pending: dict[str, str] = {}
        self._last_sequence = 0
        self._lock = RLock()

    def dispatch(self, node_ref: SemanticNodeRef, action: SemanticActionRef, *,
                 sequence: int, idempotency_key: str) -> ActionBridgeAck:
        if not isinstance(node_ref, SemanticNodeRef):
            return _ack(ActionBridgeStatus.REJECTED, None, "typed semantic node ref required")
        if self._tree_owner is None:
            return _ack(ActionBridgeStatus.UNAVAILABLE, None, "canonical semantic tree owner is not configured")
        snapshot = self._tree_owner.snapshot()
        if not isinstance(snapshot, SemanticTreeSnapshot):
            return _ack(ActionBridgeStatus.UNAVAILABLE, None, "canonical semantic tree snapshot is unavailable")
        try:
            _bounded_id("idempotency_key", idempotency_key)
            if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
                raise ActionBridgeError("sequence must be positive")
            if not isinstance(action, SemanticActionRef):
                raise ActionBridgeError("typed semantic action required")
            _validate_action(action, snapshot.tree, node_ref)
        except ActionBridgeError as exc:
            return _ack(ActionBridgeStatus.REJECTED, None, str(exc))

        fingerprint = _fingerprint(self.requester_owner, self.requester_generation, sequence,
                                   snapshot.tree, snapshot.revision, node_ref, action)
        with self._lock:
            previous = self._receipts.get(idempotency_key)
            if previous is not None:
                if previous.fingerprint == fingerprint:
                    return ActionBridgeAck(ActionBridgeStatus.DUPLICATE, None,
                                           previous.ack.target_ack, "exact idempotency replay")
                return _ack(ActionBridgeStatus.REJECTED, None, "idempotency key reused with different fingerprint")
            pending_fingerprint = self._pending.get(idempotency_key)
            if pending_fingerprint is not None:
                if pending_fingerprint == fingerprint:
                    return _ack(ActionBridgeStatus.UNAVAILABLE, None, "identical request is already in flight")
                return _ack(ActionBridgeStatus.REJECTED, None, "in-flight idempotency key reused with different fingerprint")
        node = next((n for n in snapshot.nodes if n.ref == node_ref), None)
        if node is None or action not in node.actions:
            return _ack(ActionBridgeStatus.STALE, None, "exact node/action is not present in canonical tree snapshot")
        if action.action_kind is not SemanticActionKind.ACTIVATE:
            return _ack(ActionBridgeStatus.UNAVAILABLE, None, "semantic action kind has no registered target contract")
        request_id = "action:" + sha256(
            f"{self.requester_owner}:{self.requester_generation}:{sequence}".encode("utf-8")
        ).hexdigest()[:32]
        request = ActionBridgeRequest(
            BRIDGE_CONTRACT_VERSION, request_id, idempotency_key, fingerprint, sequence,
            self.requester_owner, self.requester_generation, snapshot.tree, snapshot.revision,
            node_ref, action, action.target_owner, action.target_generation,
        )
        with self._lock:
            if sequence <= self._last_sequence:
                return _ack(ActionBridgeStatus.STALE, request, "sequence is not above the session high-water mark")
            if self._pending:
                return _ack(ActionBridgeStatus.BACKPRESSURE, request, "another action is in flight for this session")
            if len(self._receipts) + len(self._pending) >= self._receipt_limit:
                return _ack(ActionBridgeStatus.BACKPRESSURE, request, "bounded receipt capacity reached")
            self._last_sequence = sequence
            self._pending[idempotency_key] = fingerprint

        # Resolver, policy and target code execute outside the bridge lock.
        if self._resolver is None or self._policy is None:
            return self._remember(idempotency_key, fingerprint,
                                  _ack(ActionBridgeStatus.UNAVAILABLE, request, "trusted resolver/policy port is not configured"))
        try:
            target = self._resolver.resolve_exact(action)
            if target is None:
                return self._remember(idempotency_key, fingerprint,
                                      _ack(ActionBridgeStatus.UNAVAILABLE, request, "exact typed target resolution unavailable"))
            if (target.owner_id != action.target_owner or target.object_id != action.target_object_id
                    or target.generation != action.target_generation):
                return self._remember(idempotency_key, fingerprint,
                                      _ack(ActionBridgeStatus.STALE, request, "resolved target does not exactly match descriptor"))
            port = self._targets.get(target.owner_id)
            if port is None:
                return self._remember(idempotency_key, fingerprint,
                                      _ack(ActionBridgeStatus.UNAVAILABLE, request, "no target owner port registered"))
            decision = self._policy.decide(request, target)
            if not _decision_matches(decision, request, target):
                return self._remember(idempotency_key, fingerprint,
                                      _ack(ActionBridgeStatus.REJECTED, request, "policy decision binding mismatch"))
            if decision.capability_id != "PO_WINDOW_ACTIVATE":
                return self._remember(idempotency_key, fingerprint,
                                      _ack(ActionBridgeStatus.REJECTED, request, "capability does not match WINDOW_ACTIVATE"))
            if decision.outcome is not PolicyOutcome.ALLOW:
                status = ActionBridgeStatus.REJECTED if decision.outcome is PolicyOutcome.DENY else ActionBridgeStatus.UNAVAILABLE
                return self._remember(idempotency_key, fingerprint,
                                      _ack(status, request, f"policy outcome: {decision.outcome.value}"))
            latest = self._tree_owner.snapshot()
            current = (next((n for n in latest.nodes if n.ref == node_ref), None)
                       if isinstance(latest, SemanticTreeSnapshot) and latest.tree == snapshot.tree
                       and latest.revision == snapshot.revision else None)
            if current is None or action not in current.actions:
                return self._remember(idempotency_key, fingerprint,
                                      _ack(ActionBridgeStatus.STALE, request, "tree/action changed before dispatch"))
            target_ack = port.execute(request, target, decision)
            if not isinstance(target_ack, ActionTargetAck):
                return self._remember(idempotency_key, fingerprint,
                                      _ack(ActionBridgeStatus.UNAVAILABLE, request, "target returned an untyped acknowledgement"))
            if (target_ack.request_id != request.request_id
                    or target_ack.idempotency_key != request.idempotency_key
                    or target_ack.fingerprint != request.fingerprint
                    or target_ack.target_owner != target.owner_id
                    or target_ack.target_generation != target.generation):
                return self._remember(idempotency_key, fingerprint,
                                      _ack(ActionBridgeStatus.REJECTED, request, "target acknowledgement binding mismatch"))
            return self._remember(idempotency_key, fingerprint,
                                  ActionBridgeAck(target_ack.status, request, target_ack, target_ack.reason))
        except Exception as exc:
            return self._remember(idempotency_key, fingerprint,
                                  _ack(ActionBridgeStatus.UNAVAILABLE, request,
                                       f"typed port failure: {type(exc).__name__}"))

    def _remember(self, key: str, fingerprint: str, ack: ActionBridgeAck) -> ActionBridgeAck:
        with self._lock:
            self._pending.pop(key, None)
            if key not in self._receipts and len(self._receipts) < self._receipt_limit:
                self._receipts[key] = _Receipt(fingerprint, ack)
        return ack


def _decision_matches(decision: ActionPolicyDecision, request: ActionBridgeRequest,
                      target: ResolvedActionTarget) -> bool:
    return (isinstance(decision, ActionPolicyDecision)
            and decision.request_id == request.request_id
            and decision.fingerprint == request.fingerprint
            and decision.requester_owner == request.requester_owner
            and decision.requester_generation == request.requester_generation
            and decision.target_owner == target.owner_id
            and decision.target_object_id == target.object_id
            and decision.target_generation == target.generation
            and decision.capability_id == "PO_WINDOW_ACTIVATE"
            and decision.target_owner_generation >= 1)



def _validate_action(action: SemanticActionRef, tree: SemanticTreeRef,
                     node: SemanticNodeRef) -> None:
    for name, value in (
        ("tree owner", tree.owner_id), ("tree id", tree.tree_id),
        ("node source owner", node.source_owner), ("node id", node.node_id),
        ("action id", action.action_id), ("action target owner", action.target_owner),
        ("action target object", action.target_object_id),
    ):
        _bounded_id(name, value)
    for parameter in action.parameters:
        _bounded_id("action parameter name", parameter.name)
        if isinstance(parameter.value, str) and len(parameter.value) > 256:
            raise ActionBridgeError("action parameter string exceeds bridge limit")
        if isinstance(parameter.value, int) and not isinstance(parameter.value, bool):
            if parameter.value.bit_length() > 63:
                raise ActionBridgeError("action integer parameter exceeds signed 64-bit bridge limit")



def _fingerprint(owner: str, generation: int, sequence: int, tree: SemanticTreeRef, revision: int,
                 node: SemanticNodeRef, action: SemanticActionRef) -> str:
    payload = {
        "sequence": sequence,
        "owner": owner, "owner_generation": generation,
        "tree": [tree.owner_id, tree.tree_id, tree.generation], "tree_revision": revision,
        "node": [node.source_owner, node.node_id, node.generation],
        "action": [action.action_id, action.target_owner, action.target_object_id,
                   action.target_generation, action.action_kind.value,
                   [[p.name, type(p.value).__name__, p.value] for p in action.parameters]],
    }
    return sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode("utf-8")).hexdigest()


def _bounded_id(name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_ID:
        raise ActionBridgeError(f"{name} must be a non-empty string of at most {MAX_ID} characters")


def _ack(status: ActionBridgeStatus, request: ActionBridgeRequest | None, reason: str) -> ActionBridgeAck:
    return ActionBridgeAck(status, request, None, reason)


__all__ = [
    "ActionBridgeAck", "ActionBridgeError", "ActionBridgeRequest", "ActionBridgeStatus",
    "ActionPolicyDecision", "ActionPolicyPort", "ActionTargetAck", "ActionTargetPort",
    "ActionTargetResolver", "PolicyOutcome", "ResolvedActionTarget",
    "SemanticActionBridge", "BRIDGE_CONTRACT_VERSION",
]
