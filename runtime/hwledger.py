"""Phase 5.7 硬體能力帳（軟體層）：使用成熟 onnxruntime provider 偵測與量測。

- 單一裝置解析（resolve_device）：字串等於張量 placement。
- 能力量測：每功能 × 硬體的實測成本（CPU 對照組）。
- 目錄第三軸：requires.hardware（device/dtype/max_host_rss_mib/measured_at/state）。
- 沒量過的能力不得當成可用。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

try:
    import onnxruntime as _ort
    _ORT_AVAILABLE = True
except Exception:  # noqa: BLE001
    _ort = None
    _ORT_AVAILABLE = False


def ort_available() -> bool:
    return _ORT_AVAILABLE


def available_providers() -> list[str]:
    if not _ORT_AVAILABLE:
        return []
    try:
        return list(_ort.get_available_providers())
    except Exception:  # noqa: BLE001
        return []


def has_provider(name: str) -> bool:
    return name in available_providers()


def resolve_device(preferred: str = "cpu") -> str:
    """單一裝置解析：preferred 不可用時降回 cpu。"""
    preferred = (preferred or "cpu").lower()
    if preferred == "cpu":
        return "cpu"
    # map friendly names
    provs = [p.lower() for p in available_providers()]
    if preferred in ("cuda", "gpu"):
        if any("cuda" in p for p in provs):
            return "cuda"
        return "cpu"
    if preferred in ("directml",):
        if any("directml" in p for p in provs):
            return "directml"
        return "cpu"
    if preferred in ("coreml",):
        if any("coreml" in p for p in provs):
            return "coreml"
        return "cpu"
    # unknown -> cpu
    if preferred in provs:
        return preferred
    return "cpu"


def resolve_torch_device(preferred: str = "cpu") -> str:
    """單一裝置解析（resolve_torch_device）：字串等於張量 placement（I22）。

    preferred 不可用時降回 cpu。torch 未安裝時一律回 cpu。
    """
    preferred = (preferred or "cpu").strip().lower()
    if preferred in ("", "cpu"):
        return "cpu"
    try:
        import torch  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        return "cpu"
    try:
        if preferred in ("cuda", "gpu"):
            if torch.cuda.is_available():
                return "cuda"
            return "cpu"
        if preferred.startswith("cuda:"):
            idx = preferred.split(":", 1)[1]
            if torch.cuda.is_available() and int(idx) < torch.cuda.device_count():
                return preferred
            return "cpu"
        if preferred in ("mps",):
            if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
                return "mps"
            return "cpu"
        # direct passthrough if torch recognises it
        try:
            torch.device(preferred)
            return preferred
        except Exception:  # noqa: BLE001
            return "cpu"
    except Exception:  # noqa: BLE001
        return "cpu"


def compute_duty_bound(drm_cycles: float, ccs_cycles: float) -> float:
    """上限計算：drm-cycles / ccs-cycles 比值，暫停前算定。

    回傳 duty 比值（0..1）。ccs_cycles <= 0 時回 0.0。
    """
    if ccs_cycles is None or ccs_cycles <= 0:
        return 0.0
    ratio = drm_cycles / ccs_cycles
    if ratio < 0.0:
        ratio = 0.0
    if ratio > 1.0:
        ratio = 1.0
    return round(ratio, 6)


def predict_matmul_count(duty: float, base_count: int) -> int:
    """由 duty 比值預測 matmul 次數（base_count * duty）。"""
    if base_count < 0:
        base_count = 0
    if duty < 0:
        duty = 0.0
    if duty > 1:
        duty = 1.0
    return int(round(base_count * duty))


def within_tolerance(predicted: float, measured: float, tol: float = 0.01) -> bool:
    """預測值與實測值是否在 tol（預設 1 個百分點）內。"""
    return abs(predicted - measured) <= tol


@dataclass
class CapabilityEntry:
    feature: str
    device: str
    dtype: str
    max_host_rss_mib: float = 0.0
    measured_at: float = 0.0
    state: str = "declared"  # declared | measured
    cost_ms: float = 0.0
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "feature": self.feature, "device": self.device, "dtype": self.dtype,
            "max_host_rss_mib": self.max_host_rss_mib,
            "measured_at": self.measured_at, "state": self.state,
            "cost_ms": self.cost_ms, "notes": self.notes,
        }


class HardwareLedger:
    def __init__(self) -> None:
        self._entries: dict[str, CapabilityEntry] = {}

    def declare(self, feature: str, device: str = "cpu", dtype: str = "float32",
                max_host_rss_mib: float = 0.0, notes: str = "") -> CapabilityEntry:
        e = CapabilityEntry(feature=feature, device=resolve_device(device),
                            dtype=dtype, max_host_rss_mib=max_host_rss_mib,
                            state="declared", notes=notes)
        self._entries[feature] = e
        return e

    def measure(self, feature: str, fn, *args, **kwargs) -> CapabilityEntry:
        """執行 fn 並記錄實測成本與記憶體（以時間為代理）。"""
        e = self._entries.get(feature)
        if e is None:
            e = self.declare(feature)
        start = time.perf_counter()
        try:
            fn(*args, **kwargs)
            ok = True
        except Exception:  # noqa: BLE001
            ok = False
        dur_ms = (time.perf_counter() - start) * 1000.0
        e.cost_ms = round(dur_ms, 3)
        e.measured_at = time.time()
        e.state = "measured" if ok else "declared"
        if not ok:
            e.notes = (e.notes + " measurement failed").strip()
        return e

    def get(self, feature: str) -> CapabilityEntry | None:
        return self._entries.get(feature)

    def list_entries(self) -> list[CapabilityEntry]:
        return list(self._entries.values())

    def to_list(self) -> list[dict[str, Any]]:
        return [e.to_dict() for e in self._entries.values()]

    def measured_only(self) -> list[CapabilityEntry]:
        return [e for e in self._entries.values() if e.state == "measured"]

    def cpu_baseline_ms(self, work_fn) -> float:
        start = time.perf_counter()
        work_fn()
        return (time.perf_counter() - start) * 1000.0


def run_cpu_baseline_inference() -> float:
    """使用 onnxruntime 跑一個最小推論，回傳耗時 ms；作為 CPU 對照組。"""
    if not _ORT_AVAILABLE:
        return -1.0
    import numpy as np
    import onnx
    from onnx import helper, TensorProto
    A = helper.make_tensor_value_info("A", TensorProto.FLOAT, [4])
    B = helper.make_tensor_value_info("B", TensorProto.FLOAT, [4])
    C = helper.make_tensor_value_info("C", TensorProto.FLOAT, [4])
    node = helper.make_node("Add", ["A", "B"], ["C"])
    graph = helper.make_graph([node], "g", [A, B], [C])
    model = helper.make_model(graph, producer_name="baseline")
    import tempfile, os
    path = os.path.join(tempfile.mkdtemp(), "base.onnx")
    onnx.save(model, path)
    sess = _ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    x = np.ones(4, dtype=np.float32)
    start = time.perf_counter()
    for _ in range(10):
        sess.run(["C"], {"A": x, "B": x})
    return (time.perf_counter() - start) * 1000.0 / 10.0


def downgrade_unmeasured(entries: list) -> list:
    """state=measured 但 measured_at==0 的條目降回 declared。"""
    out = []
    for e in entries:
        d = dict(e) if isinstance(e, dict) else e.to_dict() if hasattr(e, "to_dict") else dict(e)
        if d.get("state") == "measured" and not d.get("measured_at"):
            d["state"] = "declared"
        out.append(d)
    return out


def build_hardware_axis(ledger: "HardwareLedger") -> list[dict[str, Any]]:
    """從 HardwareLedger 建立目錄第三軸 requires.hardware 列表。"""
    out = []
    for e in ledger.list_entries():
        d = e.to_dict()
        # normalise to requires.hardware schema
        out.append({
            "feature": d["feature"],
            "device": d["device"],
            "dtype": d["dtype"],
            "max_host_rss_mib": d["max_host_rss_mib"],
            "measured_at": d["measured_at"],
            "state": d["state"],
            "cost_ms": d["cost_ms"],
        })
    return downgrade_unmeasured(out)


def augment_catalog_with_hardware(cat: dict[str, Any], ledger: "HardwareLedger") -> dict[str, Any]:
    """將 HardwareLedger 的能力帳寫入 catalog['hardware']（第三軸）。"""
    cat = dict(cat)
    cat["hardware"] = build_hardware_axis(ledger)
    return cat




__all__ = ["ort_available", "available_providers", "has_provider", "resolve_device",
           "resolve_torch_device", "compute_duty_bound", "predict_matmul_count",
           "within_tolerance", "downgrade_unmeasured", "build_hardware_axis",
           "augment_catalog_with_hardware", "CapabilityEntry", "HardwareLedger",
           "run_cpu_baseline_inference"]
