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

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
