"""Resource manager: software-level capacity/health accounting.

Uses psutil for read-only system metrics (memory, disk). No system state
is modified.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

try:
    import psutil
    _PSUTIL = True
except ImportError:  # pragma: no cover - psutil is a project dependency
    psutil = None  # type: ignore[assignment]
    _PSUTIL = False


class ResMgr:
    def capacity(self) -> dict:
        if not _PSUTIL:
            return {
                "available_bytes": None,
                "used_bytes": None,
                "reserved_bytes": None,
                "raw_capacity_bytes": None,
                "status": "unknown",
                "note": "psutil unavailable",
            }
        vm = psutil.virtual_memory()
        # disk: use the root filesystem (where sandbox/runtime lives)
        try:
            du = psutil.disk_usage("/")
        except OSError:
            du = None
        return {
            "available_bytes": vm.available,
            "used_bytes": vm.used,
            "reserved_bytes": None,
            "raw_capacity_bytes": vm.total,
            "disk_total_bytes": du.total if du else None,
            "disk_used_bytes": du.used if du else None,
            "disk_free_bytes": du.free if du else None,
            "status": "ok",
            "note": "software-level accounting via psutil",
        }

    def health(self) -> dict:
        if not _PSUTIL:
            return {"level": "unknown", "components": {}, "note": "psutil unavailable"}
        components: dict[str, Any] = {}
        try:
            components["cpu_percent"] = psutil.cpu_percent(interval=0.0)
        except Exception:  # noqa: BLE001
            components["cpu_percent"] = None
        try:
            components["memory_percent"] = psutil.virtual_memory().percent
        except Exception:  # noqa: BLE001
            components["memory_percent"] = None
        try:
            components["load_avg"] = os.getloadavg() if hasattr(os, "getloadavg") else None
        except OSError:
            components["load_avg"] = None
        # level heuristic: degraded if memory > 90%
        mem_pct = components.get("memory_percent") or 0
        level = "degraded" if mem_pct > 90 else "ok"
        return {"level": level, "components": components, "note": "software-level health"}