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


def run_wine(program: str, args: list[str] | None = None, *,
             prefix: str | None = None, timeout: float = 60.0,
             env_extra: dict[str, str] | None = None) -> dict[str, Any]:
    if not wine_available():
        return {"ok": False, "error": "wine not available", "exit_code": -1,
                "stdout": "", "stderr": "", "duration_s": 0.0}
    args = list(args or [])
    env = dict(os.environ)
    if prefix:
        env["WINEPREFIX"] = prefix
        os.makedirs(prefix, exist_ok=True)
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
    """高階模擬 shim 註冊表（kernel32/ntdll/user32/gdi32 核心子集）。"""

    def __init__(self) -> None:
        self._shims: dict[str, Callable[..., Any]] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        import os as _os
        self.register("kernel32.GetCurrentProcessId", lambda: _os.getpid())
        self.register("kernel32.GetTickCount", lambda: int(time.time() * 1000) & 0xFFFFFFFF)
        self.register("kernel32.GetLastError", lambda: 0)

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
            return {"ok": True, "name": name, "result": r}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e), "name": name}

    def list_shims(self) -> list[str]:
        return sorted(self._shims.keys())


def hle_available() -> bool:
    return True  # pure python registry always available


__all__ = ["wine_available", "run_wine", "WineHLE", "hle_available"]
