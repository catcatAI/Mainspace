import tempfile
from pathlib import Path

from runtime.supervisor import Supervisor
from runtime.state import RuntimeState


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


def test_machine_power_denied():
    with tempfile.TemporaryDirectory() as d:
        sup = Supervisor(Path(d))
        r = sup.power.request_machine_shutdown({"reason": "test"})
        assert r["accepted"] is False
        assert r["error"] == "MS_E_UNAVAILABLE"
