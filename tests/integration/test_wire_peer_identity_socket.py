"""Real AF_UNIX + SO_PEERCRED integration; disposable VM only, never daily host."""
from __future__ import annotations

import os
import stat

from runtime.contract.gate import GateCall
from runtime.mainspace import Mainspace
from runtime.wire.guest import WireGuest
from runtime.wire.host import WireHost
from runtime.wire.identity import SameUidPeerIdentityPolicy


class RecordingMainspace(Mainspace):
    def __init__(self):
        super().__init__()
        self.seen_jobs = []

    def gate(self, call, job_id="", persona=""):
        self.seen_jobs.append((job_id, dict(self.job_context.get(job_id, {})), call.persona_tag))
        return super().gate(call, job_id=job_id, persona=persona)


def test_real_unix_peer_is_bound_to_kernel_uid_scoped_connection_job(tmp_path):
    ms = RecordingMainspace()
    socket_path = tmp_path / "wire.sock"
    host = WireHost(ms, str(socket_path), identity_policy=SameUidPeerIdentityPolicy(ms))
    host.start()
    try:
        socket_stat = os.lstat(socket_path)
        assert stat.S_ISSOCK(socket_stat.st_mode)
        assert socket_stat.st_uid == os.geteuid()
        assert stat.S_IMODE(socket_stat.st_mode) == 0o600

        guest = WireGuest(str(socket_path))
        guest.connect()
        try:
            # Unknown service is sufficient: reaching Gate proves identity was bound first.
            guest.call(GateCall(gate_id=0x7FFFFFFF, method=1, persona_tag=0xDEADBEEF))
        finally:
            guest.close()

        assert len(ms.seen_jobs) == 1
        job_id, context, supplied_persona_tag = ms.seen_jobs[0]
        assert job_id.startswith("wire:")
        assert context["tenant_id"] == f"local-uid:{os.geteuid()}"
        assert context["persona_id"] == f"local-uid:{os.geteuid()}"
        assert supplied_persona_tag == 0xDEADBEEF
        assert host.stop(timeout_s=2.0) is True
        assert job_id not in ms.jobs
    finally:
        host.stop(timeout_s=2.0)
