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


def test_resolve_torch_device_cpu():
    from runtime.hwledger import resolve_torch_device
    assert resolve_torch_device("cpu") == "cpu"
    assert resolve_torch_device("") == "cpu"
    assert resolve_torch_device(None) == "cpu"


def test_resolve_torch_device_unknown():
    from runtime.hwledger import resolve_torch_device
    # torch not installed in this env -> always cpu
    assert resolve_torch_device("cuda") == "cpu"
    assert resolve_torch_device("mps") == "cpu"


def test_compute_duty_bound():
    from runtime.hwledger import compute_duty_bound
    assert compute_duty_bound(50.0, 100.0) == 0.5
    assert compute_duty_bound(0.0, 100.0) == 0.0
    assert compute_duty_bound(100.0, 100.0) == 1.0
    assert compute_duty_bound(200.0, 100.0) == 1.0  # clamped
    assert compute_duty_bound(50.0, 0.0) == 0.0
    assert compute_duty_bound(50.0, -1.0) == 0.0


def test_predict_matmul_count():
    from runtime.hwledger import predict_matmul_count
    assert predict_matmul_count(0.5, 100) == 50
    assert predict_matmul_count(1.0, 100) == 100
    assert predict_matmul_count(0.0, 100) == 0
    assert predict_matmul_count(0.5, -5) == 0


def test_within_tolerance():
    from runtime.hwledger import within_tolerance
    assert within_tolerance(0.5, 0.505) is True
    assert within_tolerance(0.5, 0.52) is False
    assert within_tolerance(0.5, 0.495) is True


def test_downgrade_unmeasured():
    from runtime.hwledger import downgrade_unmeasured
    entries = [
        {"feature": "a", "state": "measured", "measured_at": 0},
        {"feature": "b", "state": "measured", "measured_at": 100},
        {"feature": "c", "state": "declared", "measured_at": 0},
    ]
    out = downgrade_unmeasured(entries)
    assert out[0]["state"] == "declared"
    assert out[1]["state"] == "measured"
    assert out[2]["state"] == "declared"


def test_build_hardware_axis():
    from runtime.hwledger import HardwareLedger, build_hardware_axis
    ledger = HardwareLedger()
    ledger.declare("feat1", device="cpu", dtype="float32")
    e = ledger.get("feat1")
    # measured but no measured_at -> downgraded
    e.state = "measured"
    e.measured_at = 0
    axis = build_hardware_axis(ledger)
    assert len(axis) == 1
    assert axis[0]["feature"] == "feat1"
    assert axis[0]["state"] == "declared"  # downgraded


def test_augment_catalog_with_hardware():
    from runtime.catalog import build_catalog, augment_catalog_with_hardware
    from runtime.hwledger import HardwareLedger
    cat = build_catalog()
    assert cat["hardware"] == []
    ledger = HardwareLedger()
    ledger.declare("feat2", device="cpu")
    cat2 = augment_catalog_with_hardware(cat, ledger)
    assert len(cat2["hardware"]) == 1
    assert cat2["hardware"][0]["feature"] == "feat2"
    # original unchanged
    assert cat["hardware"] == []


def test_catalog_hardware_render():
    from runtime.catalog import build_catalog, render_markdown, augment_catalog_with_hardware
    from runtime.hwledger import HardwareLedger
    cat = build_catalog()
    ledger = HardwareLedger()
    ledger.declare("feat3", device="cpu")
    e = ledger.get("feat3")
    e.measured_at = 999.0
    e.state = "measured"
    cat = augment_catalog_with_hardware(cat, ledger)
    md = render_markdown(cat)
    assert "## Hardware" in md
    assert "feat3" in md
