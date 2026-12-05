"""Runtime supervisor: owns lifecycle state and orchestrates boot/shutdown."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from runtime.state import RuntimeState, can_transition
from runtime.storage import paths
from runtime.journal import append, read_all, read_checkpoint, write_checkpoint, replay
from runtime.diag import decision_record, event
from runtime.selfcheck import run_all
from runtime.session import SessionManager
from runtime.policy import PolicyModule
from runtime.metrics import MetricsCollector
from runtime.resmgr import ResMgr
from runtime.broker.power import PowerAdapter
from runtime.mainspace import Mainspace
from runtime.wire.host import WireHost
from runtime.services.objects import GATE_OBJECT, make_handler as make_obj_handler
from runtime.services.fs import GATE_FS, FsService
from runtime.services.mem import GATE_MEM, MemService, ResMgrMemoryAccountingPort


class Supervisor:
    def __init__(self, root: Path | None = None, socket_path: str | None = None) -> None:
        self.paths = paths(root)
        self.state = RuntimeState.OFFLINE
        self.session_mgr = SessionManager()
        self.policy = PolicyModule(self.paths["decisions"])
        self.resmgr = ResMgr(self.paths["root"])
        self.power = PowerAdapter()
        self.mainspace = Mainspace(policy=self.policy)
        # wire metrics collector (vol 14 §1.1)
        self.metrics = MetricsCollector(sticky_cache=self.mainspace.sticky)
        self.mainspace.metrics = self.metrics
        self.socket_path = socket_path or str(self.paths["root"] / "ms.sock")
        self.wire_host = None
        self._lock_fd: int | None = None
        self._lock_identity: tuple[int, int] | None = None
        self._boot_started: float | None = None

    # ---- locking (software-level, single instance) ----
    def _acquire_lock(self) -> bool:
        lock_path = self.paths["lock"]
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            return False
        os.write(fd, str(os.getpid()).encode())
        stat = os.fstat(fd)
        self._lock_fd = fd
        self._lock_identity = (stat.st_dev, stat.st_ino)
        return True

    def _release_lock(self) -> bool:
        # A restored/read-only Supervisor may know the runtime state without
        # owning its lock. Never unlink a lock owned by another instance.
        fd = self._lock_fd
        identity = self._lock_identity
        if fd is None or identity is None:
            return False
        try:
            os.close(fd)
        except OSError:
            pass
        self._lock_fd = None
        self._lock_identity = None
        try:
            stat = self.paths["lock"].stat(follow_symlinks=False)
            if (stat.st_dev, stat.st_ino) != identity:
                return False
            self.paths["lock"].unlink()
            return True
        except FileNotFoundError:
            return False
        except OSError:
            return False

    def _transition(self, dst: RuntimeState, *, trigger: str, inputs: dict[str, Any],
                    result: str, reversible: bool = True, rule: str = "lifecycle.transition") -> bool:
        if not can_transition(self.state, dst):
            return False
        from_state = self.state.value
        self.state = dst
        decision_record(
            self.paths["decisions"],
            actor="runtime.supervisor",
            rule=rule,
            trigger=trigger,
            from_state=from_state,
            to_state=dst.value,
            inputs=inputs,
            result=result,
            reversible=reversible,
            policy_id="PO_LIFECYCLE",
        )
        self._persist_status()
        return True

    def _persist_status(self) -> None:
        status = {
            "state": self.state.value,
            "pid": os.getpid(),
            "updated_at": time.time(),
            "sessions": self.session_mgr.list_ids(),
        }
        self.paths["status"].write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")

    # ---- boot ----
    def start(self, *, mode: str = "software") -> dict[str, Any]:
        if self.state not in (RuntimeState.OFFLINE, RuntimeState.STOPPED, RuntimeState.STOPPED_UNCLEAN, RuntimeState.FAILED):
            return {"ok": False, "state": self.state.value, "reason": "already running or booting"}

        if not self._acquire_lock():
            return {"ok": False, "state": self.state.value, "reason": "another runtime instance holds the lock"}

        self._boot_started = time.time()
        self._transition(RuntimeState.BOOTING, trigger="start", inputs={"mode": mode},
                         result="booting", reversible=False, rule="lifecycle.boot")

        # S1: journal open + replay
        cp = read_checkpoint(self.paths["checkpoint"])
        entries = read_all(self.paths["journal"])
        base_state = cp.get("state") if cp else None
        recovered = replay(base_state, entries)

        # S2: mechanism self-check (read-only)
        sc = run_all()
        critical_ok = sc["critical_ok"]

        # S3: core services are already in-process stubs; record readiness
        #     Bootstrap mainspace object service (minimal)
        self.mainspace.register_service(GATE_OBJECT, make_obj_handler(self.mainspace))
        fs = FsService(self.paths["root"] / "fs-sandbox")
        self.mainspace.register_service(GATE_FS, fs.make_handler(self.mainspace))
        mem = MemService(accounting=ResMgrMemoryAccountingPort(self.resmgr))
        self.mainspace.register_service(GATE_MEM, mem.make_handler(self.mainspace))
        self.mainspace.create_job("boot")
        # S4: open boot session
        self.session_mgr.open("boot")

        # S5: cross-process wire host (daemon/IPC) — optional but default on
        try:
            self.wire_host = WireHost(self.mainspace, self.socket_path, job_id="boot")
            self.wire_host.start()
        except OSError:
            self.wire_host = None

        # Decide final boot state
        if not critical_ok:
            self._transition(RuntimeState.DEGRADED if False else RuntimeState.DEGRADED,
                             trigger="selfcheck", inputs={"missing": sc["missing_list"]},
                             result="degraded: critical mechanisms missing", reversible=True)
            # Actually use DEGRADED
            final = RuntimeState.DEGRADED
        else:
            final = RuntimeState.READY

        # ensure state reflects decision (transition already moved to BOOTING only)
        if self.state == RuntimeState.BOOTING:
            self._transition(final, trigger="boot_complete",
                             inputs={"selfcheck": sc, "recovered_last_seq": recovered.get("last_seq", 0)},
                             result=f"booted: {final.value}", reversible=False)

        # persist checkpoint of recovered state
        write_checkpoint(self.paths["checkpoint"], {"state": recovered, "booted_at": time.time()})

        event(self.paths["events"], event_id="runtime.boot",
              summary=f"runtime booted in state {self.state.value}",
              severity="info", details={"selfcheck": sc, "mode": mode})

        return {
            "ok": True,
            "state": self.state.value,
            "selfcheck": sc,
            "recovered_last_seq": recovered.get("last_seq", 0),
            "duration_ms": int((time.time() - self._boot_started) * 1000),
        }

    # ---- shutdown ----
    def stop(self, *, mode: str = "drain", timeout_ms: int = 5000, reason: str = "") -> dict[str, Any]:
        if self.state in (RuntimeState.OFFLINE, RuntimeState.STOPPED, RuntimeState.STOPPED_UNCLEAN):
            return {"ok": True, "state": self.state.value, "reason": "already stopped"}

        if mode not in ("soft", "drain", "force"):
            return {"ok": False, "state": self.state.value, "reason": f"unknown mode: {mode}"}

        # D0: request recorded
        decision_record(
            self.paths["decisions"], actor="runtime.supervisor", rule="lifecycle.shutdown",
            trigger="stop", from_state=self.state.value, to_state="DRAINING",
            inputs={"mode": mode, "timeout_ms": timeout_ms, "reason": reason},
            result="draining", reversible=False, policy_id="PO_LIFECYCLE",
        )

        self._transition(RuntimeState.DRAINING, trigger="stop", inputs={"mode": mode},
                         result="draining", reversible=False, rule="lifecycle.drain")

        # D2: drain (bounded, simulated)
        drained_ok = True
        if mode == "force":
            drained_ok = False  # forced: skip graceful drain

        # D3: revoke & flush
        self.session_mgr.close("boot")
        # close any remaining sessions
        for sid in list(self.session_mgr.list_ids()):
            self.session_mgr.close(sid)

        # flush a final checkpoint marking stopped
        cp = read_checkpoint(self.paths["checkpoint"]) or {}
        cp_state = cp.get("state", {})
        cp_state["stopped_at"] = time.time()
        write_checkpoint(self.paths["checkpoint"], {"state": cp_state})

        append(self.paths["journal"], {"kind": "runtime_stop", "mode": mode, "reason": reason})

        # D4: determine clean vs unclean
        clean = drained_ok and (mode != "force")
        final = RuntimeState.STOPPED if clean else RuntimeState.STOPPED_UNCLEAN
        self._transition(final, trigger="stop_complete", inputs={"mode": mode},
                         result=f"stopped: {final.value}", reversible=False)

        event(self.paths["events"], event_id="runtime.stop",
              summary=f"runtime stopped in state {self.state.value}",
              severity="info", details={"mode": mode, "reason": reason})

        if self.wire_host is not None:
            try:
                self.wire_host.stop()
            except Exception:
                pass
            self.wire_host = None
        self._release_lock()
        return {"ok": True, "state": self.state.value, "clean": clean, "mode": mode}

    def restart(self, *, mode: str = "soft") -> dict[str, Any]:
        r1 = self.stop(mode=mode, reason="restart")
        # reset in-memory state for a fresh boot
        self.state = RuntimeState.OFFLINE
        self.session_mgr = SessionManager()
        r2 = self.start(mode="software")
        return {"stop": r1, "start": r2, "state": self.state.value}

    def status(self) -> dict[str, Any]:
        sc = run_all()
        return {
            "state": self.state.value,
            "sessions": self.session_mgr.list_ids(),
            "mainspace": {
                "objects": len(self.mainspace.objects),
                "gates": sorted(self.mainspace.services.keys()),
                "jobs": sorted(self.mainspace.jobs),
            },
            "selfcheck": sc,
            "capacity": self.resmgr.capacity(),
            "health": self.resmgr.health(),
            "power": {
                "software_shutdown": self.power.capability().software_shutdown,
                "machine_shutdown": self.power.capability().machine_shutdown,
                "machine_reboot": self.power.capability().machine_reboot,
            },
            "paths": {k: str(v) for k, v in self.paths.items()},
        }

    def doctor(self) -> dict[str, Any]:
        sc = run_all()
        return {
            "state": self.state.value,
            "selfcheck": sc,
            "critical_ok": sc["critical_ok"],
            "available": sc["available_list"],
            "missing": sc["missing_list"],
            "suggestion": (
                "all critical mechanisms present" if sc["critical_ok"]
                else "install/enable missing mechanisms or run in degraded mode"
            ),
        }
