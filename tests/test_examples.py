import os, tempfile

from runtime.examples import generate_examples, write_examples, run_examples


def test_generate_examples():
    exs = generate_examples()
    assert "fs_open.py" in exs
    assert "mem_alloc.py" in exs
    assert any(k.startswith("gate_") for k in exs)


def test_write_and_run(tmp_path):
    out = str(tmp_path / "ex")
    res = write_examples(out)
    assert res["count"] >= 2
    rr = run_examples(out)
    assert rr["ok"] is True, rr
    assert rr["passed"] == rr["total"]


def test_run_missing_dir():
    rr = run_examples("/tmp/does_not_exist_xyz_ex")
    assert rr["ok"] is False