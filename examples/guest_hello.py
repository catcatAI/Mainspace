"""示範客體（軟體層）：透過 wire 呼叫主空間的 fs 服務。"""

from __future__ import annotations

import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from runtime.contract.gate import GateCall
from runtime.services.fs import GATE_FS, OPEN, READ, WRITE, CLOSE, F_READ, F_WRITE, F_CREATE
from runtime.wire.guest import WireGuest


def main() -> int:
    sock = os.environ.get("MS_SOCKET", "/tmp/ms-guest.sock")
    g = WireGuest(sock)
    # wait for host
    for _ in range(50):
        try:
            g.connect()
            break
        except (ConnectionRefusedError, FileNotFoundError):
            time.sleep(0.1)
    else:
        print("cannot connect to host", file=sys.stderr)
        return 1
    try:
        r1 = g.call(GateCall(gate_id=GATE_FS, method=OPEN,
                             args=[F_READ | F_WRITE | F_CREATE, 0, 0, 0],
                             payload=b"guest.txt"))
        print("OPEN", r1.status, "handle=", r1.handle_out)
        h = r1.handle_out
        w = g.call(GateCall(gate_id=GATE_FS, method=WRITE, args=[h, 0, 0, 0],
                            payload=b"hello from guest"))
        print("WRITE", w.status, "bytes=", w.aux)
        rd = g.call(GateCall(gate_id=GATE_FS, method=READ, args=[h, 100, 0, 0]))
        print("READ", rd.status, "data=", rd.payload)
        g.call(GateCall(gate_id=GATE_FS, method=CLOSE, args=[h, 0, 0, 0]))
        print("CLOSE ok")
    finally:
        g.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())