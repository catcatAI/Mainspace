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
    # Read-only: L5 需要 kernel 支援 seccomp + user notification（非本進程自身啟用）。
    # 1) 檢查 kernel config 是否編譯 seccomp filter。
    cfg_candidates = [Path("/proc/config.gz")] + sorted(Path("/boot").glob("config-*"))
    cfg_text = ""
    for c in cfg_candidates:
        try:
            if c.name == "config.gz":
                import gzip
                with gzip.open(c, "rt") as f:
                    cfg_text = f.read()
                break
            elif c.exists():
                cfg_text = c.read_text()
                break
        except OSError:
            continue
    if cfg_text:
        has_seccomp = "CONFIG_SECCOMP=y" in cfg_text
        has_filter = "CONFIG_SECCOMP_FILTER=y" in cfg_text
        if has_seccomp and has_filter:
            return True, "kernel supports seccomp+filter (user-notif available)"
        return False, f"seccomp={has_seccomp} filter={has_filter}"
    # fallback: 檢查 /proc/self/status 的 Seccomp 行（至少表示介面存在）
    try:
        txt = Path("/proc/self/status").read_text()
    except OSError as e:
        return False, f"unreadable: {e}"
    for line in txt.splitlines():
        if line.startswith("Seccomp:"):
            return True, f"seccomp interface present (self={line.split(':',1)[1].strip()})"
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


def _hwmon() -> tuple[bool, str]:
    p = Path("/sys/class/hwmon")
    if not p.is_dir():
        return False, "no /sys/class/hwmon"
    count = sum(1 for x in p.iterdir() if x.is_dir())
    if count == 0:
        return False, "no hwmon devices"
    return True, f"devices={count}"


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
    "hwmon": _hwmon,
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
