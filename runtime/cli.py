"""CLI for ms-runtime (software level only)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from runtime.supervisor import Supervisor
from runtime.storage import DEFAULT_ROOT


def _sup(root: str | None) -> Supervisor:
    return Supervisor(Path(root) if root else None)


def _print(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def cmd_start(args) -> int:
    sup = _sup(args.root)
    res = sup.start(mode=args.mode)
    _print(res)
    return 0 if res.get("ok") else 1


def cmd_stop(args) -> int:
    sup = _sup(args.root)
    # restore state from status file if present
    _restore_state(sup)
    res = sup.stop(mode=args.mode, timeout_ms=args.timeout, reason=args.reason or "")
    _print(res)
    return 0 if res.get("ok") else 1


def cmd_status(args) -> int:
    sup = _sup(args.root)
    _restore_state(sup)
    _print(sup.status())
    return 0


def cmd_doctor(args) -> int:
    sup = _sup(args.root)
    _restore_state(sup)
    _print(sup.doctor())
    return 0


def cmd_restart(args) -> int:
    sup = _sup(args.root)
    _restore_state(sup)
    res = sup.restart(mode=args.mode)
    _print(res)
    return 0


def cmd_demo(args) -> int:
    """最小示範：透過主空間 gate 跑一次 fs open/write/read/close。"""
    sup = _sup(args.root)
    _restore_state(sup)
    if sup.state not in ("READY", "DEGRADED"):
        sup.start()
    from runtime.contract.gate import GateCall
    from runtime.services.fs import GATE_FS, OPEN, READ, WRITE, CLOSE, F_READ, F_WRITE, F_CREATE
    job = "boot" if "boot" in sup.mainspace.jobs else sup.mainspace.create_job("demo")
    r1 = sup.mainspace.gate(GateCall(gate_id=GATE_FS, method=OPEN,
                                     args=[F_READ | F_WRITE | F_CREATE, 0, 0, 0],
                                     payload=b"demo.txt"), job_id=job)
    h = r1.handle_out
    sup.mainspace.gate(GateCall(gate_id=GATE_FS, method=WRITE, args=[h, 0, 0, 0],
                               payload=b"mainspace runs"), job_id=job)
    rd = sup.mainspace.gate(GateCall(gate_id=GATE_FS, method=READ, args=[h, 100, 0, 0]), job_id=job)
    sup.mainspace.gate(GateCall(gate_id=GATE_FS, method=CLOSE, args=[h, 0, 0, 0]), job_id=job)
    _print({"ok": True, "demo": "fs round-trip via mainspace gate",
            "read_back": rd.payload.decode("utf-8"), "state": sup.state.value})
    return 0


def _restore_state(sup: Supervisor) -> None:
    """Best-effort: load persisted state from status file into supervisor."""
    try:
        import json as _j
        p = sup.paths["status"]
        if p.exists():
            data = _j.loads(p.read_text())
            from runtime.state import RuntimeState
            sup.state = RuntimeState(data.get("state", "OFFLINE"))
            # sessions
            for sid in data.get("sessions", []):
                sup.session_mgr.open(sid)
    except Exception:
        pass


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="ms-runtime", description="Mainspace runtime (software level)")
    parser.add_argument("--root", default=None, help="runtime state root dir (default .runtime-state)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("start", help="start runtime (software level)")
    p.add_argument("--mode", default="software", choices=["software"])
    p.set_defaults(func=cmd_start)

    p = sub.add_parser("stop", help="stop runtime (software level)")
    p.add_argument("--mode", default="drain", choices=["soft", "drain", "force"])
    p.add_argument("--timeout", type=int, default=5000)
    p.add_argument("--reason", default="")
    p.set_defaults(func=cmd_stop)

    p = sub.add_parser("status", help="show runtime status")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("doctor", help="read-only mechanism self-check")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("restart", help="restart runtime (software level)")
    p.add_argument("--mode", default="soft", choices=["soft", "drain", "force"])
    p.set_defaults(func=cmd_restart)

    p = sub.add_parser("demo", help="run a minimal mainspace gate demo")
    p.set_defaults(func=cmd_demo)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
