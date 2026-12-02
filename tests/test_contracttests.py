import os, tempfile

from runtime.contracttests import generate_contract_tests, write_contract_tests, check_contract_tests


def test_generate_contains_tests():
    src = generate_contract_tests()
    assert "def test_catalog_version" in src
    assert "def test_bindings_drift" in src


def test_write_and_check(tmp_path):
    out = str(tmp_path / "ct")
    res = write_contract_tests(out)
    assert os.path.exists(res["path"])
    r = check_contract_tests(out)
    assert r["ok"] is True


def test_check_missing():
    r = check_contract_tests("/tmp/does_not_exist_xyz_ct")
    assert r["ok"] is False