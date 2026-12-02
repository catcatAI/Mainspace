"""Policy module stub: query interface only; decisions are explainable."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PolicyReply:
    decision: str  # ALLOW / DENY / ALLOW_ONCE / DEFER
    policy_id: str
    ttl_ms: int


class PolicyModule:
    """Minimal in-process policy stub.

    Real policy runs out-of-process (see design/03-mainspace.md 3.1).
    This stub keeps the interface shape so callers do not depend on internals.
    """

    def query(self, point: str, obj_type: str = "", rights: int = 0,
              persona: str = "", job_profile: str = "") -> PolicyReply:
        # Conservative default: allow lifecycle/doctor, defer unknown privileged ops.
        if point in {"PO_OPEN", "PO_EXEC"}:
            return PolicyReply("ALLOW", f"policy.{point}.default", 5000)
        if point.startswith("PO_"):
            return PolicyReply("DEFER", f"policy.{point}.stub", 0)
        return PolicyReply("ALLOW", "policy.default.allow", 5000)
