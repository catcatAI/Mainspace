"""Hardware sensors: read-only hwmon/EDAC/SMART inputs for the health face.

Software layer only.  Reads standard Linux sysfs interfaces (hwmon, EDAC, NVMe)
and produces normalised readings + health signals.  No hardware is modified.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


@dataclass
class SensorReading:
    """A single normalised sensor reading."""
    source: str          # "hwmon" | "edac" | "nvme"
    device: str          # e.g. "coretemp", "nvme0"
    label: str           # e.g. "temp1", "fan1", "ce_count"
    value: float
    unit: str            # "celsius" | "rpm" | "volts" | "count"
    path: str            # sysfs path read


# Default thresholds (conservative; design leaves tuning to resmgr)
_TEMP_YELLOW_C = 70.0
_TEMP_RED_C = 90.0


def _read_int(path: Path) -> int | None:
    try:
        return int(path.read_text().strip())
    except (OSError, ValueError):
        return None


def _read_str(path: Path) -> str | None:
    try:
        return path.read_text().strip()
    except OSError:
        return None


class SensorReader:
    """Read-only hardware sensor reader (hwmon + EDAC + NVMe)."""

    def __init__(self, *,
                 hwmon_root: str = "/sys/class/hwmon",
                 edac_root: str = "/sys/devices/system/edac/mc",
                 nvme_root: str = "/sys/class/nvme") -> None:
        self.hwmon_root = Path(hwmon_root)
        self.edac_root = Path(edac_root)
        self.nvme_root = Path(nvme_root)

    # ---- hwmon ----

    def read_hwmon(self) -> list[SensorReading]:
        out: list[SensorReading] = []
        if not self.hwmon_root.is_dir():
            return out
        for hw in sorted(self.hwmon_root.iterdir()):
            if not hw.is_dir():
                continue
            name = _read_str(hw / "name") or hw.name
            # temperatures
            for p in sorted(hw.glob("temp*_input")):
                raw = _read_int(p)
                if raw is None:
                    continue
                label = p.stem.replace("_input", "")
                out.append(SensorReading(
                    source="hwmon", device=name, label=label,
                    value=raw / 1000.0, unit="celsius", path=str(p),
                ))
            # fans
            for p in sorted(hw.glob("fan*_input")):
                raw = _read_int(p)
                if raw is None:
                    continue
                label = p.stem.replace("_input", "")
                out.append(SensorReading(
                    source="hwmon", device=name, label=label,
                    value=float(raw), unit="rpm", path=str(p),
                ))
            # voltages (in*_input)
            for p in sorted(hw.glob("in*_input")):
                raw = _read_int(p)
                if raw is None:
                    continue
                label = p.stem.replace("_input", "")
                out.append(SensorReading(
                    source="hwmon", device=name, label=label,
                    value=raw / 1000.0, unit="volts", path=str(p),
                ))
        return out

    # ---- EDAC ----

    def read_edac(self) -> list[SensorReading]:
        out: list[SensorReading] = []
        if not self.edac_root.is_dir():
            return out
        for mc in sorted(self.edac_root.iterdir()):
            if not mc.is_dir() or not mc.name.startswith("mc"):
                continue
            dev_name = mc.name
            for counter, unit_label in (("ce_count", "correctable_ecc"),
                                        ("ue_count", "uncorrectable_ecc")):
                p = mc / counter
                raw = _read_int(p)
                if raw is None:
                    continue
                out.append(SensorReading(
                    source="edac", device=dev_name, label=unit_label,
                    value=float(raw), unit="count", path=str(p),
                ))
        return out

    # ---- NVMe (temperature via hwmon already, but expose controller state) ----

    def read_nvme(self) -> list[SensorReading]:
        out: list[SensorReading] = []
        if not self.nvme_root.is_dir():
            return out
        for nv in sorted(self.nvme_root.iterdir()):
            if not nv.is_dir() or not nv.name.startswith("nvme"):
                continue
            # temperature may be exposed via hwmon child; skip duplicate
            # but record controller presence as a boolean-ish count (0/1)
            state_p = nv / "state"
            state = _read_str(state_p)
            if state is not None:
                out.append(SensorReading(
                    source="nvme", device=nv.name, label="controller_state",
                    value=1.0 if state.lower() == "live" else 0.0,
                    unit="count", path=str(state_p),
                ))
        return out

    def read_all(self) -> list[SensorReading]:
        return self.read_hwmon() + self.read_edac() + self.read_nvme()

    # ---- health signals ----

    def to_health_signals(self, readings: list[SensorReading] | None = None) -> dict[str, int]:
        """Convert readings into {key: severity} for HealthMonitor.report()."""
        if readings is None:
            readings = self.read_all()
        signals: dict[str, int] = {}
        for r in readings:
            if r.unit == "celsius":
                if r.value >= _TEMP_RED_C:
                    signals[f"temp.{r.device}.{r.label}"] = 2
                elif r.value >= _TEMP_YELLOW_C:
                    signals[f"temp.{r.device}.{r.label}"] = 1
                else:
                    signals[f"temp.{r.device}.{r.label}"] = 0
            elif r.unit == "count" and r.source == "edac":
                if "uncorrectable" in r.label and r.value > 0:
                    signals[f"edac.{r.device}.{r.label}"] = 2
                elif "correctable" in r.label and r.value > 100:
                    signals[f"edac.{r.device}.{r.label}"] = 1
                else:
                    signals[f"edac.{r.device}.{r.label}"] = 0
        return signals

    def feed_health(self, monitor: Any) -> dict[str, Any]:
        """Read all sensors and report into a HealthMonitor. Returns status."""
        readings = self.read_all()
        signals = self.to_health_signals(readings)
        for key, sev in signals.items():
            monitor.report(key, sev)
        return {
            "readings": [r.__dict__ for r in readings],
            "signals": signals,
            "count": len(readings),
        }


def smoke_sensors(*, reader: SensorReader | None = None) -> dict[str, Any]:
    """Smoke: read sensors, convert to health signals, verify at least hwmon present.

    A reader may be injected by tests so routine validation never needs host sysfs.
    The default remains the live host reader for an explicitly requested CLI smoke.
    """
    sr = reader if reader is not None else SensorReader()
    readings = sr.read_all()
    signals = sr.to_health_signals(readings)
    hwmon_count = sum(1 for r in readings if r.source == "hwmon")
    return {
        "ok": hwmon_count > 0,
        "hwmon_readings": hwmon_count,
        "edac_readings": sum(1 for r in readings if r.source == "edac"),
        "nvme_readings": sum(1 for r in readings if r.source == "nvme"),
        "total_readings": len(readings),
        "signals": signals,
        "sample": [r.__dict__ for r in readings[:5]],
    }


__all__ = ["SensorReading", "SensorReader", "smoke_sensors"]
