import os
import tempfile
import time
from pathlib import Path

from runtime.supervisor import Supervisor
from runtime.state import RuntimeState
from runtime.wire.guest import WireGuest
from runtime.contract.gate import GateCall
from runtime.services.fs import GATE_FS, OPEN, READ, F_READ


def test_start_stop():
    with tempfile.TemporaryDirectory() as d:
        sup = Supervisor(Path(d))
        r = sup.start()
        assert r["ok"] is True
        assert sup.state in (RuntimeState.READY, RuntimeState.DEGRADED)
        s = sup.stop(mode="drain", reason="test")
        assert s["ok"] is True
        assert sup.state in (RuntimeState.STOPPED, RuntimeState.STOPPED_UNCLEAN)


def test_doctor_readonly():
    with tempfile.TemporaryDirectory() as d:
        sup = Supervisor(Path(d))
        doc = sup.doctor()
        assert "selfcheck" in doc
        assert "critical_ok" in doc


def test_restart():
    with tempfile.TemporaryDirectory() as d:
        sup = Supervisor(Path(d))
        sup.start()
        r = sup.restart()
        assert "start" in r
        assert r["start"]["ok"] is True
        sup.stop()


def test_wire_host_comes_up():
    with tempfile.TemporaryDirectory() as d:
        sup = Supervisor(Path(d))
        r = sup.start()
        assert r["ok"] is True
        assert sup.wire_host is not None
        # give listener a moment
        time.sleep(0.2)
        g = WireGuest(sup.socket_path)
        g.connect()
        # write a file into the fs sandbox then read it back via gate
        sb = Path(d) / "fs-sandbox"
        sb.mkdir(parents=True, exist_ok=True)
        (sb / "w.txt").write_text("hi")
        rr = g.call(GateCall(gate_id=GATE_FS, method=OPEN,
                             args=[F_READ, 0, 0, 0], payload=b"w.txt"))
        assert rr.ok
        rd = g.call(GateCall(gate_id=GATE_FS, method=READ,
                             args=[rr.handle_out, 100, 0, 0]))
        assert rd.payload == b"hi"
        g.close()
        sup.stop(mode="drain", reason="test")


def test_machine_power_denied():
    with tempfile.TemporaryDirectory() as d:
        sup = Supervisor(Path(d))
        r = sup.power.request_machine_shutdown({"reason": "test"})
        assert r["accepted"] is False
        assert r["error"] == "MS_E_NOTSUP"
