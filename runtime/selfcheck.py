"""Mechanism self-check: read-only probes. Never modifies system state."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any


def _probe(name: str, fn) -> dict[str, Any]:
    try:
        ok, detail = fn()
        return {"name": name, "available": bool(ok), "detail": detail}
    except Exception as e:  # noqa: BLE001 - probe must not crash supervisor
        return {"name": name, "available": False, "detail": f"error: {e}"}


def _cgroup_v2() -> tuple[bool, str]:
    p = Path("/sys/fs/cgroup/cgroup.controllers")
    if not p.exists():
        return False, "no /sys/fs/cgroup/cgroup.controllers"
    try:
        ctrl = p.read_text().strip()
    except OSError as e:
        return False, f"unreadable: {e}"
    return True, f"controllers={ctrl}"


def _psi() -> tuple[bool, str]:
    p = Path("/proc/pressure/memory")
    if not p.exists():
        return False, "no /proc/pressure/memory"
    try:
        first = p.read_text().splitlines()[0]
    except OSError as e:
        return False, f"unreadable: {e}"
    return True, first.strip()


def _seccomp() -> tuple[bool, str]:
    # Read-only: check kernel advertises seccomp via /proc/self/status.
    try:
        txt = Path("/proc/self/status").read_text()
    except OSError as e:
        return False, f"unreadable: {e}"
    for line in txt.splitlines():
        if line.startswith("Seccomp:"):
            val = line.split(":", 1)[1].strip()
            # 0=disabled,1=strict,2=filter
            ok = val in ("1", "2")
            return ok, f"seccomp={val}"
    return False, "no Seccomp line"


def _dri() -> tuple[bool, str]:
    p = Path("/dev/dri")
    if not p.exists():
        return False, "no /dev/dri"
    nodes = sorted(x.name for x in p.iterdir()) if p.is_dir() else []
    return True, f"nodes={nodes}"


def _zram() -> tuple[bool, str]:
    p = Path("/sys/block/zram0")
    if not p.exists():
        return False, "no /sys/block/zram0"
    return True, "present"


def _proc_pressure_cpu() -> tuple[bool, str]:
    p = Path("/proc/pressure/cpu")
    if not p.exists():
        return False, "no /proc/pressure/cpu"
    return True, "present"


PROBES = {
    "cgroup_v2": _cgroup_v2,
    "psi_memory": _psi,
    "psi_cpu": _proc_pressure_cpu,
    "seccomp": _seccomp,
    "dri": _dri,
    "zram": _zram,
}


def run_all() -> dict[str, Any]:
    results = {name: _probe(name, fn) for name, fn in PROBES.items()}
    critical = {"cgroup_v2", "psi_memory", "seccomp"}
    critical_ok = all(results[n]["available"] for n in critical)
    available_count = sum(1 for r in results.values() if r["available"])
    return {
        "results": results,
        "critical_ok": critical_ok,
        "available": available_count,
        "total": len(results),
        "available_list": [n for n, r in results.items() if r["available"]],
        "missing_list": [n for n, r in results.items() if not r["available"]],
    }
