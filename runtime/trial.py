"""Phase 5.6 ms-trial：S1 sandbox + 結構化錯誤 + 有界修復迴路。

軟體層：以子行程執行候選程式，擷取 stdout/stderr/exit，解析 Python traceback
為結構化錯誤清單；提供有界修復迴路（最多 N 輪）。
"""

from __future__ import annotations

import re
import subprocess
import sys
import time
from typing import Any, Callable

_TRACEBACK_RE = re.compile(r'File "([^"]+)", line (\d+), in (.+)')
_ERROR_RE = re.compile(r"^(\w+(?:\.\w+)*Error|Exception): (.*)$", re.MULTILINE)


def run_trial(code: str, *, timeout: float = 10.0, max_output: int = 65536,
              python: str | None = None) -> dict[str, Any]:
    """在子行程執行一段 Python 程式碼，回傳結構化結果。"""
    py = python or sys.executable
    start = time.monotonic()
    try:
        proc = subprocess.run(
            [py, "-c", code],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        stdout = proc.stdout[:max_output]
        stderr = proc.stderr[:max_output]
        exit_code = proc.returncode
        timed_out = False
    except subprocess.TimeoutExpired as e:
        stdout = (e.stdout or "")[:max_output] if isinstance(e.stdout, str) else ""
        stderr = (e.stderr or "")[:max_output] if isinstance(e.stderr, str) else ""
        exit_code = -1
        timed_out = True
    duration = round(time.monotonic() - start, 3)
    errors = parse_errors(stderr)
    return {
        "ok": (exit_code == 0 and not timed_out),
        "exit_code": exit_code,
        "timed_out": timed_out,
        "duration_s": duration,
        "stdout": stdout,
        "stderr": stderr,
        "errors": errors,
    }


def parse_errors(text: str) -> list[dict[str, Any]]:
    """從 traceback 文字解析結構化錯誤。"""
    out: list[dict[str, Any]] = []
    frames = _TRACEBACK_RE.findall(text)
    for path, line, func in frames:
        out.append({"file": path, "line": int(line), "function": func})
    # final error line
    m = _ERROR_RE.search(text)
    if m:
        out.append({"type": m.group(1), "message": m.group(2)})
    if not out and text.strip():
        out.append({"type": "UnknownError", "message": text.strip()[:500]})
    return out


def repair_loop(code: str, fixer: Callable[[str, list[dict[str, Any]]], str],
                *, max_iters: int = 5, timeout: float = 10.0) -> dict[str, Any]:
    """有界修復迴路：執行 → 若失敗，呼叫 fixer(code, errors) 產生新 code，重試。"""
    history = []
    cur = code
    for i in range(max_iters):
        res = run_trial(cur, timeout=timeout)
        history.append({"iter": i, "ok": res["ok"], "errors": res["errors"]})
        if res["ok"]:
            return {"ok": True, "code": cur, "iters": i + 1, "history": history,
                    "result": res}
        if i == max_iters - 1:
            return {"ok": False, "code": cur, "iters": i + 1, "history": history,
                    "result": res}
        try:
            cur = fixer(cur, res["errors"])
        except Exception as e:  # noqa: BLE001
            history.append({"iter": i, "fixer_error": str(e)})
            return {"ok": False, "code": cur, "iters": i + 1, "history": history,
                    "result": res}
    return {"ok": False, "code": cur, "iters": max_iters, "history": history}


__all__ = ["run_trial", "parse_errors", "repair_loop"]
