import os, tempfile
from runtime.wine import wine_available, run_wine, WineHLE


def test_wine_available():
    assert wine_available() is True


def test_run_wine_echo():
    prefix = tempfile.mkdtemp() + "/wineprefix"
    r = run_wine("cmd", ["/c", "echo", "hello-from-wine"], prefix=prefix, timeout=60)
    assert r["ok"] is True
    assert "hello-from-wine" in r["stdout"]


def test_run_wine_missing():
    r = run_wine("/tmp/definitely-not-a-program.exe", prefix=tempfile.mkdtemp(), timeout=30)
    # may fail; just ensure structured result
    assert "exit_code" in r
    assert "stdout" in r


def test_hle_registry():
    h = WineHLE()
    assert h.has("kernel32.GetCurrentProcessId")
    r = h.call("kernel32.GetCurrentProcessId")
    assert r["ok"] is True
    assert isinstance(r["result"], int)
    r2 = h.call("kernel32.NonExistent")
    assert r2["ok"] is False
    h.register("user32.MessageBoxA", lambda a, b, c, d: 1)
    assert h.has("user32.MessageBoxA")
    assert h.call("user32.MessageBoxA", 0, "t", "c", 0)["result"] == 1
    assert "kernel32.GetTickCount" in h.list_shims()
