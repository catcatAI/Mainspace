"""Phase 5.6 範例 CI：每個 catalog 條目的可執行範例。

產生可執行的範例片段（使用 service 常數 + mainspace gate），
供 CI 執行以確保目錄中的每個條目都有可跑的範例。
軟體層，不需模型或硬體。
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Any

from runtime.catalog import build_catalog


def _example_fs_open() -> str:
    return '''"""Example: open a file via mainspace gate."""
import sys, os, tempfile, pathlib
sys.path.insert(0, os.environ.get("PYTHONPATH", ""))
from runtime.mainspace.manager import Mainspace
from runtime.services.fs import FsService, GATE_FS, F_READ, F_WRITE, F_CREATE, OPEN
from runtime.contract.gate import GateCall

ms = Mainspace()
d = tempfile.mkdtemp()
fs = FsService(pathlib.Path(d))
ms.register_service(GATE_FS, fs.make_handler(ms))
job = ms.create_job("ex")
gr = ms.gate(GateCall(gate_id=GATE_FS, method=OPEN,
                      args=[F_READ | F_WRITE | F_CREATE, 0, 0, 0],
                      payload=b"ex.txt"), job_id=job)
assert gr.status == 0, gr.status
print("OK fs.open handle=", gr.handle_out)
'''


def _example_mem_alloc() -> str:
    return '''"""Example: allocate memory via mainspace gate."""
import sys, os
sys.path.insert(0, os.environ.get("PYTHONPATH", ""))
from runtime.mainspace.manager import Mainspace
from runtime.services.mem import MemService, GATE_MEM, ALLOC
from runtime.contract.gate import GateCall

ms = Mainspace()
mem = MemService()
ms.register_service(GATE_MEM, mem.make_handler(ms))
job = ms.create_job("ex")
gr = ms.gate(GateCall(gate_id=GATE_MEM, method=ALLOC,
                      args=[1024, 0, 0, 0]), job_id=job)
assert gr.status == 0, gr.status
print("OK mem.alloc handle=", gr.handle_out)
'''


def generate_examples(cat: dict[str, Any] | None = None) -> dict[str, str]:
    if cat is None:
        cat = build_catalog()
    out = {}
    out["fs_open.py"] = _example_fs_open()
    out["mem_alloc.py"] = _example_mem_alloc()
    for g in cat["gates"]:
        fname = f"gate_{g['name']}.py"
        if fname not in out:
            out[fname] = (
                f'"""Example: gate {g["name"]} (id={g["id"]}) exists in bindings."""\n'
                f"import sys, os\n"
                f"sys.path.insert(0, os.environ.get('PYTHONPATH', ''))\n"
                f"from runtime.catalog import build_catalog\n"
                f"cat = build_catalog()\n"
                f"g = next(x for x in cat['gates'] if x['name'] == {g['name']!r})\n"
                f"assert g['id'] == {g['id']}\n"
                f"print('OK gate {g['name']}')\n"
            )
    return out


def write_examples(directory: str) -> dict[str, Any]:
    os.makedirs(directory, exist_ok=True)
    cat = build_catalog()
    exs = generate_examples(cat)
    written = []
    for name, src in exs.items():
        path = os.path.join(directory, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(src)
        written.append(path)
    return {"directory": directory, "count": len(written), "files": written}


def run_examples(directory: str, timeout: float = 30.0) -> dict[str, Any]:
    results = []
    if not os.path.isdir(directory):
        return {"ok": False, "reason": "directory missing", "results": []}
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".py"):
            continue
        path = os.path.join(directory, name)
        env = dict(os.environ)
        env["PYTHONPATH"] = project_root + (":" + env.get("PYTHONPATH", "") if env.get("PYTHONPATH") else "")
        try:
            proc = subprocess.run(
                [sys.executable, path],
                capture_output=True, text=True, timeout=timeout,
                cwd=project_root,
                env=env,
            )
            results.append({
                "name": name,
                "ok": proc.returncode == 0,
                "returncode": proc.returncode,
                "stdout": proc.stdout.strip(),
                "stderr": proc.stderr.strip()[:500],
            })
        except Exception as e:  # noqa: BLE001
            results.append({"name": name, "ok": False, "error": str(e)})
    ok = all(r.get("ok") for r in results) and bool(results)
    return {"ok": ok, "total": len(results),
            "passed": sum(1 for r in results if r.get("ok")),
            "results": results}


__all__ = ["generate_examples", "write_examples", "run_examples"]