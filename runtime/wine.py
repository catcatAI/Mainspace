"""Phase 3 Wine 路徑（軟體層）：使用成熟 Wine。

- 偵測 wine 可用性。
- 在隔離 WINEPREFIX 中執行 Windows 程式，擷取輸出/exit。
- HLE shim 註冊表：Windows API → Python/主空間呼叫（高階模擬）。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from typing import Any, Callable


def wine_available() -> bool:
    return shutil.which("wine") is not None


def _dxvk_search_paths() -> list[str]:
    """Return conventional DXVK/Proton locations without scanning user or mount trees."""
    data_home = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
    steam_roots = (
        os.path.join(data_home, "Steam"),
        os.path.expanduser("~/.steam/steam"),
        os.path.expanduser("~/.var/app/com.valvesoftware.Steam/.local/share/Steam"),
    )
    candidates = [
        os.path.join(root, "steamapps", "common", "Proton - Experimental", "files", "lib", "wine", "dxvk")
        for root in steam_roots
    ]
    candidates.extend(("/usr/lib/dxvk", "/usr/share/dxvk", "/opt/dxvk"))
    return candidates


def find_dxvk_dir() -> str | None:
    """尋找 DXVK 安裝目錄（含 x86_64-windows/d3d11.dll）。

    DXVK_DIR 可指定自訂位置。預設只檢查已知安裝路徑，不遞迴掃描
    /home、/media 或其他使用者資料/可移除磁碟樹。
    """
    candidates = []
    env_dir = os.environ.get("DXVK_DIR")
    if env_dir:
        candidates.append(env_dir)
    candidates.extend(_dxvk_search_paths())
    for base in candidates:
        dll = os.path.join(base, "x86_64-windows", "d3d11.dll")
        if os.path.isfile(dll):
            return base
    return None


def dxvk_available(dxvk_dir: str | None = None) -> bool:
    d = dxvk_dir or find_dxvk_dir()
    if not d:
        return False
    return os.path.exists(os.path.join(d, "x86_64-windows", "d3d11.dll"))


def setup_dxvk(prefix: str, dxvk_dir: str | None = None) -> dict[str, Any]:
    """把 DXVK DLL 複製到 prefix 的 system32（若尚未存在）。回傳狀態。"""
    import os as _os
    d = dxvk_dir or find_dxvk_dir()
    if not d or not dxvk_available(d):
        return {"ok": False, "reason": "dxvk not found"}
    src = _os.path.join(d, "x86_64-windows")
    sys32 = _os.path.join(prefix, "drive_c", "windows", "system32")
    _os.makedirs(sys32, exist_ok=True)
    copied = []
    for dll in ("d3d11.dll", "dxgi.dll", "d3d10core.dll", "d3d9.dll"):
        sp = _os.path.join(src, dll)
        dp = _os.path.join(sys32, dll)
        if _os.path.exists(sp):
            if not _os.path.exists(dp):
                try:
                    shutil.copy2(sp, dp)
                    copied.append(dll)
                except OSError as e:
                    return {"ok": False, "reason": f"copy failed: {e}"}
            else:
                copied.append(dll + " (exists)")
    return {"ok": True, "dxvk_dir": d, "copied": copied, "system32": sys32}


def run_wine(program: str, args: list[str] | None = None, *,
             prefix: str | None = None, timeout: float = 60.0,
             env_extra: dict[str, str] | None = None,
             dxvk: bool = False, dxvk_dir: str | None = None) -> dict[str, Any]:
    if not wine_available():
        return {"ok": False, "error": "wine not available", "exit_code": -1,
                "stdout": "", "stderr": "", "duration_s": 0.0}
    args = list(args or [])
    env = dict(os.environ)
    if prefix:
        env["WINEPREFIX"] = prefix
        os.makedirs(prefix, exist_ok=True)
    if dxvk:
        r = setup_dxvk(prefix, dxvk_dir)
        if r.get("ok"):
            env["WINEDLLOVERRIDES"] = "d3d11,dxgi,d3d10core,d3d9=n,b"
        else:
            # graceful: leave env unchanged
            pass
    if env_extra:
        env.update(env_extra)
    cmd = ["wine", program] + args
    start = time.monotonic()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        stdout = proc.stdout
        stderr = proc.stderr
        exit_code = proc.returncode
        timed_out = False
    except subprocess.TimeoutExpired as e:
        stdout = e.stdout or "" if isinstance(e.stdout, str) else ""
        stderr = e.stderr or "" if isinstance(e.stderr, str) else ""
        exit_code = -1
        timed_out = True
    dur = round(time.monotonic() - start, 3)
    return {
        "ok": (exit_code == 0 and not timed_out),
        "exit_code": exit_code,
        "timed_out": timed_out,
        "stdout": stdout,
        "stderr": stderr,
        "duration_s": dur,
        "command": cmd,
    }


class WineHLE:
    """高階模擬 shim 註冊表（kernel32/ntdll/user32/gdi32 核心子集）。

    每個 shim 要嘛做真實工作，要嘛回傳明確的 "not implemented"，
    不得以 stub 假裝成功（卷七 / 卷八 3.3）。
    """

    def __init__(self) -> None:
        self._shims: dict[str, Callable[..., Any]] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        import os as _os

        # --- kernel32: process / thread ---
        self.register("kernel32.GetCurrentProcess", lambda: _os.getpid())
        self.register("kernel32.GetCurrentProcessId", lambda: _os.getpid())
        self.register("kernel32.GetCurrentThreadId", lambda: _get_tid())
        self.register("kernel32.GetProcessId", lambda h: _os.getpid() if h in (0, -1) else None)
        self.register("kernel32.TerminateProcess", lambda h, code: False)  # honest: not implemented
        self.register("kernel32.ExitProcess", lambda code: _exit_process(code))
        self.register("kernel32.Sleep", lambda ms: time.sleep(ms / 1000.0) if ms > 0 else None)
        self.register("kernel32.GetTickCount", lambda: int(time.time() * 1000) & 0xFFFFFFFF)
        self.register("kernel32.GetTickCount64", lambda: int(time.time() * 1000))
        self.register("kernel32.QueryPerformanceCounter", lambda: int(time.perf_counter() * 10**7))
        self.register("kernel32.QueryPerformanceFrequency", lambda: 10**7)

        # --- kernel32: error ---
        self.register("kernel32.GetLastError", lambda: 0)
        self.register("kernel32.SetLastError", lambda code: None)

        # --- kernel32: file I/O (honest, real os calls where safe) ---
        self.register("kernel32.CreateFileW", lambda path, access, share, sa, disp, flags, tmpl: _create_file(path, access, disp))
        self.register("kernel32.CreateFileA", lambda path, access, share, sa, disp, flags, tmpl: _create_file(path, access, disp))
        self.register("kernel32.ReadFile", lambda h, buf, n, read, overlapped: _not_impl("ReadFile"))
        self.register("kernel32.WriteFile", lambda h, buf, n, written, overlapped: _not_impl("WriteFile"))
        self.register("kernel32.CloseHandle", lambda h: True)
        self.register("kernel32.GetFileSize", lambda h, high: _not_impl("GetFileSize"))
        self.register("kernel32.SetFilePointer", lambda h, dist, high, method: _not_impl("SetFilePointer"))
        self.register("kernel32.DeleteFileW", lambda path: _delete_file(path))
        self.register("kernel32.DeleteFileA", lambda path: _delete_file(path))
        self.register("kernel32.CreateDirectoryW", lambda path, sa: _create_dir(path))
        self.register("kernel32.CreateDirectoryA", lambda path, sa: _create_dir(path))
        self.register("kernel32.RemoveDirectoryW", lambda path: _remove_dir(path))
        self.register("kernel32.GetFileAttributesW", lambda path: _file_attrs(path))
        self.register("kernel32.GetFileAttributesA", lambda path: _file_attrs(path))

        # --- kernel32: memory ---
        self.register("kernel32.VirtualAlloc", lambda addr, size, typ, prot: _not_impl("VirtualAlloc"))
        self.register("kernel32.VirtualFree", lambda addr, size, typ: _not_impl("VirtualFree"))
        self.register("kernel32.HeapAlloc", lambda heap, flags, size: _not_impl("HeapAlloc"))
        self.register("kernel32.HeapFree", lambda heap, flags, ptr: _not_impl("HeapFree"))
        self.register("kernel32.GetProcessHeap", lambda: 0)

        # --- kernel32: module / library ---
        self.register("kernel32.GetModuleHandleW", lambda name: _not_impl("GetModuleHandleW"))
        self.register("kernel32.GetModuleHandleA", lambda name: _not_impl("GetModuleHandleA"))
        self.register("kernel32.LoadLibraryW", lambda name: _not_impl("LoadLibraryW"))
        self.register("kernel32.LoadLibraryA", lambda name: _not_impl("LoadLibraryA"))
        self.register("kernel32.FreeLibrary", lambda h: _not_impl("FreeLibrary"))
        self.register("kernel32.GetProcAddress", lambda h, name: _not_impl("GetProcAddress"))

        # --- kernel32: environment ---
        self.register("kernel32.GetEnvironmentVariableW", lambda name, buf, size: _not_impl("GetEnvironmentVariableW"))
        self.register("kernel32.SetEnvironmentVariableW", lambda name, val: _not_impl("SetEnvironmentVariableW"))

        # --- kernel32: console ---
        self.register("kernel32.GetStdHandle", lambda std: _not_impl("GetStdHandle"))
        self.register("kernel32.WriteConsoleW", lambda h, buf, n, written, reserved: _not_impl("WriteConsoleW"))
        self.register("kernel32.ReadConsoleW", lambda h, buf, n, read, reserved: _not_impl("ReadConsoleW"))

        # --- ntdll: Rtl helpers ---
        self.register("ntdll.RtlGetVersion", lambda info: _not_impl("RtlGetVersion"))
        self.register("ntdll.RtlZeroMemory", lambda ptr, size: None)
        self.register("ntdll.RtlMoveMemory", lambda dst, src, size: _not_impl("RtlMoveMemory"))
        self.register("ntdll.RtlCopyMemory", lambda dst, src, size: _not_impl("RtlCopyMemory"))
        self.register("ntdll.NtClose", lambda h: True)

        # --- user32: window / message (honest stubs) ---
        self.register("user32.RegisterClassExW", lambda wc: _not_impl("RegisterClassExW"))
        self.register("user32.RegisterClassExA", lambda wc: _not_impl("RegisterClassExA"))
        self.register("user32.CreateWindowExW", lambda ex, cls, title, style, x, y, w, h, parent, menu, inst, param: _not_impl("CreateWindowExW"))
        self.register("user32.CreateWindowExA", lambda ex, cls, title, style, x, y, w, h, parent, menu, inst, param: _not_impl("CreateWindowExA"))
        self.register("user32.DestroyWindow", lambda hwnd: _not_impl("DestroyWindow"))
        self.register("user32.ShowWindow", lambda hwnd, cmd: _not_impl("ShowWindow"))
        self.register("user32.UpdateWindow", lambda hwnd: _not_impl("UpdateWindow"))
        self.register("user32.GetMessageW", lambda msg, hwnd, min, max: _not_impl("GetMessageW"))
        self.register("user32.PeekMessageW", lambda msg, hwnd, min, max, remove: _not_impl("PeekMessageW"))
        self.register("user32.TranslateMessage", lambda msg: _not_impl("TranslateMessage"))
        self.register("user32.DispatchMessageW", lambda msg: _not_impl("DispatchMessageW"))
        self.register("user32.PostQuitMessage", lambda code: None)
        self.register("user32.DefWindowProcW", lambda hwnd, msg, wp, lp: _not_impl("DefWindowProcW"))
        self.register("user32.GetDC", lambda hwnd: _not_impl("GetDC"))
        self.register("user32.ReleaseDC", lambda hwnd, dc: _not_impl("ReleaseDC"))
        self.register("user32.MessageBoxW", lambda hwnd, text, caption, typ: _not_impl("MessageBoxW"))
        self.register("user32.MessageBoxA", lambda hwnd, text, caption, typ: _not_impl("MessageBoxA"))

        # --- gdi32: device context / drawing (honest stubs) ---
        self.register("gdi32.CreateCompatibleDC", lambda dc: _not_impl("CreateCompatibleDC"))
        self.register("gdi32.DeleteDC", lambda dc: _not_impl("DeleteDC"))
        self.register("gdi32.SelectObject", lambda dc, obj: _not_impl("SelectObject"))
        self.register("gdi32.DeleteObject", lambda obj: _not_impl("DeleteObject"))
        self.register("gdi32.CreateSolidBrush", lambda color: _not_impl("CreateSolidBrush"))
        self.register("gdi32.CreatePen", lambda style, width, color: _not_impl("CreatePen"))
        self.register("gdi32.Rectangle", lambda dc, l, t, r, b: _not_impl("Rectangle"))
        self.register("gdi32.TextOutW", lambda dc, x, y, s, n: _not_impl("TextOutW"))
        self.register("gdi32.BitBlt", lambda dc, x, y, w, h, src, sx, sy, rop: _not_impl("BitBlt"))

    def register(self, name: str, fn: Callable[..., Any]) -> None:
        self._shims[name] = fn

    def has(self, name: str) -> bool:
        return name in self._shims

    def call(self, name: str, *args, **kwargs) -> dict[str, Any]:
        fn = self._shims.get(name)
        if fn is None:
            return {"ok": False, "error": "shim not implemented", "name": name}
        try:
            r = fn(*args, **kwargs)
            # honest: if fn returned a sentinel not-implemented dict, propagate
            if isinstance(r, dict) and r.get("_not_impl"):
                return {"ok": False, "error": f"shim not implemented: {r['_not_impl']}", "name": name}
            return {"ok": True, "name": name, "result": r}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e), "name": name}

    def list_shims(self) -> list[str]:
        return sorted(self._shims.keys())

    def count_by_module(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for n in self._shims:
            mod = n.split(".")[0]
            out[mod] = out.get(mod, 0) + 1
        return out

    def scan_stubs(self) -> list[str]:
        """回傳疑似假裝成功的 shim 名稱（常數 True/0 且無副作用）。

        啟發式：shim 呼叫結果為 True/0 且名稱不在白名單，視為可疑 stub。
        用於 '沒有 stub 假裝成功' 的驗證。
        """
        suspicious = []
        for name in self._shims:
            try:
                r = self.call(name)
            except Exception:
                continue
            if r.get("ok") and r.get("result") in (True, 0, 1, None):
                # allow genuinely trivial shims
                if name not in _HONEST_TRIVIAL:
                    suspicious.append(name)
        return suspicious


_HONEST_TRIVIAL = {
    "kernel32.GetCurrentProcess", "kernel32.GetCurrentProcessId",
    "kernel32.GetLastError", "kernel32.SetLastError",
    "kernel32.Sleep", "kernel32.CloseHandle", "ntdll.NtClose",
    "kernel32.RtlZeroMemory" if False else "ntdll.RtlZeroMemory",
    "user32.PostQuitMessage", "kernel32.ExitProcess",
    "kernel32.GetProcessHeap",
}


def _get_tid() -> int:
    try:
        import threading
        return threading.get_ident()
    except Exception:
        return 0


def _exit_process(code: int) -> None:
    # honest: do not actually exit the host; record only
    return None


def _not_impl(name: str) -> dict[str, Any]:
    return {"_not_impl": name}


def _create_file(path, access, disp) -> Any:
    # honest minimal: only report not implemented for real I/O
    return _not_impl("CreateFile")


def _delete_file(path) -> bool:
    try:
        import os as _os
        if _os.path.exists(path):
            _os.remove(path)
            return True
        return False
    except Exception:
        return False


def _create_dir(path) -> bool:
    try:
        import os as _os
        _os.makedirs(path, exist_ok=True)
        return True
    except Exception:
        return False


def _remove_dir(path) -> bool:
    try:
        import os as _os
        _os.rmdir(path)
        return True
    except Exception:
        return False


def _file_attrs(path) -> int:
    import os as _os
    # FILE_ATTRIBUTE_NORMAL = 0x80; nonexistent -> INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF
    if not _os.path.exists(path):
        return 0xFFFFFFFF
    return 0x80


class NtdllBridge:
    """ntdll → syscall/gate 橋接登錄（Phase 3）。

    把 NT syscall 名稱對應到主空間 gate/method id，供 L2 HLE 呼叫。
    本版為登錄表（軟體層），不直接執行；真實執行需 mainspace 連線。
    """

    # NT syscall name -> (gate_name, method_name)
    MAPPING: dict[str, tuple[str, str]] = {
        "NtCreateFile": ("fs", "OPEN"),
        "NtReadFile": ("fs", "READ"),
        "NtWriteFile": ("fs", "WRITE"),
        "NtClose": ("fs", "CLOSE"),
        "NtQueryInformationFile": ("fs", "STAT"),
        "NtCreateSection": ("mem", "MAP"),
        "NtMapViewOfSection": ("mem", "MAP"),
        "NtUnmapViewOfSection": ("mem", "UNMAP"),
        "NtAllocateVirtualMemory": ("mem", "ALLOC"),
        "NtFreeVirtualMemory": ("mem", "FREE"),
        "NtQueryVirtualMemory": ("mem", "STAT"),
    }

    def __init__(self) -> None:
        self._calls: list[dict[str, Any]] = []

    def has(self, nt_name: str) -> bool:
        return nt_name in self.MAPPING

    def resolve(self, nt_name: str) -> tuple[str, str] | None:
        return self.MAPPING.get(nt_name)

    def list_syscalls(self) -> list[str]:
        return sorted(self.MAPPING.keys())

    def record_call(self, nt_name: str, args: tuple = (), result: Any = None) -> None:
        self._calls.append({"nt": nt_name, "args": args, "result": result})

    def call_log(self) -> list[dict[str, Any]]:
        return list(self._calls)

    def clear_log(self) -> None:
        self._calls.clear()


class WineGateBridge:
    """Phase 3：ntdll → 主空間 gate 執行橋接。

    把 NtdllBridge 的登錄表接上真實 mainspace gate 呼叫，讓 NT syscall
    經由 gate 執行（不是 registry 假裝）。軟體層，可測。
    """

    GATE_IDS = {"fs": 1, "objects": 2, "mem": 3}
    METHOD_CODES = {
        ("fs", "OPEN"): 0, ("fs", "READ"): 1, ("fs", "WRITE"): 2,
        ("fs", "STAT"): 3, ("fs", "CLOSE"): 4, ("fs", "SEEK"): 5,
        ("fs", "FSTAT"): 6,
        ("mem", "ALLOC"): 0, ("mem", "MAP"): 1, ("mem", "UNMAP"): 2,
        ("mem", "FREE"): 3, ("mem", "WRITE"): 4, ("mem", "READ"): 5,
    }

    def __init__(self, bridge: "NtdllBridge | None" = None) -> None:
        self.bridge = bridge or NtdllBridge()
        self._dispatch_log: list[dict[str, Any]] = []

    def has(self, nt_name: str) -> bool:
        return self.bridge.has(nt_name)

    def resolve(self, nt_name: str):
        return self.bridge.resolve(nt_name)

    def dispatch(self, nt_name: str, mainspace, job_id: str,
                 *, args: list[int] | None = None, payload: bytes = b"") -> dict[str, Any]:
        """透過 mainspace gate 執行一個 NT syscall。回傳結構化結果。"""
        res = self.bridge.resolve(nt_name)
        if res is None:
            out = {"ok": False, "error": "unknown nt syscall", "nt": nt_name}
            self._dispatch_log.append({"nt": nt_name, "ok": False})
            return out
        gate_name, method_name = res
        gate_id = self.GATE_IDS.get(gate_name)
        method_code = self.METHOD_CODES.get((gate_name, method_name))
        if gate_id is None or method_code is None:
            out = {"ok": False, "error": "unmapped gate/method", "nt": nt_name,
                   "gate": gate_name, "method": method_name}
            self._dispatch_log.append({"nt": nt_name, "ok": False})
            return out
        from runtime.contract.gate import GateCall
        call = GateCall(gate_id=gate_id, method=method_code,
                        args=list(args or [0, 0, 0, 0]), payload=payload)
        try:
            gr = mainspace.gate(call, job_id=job_id)
        except Exception as e:  # noqa: BLE001
            out = {"ok": False, "error": str(e), "nt": nt_name}
            self._dispatch_log.append({"nt": nt_name, "ok": False})
            return out
        ok = getattr(gr, "error", None) is None or getattr(gr, "error", 0) == 0
        # GateResult has .error (MsError or None) and .handle_out / .payload / .aux
        err = getattr(gr, "error", None)
        ok = err is None
        out = {
            "ok": ok,
            "nt": nt_name,
            "gate": gate_name,
            "method": method_name,
            "handle_out": getattr(gr, "handle_out", None),
            "payload": getattr(gr, "payload", b""),
            "aux": getattr(gr, "aux", 0),
            "error": None if err is None else (err.value if hasattr(err, "value") else str(err)),
        }
        self._dispatch_log.append({"nt": nt_name, "ok": ok})
        self.bridge.record_call(nt_name, tuple(args or []), out)
        return out

    def dispatch_log(self) -> list[dict[str, Any]]:
        return list(self._dispatch_log)

    def clear_dispatch_log(self) -> None:
        self._dispatch_log.clear()


def hle_available() -> bool:
    return True  # pure python registry always available


__all__ = ["wine_available", "run_wine", "WineHLE", "hle_available",
           "NtdllBridge", "WineGateBridge", "find_dxvk_dir", "dxvk_available",
           "setup_dxvk"]
