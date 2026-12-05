"""Runtime lifecycle state machine (software level only)."""

from enum import Enum


class RuntimeState(str, Enum):
    OFFLINE = "OFFLINE"
    BOOTING = "BOOTING"
    READY = "READY"
    DEGRADED = "DEGRADED"
    FAILED = "FAILED"
    DRAINING = "DRAINING"
    STOPPED = "STOPPED"
    STOPPED_UNCLEAN = "STOPPED_UNCLEAN"


# Allowed transitions. Key = from-state, value = set of to-states.
TRANSITIONS: dict[RuntimeState, set[RuntimeState]] = {
    RuntimeState.OFFLINE: {RuntimeState.BOOTING},
    RuntimeState.BOOTING: {RuntimeState.READY, RuntimeState.DEGRADED, RuntimeState.FAILED},
    RuntimeState.READY: {RuntimeState.DRAINING, RuntimeState.DEGRADED},
    RuntimeState.DEGRADED: {RuntimeState.DRAINING, RuntimeState.DEGRADED, RuntimeState.FAILED},
    RuntimeState.FAILED: {RuntimeState.BOOTING, RuntimeState.OFFLINE},
    RuntimeState.DRAINING: {RuntimeState.STOPPED, RuntimeState.STOPPED_UNCLEAN},
    RuntimeState.STOPPED: {RuntimeState.BOOTING, RuntimeState.OFFLINE},
    RuntimeState.STOPPED_UNCLEAN: {RuntimeState.BOOTING, RuntimeState.OFFLINE, RuntimeState.DRAINING},
}


def can_transition(src: RuntimeState, dst: RuntimeState) -> bool:
    return dst in TRANSITIONS.get(src, set())
