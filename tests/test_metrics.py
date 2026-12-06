import time
from runtime.metrics import MetricsCollector
from runtime.mainspace.manager import Mainspace
from runtime.services.fs import GATE_FS, OPEN, CLOSE, READ
from runtime.contract.gate import GateCall


def test_metrics_basic():
    m = MetricsCollector()
    m.record_gate_call(1, 0, 0, 1000)
    m.record_gate_call(1, 1, 4, 2000, "MS_E_RIGHTS")
    snap = m.snapshot()
    assert snap["total_calls"] == 2
    assert snap["total_errors"] == 1
    assert snap["gates"][1]["calls"] == 2
    assert snap["gates"][1]["errors"][4] == 1
    assert snap["error_distribution"]["MS_E_RIGHTS"] == 1


def test_metrics_sticky_cache():
    from runtime.contract.sticky import StickyCache
    sc = StickyCache()
    sc.bind(1, 1, gate_id=1, method=1)
    for _ in range(5):
        sc.lookup(1, 1)
    for cookie in (2, 3):
        sc.lookup(cookie, 1)
    m = MetricsCollector(sticky_cache=sc)
    snap = m.snapshot()
    assert snap["sticky"]["hit"] == 5
    assert snap["sticky"]["miss"] == 2


def test_metrics_latency_percentile():
    m = MetricsCollector()
    for v in [1000, 2000, 3000, 4000, 5000]:
        m.record_gate_call(1, 0, 0, v * 1000)
    p50 = m.latency_percentile(1, 0.5)
    assert p50 > 0
    snap = m.snapshot()
    assert snap["gates"][1]["p50_us"] > 0


def test_metrics_reset():
    m = MetricsCollector()
    m.record_gate_call(1, 0, 0, 100)
    m.reset()
    snap = m.snapshot()
    assert snap["total_calls"] == 0
    assert snap["gates"] == {}


def test_metrics_to_dict():
    m = MetricsCollector()
    m.record_gate_call(2, 0, 0)
    assert m.to_dict()["total_calls"] == 1


def test_mainspace_metrics_wiring():
    from runtime.services.fs import FsService
    import tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    ms = Mainspace(metrics=MetricsCollector())
    ms.register_service(GATE_FS, FsService(d).make_handler(ms))
    job = ms.create_job("j")
    h = ms.gate(GateCall(gate_id=GATE_FS, method=OPEN,
                          args=[1 | 2 | 4, 0, 0, 0], payload=b"t.txt"), job_id=job)
    assert h.handle_out > 0
    snap = ms.metrics.snapshot()
    assert snap["total_calls"] >= 1
    assert snap["gates"].get(GATE_FS, {}).get("calls", 0) >= 1


def test_mainspace_no_metrics_backward_compat():
    from runtime.services.fs import FsService
    import tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    ms = Mainspace()  # no metrics
    ms.register_service(GATE_FS, FsService(d).make_handler(ms))
    job = ms.create_job("j")
    r = ms.gate(GateCall(gate_id=GATE_FS, method=OPEN,
                         args=[1 | 2 | 4, 0, 0, 0], payload=b"t.txt"), job_id=job)
    assert r.handle_out > 0
    assert ms.metrics is None
