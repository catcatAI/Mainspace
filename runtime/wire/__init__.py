"""契約線路（軟體層）：把 GateCall/GateResult 送到主空間並取回結果。"""

from runtime.wire.framing import (
    frame_gate_call, unframe_gate_call, frame_gate_result, unframe_gate_result,
    send_frame, recv_frame,
)
from runtime.wire.host import WireHost
from runtime.wire.guest import WireGuest
from runtime.wire.identity import (
    ConnectionIdentity, PeerCredentials, PeerIdentityError, SameUidPeerIdentityPolicy,
)

__all__ = [
    "frame_gate_call", "unframe_gate_call", "frame_gate_result", "unframe_gate_result",
    "send_frame", "recv_frame", "WireHost", "WireGuest",
    "ConnectionIdentity", "PeerCredentials", "PeerIdentityError",
    "SameUidPeerIdentityPolicy",
]
