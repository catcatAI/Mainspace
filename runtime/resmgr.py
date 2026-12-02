"""Resource manager stub: capacity/health as explainable placeholders."""

from __future__ import annotations


class ResMgr:
    def capacity(self) -> dict:
        # Software-level placeholder: no real device accounting yet.
        return {
            "available_bytes": None,
            "used_bytes": None,
            "reserved_bytes": None,
            "raw_capacity_bytes": None,
            "status": "unknown",
            "note": "capacity accounting not wired (software skeleton)",
        }

    def health(self) -> dict:
        return {
            "level": "unknown",
            "components": {},
            "note": "health aggregation not wired (software skeleton)",
        }
