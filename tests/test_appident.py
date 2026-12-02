import os, tempfile

from runtime.appident import detect_persona, scan_imports, infer_dependencies, identify_app


def test_detect_persona_exe():
    with tempfile.NamedTemporaryFile(suffix=".exe", delete=False) as f:
        f.write(b"MZ" + b"\x00" * 10)
        p = f.name
    try:
        assert detect_persona(p) == "win32"
    finally:
        os.remove(p)


def test_detect_persona_elf():
    with tempfile.NamedTemporaryFile(suffix=".so", delete=False) as f:
        f.write(b"\x7fELF" + b"\x00" * 10)
        p = f.name
    try:
        assert detect_persona(p) == "posix"
    finally:
        os.remove(p)


def test_scan_imports():
    with tempfile.NamedTemporaryFile(suffix=".exe", delete=False) as f:
        f.write(b"MZ" + b"d3d11.dll kernel32.dll msvcp140.dll" + b"\x00" * 10)
        p = f.name
    try:
        imps = scan_imports(p)
        assert "d3d11.dll" in imps
        assert "kernel32.dll" in imps
    finally:
        os.remove(p)


def test_infer_dependencies():
    deps = infer_dependencies(["d3d11.dll", "kernel32.dll"])
    assert "graphics-d3d11" in deps
    assert "core-win32" in deps


def test_identify_app():
    with tempfile.NamedTemporaryFile(suffix=".exe", delete=False) as f:
        f.write(b"MZ" + b"d3d11.dll" + b"\x00" * 10)
        p = f.name
    try:
        r = identify_app(p)
        assert r["persona"] == "win32"
        assert "graphics-d3d11" in r["dependencies"]
        assert r["name"] == os.path.basename(p)
    finally:
        os.remove(p)