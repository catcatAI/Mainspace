import os, tempfile, importlib.util

from runtime.bindings import generate_bindings, write_bindings, check_drift
from runtime.catalog import build_catalog


def test_generate_bindings_contains_gates():
    src = generate_bindings()
    assert "GATE_FS = 1" in src
    assert "MS_E_BAD_HANDLE" in src
    assert "RIGHT_READ" in src
    assert "CATALOG_VERSION = 1" in src


def test_write_bindings_and_import(tmp_path):
    out = str(tmp_path / "b")
    res = write_bindings(out)
    assert os.path.exists(res["path"])
    # import the generated module
    spec = importlib.util.spec_from_file_location("ms_bindings_gen", res["path"])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cat = build_catalog()
    assert mod.CATALOG_VERSION == cat["version"]
    assert mod.GATE_FS == 1


def test_check_drift_ok(tmp_path):
    out = str(tmp_path / "b2")
    write_bindings(out)
    r = check_drift(out)
    assert r["ok"] is True, r
    assert r["count"] == 0


def test_check_drift_missing():
    out = str(tempfile.mkdtemp() / "nope") if False else "/tmp/does_not_exist_xyz"
    r = check_drift(out)
    assert r["ok"] is False