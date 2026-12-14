"""Versioned, typed contracts for model-internal memory-request triggers.

Pure software data structures: no I/O, no model loading, no hardware access.
The model (or an external component) may only *propose* a memory need; the
DCCC admission layer decides, and a proposal never writes canonical memory.

Invariants enforced here:

- a trigger names its source (T0 external / T1 model interface / T2 model
  internal); an external source cannot claim an internal signal, and T1/T2
  must name the model that produced them;
- every request is tied to the trigger's session and state version;
- re-entry is bounded (``MAX_REENTRY_DEPTH``) and every nested trigger must
  name the request that caused it;
- a decision can only be applied to the request it was made for, in the same
  session, and only through the declared status transitions;
- everything is JSON-serialisable for the audit trail.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import hashlib
import json
import math
import re
from types import MappingProxyType
from typing import Any, Mapping

from .contracts import ContractError

MAX_REENTRY_DEPTH = 2

_SCOPE_RE = re.compile(r"^[a-z][a-z0-9_-]*(\.[a-z][a-z0-9_-]*)+$")


def _non_empty(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"{name} must be a non-empty string")
    return value


def _timestamp(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise ContractError("timestamp must be a non-empty ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError("timestamp must be valid ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractError("timestamp must include a timezone")
    return parsed.isoformat()


def _counter(value: Any, name: str, *, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ContractError(f"{name} must be a non-negative integer")
    if maximum is not None and value > maximum:
        raise ContractError(f"{name} must be <= {maximum}")
    return value


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


class TriggerSource(str, Enum):
    T0_EXTERNAL = "t0_external"
    T1_MODEL_INTERFACE = "t1_model_interface"
    T2_MODEL_INTERNAL = "t2_model_internal"


class MemoryNeed(str, Enum):
    RECALL = "recall"
    SAVE = "save"
    VERIFY = "verify"
    UPDATE = "update"
    REPAIR = "repair"


class RequestKind(str, Enum):
    READ = "read"
    WRITE_PROPOSAL = "write_proposal"
    UPDATE_PROPOSAL = "update_proposal"
    VERIFY = "verify"
    REPAIR = "repair"
    NOOP = "noop"


class Decision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    DEFER = "defer"
    REQUIRE_CONFIRMATION = "require_confirmation"


class RequestStatus(str, Enum):
    PROPOSED = "proposed"
    ALLOWED = "allowed"
    DENIED = "denied"
    DEFERRED = "deferred"
    CONFIRMATION_REQUIRED = "confirmation_required"
    EXECUTED = "executed"
    FAILED = "failed"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"


_TRANSITIONS: dict[RequestStatus, frozenset[RequestStatus]] = {
    RequestStatus.PROPOSED: frozenset({
        RequestStatus.ALLOWED, RequestStatus.DENIED, RequestStatus.DEFERRED,
        RequestStatus.CONFIRMATION_REQUIRED, RequestStatus.WITHDRAWN,
    }),
    RequestStatus.ALLOWED: frozenset({
        RequestStatus.EXECUTED, RequestStatus.FAILED, RequestStatus.EXPIRED,
    }),
    RequestStatus.DEFERRED: frozenset({
        RequestStatus.ALLOWED, RequestStatus.DENIED, RequestStatus.EXPIRED,
    }),
    RequestStatus.CONFIRMATION_REQUIRED: frozenset({
        RequestStatus.ALLOWED, RequestStatus.DENIED,
        RequestStatus.WITHDRAWN, RequestStatus.EXPIRED,
    }),
}

_DECISION_STATUS = {
    Decision.ALLOW: RequestStatus.ALLOWED,
    Decision.DENY: RequestStatus.DENIED,
    Decision.DEFER: RequestStatus.DEFERRED,
    Decision.REQUIRE_CONFIRMATION: RequestStatus.CONFIRMATION_REQUIRED,
}


def transition(current: RequestStatus, target: RequestStatus) -> RequestStatus:
    """Apply one declared status transition; anything else is a contract error."""
    if current not in _TRANSITIONS or target not in _TRANSITIONS[current]:
        raise ContractError(f"illegal request transition: {current.value} -> {target.value}")
    return target


@dataclass(frozen=True)
class TriggerSignal:
    signal_id: str
    source: TriggerSource
    producer: str
    session_id: str
    task_id: str
    step: int
    need: MemoryNeed
    confidence: float
    reason: str
    state_version: int
    observed_at: str
    model_kind: str | None = None
    internal_signal: str | None = None
    caused_by_request_id: str | None = None
    depth: int = 0

    def __post_init__(self) -> None:
        _non_empty(self.signal_id, "signal_id")
        _non_empty(self.producer, "producer")
        _non_empty(self.session_id, "session_id")
        _non_empty(self.task_id, "task_id")
        _non_empty(self.reason, "reason")
        for name, enum_type in (("source", TriggerSource), ("need", MemoryNeed)):
            try:
                object.__setattr__(self, name, enum_type(getattr(self, name)))
            except ValueError as exc:
                raise ContractError(f"unsupported {name}") from exc
        _counter(self.step, "step")
        _counter(self.state_version, "state_version")
        _counter(self.depth, "depth", maximum=MAX_REENTRY_DEPTH)
        if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)):
            raise ContractError("confidence must be a number in [0, 1]")
        if not math.isfinite(float(self.confidence)) or not 0.0 <= float(self.confidence) <= 1.0:
            raise ContractError("confidence must be a number in [0, 1]")
        object.__setattr__(self, "confidence", float(self.confidence))
        object.__setattr__(self, "observed_at", _timestamp(self.observed_at))
        if self.source is TriggerSource.T0_EXTERNAL:
            if self.model_kind is not None or self.internal_signal is not None:
                raise ContractError(
                    "an external (T0) signal cannot claim a model or an internal signal"
                )
        else:
            _non_empty(self.model_kind, "model_kind for T1/T2 signals")
        if self.source is TriggerSource.T2_MODEL_INTERNAL:
            _non_empty(self.internal_signal, "internal_signal for T2 signals")
        elif self.internal_signal is not None:
            raise ContractError("internal_signal is only meaningful for T2 signals")
        if self.depth > 0 and self.caused_by_request_id is None:
            raise ContractError("a nested trigger must name the request that caused it")
        if self.depth == 0 and self.caused_by_request_id is not None:
            raise ContractError("a top-level trigger cannot be caused by a request")
        if self.caused_by_request_id is not None:
            _non_empty(self.caused_by_request_id, "caused_by_request_id")

    @property
    def is_model_internal(self) -> bool:
        return self.source is not TriggerSource.T0_EXTERNAL

    def to_dict(self) -> dict[str, Any]:
        return {
            "signal_id": self.signal_id, "source": self.source.value,
            "producer": self.producer, "session_id": self.session_id,
            "task_id": self.task_id, "step": self.step, "need": self.need.value,
            "confidence": self.confidence, "reason": self.reason,
            "state_version": self.state_version, "observed_at": self.observed_at,
            "model_kind": self.model_kind, "internal_signal": self.internal_signal,
            "caused_by_request_id": self.caused_by_request_id, "depth": self.depth,
        }


@dataclass(frozen=True)
class MemoryRequest:
    request_id: str
    trigger: TriggerSignal
    kind: RequestKind
    scope: str
    created_at: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    budget_items: int = 1

    def __post_init__(self) -> None:
        _non_empty(self.request_id, "request_id")
        if not isinstance(self.trigger, TriggerSignal):
            raise ContractError("request requires a TriggerSignal")
        try:
            object.__setattr__(self, "kind", RequestKind(self.kind))
        except ValueError as exc:
            raise ContractError("unsupported request kind") from exc
        if not isinstance(self.scope, str) or not _SCOPE_RE.fullmatch(self.scope):
            raise ContractError("scope must be a dotted lowercase namespace")
        object.__setattr__(self, "created_at", _timestamp(self.created_at))
        _counter(self.budget_items, "budget_items")
        if self.budget_items < 1:
            raise ContractError("budget_items must be >= 1")
        if not isinstance(self.payload, Mapping):
            raise ContractError("payload must be a mapping")
        try:
            _canonical(dict(self.payload))
        except (TypeError, ValueError) as exc:
            raise ContractError("payload must be JSON-serialisable") from exc
        object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))

    @property
    def session_id(self) -> str:
        return self.trigger.session_id

    @property
    def state_version(self) -> int:
        return self.trigger.state_version

    @property
    def depth(self) -> int:
        return self.trigger.depth

    def idempotency_key(self) -> str:
        """Same trigger + kind + scope + state version => same key (dedupe)."""
        return hashlib.sha256(_canonical({
            "signal_id": self.trigger.signal_id, "kind": self.kind.value,
            "scope": self.scope, "state_version": self.state_version,
            "step": self.trigger.step,
        })).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id, "trigger": self.trigger.to_dict(),
            "kind": self.kind.value, "scope": self.scope,
            "created_at": self.created_at, "payload": dict(self.payload),
            "budget_items": self.budget_items,
            "idempotency_key": self.idempotency_key(),
        }


@dataclass(frozen=True)
class AdmissionDecision:
    request_id: str
    session_id: str
    decision: Decision
    decided_at: str
    policy: str
    admitted_state_version: int | None = None
    scope: str | None = None
    budget_items: int | None = None
    limits: tuple[str, ...] = ()
    reason: str | None = None
    retry_after_s: float | None = None

    def __post_init__(self) -> None:
        _non_empty(self.request_id, "request_id")
        _non_empty(self.session_id, "session_id")
        _non_empty(self.policy, "policy")
        try:
            object.__setattr__(self, "decision", Decision(self.decision))
        except ValueError as exc:
            raise ContractError("unsupported decision") from exc
        object.__setattr__(self, "decided_at", _timestamp(self.decided_at))
        limits = tuple(self.limits)
        if any(not isinstance(item, str) or not item.strip() for item in limits):
            raise ContractError("limits must be non-empty strings")
        object.__setattr__(self, "limits", limits)

        if self.decision is Decision.ALLOW:
            if self.admitted_state_version is None:
                raise ContractError("ALLOW requires the admitted state version")
            _counter(self.admitted_state_version, "admitted_state_version")
            if not isinstance(self.scope, str) or not _SCOPE_RE.fullmatch(self.scope):
                raise ContractError("ALLOW requires a permitted scope")
            if self.budget_items is None:
                raise ContractError("ALLOW requires a granted budget")
            _counter(self.budget_items, "budget_items")
            if self.reason is not None:
                raise ContractError("ALLOW cannot carry a denial reason")
        else:
            _non_empty(self.reason, "reason for non-ALLOW decisions")
            if self.scope is not None or self.budget_items is not None:
                raise ContractError("non-ALLOW decisions cannot grant a scope or budget")
            if self.admitted_state_version is not None:
                raise ContractError("non-ALLOW decisions cannot admit a state version")
        if self.decision is Decision.DEFER:
            if self.retry_after_s is None or not math.isfinite(float(self.retry_after_s)) or self.retry_after_s <= 0:
                raise ContractError("DEFER requires a finite positive retry_after_s")
        elif self.retry_after_s is not None:
            raise ContractError("retry_after_s is only meaningful for DEFER")

    @property
    def status(self) -> RequestStatus:
        return _DECISION_STATUS[self.decision]

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id, "session_id": self.session_id,
            "decision": self.decision.value, "decided_at": self.decided_at,
            "policy": self.policy, "admitted_state_version": self.admitted_state_version,
            "scope": self.scope, "budget_items": self.budget_items,
            "limits": list(self.limits), "reason": self.reason,
            "retry_after_s": self.retry_after_s,
        }


def admit(
    request: MemoryRequest,
    *,
    current_state_version: int,
    memory_available: bool,
    budget_items: int,
    policy: str = "dccc.default.v1",
    decided_at: str,
) -> AdmissionDecision:
    """Pure admission policy: propose, never execute.

    Order matters and is part of the contract: a stale request is refused
    before availability is considered, so a version conflict is never hidden
    behind a DEFER.
    """
    _counter(current_state_version, "current_state_version")
    _counter(budget_items, "budget_items")
    common = {"request_id": request.request_id, "session_id": request.session_id,
              "decided_at": decided_at, "policy": policy}
    if request.state_version != current_state_version:
        return AdmissionDecision(decision=Decision.DENY, reason="stale state version", **common)
    if request.depth > MAX_REENTRY_DEPTH:
        return AdmissionDecision(decision=Decision.DENY, reason="re-entry depth exceeded", **common)
    if not memory_available:
        return AdmissionDecision(
            decision=Decision.DEFER, reason="memory container unavailable",
            retry_after_s=1.0, **common,
        )
    if request.kind in (RequestKind.WRITE_PROPOSAL, RequestKind.UPDATE_PROPOSAL):
        return AdmissionDecision(
            decision=Decision.REQUIRE_CONFIRMATION,
            reason="canonical write requires authority confirmation", **common,
        )
    if request.budget_items > budget_items:
        return AdmissionDecision(decision=Decision.DENY, reason="budget exceeded", **common)
    return AdmissionDecision(
        decision=Decision.ALLOW, admitted_state_version=current_state_version,
        scope=request.scope, budget_items=request.budget_items,
        limits=("read_only",) if request.kind is RequestKind.READ else (),
        **common,
    )


def apply_decision(
    request: MemoryRequest, decision: AdmissionDecision, current: RequestStatus
) -> RequestStatus:
    """Bind a decision to its request and session, then apply the transition."""
    if decision.request_id != request.request_id:
        raise ContractError("decision was not made for this request")
    if decision.session_id != request.session_id:
        raise ContractError("decision belongs to a different session")
    return transition(current, decision.status)


#: Keys emitted by the Unified AI receiving point (ai/core/dsdc_trigger.py).
#: Both sides are tested against this schema; a cross-repo integration test
#: would need both packages installed.
RETURN_OBSERVATION_KEYS = (
    "receiver", "claim", "session_id", "task_id", "step_id", "state_version",
    "has_logits", "logits_shape", "has_state", "returned_state_is_input",
    "model_request",
)

CLAIM_RETURN_OBSERVED = "return_observed"
CLAIM_MODEL_REQUESTED = "model_requested"


@dataclass(frozen=True)
class ReturnObservation:
    """What a model-interface receiving point actually returned.

    ``claim`` distinguishes a bare return from an explicit model request: only
    the latter can become a T1 trigger. The current Unified AI ``CoreStep``
    contract has no request channel, so its runtime always emits
    ``return_observed`` with ``model_request=None``.
    """

    receiver: str
    claim: str
    session_id: str
    task_id: str
    step_id: int
    state_version: int
    has_logits: bool
    has_state: bool
    logits_shape: tuple[int, ...] | None = None
    returned_state_is_input: bool | None = None
    model_request: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        _non_empty(self.receiver, "receiver")
        _non_empty(self.session_id, "session_id")
        if not isinstance(self.task_id, str):
            raise ContractError("task_id must be a string")
        _counter(self.step_id, "step_id")
        _counter(self.state_version, "state_version")
        for name in ("has_logits", "has_state"):
            if not isinstance(getattr(self, name), bool):
                raise ContractError(f"{name} must be a bool")
        if self.claim not in (CLAIM_RETURN_OBSERVED, CLAIM_MODEL_REQUESTED):
            raise ContractError("unsupported claim")
        if self.logits_shape is not None:
            shape = tuple(self.logits_shape)
            if not shape or any(
                isinstance(dim, bool) or not isinstance(dim, int) or dim < 0 for dim in shape
            ):
                raise ContractError("logits_shape must be a tuple of non-negative integers")
            object.__setattr__(self, "logits_shape", shape)
        if self.claim == CLAIM_MODEL_REQUESTED and self.model_request is None:
            raise ContractError("model_requested requires a structured request")
        if self.claim == CLAIM_RETURN_OBSERVED and self.model_request is not None:
            raise ContractError("a bare return cannot carry a model request")
        if self.model_request is not None:
            if not isinstance(self.model_request, Mapping):
                raise ContractError("model_request must be a mapping")
            request = dict(self.model_request)
            try:
                kind = RequestKind(request.get("kind"))
            except ValueError as exc:
                raise ContractError("model_request has an unsupported kind") from exc
            try:
                _canonical(request)
            except (TypeError, ValueError) as exc:
                raise ContractError("model_request must be JSON-serialisable") from exc
            request["kind"] = kind.value
            object.__setattr__(self, "model_request", MappingProxyType(request))

    def to_trigger(
        self,
        *,
        signal_id: str,
        producer: str,
        model_kind: str,
        need: MemoryNeed,
        confidence: float,
        reason: str,
        observed_at: str,
    ) -> TriggerSignal | None:
        """A T1 trigger only for an explicit request; a bare return is None."""
        if self.model_request is None:
            return None
        return TriggerSignal(
            signal_id=signal_id, source=TriggerSource.T1_MODEL_INTERFACE,
            producer=producer, session_id=self.session_id, task_id=self.task_id,
            step=self.step_id, need=need, confidence=confidence, reason=reason,
            state_version=self.state_version, observed_at=observed_at,
            model_kind=model_kind,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "receiver": self.receiver, "claim": self.claim,
            "session_id": self.session_id, "task_id": self.task_id,
            "step_id": self.step_id, "state_version": self.state_version,
            "has_logits": self.has_logits,
            "logits_shape": list(self.logits_shape) if self.logits_shape is not None else None,
            "has_state": self.has_state,
            "returned_state_is_input": self.returned_state_is_input,
            "model_request": dict(self.model_request) if self.model_request is not None else None,
        }
