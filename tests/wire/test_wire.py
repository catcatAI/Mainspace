import os, tempfile, time, threading

from runtime.contract.gate import GateCall
from runtime.mainspace import Mainspace
from runtime.services.fs import FsService, GATE_FS, OPEN, READ, WRITE, CLOSE, SEEK, F_READ, F_WRITE, F_CREATE
from runtime.wire.host import WireHost
from runtime.wire.guest import WireGuest
from runtime.wire.identity import SameUidPeerIdentityPolicy


def test_wire_roundtrip():
    tmp = tempfile.mkdtemp()
    ms = Mainspace()
    fs = FsService(__import__("pathlib").Path(tmp) / "sandbox")
    ms.register_service(GATE_FS, fs.make_handler(ms))
    ms.create_job("guest")
    sock_path = os.path.join(tmp, "ms-test.sock")
    host = WireHost(ms, sock_path, identity_policy=SameUidPeerIdentityPolicy(ms))
    host.start()
    time.sleep(0.2)
    try:
        g = WireGuest(sock_path)
        g.connect()
        r1 = g.call(GateCall(gate_id=GATE_FS, method=OPEN,
                             args=[F_READ | F_WRITE | F_CREATE, 0, 0, 0],
                             payload=b"wire.txt"))
        assert r1.ok
        h = r1.handle_out
        g.call(GateCall(gate_id=GATE_FS, method=WRITE, args=[h, 0, 0, 0],
                        payload=b"hello wire"))
        g.call(GateCall(gate_id=GATE_FS, method=SEEK, args=[h, 0, 0, 0]))
        rd = g.call(GateCall(gate_id=GATE_FS, method=READ, args=[h, 100, 0, 0]))
        assert rd.payload == b"hello wire"
        g.call(GateCall(gate_id=GATE_FS, method=CLOSE, args=[h, 0, 0, 0]))
        g.close()
    finally:
        host.stop()