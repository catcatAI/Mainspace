"""Pure/fake peer identity policy tests; no AF_UNIX socket is created."""
from __future__ import annotations

import socket
import struct

import pytest

import runtime.wire.identity as identity_module
from runtime.contract.gate import GateCall, GateResult
from runtime.wire.framing import frame_gate_call, unframe_gate_result
from runtime.wire.host import WireHost
from runtime.wire.identity import (
    PeerIdentityError, SameUidPeerIdentityPolicy,
)


class FakeMainspace:
    def __init__(self):
        self.created = []
        self.destroyed = []
        self.draining = []
        self.calls = []
    def create_job(self, job_id, *, tenant_id=None, persona_id=None):
        self.created.append((job_id, tenant_id, persona_id))
    def begin_job_drain(self, job_id):
        self.draining.append(job_id)
        return True
    def destroy_job(self, job_id, timeout_s=0.0):
        self.destroyed.append((job_id, timeout_s))
        return True
    def gate(self, call, *, job_id):
        self.calls.append((call, job_id))
        return GateResult(status=0, aux=77, payload=b"ok")


class FakePeerSocket:
    def __init__(self, pid=123, uid=1000, gid=1000, raw=None):
        self.raw = struct.pack("3i", pid, uid, gid) if raw is None else raw
        self.closed = False
    def getsockopt(self, level, option, size):
        assert level == socket.SOL_SOCKET
        assert size == struct.calcsize("3i")
        return self.raw
    def recv(self, size): return b""
    def close(self): self.closed = True


def test_peer_identity_uses_kernel_credentials_and_creates_unique_connection_jobs():
    ms = FakeMainspace()
    policy = SameUidPeerIdentityPolicy(ms, expected_uid=1000)
    one = policy.bind(FakePeerSocket(pid=11, uid=1000, gid=20))
    two = policy.bind(FakePeerSocket(pid=12, uid=1000, gid=20))
    assert one.credentials.pid == 11 and one.credentials.uid == 1000
    assert one.job_id != two.job_id
    assert all(item[1:] == ("local-uid:1000", "local-uid:1000") for item in ms.created)
    assert policy.release(one) is True
    assert ms.destroyed == [(one.job_id, 0.0)]


def test_peer_identity_rejects_uid_mismatch_before_creating_job():
    ms = FakeMainspace()
    policy = SameUidPeerIdentityPolicy(ms, expected_uid=1000)
    with pytest.raises(PeerIdentityError, match="UID"):
        policy.bind(FakePeerSocket(uid=1001))
    assert not ms.created


def test_peer_identity_rejects_malformed_kernel_credentials():
    policy = SameUidPeerIdentityPolicy(FakeMainspace(), expected_uid=1000)
    with pytest.raises(PeerIdentityError, match="invalid size"):
        policy.bind(FakePeerSocket(raw=b"short"))


def test_peer_identity_fails_closed_when_so_peercred_is_unavailable(monkeypatch):
    ms = FakeMainspace()
    policy = SameUidPeerIdentityPolicy(ms, expected_uid=1000)
    monkeypatch.setattr(identity_module.socket, "SO_PEERCRED", None, raising=False)
    with pytest.raises(PeerIdentityError, match="unavailable"):
        policy.bind(FakePeerSocket())
    assert not ms.created


def test_wire_host_authenticates_before_gate_and_releases_connection_job():
    ms = FakeMainspace()
    policy = SameUidPeerIdentityPolicy(ms, expected_uid=1000)
    conn = FakePeerSocket(uid=1000)
    host = WireHost(ms, "unused", identity_policy=policy)
    host._handle_conn(conn)
    assert not ms.calls  # EOF immediately after authentication
    assert len(ms.created) == 1
    assert ms.destroyed == [(ms.created[0][0], 0.0)]
    assert conn.closed


def test_wire_host_rejects_unauthorized_peer_without_gate_dispatch():
    ms = FakeMainspace()
    policy = SameUidPeerIdentityPolicy(ms, expected_uid=1000)
    conn = FakePeerSocket(uid=1001)
    host = WireHost(ms, "unused", identity_policy=policy)
    host._handle_conn(conn)
    assert not ms.created and not ms.calls and not ms.destroyed
    assert conn.closed


def test_wire_host_start_requires_explicit_trusted_identity_policy():
    host = WireHost(FakeMainspace(), "/tmp/not-started.sock")
    with pytest.raises(RuntimeError, match="identity policy"):
        host.start()


def test_wire_host_closes_connection_job_gate_before_shutdown_socket_teardown():
    import threading

    class BlockingPeerSocket(FakePeerSocket):
        def __init__(self):
            super().__init__(uid=1000)
            self.entered = threading.Event()
            self.closed_event = threading.Event()
        def recv(self, size):
            self.entered.set()
            self.closed_event.wait(1.0)
            return b""
        def shutdown(self, how):
            self.closed_event.set()
        def close(self):
            self.closed = True
            self.closed_event.set()

    ms = FakeMainspace()
    policy = SameUidPeerIdentityPolicy(ms, expected_uid=1000)
    conn = BlockingPeerSocket()
    host = WireHost(ms, "unused", identity_policy=policy)
    worker = threading.Thread(target=host._handle_conn, args=(conn,), daemon=True)
    with host._conns_lock:
        host._workers.add(worker)
    worker.start()
    assert conn.entered.wait(0.5)
    job_id = ms.created[0][0]
    assert host.stop(timeout_s=0.5) is True
    assert ms.draining == [job_id]
    assert ms.destroyed == [(job_id, 0.0)]
    assert not worker.is_alive()


def test_gate_persona_tag_is_not_used_as_connection_identity():
    class OneFramePeer(FakePeerSocket):
        def __init__(self):
            super().__init__(uid=1000)
            self.incoming = bytearray(frame_gate_call(GateCall(persona_tag=0xDEADBEEF)))
            self.sent = bytearray()
        def recv(self, size):
            if not self.incoming: return b""
            chunk = bytes(self.incoming[:size])
            del self.incoming[:size]
            return chunk
        def send(self, data):
            self.sent.extend(data)
            return len(data)

    ms = FakeMainspace()
    policy = SameUidPeerIdentityPolicy(ms, expected_uid=1000)
    conn = OneFramePeer()
    host = WireHost(ms, "unused", job_id="shared-boot", identity_policy=policy)
    host._handle_conn(conn)
    assert len(ms.calls) == 1
    call, bound_job = ms.calls[0]
    assert call.persona_tag == 0xDEADBEEF  # ABI payload is preserved, not trusted as identity
    assert bound_job == ms.created[0][0]
    assert bound_job != "shared-boot"
    assert ms.created[0][1:] == ("local-uid:1000", "local-uid:1000")
    assert unframe_gate_result(bytes(conn.sent)).payload == b"ok"
