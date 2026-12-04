"""Phase 3 顯示整合（軟體層）：客體視窗 → surface → 顯示經紀。

軟體層，無 DRM/GPU 依賴。顯示經紀持有 surface、合成幀、回收。
主空間只授權建立（PO_GPU_SUBMIT）與追蹤 job 所有權；每幀不進主空間（I18）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional
import time
import uuid


# 幀預算（卷十二 §2.2）
FRAME_BUDGETS = {
    60: {"total_ms": 16.6, "compose_ms": 4.0, "app_ms": 11.0},
    120: {"total_ms": 8.3, "compose_ms": 2.0, "app_ms": 5.5},
    144: {"total_ms": 6.9, "compose_ms": 1.7, "app_ms": 4.5},
}
COMPOSE_BUDGET_RATIO = 0.25  # 合成不得超過預算的 25%


@dataclass
class Surface:
    surface_id: str
    job_id: str
    width: int
    height: int
    pixel_format: str = "rgba8"
    frame: bytes | None = None
    frame_generation: int = 0
    frame_ts: float = 0.0
    created_ts: float = field(default_factory=time.time)
    destroyed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "surface_id": self.surface_id,
            "job_id": self.job_id,
            "width": self.width,
            "height": self.height,
            "pixel_format": self.pixel_format,
            "frame_generation": self.frame_generation,
            "frame_bytes": len(self.frame) if self.frame else 0,
            "destroyed": self.destroyed,
        }


class DisplayBroker:
    """顯示經紀（軟體層）：管理 surface、合成、回收。"""

    def __init__(self, *, refresh_rate: int = 60) -> None:
        self.refresh_rate = refresh_rate if refresh_rate in FRAME_BUDGETS else 60
        self._surfaces: dict[str, Surface] = {}
        self._focus: str | None = None
        self._composite_count: int = 0
        self._last_composite_ts: float = 0.0
        # frame timing
        self._frame_times: list[float] = []  # ms per frame
        self._dropped_frames: int = 0
        self._overbudget_frames: int = 0
        # input-to-photon tracking
        self._input_events: dict[str, float] = {}  # event_id -> input_ts
        self._photon_times: list[float] = []  # ms input-to-photon
        # direct scanout
        self._direct_scanout: str | None = None  # surface_id with direct scanout

    def create_surface(self, job_id: str, width: int, height: int,
                       pixel_format: str = "rgba8") -> Surface:
        if width <= 0 or height <= 0:
            raise ValueError("invalid surface size")
        sid = str(uuid.uuid4())
        s = Surface(surface_id=sid, job_id=job_id, width=width, height=height,
                    pixel_format=pixel_format)
        self._surfaces[sid] = s
        return s

    def get_surface(self, surface_id: str) -> Surface | None:
        return self._surfaces.get(surface_id)

    def destroy_surface(self, surface_id: str) -> bool:
        s = self._surfaces.get(surface_id)
        if s is None or s.destroyed:
            return False
        s.destroyed = True
        s.frame = None
        return True

    def submit_frame(self, surface_id: str, frame: bytes,
                     ts: float | None = None) -> dict[str, Any]:
        s = self._surfaces.get(surface_id)
        if s is None or s.destroyed:
            return {"ok": False, "error": "surface not found or destroyed"}
        expected = s.width * s.height * 4  # rgba8
        if len(frame) != expected and s.pixel_format == "rgba8":
            return {"ok": False, "error": f"frame size mismatch: {len(frame)} != {expected}"}
        s.frame = frame
        s.frame_generation += 1
        s.frame_ts = ts if ts is not None else time.time()
        return {"ok": True, "generation": s.frame_generation}

    def set_focus(self, surface_id: str | None) -> bool:
        if surface_id is not None and surface_id not in self._surfaces:
            return False
        self._focus = surface_id
        return True

    def focus(self) -> str | None:
        return self._focus

    def recycle_job(self, job_id: str) -> int:
        """job 終止時回收其所有 surface。回傳回收數。"""
        n = 0
        for sid, s in list(self._surfaces.items()):
            if s.job_id == job_id and not s.destroyed:
                s.destroyed = True
                s.frame = None
                n += 1
        return n

    def composite(self) -> dict[str, Any]:
        """合成：回傳當前各 surface 的幀狀態（軟體層，不實際渲染）。"""
        self._composite_count += 1
        self._last_composite_ts = time.time()
        surfaces = []
        for s in self._surfaces.values():
            if s.destroyed:
                continue
            surfaces.append({
                "surface_id": s.surface_id,
                "job_id": s.job_id,
                "generation": s.frame_generation,
                "has_frame": s.frame is not None,
                "focused": s.surface_id == self._focus,
            })
        return {
            "composite_count": self._composite_count,
            "surface_count": len(surfaces),
            "surfaces": surfaces,
        }

    def frame_budget_ms(self) -> float:
        return FRAME_BUDGETS[self.refresh_rate]["total_ms"]

    def compose_budget_ms(self) -> float:
        return FRAME_BUDGETS[self.refresh_rate]["compose_ms"]

    def app_budget_ms(self) -> float:
        return FRAME_BUDGETS[self.refresh_rate]["app_ms"]

    def record_frame_time(self, ms: float) -> dict[str, Any]:
        """Record a frame's render time (ms). Track overbudget/dropped."""
        self._frame_times.append(ms)
        budget = self.frame_budget_ms()
        overbudget = ms > budget
        if overbudget:
            self._overbudget_frames += 1
        # drop if exceeds total budget
        dropped = False
        if ms > budget * 1.5:
            self._dropped_frames += 1
            dropped = True
        return {"ms": ms, "budget_ms": budget, "overbudget": overbudget,
                "dropped": dropped}

    def input_event(self, event_id: str, ts: float | None = None) -> None:
        """Record an input event timestamp for input-to-photon tracking."""
        self._input_events[event_id] = ts if ts is not None else time.time()

    def photon_out(self, event_id: str, ts: float | None = None) -> dict[str, Any]:
        """Record photon output for a tracked input event."""
        inp = self._input_events.pop(event_id, None)
        if inp is None:
            return {"ok": False, "reason": "unknown input event"}
        out_ts = ts if ts is not None else time.time()
        latency_ms = (out_ts - inp) * 1000.0
        self._photon_times.append(latency_ms)
        return {"ok": True, "event_id": event_id,
                "latency_ms": round(latency_ms, 2)}

    def input_to_photon_p99(self) -> float:
        if not self._photon_times:
            return 0.0
        sorted_times = sorted(self._photon_times)
        idx = int(len(sorted_times) * 0.99)
        idx = min(idx, len(sorted_times) - 1)
        return round(sorted_times[idx], 2)

    def enable_direct_scanout(self, surface_id: str) -> bool:
        """Enable direct scanout for a surface (fullscreen exclusive)."""
        s = self._surfaces.get(surface_id)
        if s is None or s.destroyed:
            return False
        self._direct_scanout = surface_id
        return True

    def disable_direct_scanout(self) -> None:
        self._direct_scanout = None

    def direct_scanout_surface(self) -> str | None:
        return self._direct_scanout

    def frame_stats(self) -> dict[str, Any]:
        if self._frame_times:
            avg = sum(self._frame_times) / len(self._frame_times)
        else:
            avg = 0.0
        return {
            "refresh_rate": self.refresh_rate,
            "frame_budget_ms": self.frame_budget_ms(),
            "compose_budget_ms": self.compose_budget_ms(),
            "frames_recorded": len(self._frame_times),
            "avg_frame_ms": round(avg, 2),
            "overbudget_frames": self._overbudget_frames,
            "dropped_frames": self._dropped_frames,
            "input_to_photon_p99_ms": self.input_to_photon_p99(),
            "direct_scanout": self._direct_scanout,
        }

    def list_surfaces(self, job_id: str | None = None) -> list[dict[str, Any]]:
        out = []
        for s in self._surfaces.values():
            if s.destroyed:
                continue
            if job_id is not None and s.job_id != job_id:
                continue
            out.append(s.to_dict())
        return out

    def stats(self) -> dict[str, Any]:
        alive = [s for s in self._surfaces.values() if not s.destroyed]
        return {
            "total_surfaces": len(self._surfaces),
            "alive_surfaces": len(alive),
            "composite_count": self._composite_count,
            "focus": self._focus,
            "frame_stats": self.frame_stats(),
        }


__all__ = ["Surface", "DisplayBroker"]