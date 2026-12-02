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


def cmd_serve(args) -> int:
    """Run runtime as a foreground daemon with cross-process wire host."""
    import signal
    import time
    import os
    from runtime.state import RuntimeState
    sup = _sup(args.root)
    _restore_state(sup)
    if args.socket:
        sup.socket_path = args.socket
    res = sup.start(mode="software")
    if not res.get("ok"):
        _print(res)
        return 1
    _print({"ok": True, "state": sup.state.value, "socket": sup.socket_path,
            "pid": os.getpid()})
    stop_flag = {"v": False}

    def _handle(signum, frame):
        stop_flag["v"] = True

    signal.signal(signal.SIGINT, _handle)
    signal.signal(signal.SIGTERM, _handle)
    try:
        while not stop_flag["v"]:
            time.sleep(0.2)
    except KeyboardInterrupt:
        stop_flag["v"] = True
    sup.stop(mode="drain", reason="serve")
    return 0


def cmd_run(args) -> int:
    """Supervise a real Linux program under L5 seccomp, confined to a sandbox."""
    import os as _os
    from pathlib import Path as _Path
    from runtime.mainspace import Mainspace
    from runtime.services.fs import FsService, GATE_FS
    from runtime.l5.translator import Translator
    from runtime.l5.supervisor import L5Supervisor

    sandbox = _Path(args.sandbox).resolve()
    sandbox.mkdir(parents=True, exist_ok=True)
    ms = Mainspace()
    fs = FsService(sandbox)
    ms.register_service(GATE_FS, fs.make_handler(ms))
    job = "run"
    ms.create_job(job)
    trans = Translator(ms, job_id=job, sandbox_root=str(sandbox))
    sup = L5Supervisor(translator=trans)
    argv = list(args.program)
    if argv and argv[0] == "--":
        argv = argv[1:]
    if not argv:
        _print({"ok": False, "reason": "no program given"})
        return 2
    status = sup.run(argv)
    _print({"ok": True, "argv": argv, "sandbox": str(sandbox),
            "exit_status": status, "events": len(sup.log)})
    return 0 if (isinstance(status, int) and (status == 0 or (status & 0xff) == 0 and (status >> 8) == 0)) else 1


def cmd_bench(args) -> int:
    """量 gate 延遲並跑 handle/sticky 壓測；cycles 不可用會明說。"""
    from pathlib import Path as _Path
    from runtime.bench import run_report
    sup = _sup(args.root)
    root = sup.paths["root"]
    sandbox = _Path(args.sandbox) if args.sandbox else root / "bench"
    report = run_report(sandbox, iterations=args.iterations,
                        stress_rounds=args.stress_rounds,
                        sticky_rounds=args.sticky_rounds)
    _print(report)
    return 0 if report.get("ok") else 1


def cmd_soak(args) -> int:
    """以 wall clock 跑 handle/sticky 長跑；JSON lines 進度 + 最終摘要。"""
    from pathlib import Path as _Path
    from runtime.bench import soak
    sup = _sup(args.root)
    sandbox = _Path(args.sandbox) if args.sandbox else sup.paths["root"] / "soak"
    summary = soak(sandbox, args.duration, chunk_rounds=args.chunk_rounds,
                    report_interval_s=args.report_interval)
    return 0 if not summary.get("leaked") else 1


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
    # 輸出一直是 JSON；--json 為契約相容旗標（卷二十 §6）
    p.add_argument("--json", action="store_true", help="output JSON (default; accepted for compatibility)")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("doctor", help="read-only mechanism self-check")
    p.add_argument("--json", action="store_true", help="output JSON (default; accepted for compatibility)")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("restart", help="restart runtime (software level)")
    p.add_argument("--mode", default="soft", choices=["soft", "drain", "force"])
    p.set_defaults(func=cmd_restart)

    p = sub.add_parser("demo", help="run a minimal mainspace gate demo")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("run", help="supervise a real Linux program under L5 seccomp")
    p.add_argument("--sandbox", default=".runtime-state/l5-sandbox",
                   help="sandbox root directory")
    p.add_argument("program", nargs=argparse.REMAINDER, help="program and args")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("bench", help="measure gate latency + handle/sticky soak (software level)")
    p.add_argument("--iterations", type=int, default=1000, help="gate samples per method")
    p.add_argument("--stress-rounds", type=int, default=10000, help="open/close soak rounds")
    p.add_argument("--sticky-rounds", type=int, default=2000, help="sticky/invalidate soak rounds")
    p.add_argument("--sandbox", default=None, help="sandbox dir (default <root>/bench)")
    p.set_defaults(func=cmd_bench)

    p = sub.add_parser("soak", help="long handle/sticky soak (wall-clock duration)")
    p.add_argument("--duration", type=float, default=3600.0, help="seconds (default 3600)")
    p.add_argument("--chunk-rounds", type=int, default=2000, help="rounds per chunk")
    p.add_argument("--report-interval", type=float, default=30.0, help="seconds between progress lines")
    p.add_argument("--sandbox", default=None, help="sandbox dir (default <root>/soak)")
    p.set_defaults(func=cmd_soak)

    p = sub.add_parser("serve", help="run runtime as a foreground daemon with wire host")
    p.add_argument("--socket", default=None, help="unix socket path for wire host")
    p.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
