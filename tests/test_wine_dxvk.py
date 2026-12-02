import os, tempfile

from runtime.wine import (find_dxvk_dir, dxvk_available, setup_dxvk)


def test_find_dxvk_dir():
    d = find_dxvk_dir()
    assert d is not None, "DXVK not found on this system"
    assert os.path.exists(os.path.join(d, "x86_64-windows", "d3d11.dll"))


def test_dxvk_available():
    assert dxvk_available() is True


def test_setup_dxvk(tmp_path):
    prefix = str(tmp_path / "pfx")
    os.makedirs(prefix + "/drive_c/windows/system32", exist_ok=True)
    r = setup_dxvk(prefix)
    assert r["ok"] is True, r
    assert os.path.exists(os.path.join(prefix, "drive_c", "windows", "system32", "d3d11.dll"))


def test_setup_dxvk_bad_dir(tmp_path):
    r = setup_dxvk(str(tmp_path / "pfx2"), dxvk_dir="/nonexistent/path")
    assert r["ok"] is False