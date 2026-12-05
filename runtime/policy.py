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
from pathlib import Path
from typing import Any

from runtime.diag import decision_record


def _policy_locked(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


@dataclass
class PolicyReply:
    decision: str  # ALLOW / DENY / ALLOW_ONCE / DEFER
    policy_id: str
    ttl_ms: int
    reason: str = ""


class PolicyModule:
    def __init__(self, decisions_path: Path | None = None) -> None:
        self._lock = threading.RLock()
        self.decisions_path = decisions_path
        self._trusted_exec: set[str] = set()
        self._denied_exec: set[str] = set()

    # ---- trust management ----
    @_policy_locked
    def trust(self, subject: str) -> None:
        self._denied_exec.discard(subject)
        self._trusted_exec.add(subject)

    @_policy_locked
    def revoke_trust(self, subject: str) -> None:
        self._trusted_exec.discard(subject)

    @_policy_locked
    def deny(self, subject: str) -> None:
        self._trusted_exec.discard(subject)
        self._denied_exec.add(subject)

    @_policy_locked
    def is_trusted(self, subject: str) -> bool:
        return subject in self._trusted_exec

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
        elif point.startswith("PO_"):
            reply = PolicyReply("DEFER", f"policy.{point}.unimplemented", 0,
                                "policy point not yet implemented")
        else:
            reply = PolicyReply("ALLOW", "policy.default.allow", 5000,
                                "unknown point defaults to allow")

        self._record(point, reply, inps)
        return reply

    def _record(self, point: str, reply: PolicyReply, inputs: dict[str, Any]) -> None:
        if self.decisions_path is None:
            return
        try:
            decision_record(
                self.decisions_path,
                actor="policy.module",
                rule=reply.policy_id,
                trigger=point,
                from_state="query",
                to_state=reply.decision,
                inputs=inputs,
                result=reply.decision,
                reversible=(reply.decision != "DENY"),
                policy_id=reply.policy_id,
            )
        except Exception:  # noqa: BLE001
            pass
