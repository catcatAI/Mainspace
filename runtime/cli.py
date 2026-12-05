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


def cmd_metrics(args) -> int:
    sup = _sup(args.root)
    _restore_state(sup)
    m = getattr(sup.mainspace, "metrics", None)
    snap = m.snapshot() if m is not None else {}
    _print(snap)
    return 0


def cmd_events(args) -> int:
    sup = _sup(args.root)
    _restore_state(sup)
    evs = sup.resmgr.list_events()
    _print({"events": evs, "active_count": sup.resmgr.active_event_count()})
    return 0


def cmd_why(args) -> int:
    sup = _sup(args.root)
    _restore_state(sup)
    res = sup.resmgr.why(range_seconds=float(getattr(args, "range", 86400.0)))
    _print(res)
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
    profile = getattr(args, "profile", "legacy")
    if profile == "hardware_safe":
        if not sandbox.is_dir():
            _print({"ok": False, "reason": "hardware-safe sandbox must already exist"})
            return 2
    else:
        sandbox.mkdir(parents=True, exist_ok=True)
    ms = Mainspace()
    fs = FsService(sandbox)
    ms.register_service(GATE_FS, fs.make_handler(ms))
    job = "run"
    ms.create_job(job)
    trans = Translator(ms, job_id=job, sandbox_root=str(sandbox))
    sup = L5Supervisor(
        translator=trans,
        landlock=(None if profile == "hardware_safe" else getattr(args, "landlock", False)),
        namespace=(None if profile == "hardware_safe" else getattr(args, "namespace", False)),
        profile=profile,
    )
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


def cmd_bindings(args) -> int:
    """產生/檢查 Phase 5.6 Python 綁定模組（ms_bindings.py）。"""
    from runtime.bindings import write_bindings, check_drift
    import os
    out_dir = getattr(args, "dir", None) or ".runtime-state/bindings"
    if getattr(args, "check", False):
        res = check_drift(out_dir)
        _print(res)
        return 0 if res.get("ok") else 1
    res = write_bindings(out_dir)
    _print(res)
    return 0


def cmd_contract_tests(args) -> int:
    """產生/檢查 Phase 5.6 契約測試（test_ms_contract.py）。"""
    from runtime.contracttests import write_contract_tests, check_contract_tests
    out_dir = getattr(args, "dir", None) or ".runtime-state/contract-tests"
    if getattr(args, "check", False):
        res = check_contract_tests(out_dir)
        _print(res)
        return 0 if res.get("ok") else 1
    res = write_contract_tests(out_dir)
    _print(res)
    return 0


def cmd_examples(args) -> int:
    """產生並執行 Phase 5.6 範例 CI。"""
    from runtime.examples import write_examples, run_examples
    out_dir = getattr(args, "dir", None) or ".runtime-state/examples"
    res = write_examples(out_dir)
    _print({"written": res["count"], "directory": res["directory"]})
    if getattr(args, "run", False):
        rr = run_examples(out_dir)
        _print(rr)
        return 0 if rr.get("ok") else 1
    return 0


def cmd_catalog(args) -> int:
    """輸出 Phase 5.6 生成的 ms.catalog（JSON 或 Markdown）。"""
    from runtime.catalog import build_catalog, catalog_to_json, render_markdown
    cat = build_catalog()
    if getattr(args, "format", "json") == "md":
        print(render_markdown(cat))
    else:
        print(catalog_to_json(cat))
    return 0


def cmd_identify(args) -> int:
    """應用識別（Phase 5.5）：拖拽進來的應用之依賴推斷。"""
    from runtime.appident import identify_app
    path = getattr(args, "path", None)
    if not path:
        _print({"error": "path required"})
        return 1
    res = identify_app(path)
    _print(res)
    return 0


def cmd_display(args) -> int:
    """顯示經紀 smoke（Phase 3 顯示整合）。"""
    from runtime.display import DisplayBroker
    b = DisplayBroker()
    s = b.create_surface("job1", 64, 64)
    frame = bytes([0, 128, 255, 255] * (64 * 64))
    r = b.submit_frame(s.surface_id, frame)
    comp = b.composite()
    recycled = b.recycle_job("job1")
    _print({"surface": s.surface_id, "submit": r, "composite": comp,
            "recycled": recycled, "stats": b.stats()})
    return 0 if r.get("ok") else 1


def cmd_winedisplay(args) -> int:
    """Wine/X11 客體視窗 → DisplayBroker 幀橋接 smoke（Phase 3）。"""
    from runtime.winedisplay import smoke_bridge
    display = getattr(args, "display", None) or ":99"
    title = getattr(args, "title", None) or "FIRMWARE"
    res = smoke_bridge(display=display, title_filter=title)
    _print(res)
    return 0 if res.get("ok") else 1


def cmd_cas(args) -> int:
    """CAS + chunk 儲存 smoke（Phase 2）。"""
    import tempfile
    from runtime.cas import CASStore
    d = getattr(args, "dir", None) or tempfile.mkdtemp()
    store = CASStore(d)
    data = (b"hello world " * 1000)
    m = store.put(data)
    got = store.get(m["digest"])
    assert got == data
    stats_before = store.stats()
    # gc (nothing orphaned yet since manifest references chunks)
    gc_res = store.gc()
    _print({"put": m, "get_ok": got == data, "stats": stats_before,
            "gc": gc_res, "root": d})
    return 0


def cmd_dmcache(args) -> int:
    """dm-cache 分層 smoke（Phase 2）。"""
    import tempfile
    from runtime.dmcache import DmCache
    c = DmCache(fast_capacity=100, promote_threshold=2)
    # touch same key 3 times -> promote
    for _ in range(3):
        c.touch("hotkey", size=10)
    c.touch("coldkey", size=5)
    # demote idle (force time)
    demoted = c.demote_idle(now=__import__("time").time() + 1000)
    _print({"stats": c.stats(), "hot_tier": c.tier_of("hotkey"),
            "cold_tier": c.tier_of("coldkey"), "demoted": demoted})
    # manifest roundtrip
    p = tempfile.mktemp(suffix=".json")
    c.save_manifest(p)
    c2 = DmCache.load_manifest(p)
    _print({"roundtrip_ok": c2.tier_of("hotkey") == c.tier_of("hotkey"),
            "manifest": p})
    return 0


def cmd_inputrouting(args) -> int:
    """輸入路由 smoke（Phase 3）。"""
    from runtime.inputrouting import smoke_input
    res = smoke_input()
    _print(res)
    return 0 if res.get("ok") else 1


def cmd_memory(args) -> int:
    """記憶體 smoke（Phase 2）。"""
    from runtime.memory import smoke_memory
    res = smoke_memory()
    _print(res)
    return 0 if res.get("ok") else 1


def cmd_health(args) -> int:
    """健康面 smoke（Phase 2）。"""
    from runtime.health import smoke_health
    res = smoke_health()
    _print(res)
    return 0 if res.get("ok") else 1

def cmd_sensors(args) -> int:
    """硬體感測器 smoke（hwmon/EDAC/NVMe，Phase 2）。"""
    from runtime.sensors import smoke_sensors
    res = smoke_sensors()
    _print(res)
    return 0 if res.get("ok") else 1


def cmd_zram(args) -> int:
    """zram 壓縮池 smoke（Phase 2）。"""
    from runtime.zram import smoke_zram
    res = smoke_zram()
    _print(res)
    return 0 if res.get("ok") else 1


def cmd_suspend(args) -> int:
    from runtime.suspend import smoke_suspend
    res = smoke_suspend()
    _print(res)
    return 0 if res.get("ok") else 1


def cmd_scheduling(args) -> int:
    from runtime.scheduling import smoke_scheduling
    res = smoke_scheduling()
    _print(res)
    return 0 if res.get("ok") else 1


def cmd_session(args) -> int:
    """session manager smoke (vol 12 §1)."""
    from runtime.session import smoke_session
    res = smoke_session()
    _print(res)
    return 0 if res.get("ok") else 1


def cmd_advisor(args) -> int:
    """AI 顧問層狀態 + 資源預測（Phase 5.5）。"""
    from runtime.aiadvisor import advisor_status
    from runtime.resourcepred import linear_trend
    import json as _json
    st = advisor_status()
    # optional trend from --samples file (json list of [t, v])
    samples = None
    if getattr(args, "samples", None):
        with open(args.samples, encoding="utf-8") as f:
            raw = _json.load(f)
        samples = [(float(x[0]), float(x[1])) for x in raw]
    out = {"advisor": st}
    if samples:
        out["trend"] = linear_trend(samples).to_dict()
    _print(out)
    return 0


def cmd_trial(args) -> int:
    """ms-trial：執行一個 Python 檔並回報結構化錯誤。"""
    from runtime.trial import run_trial
    import json as _json
    path = args.file
    with open(path, encoding="utf-8") as f:
        code = f.read()
    res = run_trial(code, timeout=args.timeout)
    print(_json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


def cmd_demo(args) -> int:
    """最小示範：透過主空間 gate 跑一次 fs open/write/read/close。"""
    sup = _sup(args.root)
    _restore_state(sup)
    if sup.state not in ("READY", "DEGRADED") or not sup.mainspace.services:
        sup.start()
    from runtime.contract.gate import GateCall
    from runtime.services.fs import GATE_FS, OPEN, READ, WRITE, CLOSE, SEEK, F_READ, F_WRITE, F_CREATE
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
                try:
                    sup.session_mgr.open(sid)
                except Exception:  # noqa: BLE001
                    pass
            # re-bootstrap mainspace services when restored to a live state,
            # so gate dispatch works in a fresh process (services are in-memory).
            if sup.state in (RuntimeState.READY, RuntimeState.DEGRADED):
                from runtime.services.objects import GATE_OBJECT, make_handler as make_obj_handler
                from runtime.services.fs import GATE_FS, FsService
                from runtime.services.mem import GATE_MEM, MemService, ResMgrMemoryAccountingPort
                if GATE_OBJECT not in sup.mainspace.services:
                    sup.mainspace.register_service(GATE_OBJECT, make_obj_handler(sup.mainspace))
                if GATE_FS not in sup.mainspace.services:
                    fs = FsService(sup.paths["root"] / "fs-sandbox")
                    sup.mainspace.register_service(GATE_FS, fs.make_handler(sup.mainspace))
                if GATE_MEM not in sup.mainspace.services:
                    mem = MemService(accounting=ResMgrMemoryAccountingPort(sup.resmgr))
                    sup.mainspace.register_service(GATE_MEM, mem.make_handler(sup.mainspace))
                if "boot" not in sup.mainspace.jobs:
                    sup.mainspace.create_job("boot")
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

    p = sub.add_parser("metrics", help="show L3 metrics snapshot")
    p.add_argument("--root", default=".runtime-state")
    p.set_defaults(func=cmd_metrics)

    p = sub.add_parser("events", help="list runtime events")
    p.add_argument("--root", default=".runtime-state")
    p.set_defaults(func=cmd_events)

    p = sub.add_parser("why", help="diagnostic query of decisions")
    p.add_argument("--root", default=".runtime-state")
    p.add_argument("--range", type=float, default=86400.0)
    p.set_defaults(func=cmd_why)

    p = sub.add_parser("restart", help="restart runtime (software level)")
    p.add_argument("--mode", default="soft", choices=["soft", "drain", "force"])
    p.set_defaults(func=cmd_restart)

    p = sub.add_parser("demo", help="run a minimal mainspace gate demo")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("run", help="supervise a real Linux program under L5 seccomp")
    p.add_argument("--sandbox", default=".runtime-state/l5-sandbox",
                   help="sandbox root directory")
    p.add_argument("--landlock", action="store_true",
                   help="enable Landlock sandbox in legacy profile")
    p.add_argument("--namespace", action="store_true",
                   help="enable minimal mount/user namespace in legacy profile")
    p.add_argument("--profile", choices=("legacy", "hardware_safe"), default="legacy",
                   help="hardware_safe requires existing sandbox, namespace, Landlock ABI >= 5, and safe stdio")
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

    p = sub.add_parser("bindings", help="generate/check ms_bindings.py (Phase 5.6)")
    p.add_argument("--dir", default=None, help="output/check directory (default .runtime-state/bindings)")
    p.add_argument("--check", action="store_true", help="check drift instead of generating")
    p.set_defaults(func=cmd_bindings)

    p = sub.add_parser("contract-tests", help="generate/check contract tests (Phase 5.6)")
    p.add_argument("--dir", default=None, help="output/check directory")
    p.add_argument("--check", action="store_true", help="check instead of generating")
    p.set_defaults(func=cmd_contract_tests)

    p = sub.add_parser("examples", help="generate/run example CI (Phase 5.6)")
    p.add_argument("--dir", default=None, help="output directory")
    p.add_argument("--run", action="store_true", help="run the generated examples")
    p.set_defaults(func=cmd_examples)

    p = sub.add_parser("catalog", help="print generated ms.catalog (Phase 5.6)")
    p.add_argument("--format", choices=["json", "md"], default="json")
    p.set_defaults(func=cmd_catalog)

    p = sub.add_parser("identify", help="identify a dragged-in app + infer deps (Phase 5.5)")
    p.add_argument("path", help="path to app binary/manifest")
    p.set_defaults(func=cmd_identify)

    p = sub.add_parser("display", help="display broker smoke (Phase 3 display integration)")
    p.set_defaults(func=cmd_display)

    p = sub.add_parser("winedisplay", help="Wine/X11 guest window -> DisplayBroker frame bridge smoke")
    p.add_argument("--display", default=":99", help="X11 display")
    p.add_argument("--title", default="FIRMWARE", help="window title filter")
    p.set_defaults(func=cmd_winedisplay)

    p = sub.add_parser("cas", help="CAS + chunk storage smoke (Phase 2)")
    p.add_argument("--dir", default=None, help="storage root")
    p.set_defaults(func=cmd_cas)

    p = sub.add_parser("dmcache", help="dm-cache tiering smoke (Phase 2)")
    p.set_defaults(func=cmd_dmcache)

    p = sub.add_parser("inputrouting", help="input routing smoke (Phase 3)")
    p.set_defaults(func=cmd_inputrouting)

    p = sub.add_parser("memory", help="memory subsystem smoke (Phase 2)")
    p.set_defaults(func=cmd_memory)

    p = sub.add_parser("health", help="health monitor smoke (Phase 2)")
    p.set_defaults(func=cmd_health)

    p = sub.add_parser("sensors", help="hardware sensor smoke (hwmon/EDAC/NVMe)")
    p.set_defaults(func=cmd_sensors)

    p = sub.add_parser("zram", help="zram compression pool smoke (Phase 2)")
    p.set_defaults(func=cmd_zram)

    p = sub.add_parser("suspend", help="suspend/resume smoke (vol 12 §5)")
    p.set_defaults(func=cmd_suspend)

    p = sub.add_parser("scheduling", help="scheduling smoke (vol 12 §3)")
    p.set_defaults(func=cmd_scheduling)

    p = sub.add_parser("session", help="session manager smoke (vol 12)")
    p.set_defaults(func=cmd_session)

    p = sub.add_parser("advisor", help="AI advisor status + resource prediction (Phase 5.5)")
    p.add_argument("--samples", default=None, help="JSON file: list of [t, value] samples")
    p.set_defaults(func=cmd_advisor)

    p = sub.add_parser("trial", help="ms-trial: run a Python file and report structured errors")
    p.add_argument("file", help="python file to run")
    p.add_argument("--timeout", type=float, default=10.0)
    p.set_defaults(func=cmd_trial)

    p = sub.add_parser("serve", help="run runtime as a foreground daemon with wire host")
    p.add_argument("--socket", default=None, help="unix socket path for wire host")
    p.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
