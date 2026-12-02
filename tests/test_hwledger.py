from runtime.hwledger import (ort_available, available_providers, resolve_device,
                              HardwareLedger, run_cpu_baseline_inference)


def test_ort_available():
    assert ort_available() is True


def test_available_providers():
    provs = available_providers()
    assert isinstance(provs, list)
    assert any("CPU" in p for p in provs)


def test_resolve_device_cpu():
    assert resolve_device("cpu") == "cpu"
    assert resolve_device("CUDA") in ("cuda", "cpu")  # may be cpu if no gpu
    assert resolve_device("unknown-thing") == "cpu"


def test_ledger_declare_and_measure():
    ledger = HardwareLedger()
    e = ledger.declare("inference", device="cpu", dtype="float32")
    assert e.state == "declared"
    assert e.device == "cpu"
    m = ledger.measure("inference", lambda: None)
    assert m.state == "measured"
    assert m.cost_ms >= 0
    assert ledger.get("inference").state == "measured"


def test_ledger_to_list():
    ledger = HardwareLedger()
    ledger.declare("f1", device="cpu")
    lst = ledger.to_list()
    assert len(lst) == 1
    assert lst[0]["feature"] == "f1"


def test_measured_only():
    ledger = HardwareLedger()
    ledger.declare("f1")
    ledger.declare("f2")
    ledger.measure("f1", lambda: None)
    assert len(ledger.measured_only()) == 1


def test_cpu_baseline():
    ms = run_cpu_baseline_inference()
    assert ms >= 0
