import json, os, tempfile
from runtime.catalog import build_catalog, render_markdown, catalog_to_json, write_catalog
from runtime.lifecycle import (LifecycleKind, normalize, is_valid, require, can_transfer)
from runtime.trial import run_trial, parse_errors, repair_loop


def test_catalog_structure():
    cat = build_catalog()
    assert cat["version"] == 1
    assert cat["abi"]["major"] == 2
    assert cat["abi"]["minor"] == 1
    assert len(cat["gates"]) == 3
    gate_names = {g["name"] for g in cat["gates"]}
    assert {"fs", "objects", "mem"} <= gate_names
    # fs has OPEN etc
    fs = next(g for g in cat["gates"] if g["name"] == "fs")
    codes = {m["code"] for m in fs["methods"]}
    assert 0 in codes and 4 in codes  # OPEN, CLOSE
    # errors non-empty and includes MS_E_BAD_HANDLE
    names = {e["name"] for e in cat["errors"]}
    assert "MS_E_BAD_HANDLE" in names
    assert any(e["retryable"] for e in cat["errors"])
    # rights
    assert any(r["name"] == "RIGHT_READ" for r in cat["rights"])
    assert cat["handle_states"]
    assert cat["trap_classes"]
    assert cat["gate_flags"]


def test_catalog_json_roundtrip():
    cat = build_catalog()
    s = catalog_to_json(cat)
    d = json.loads(s)
    assert d["abi"] == cat["abi"]


def test_catalog_markdown():
    cat = build_catalog()
    md = render_markdown(cat)
    assert "# ms.catalog" in md
    assert "## Gates" in md
    assert "## Errors" in md
    assert "MS_E_BAD_HANDLE" in md


def test_write_catalog(tmp_path):
    out = str(tmp_path / "cat")
    res = write_catalog(out)
    assert os.path.exists(res["json"])
    assert os.path.exists(res["markdown"])
    with open(res["json"]) as f:
        d = json.load(f)
    assert d["version"] == 1


def test_lifecycle_normalize():
    assert normalize("borrowed") == LifecycleKind.BORROWED
    assert normalize("OWNED") == LifecycleKind.OWNED
    assert normalize(LifecycleKind.PINNED) == LifecycleKind.PINNED
    assert normalize("nope") is None
    assert is_valid("borrowed") is True
    assert is_valid("x") is False


def test_lifecycle_require():
    assert require("owned") == LifecycleKind.OWNED
    try:
        require("bad")
        assert False
    except ValueError:
        pass


def test_lifecycle_transfer():
    assert can_transfer(LifecycleKind.OWNED, LifecycleKind.BORROWED) is True
    assert can_transfer(LifecycleKind.BORROWED, LifecycleKind.OWNED) is False
    assert can_transfer(LifecycleKind.PINNED, LifecycleKind.PINNED) is True
    assert can_transfer(LifecycleKind.PINNED, LifecycleKind.BORROWED) is False


def test_trial_ok():
    r = run_trial("print('hello')")
    assert r["ok"] is True
    assert r["exit_code"] == 0
    assert "hello" in r["stdout"]


def test_trial_error():
    r = run_trial("raise ValueError('boom')")
    assert r["ok"] is False
    assert r["exit_code"] != 0
    assert any(e.get("type", "").endswith("ValueError") for e in r["errors"])
    # message captured
    assert any("boom" in e.get("message", "") for e in r["errors"])


def test_trial_timeout():
    r = run_trial("import time; time.sleep(10)", timeout=0.5)
    assert r["timed_out"] is True
    assert r["ok"] is False


def test_trial_parse_errors():
    tb = '''Traceback (most recent call last):
  File "foo.py", line 3, in bar
    x()
ValueError: bad
'''
    errs = parse_errors(tb)
    assert any(e.get("file") == "foo.py" for e in errs)
    assert any(e.get("type") == "ValueError" for e in errs)


def test_repair_loop_success():
    def fixer(code, errors):
        return "print('fixed')"
    r = repair_loop("raise ValueError('x')", fixer, max_iters=3)
    assert r["ok"] is True
    assert r["iters"] == 2


def test_repair_loop_fail():
    def fixer(code, errors):
        return code  # no fix
    r = repair_loop("raise ValueError('x')", fixer, max_iters=2)
    assert r["ok"] is False
    assert r["iters"] == 2


def test_repair_loop_fixer_error():
    def fixer(code, errors):
        raise RuntimeError("fixer broke")
    r = repair_loop("raise ValueError('x')", fixer, max_iters=3)
    assert r["ok"] is False
    assert any("fixer_error" in h for h in r["history"])
