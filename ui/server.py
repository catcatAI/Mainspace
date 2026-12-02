#!/usr/bin/env python3
"""ms-runtime web UI（僅標準函式庫，無額外依賴）。

啟動：
    PYTHONPATH=. python3 ui/server.py [--root DIR] [--port 8765] [--host 127.0.0.1]

然後瀏覽器開啟 http://127.0.0.1:8765/
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

# 讓 runtime 可被 import
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from runtime.supervisor import Supervisor
from runtime.cli import _restore_state

STATIC_DIR = Path(__file__).resolve().parent


def _sup(root: str) -> Supervisor:
    return Supervisor(Path(root) if root else None)


def _json(handler, status: int, obj) -> None:
    data = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


class Handler(BaseHTTPRequestHandler):
    root: str = ".runtime-state"

    def log_message(self, *a):
        # 安靜一點
        pass

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/" or parsed.path == "/index.html":
            f = STATIC_DIR / "index.html"
            data = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if parsed.path == "/api/status":
            sup = _sup(self.root)
            _restore_state(sup)
            _json(self, 200, sup.status())
            return
        if parsed.path == "/api/doctor":
            sup = _sup(self.root)
            _restore_state(sup)
            _json(self, 200, sup.doctor())
            return
        if parsed.path == "/api/metrics":
            sup = _sup(self.root)
            _restore_state(sup)
            m = getattr(sup.mainspace, "metrics", None)
            snap = m.snapshot() if m is not None else {}
            _json(self, 200, snap)
            return
        if parsed.path == "/api/events":
            sup = _sup(self.root)
            _restore_state(sup)
            evs = sup.resmgr.list_events()
            _json(self, 200, {"events": evs, "active_count": sup.resmgr.active_event_count()})
            return
        if parsed.path == "/api/why":
            sup = _sup(self.root)
            _restore_state(sup)
            res = sup.resmgr.why()
            _json(self, 200, res)
            return
        self.send_error(404)

    def do_POST(self):
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            body = {}
        sup = _sup(self.root)
        _restore_state(sup)
        if parsed.path == "/api/start":
            mode = body.get("mode", "software")
            res = sup.start(mode=mode)
            _json(self, 200 if res.get("ok") else 400, res)
            return
        if parsed.path == "/api/stop":
            mode = body.get("mode", "drain")
            timeout = int(body.get("timeout", 5000))
            reason = body.get("reason", "ui")
            res = sup.stop(mode=mode, timeout_ms=timeout, reason=reason)
            _json(self, 200 if res.get("ok") else 400, res)
            return
        if parsed.path == "/api/restart":
            mode = body.get("mode", "soft")
            res = sup.restart(mode=mode)
            _json(self, 200 if res.get("ok") else 400, res)
            return
        if parsed.path == "/api/demo":
            # 複用 cli demo 邏輯
            from runtime.contract.gate import GateCall
            from runtime.services.fs import (GATE_FS, OPEN, READ, WRITE, CLOSE, SEEK,
                                            F_READ, F_WRITE, F_CREATE)
            if sup.state.value not in ("READY", "DEGRADED") or not sup.mainspace.services:
                sup.start()
            job = "boot" if "boot" in sup.mainspace.jobs else sup.mainspace.create_job("demo")
            r1 = sup.mainspace.gate(GateCall(gate_id=GATE_FS, method=OPEN,
                                             args=[F_READ | F_WRITE | F_CREATE, 0, 0, 0],
                                             payload=b"demo.txt"), job_id=job)
            h = r1.handle_out
            sup.mainspace.gate(GateCall(gate_id=GATE_FS, method=WRITE, args=[h, 0, 0, 0],
                                       payload=b"mainspace runs"), job_id=job)
            sup.mainspace.gate(GateCall(gate_id=GATE_FS, method=SEEK, args=[h, 0, 0, 0]), job_id=job)
            rd = sup.mainspace.gate(GateCall(gate_id=GATE_FS, method=READ, args=[h, 100, 0, 0]), job_id=job)
            sup.mainspace.gate(GateCall(gate_id=GATE_FS, method=CLOSE, args=[h, 0, 0, 0]), job_id=job)
            _json(self, 200, {"ok": True, "demo": "fs round-trip via mainspace gate",
                             "read_back": rd.payload.decode("utf-8"),
                             "state": sup.state.value})
            return
        self.send_error(404)


def main():
    ap = argparse.ArgumentParser(prog="ms-runtime-ui")
    ap.add_argument("--root", default=".runtime-state")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    Handler.root = args.root
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"ms-runtime UI listening on http://{args.host}:{args.port}/  (root={args.root})",
          flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
PY