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


def test_hle_honest_not_impl():
    h = WineHLE()
    # unimplemented shim must return ok=False, not pretend success
    r = h.call("user32.CreateWindowExW", 0, "cls", "t", 0, 0, 0, 10, 10, 0, 0, 0, None)
    assert r["ok"] is False
    assert "not implemented" in r["error"]


def test_hle_real_shims():
    import os, tempfile
    h = WineHLE()
    # DeleteFile on nonexistent returns False (honest)
    assert h.call("kernel32.DeleteFileW", "/tmp/_definitely_not_a_file_xyz")["result"] is False
    # CreateDirectory + RemoveDirectory roundtrip
    d = tempfile.mkdtemp() + "/subdir"
    assert h.call("kernel32.CreateDirectoryW", d, None)["result"] is True
    assert h.call("kernel32.RemoveDirectoryW", d)["result"] is True
    # GetFileAttributes on existing file
    p = tempfile.mktemp()
    with open(p, "w") as f:
        f.write("x")
    assert h.call("kernel32.GetFileAttributesW", p)["result"] == 0x80
    assert h.call("kernel32.GetFileAttributesW", "/no/such/file")["result"] == 0xFFFFFFFF
    os.remove(p)
    # Sleep 0 returns None without delay
    assert h.call("kernel32.Sleep", 0)["result"] is None


def test_hle_count_by_module():
    h = WineHLE()
    c = h.count_by_module()
    assert c["kernel32"] >= 30
    assert c["user32"] >= 10
    assert c["gdi32"] >= 5
    assert c["ntdll"] >= 4


def test_hle_scan_stubs_clean():
    h = WineHLE()
    # no shim should pretend success (except honest trivial set)
    suspicious = h.scan_stubs()
    assert suspicious == [], f"unexpected stubs: {suspicious}"


def test_ntdll_bridge():
    from runtime.wine import NtdllBridge
    b = NtdllBridge()
    assert b.has("NtCreateFile")
    assert b.resolve("NtCreateFile") == ("fs", "OPEN")
    assert b.has("NtNonExistent") is False
    assert b.resolve("NtNonExistent") is None
    assert len(b.list_syscalls()) >= 10
    b.record_call("NtCreateFile", args=(1, 2), result="ok")
    assert len(b.call_log()) == 1
    assert b.call_log()[0]["nt"] == "NtCreateFile"
    b.clear_log()
    assert b.call_log() == []


def test_hle_list_shims_sorted():
    h = WineHLE()
    shims = h.list_shims()
    assert shims == sorted(shims)
    assert len(shims) >= 70
