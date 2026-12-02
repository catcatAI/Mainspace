"""Power adapter: software-only by default; machine power is an explicit, denied capability.

This keeps "can do but not doing" honest: the interface exists, the
software-level shutdown path exists, but machine power actions are rejected
unless a future, authorized adapter is installed.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PowerCapability:
    software_shutdown: bool = True
    machine_shutdown: bool = False
    machine_reboot: bool = False
    reason: str = "machine power not enabled in software-level skeleton"


class PowerAdapter:
    def capability(self) -> PowerCapability:
        return PowerCapability()

    def request_runtime_shutdown(self, ctx: dict) -> dict:
        return {"accepted": True, "mode": "software", "ctx": ctx}

    def request_machine_shutdown(self, ctx: dict) -> dict:
        return {
            "accepted": False,
            "error": "MS_E_UNAVAILABLE",
            "reason": "machine power adapter not enabled",
            "available": ["software shutdown", "restart runtime"],
            "suggestion": "use ms-runtime stop (software level) instead",
        }

    def request_machine_reboot(self, ctx: dict) -> dict:
        return {
            "accepted": False,
            "error": "MS_E_UNAVAILABLE",
            "reason": "machine power adapter not enabled",
            "available": ["software restart", "restart runtime"],
            "suggestion": "use ms-runtime restart (software level) instead",
        }
