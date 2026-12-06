"""Policy module: in-process, explainable policy decisions (I6, I12).

Each rejection is attributable to a stable policy_id. Every query leaves a
decision record (when a decisions path is provided). Real policy may run
out-of-process; this in-process implementation keeps the interface shape and
provides deterministic defaults so callers do not depend on internals.
"""

from __future__ import annotations

import time
import uuid
import threading
from functools import wraps
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from runtime.resmgr_evidence import JsonlDecisionSink, append_decision_record


def _policy_locked(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


class PolicyGrantOutcome(str, Enum):
    ALLOW = "ALLOW"
    DENY = "DENY"


CAPABILITY_POLICY_POINTS = frozenset({
    "PO_WINDOW_CREATE", "PO_WINDOW_ACTIVATE", "PO_WINDOW_MOVE",
    "PO_WINDOW_VISIBILITY_SET", "PO_WINDOW_CLOSE", "PO_WINDOW_RESTORE",
    "PO_WINDOW_QUERY", "PO_WORKSPACE_CREATE", "PO_WORKSPACE_SELECT",
    "PO_WORKSPACE_REORDER",
})


def _policy_required(value: object, name: str, *, max_bytes: int = 256) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    if len(value.encode("utf-8")) > max_bytes:
        raise ValueError(f"{name} exceeds the {max_bytes}-byte limit")


def _policy_positive(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer")


@dataclass(frozen=True, slots=True)
class CapabilityGrant:
    requester_owner: str
    requester_generation: int
    capability_id: str
    subject_owner: str
    subject_id: str
    subject_generation: int
    outcome: PolicyGrantOutcome = PolicyGrantOutcome.ALLOW

    def __post_init__(self) -> None:
        for name, value in (
            ("grant requester owner", self.requester_owner),
            ("grant capability ID", self.capability_id),
            ("grant subject owner", self.subject_owner),
            ("grant subject ID", self.subject_id),
        ):
            _policy_required(value, name)
        if self.capability_id not in CAPABILITY_POLICY_POINTS:
            raise ValueError("capability grant uses an unregistered capability point")
        _policy_positive(self.requester_generation, "grant requester generation")
        _policy_positive(self.subject_generation, "grant subject generation")
        if not isinstance(self.outcome, PolicyGrantOutcome):
            raise ValueError("grant outcome must be ALLOW or DENY")


@dataclass
class PolicyReply:
    decision: str  # ALLOW / DENY / ALLOW_ONCE / DEFER
    policy_id: str
    ttl_ms: int
    reason: str = ""
    policy_generation: int = 1
    decision_id: str = ""
    policy_owner: str = ""


class PolicyModule:
    def __init__(self, decisions_path: Path | None = None, *, decision_sink: Any = None,
                 owner_id: str = "policy.module", max_capability_grants: int = 1024) -> None:
        _policy_required(owner_id, "PolicyModule owner ID")
        _policy_positive(max_capability_grants, "maximum capability grants")
        if max_capability_grants > 1024:
            raise ValueError("maximum capability grants cannot exceed 1024")
        self._lock = threading.RLock()
        self._owner_id = owner_id
        self._policy_generation = 1
        self._max_capability_grants = max_capability_grants
        self._capability_grants: dict[tuple[str, int, str, str, str, int], PolicyGrantOutcome] = {}
        self.decisions_path = decisions_path
        self.decision_sink = decision_sink or JsonlDecisionSink(decisions_path)
        self.last_decision_append = None
        self._trusted_exec: set[str] = set()
        self._denied_exec: set[str] = set()

    @property
    def owner_id(self) -> str:
        return self._owner_id

    @property
    def max_capability_grants(self) -> int:
        return self._max_capability_grants

    @property
    @_policy_locked
    def policy_generation(self) -> int:
        return self._policy_generation

    def _advance_generation(self) -> None:
        self._policy_generation += 1

    # ---- trust management ----
    @_policy_locked
    def trust(self, subject: str) -> None:
        changed = subject in self._denied_exec or subject not in self._trusted_exec
        self._denied_exec.discard(subject)
        self._trusted_exec.add(subject)
        if changed:
            self._advance_generation()

    @_policy_locked
    def revoke_trust(self, subject: str) -> None:
        if subject in self._trusted_exec:
            self._trusted_exec.discard(subject)
            self._advance_generation()

    @_policy_locked
    def deny(self, subject: str) -> None:
        changed = subject in self._trusted_exec or subject not in self._denied_exec
        self._trusted_exec.discard(subject)
        self._denied_exec.add(subject)
        if changed:
            self._advance_generation()

    @_policy_locked
    def is_trusted(self, subject: str) -> bool:
        return subject in self._trusted_exec

    @_policy_locked
    def set_capability_grant(self, grant: CapabilityGrant) -> int:
        if not isinstance(grant, CapabilityGrant):
            raise TypeError("grant must be a CapabilityGrant")
        key = (grant.requester_owner, grant.requester_generation, grant.capability_id,
               grant.subject_owner, grant.subject_id, grant.subject_generation)
        current = self._capability_grants.get(key)
        if current == grant.outcome:
            return self._policy_generation
        if current is None and len(self._capability_grants) >= self.max_capability_grants:
            raise ValueError("capability grant capacity backpressure")
        self._capability_grants[key] = grant.outcome
        self._advance_generation()
        return self._policy_generation

    @_policy_locked
    def revoke_capability_grant(self, grant: CapabilityGrant) -> int:
        if not isinstance(grant, CapabilityGrant):
            raise TypeError("grant must be a CapabilityGrant")
        key = (grant.requester_owner, grant.requester_generation, grant.capability_id,
               grant.subject_owner, grant.subject_id, grant.subject_generation)
        if key in self._capability_grants:
            del self._capability_grants[key]
            self._advance_generation()
        return self._policy_generation

    # ---- query ----
    @_policy_locked
    def query(self, point: str, *, obj_type: str = "", rights: int = 0,
              persona: str = "", job_profile: str = "", subject: str = "",
              inputs: dict[str, Any] | None = None) -> PolicyReply:
        inps = dict(inputs or {})
        inps.setdefault("point", point)
        inps.setdefault("obj_type", obj_type)
        inps.setdefault("rights", rights)
        inps.setdefault("persona", persona)
        inps.setdefault("job_profile", job_profile)
        inps.setdefault("subject", subject)

        if point == "PO_OPEN":
            if rights == 0 and not obj_type:
                reply = PolicyReply("DEFER", "policy.PO_OPEN.missing_rights", 0,
                                    "no rights/obj_type declared")
            else:
                reply = PolicyReply("ALLOW", "policy.PO_OPEN.default", 5000,
                                    "open permitted by default")
        elif point == "PO_EXEC":
            if subject and subject in self._denied_exec:
                reply = PolicyReply("DENY", "policy.PO_EXEC.denied", 0,
                                    "subject explicitly denied")
            elif (subject and subject in self._trusted_exec) or persona == "trusted" \
                    or job_profile == "trusted":
                reply = PolicyReply("ALLOW", "policy.PO_EXEC.trusted", 5000,
                                    "trusted subject/persona")
            else:
                reply = PolicyReply("DEFER", "policy.PO_EXEC.unverified", 0,
                                    "subject not verified; defer to caller")
        elif point == "PO_RESERVE":
            reply = PolicyReply("ALLOW", "policy.PO_RESERVE.default", 5000,
                                "reserve permitted; resmgr enforces capacity")
        elif point in ("PO_OBJECT_CREATE", "PO_HANDLE_GRANT"):
            if obj_type and rights:
                reply = PolicyReply("ALLOW", f"policy.{point}.default", 5000,
                                    "object/handle operation allowed by explicit baseline rule")
            else:
                reply = PolicyReply("DEFER", f"policy.{point}.incomplete", 0,
                                    "object type and rights are required")
        elif point in ("PO_HANDLE_USE", "PO_HANDLE_CLOSE"):
            if rights:
                reply = PolicyReply("ALLOW", f"policy.{point}.default", 5000,
                                    "handle operation allowed; HandleTable enforces rights and state")
            else:
                reply = PolicyReply("DEFER", f"policy.{point}.missing_rights", 0,
                                    "handle rights are required")
        elif point == "PO_MEM_ALLOC":
            if obj_type == "shm" and rights:
                reply = PolicyReply("ALLOW", "policy.PO_MEM_ALLOC.default", 5000,
                                    "software memory allocation allowed; service quota still applies")
            else:
                reply = PolicyReply("DEFER", "policy.PO_MEM_ALLOC.incomplete", 0,
                                    "shared-memory type and rights are required")
        elif point == "PO_MEM_FREE":
            if obj_type == "shm" and rights:
                reply = PolicyReply("ALLOW", "policy.PO_MEM_FREE.default", 5000,
                                    "shared-memory release allowed; finalizer owns reclamation")
            else:
                reply = PolicyReply("DEFER", "policy.PO_MEM_FREE.incomplete", 0,
                                    "shared-memory handle context is required")
        elif point == "PO_FS_STAT":
            reply = PolicyReply("ALLOW", "policy.PO_FS_STAT.default", 5000,
                                "sandbox metadata query allowed; filesystem service confines paths")
        elif point == "PO_JOB_DESTROY":
            if inputs.get("job_id"):
                reply = PolicyReply("ALLOW", "policy.PO_JOB_DESTROY.default", 5000,
                                    "job revocation allowed by explicit baseline rule")
            else:
                reply = PolicyReply("DEFER", "policy.PO_JOB_DESTROY.missing_job", 0,
                                    "job identity is required")
        elif point.startswith(("PO_WINDOW_", "PO_WORKSPACE_")):
            if point not in CAPABILITY_POLICY_POINTS:
                reply = PolicyReply("DEFER", f"policy.{point}.unregistered", 0,
                                    "capability point is not registered")
                grant_values = None
            else:
                grant_values = (
                    inps.get("requester_owner"), inps.get("requester_generation"), point,
                    inps.get("subject_owner"), inps.get("subject_id"), inps.get("subject_generation"),
                )
                grant_outcome = None
                if (isinstance(grant_values[0], str) and isinstance(grant_values[1], int)
                        and not isinstance(grant_values[1], bool)
                        and isinstance(grant_values[3], str) and isinstance(grant_values[4], str)
                        and isinstance(grant_values[5], int) and not isinstance(grant_values[5], bool)):
                    grant_outcome = self._capability_grants.get(grant_values)
                if grant_outcome == PolicyGrantOutcome.ALLOW:
                    reply = PolicyReply("ALLOW", f"policy.{point}.grant.allow", 5000,
                                        "exact capability grant matched")
                elif grant_outcome == PolicyGrantOutcome.DENY:
                    reply = PolicyReply("DENY", f"policy.{point}.grant.deny", 0,
                                        "exact capability grant explicitly denied")
                else:
                    reply = PolicyReply("DEFER", f"policy.{point}.ungranted", 0,
                                        "no exact capability grant matched")
        elif point.startswith("PO_"):
            reply = PolicyReply("DEFER", f"policy.{point}.unimplemented", 0,
                                "policy point not yet implemented")
        else:
            reply = PolicyReply("ALLOW", "policy.default.allow", 5000,
                                "unknown point defaults to allow")

        reply.policy_generation = self._policy_generation
        reply.decision_id = uuid.uuid4().hex
        reply.policy_owner = self.owner_id
        inps["policy_owner"] = reply.policy_owner
        inps["policy_generation"] = reply.policy_generation
        inps["decision_id"] = reply.decision_id
        self._record(point, reply, inps)
        return reply

    def _record(self, point: str, reply: PolicyReply, inputs: dict[str, Any]) -> None:
        self.last_decision_append = append_decision_record(
            self.decision_sink, actor=self.owner_id, rule=reply.policy_id,
            trigger=point, from_state="query", to_state=reply.decision,
            inputs=inputs, result=reply.decision,
            reversible=(reply.decision != "DENY"), policy_id=reply.policy_id,
        )
