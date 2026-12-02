"""Phase 5.6 AI 工作界面：契約 → ms.catalog + 綁定 + 文件 + 契約測試。

軟體層生成器：從 runtime/contract 與 runtime/services 內省產生結構化目錄，
供人或 AI 依目錄寫出可編譯程式。不需模型或硬體。
"""

from __future__ import annotations

import importlib
import inspect
import json
from typing import Any

from runtime.contract import (
    MsError, RETRYABLE, is_retryable,
    TrapClass, GateFlags, MS_GATE_ABI_MAJOR, MS_GATE_ABI_MINOR,
    MAX_DESC, MAX_IOVEC,
    HandleState, RIGHT_READ, RIGHT_WRITE,
)
from runtime.contract.handle import RIGHT_EXEC, RIGHT_MAP, RIGHT_GRANT, RIGHT_SEND, RIGHT_WAIT, RIGHT_SIGNAL, RIGHT_ADMIN, RIGHT_PIN
from runtime.contract.errors import _CODES
from runtime.hwledger import (build_hardware_axis, augment_catalog_with_hardware,
                              HardwareLedger, resolve_torch_device)

# gate id -> (name, module path)
_GATE_MODULES = {
    1: ("fs", "runtime.services.fs"),
    2: ("objects", "runtime.services.objects"),
    3: ("mem", "runtime.services.mem"),
}


def _collect_methods(mod) -> list[dict[str, Any]]:
    out = []
    for name, val in vars(mod).items():
        if isinstance(val, int) and name.isupper() and not name.startswith("_"):
            # skip flag constants (F_*) and gate id handled separately
            if (name.startswith("F_") or name.startswith("GATE_")
                    or name.startswith("RIGHT_") or name.startswith("MAX_")
                    or name.startswith("MS_") or name.startswith("DESC_")
                    or name.startswith("IOVEC")):
                continue
            out.append((name, val))
    # dedupe by value keeping first name
    seen = set()
    res = []
    for name, val in sorted(out, key=lambda x: x[1]):
        if val in seen:
            continue
        seen.add(val)
        res.append({"code": val, "name": name})
    return res


def _gate_name(gate_id: int) -> str:
    for gid, (name, _) in _GATES.items() if False else []:
        pass
    return {1: "fs", 2: "objects", 3: "mem"}.get(gate_id, f"gate_{gate_id}")


_GATES = {1: ("fs", "runtime.services.fs"), 2: ("objects", "runtime.services.objects"),
          3: ("mem", "runtime.services.mem")}


def build_catalog() -> dict[str, Any]:
    gates = []
    for gid, (gname, modpath) in sorted(_GATES.items()):
        mod = importlib.import_module(modpath)
        gate_const = getattr(mod, f"GATE_{gname.upper()}", gid)
        methods = _collect_methods(mod)
        gates.append({
            "id": gate_const,
            "name": gname,
            "module": modpath,
            "methods": methods,
        })

    errors = []
    for err in MsError:
        errors.append({
            "code": err.code,
            "name": err.value,
            "retryable": is_retryable(err),
        })
    errors.sort(key=lambda e: e["code"])

    rights = []
    right_names = {
        "RIGHT_READ": RIGHT_READ, "RIGHT_WRITE": RIGHT_WRITE, "RIGHT_EXEC": RIGHT_EXEC,
        "RIGHT_MAP": RIGHT_MAP, "RIGHT_GRANT": RIGHT_GRANT, "RIGHT_SEND": RIGHT_SEND,
        "RIGHT_WAIT": RIGHT_WAIT, "RIGHT_SIGNAL": RIGHT_SIGNAL, "RIGHT_ADMIN": RIGHT_ADMIN,
        "RIGHT_PIN": RIGHT_PIN,
    }
    for name, bit in right_names.items():
        rights.append({"bit": bit, "name": name, "shift": (bit.bit_length() - 1)})

    handle_states = [s.value for s in HandleState]
    trap_classes = [t.value for t in TrapClass]
    gate_flags = [{"name": f.name, "value": f.value} for f in GateFlags]

    return {
        "version": 1,
        "abi": {"major": MS_GATE_ABI_MAJOR, "minor": MS_GATE_ABI_MINOR},
        "limits": {"MAX_DESC": MAX_DESC, "MAX_IOVEC": MAX_IOVEC},
        "gates": gates,
        "errors": errors,
        "rights": rights,
        "handle_states": handle_states,
        "trap_classes": trap_classes,
        "gate_flags": gate_flags,
        "sticky": {"max_entries_default": 4096},
        "hardware": [],
    }


def render_markdown(cat: dict[str, Any]) -> str:
    lines = []
    lines.append("# ms.catalog (generated)")
    lines.append("")
    lines.append(f"ABI: {cat['abi']['major']}.{cat['abi']['minor']}")
    lines.append("")
    lines.append("## Gates")
    for g in cat["gates"]:
        lines.append(f"### {g['name']} (id={g['id']})")
        for m in g["methods"]:
            lines.append(f"- {m['code']}: {m['name']}")
        lines.append("")
    lines.append("## Errors")
    for e in cat["errors"]:
        r = " (retryable)" if e["retryable"] else ""
        lines.append(f"- {e['code']}: {e['name']}{r}")
    lines.append("")
    lines.append("## Rights")
    for r in cat["rights"]:
        lines.append(f"- bit {r['shift']}: {r['name']} ({r['bit']})")
    lines.append("")
    lines.append("## Handle states")
    lines.append(", ".join(cat["handle_states"]))
    lines.append("")
    lines.append("## Trap classes")
    lines.append(", ".join(cat["trap_classes"]))
    lines.append("")
    lines.append("## Hardware (requires.hardware)")
    hw = cat.get("hardware", [])
    if not hw:
        lines.append("(none measured)")
    else:
        for h in hw:
            lines.append(f"- {h['feature']}: device={h['device']} dtype={h['dtype']} "
                        f"state={h['state']} measured_at={h['measured_at']}")
    return "\n".join(lines) + "\n"


def catalog_to_json(cat: dict[str, Any]) -> str:
    return json.dumps(cat, ensure_ascii=False, indent=2)


def write_catalog(directory: str) -> dict[str, str]:
    import os
    os.makedirs(directory, exist_ok=True)
    cat = build_catalog()
    json_path = os.path.join(directory, "ms.catalog.json")
    md_path = os.path.join(directory, "ms.catalog.md")
    with open(json_path, "w", encoding="utf-8") as f:
        f.write(catalog_to_json(cat))
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(render_markdown(cat))
    return {"json": json_path, "markdown": md_path}


__all__ = ["build_catalog", "render_markdown", "catalog_to_json", "write_catalog",
           "augment_catalog_with_hardware", "build_hardware_axis", "HardwareLedger",
           "resolve_torch_device"]
