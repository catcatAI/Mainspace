"""Trusted Unix peer identity binding for WireHost connections.

Peer credentials are kernel supplied. GateCall fields are never identity.
This is a same-effective-UID local transport policy, not OS process isolation.
"""
from __future__ import annotations

import os
import socket
import struct
import uuid
from dataclasses import dataclass
from typing import Any


class PeerIdentityError(PermissionError):
    """The connected peer cannot be authenticated by the configured policy."""


@dataclass(frozen=True)
class PeerCredentials:
    pid: int
    uid: int
    gid: int


@dataclass(frozen=True)
class ConnectionIdentity:
    job_id: str
    tenant_id: str
    persona_id: str
    credentials: PeerCredentials


class SameUidPeerIdentityPolicy:
    """Bind each accepted AF_UNIX connection to a fresh Mainspace job.

    Only peers whose kernel-reported UID matches ``expected_uid`` are admitted.
    Each connection receives a unique job/handle table; tenant/persona metadata
    is derived solely from the authenticated UID.
    """

    def __init__(self, mainspace: Any, *, expected_uid: int | None = None) -> None:
        uid = os.geteuid() if expected_uid is None else expected_uid
        if not isinstance(uid, int) or isinstance(uid, bool) or uid < 0:
            raise ValueError("expected_uid must be a non-negative integer")
        self.mainspace = mainspace
        self.expected_uid = uid

    @staticmethod
    def read_peer_credentials(conn: Any) -> PeerCredentials:
        option = getattr(socket, "SO_PEERCRED", None)
        if option is None:
            raise PeerIdentityError("SO_PEERCRED is unavailable; refusing unauthenticated peer")
        try:
            raw = conn.getsockopt(socket.SOL_SOCKET, option, struct.calcsize("3i"))
        except (AttributeError, OSError, TypeError) as exc:
            raise PeerIdentityError("unable to obtain kernel peer credentials") from exc
        if not isinstance(raw, (bytes, bytearray)) or len(raw) != struct.calcsize("3i"):
            raise PeerIdentityError("kernel peer credentials have an invalid size")
        pid, uid, gid = struct.unpack("3i", raw)
        if pid <= 0 or uid < 0 or gid < 0:
            raise PeerIdentityError("kernel peer credentials contain invalid values")
        return PeerCredentials(pid=pid, uid=uid, gid=gid)

    def bind(self, conn: Any) -> ConnectionIdentity:
        credentials = self.read_peer_credentials(conn)
        if credentials.uid != self.expected_uid:
            raise PeerIdentityError("peer UID is not authorized by the local WireHost policy")
        job_id = f"wire:{uuid.uuid4()}"
        principal = f"local-uid:{credentials.uid}"
        self.mainspace.create_job(job_id, tenant_id=principal, persona_id=principal)
        return ConnectionIdentity(job_id, principal, principal, credentials)

    def begin_drain(self, identity: ConnectionIdentity) -> bool:
        """Close Gate admission before WireHost tears down active connections."""
        return bool(self.mainspace.begin_job_drain(identity.job_id))

    def release(self, identity: ConnectionIdentity) -> bool:
        """Revoke the connection-scoped job after its worker has stopped dispatching."""
        return bool(self.mainspace.destroy_job(identity.job_id, timeout_s=0.0))
