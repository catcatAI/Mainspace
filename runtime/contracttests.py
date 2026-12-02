"""Phase 5.6 生成器：契約測試（contract tests）。

從 runtime/contract 與 runtime/services 內省產生 pytest 風格的契約測試，
用於 CI 漂移偵測：確保 ms.catalog / ms_bindings 與實際契約一致。
軟體層，不需模型或硬體。
"""

from __future__ import annotations

import os
from typing import Any

from runtime.catalog import build_catalog


def generate_contract_tests(cat: dict[str, Any] | None = None) -> str:
    if cat is None:
        cat = build_catalog()

    lines: list[str] = []
    lines.append("# Auto-generated contract tests (Phase 5.6). Do not edit by hand.")
    lines.append("import os, sys")
    lines.append("sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))")
    lines.append("")
    lines.append("from runtime.catalog import build_catalog")
    lines.append("")
    lines.append("")
    lines.append("def test_catalog_version():")
    lines.append(f"    cat = build_catalog()")
    lines.append(f"    assert cat['version'] == {cat['version']}")
    lines.append("")
    lines.append("def test_abi():")
    lines.append(f"    cat = build_catalog()")
    lines.append(f"    assert cat['abi']['major'] == {cat['abi']['major']}")
    lines.append(f"    assert cat['abi']['minor'] == {cat['abi']['minor']}")
    lines.append("")
    lines.append("def test_gate_count():")
    lines.append(f"    cat = build_catalog()")
    lines.append(f"    assert len(cat['gates']) == {len(cat['gates'])}")
    lines.append("")
    for g in cat["gates"]:
        lines.append(f"def test_gate_{g['name']}_methods():")
        lines.append(f"    cat = build_catalog()")
        lines.append(f"    g = next(x for x in cat['gates'] if x['name'] == {g['name']!r})")
        lines.append(f"    codes = {{m['code'] for m in g['methods']}}")
        codes = sorted({m["code"] for m in g["methods"]})
        lines.append(f"    assert {set(codes)!r} <= codes")
        lines.append("")
    lines.append("def test_errors_include_bad_handle():")
    lines.append("    cat = build_catalog()")
    lines.append("    names = {e['name'] for e in cat['errors']}")
    lines.append("    assert 'MS_E_BAD_HANDLE' in names")
    lines.append("")
    lines.append("def test_rights_present():")
    lines.append("    cat = build_catalog()")
    lines.append("    rnames = {r['name'] for r in cat['rights']}")
    lines.append("    assert 'RIGHT_READ' in rnames")
    lines.append("    assert 'RIGHT_WRITE' in rnames")
    lines.append("")
    lines.append("def test_handle_states_nonempty():")
    lines.append("    cat = build_catalog()")
    lines.append("    assert cat['handle_states']")
    lines.append("")
    lines.append("def test_bindings_drift():")
    lines.append("    # bindings module must match catalog (if present)")
    lines.append("    import os")
    lines.append("    bp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),")
    lines.append("                      '.runtime-state', 'bindings', 'ms_bindings.py')")
    lines.append("    if not os.path.exists(bp):")
    lines.append("        return  # bindings not generated; skip")
    lines.append("    import importlib.util")
    lines.append("    spec = importlib.util.spec_from_file_location('ms_bindings_ct', bp)")
    lines.append("    mod = importlib.util.module_from_spec(spec)")
    lines.append("    spec.loader.exec_module(mod)")
    lines.append("    cat = build_catalog()")
    lines.append("    assert getattr(mod, 'CATALOG_VERSION', None) == cat['version']")
    lines.append("")
    return "\n".join(lines)


def write_contract_tests(directory: str) -> dict[str, str]:
    os.makedirs(directory, exist_ok=True)
    cat = build_catalog()
    src = generate_contract_tests(cat)
    path = os.path.join(directory, "test_ms_contract.py")
    with open(path, "w", encoding="utf-8") as f:
        f.write(src)
    return {"path": path, "bytes": len(src.encode("utf-8"))}


def check_contract_tests(directory: str) -> dict[str, Any]:
    path = os.path.join(directory, "test_ms_contract.py")
    if not os.path.exists(path):
        return {"ok": False, "reason": "contract test file missing"}
    # basic syntax check
    with open(path, encoding="utf-8") as f:
        src = f.read()
    try:
        compile(src, path, "exec")
    except SyntaxError as e:
        return {"ok": False, "reason": f"syntax error: {e}"}
    return {"ok": True, "path": path}


__all__ = ["generate_contract_tests", "write_contract_tests", "check_contract_tests"]