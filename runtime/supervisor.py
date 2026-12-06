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
from runtime.resmgr_evidence import JsonlDecisionSink, append_decision_record
from runtime.broker.power import PowerAdapter
from runtime.mainspace import Mainspace
from runtime.wire.host import WireHost
from runtime.wire.identity import SameUidPeerIdentityPolicy
from runtime.services.objects import GATE_OBJECT, make_handler as make_obj_handler
from runtime.services.fs import GATE_FS, FsService
from runtime.services.mem import GATE_MEM, MemService, ResMgrMemoryAccountingPort


class Supervisor:
    def __init__(self, root: Path | None = None, socket_path: str | None = None) -> None:
        self.paths = paths(root)
        self.state = RuntimeState.OFFLINE
        self._decision_sink = JsonlDecisionSink(self.paths["decisions"])
        self.session_mgr = SessionManager()
        self.policy = PolicyModule(self.paths["decisions"], decision_sink=self._decision_sink)
        self.resmgr = ResMgr(self.paths["root"], decision_sink=self._decision_sink)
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

    def _reset_runtime_generation(self) -> None:
        """Create fresh in-process Mainspace/Policy/Metrics ownership after clean drain."""
        self.policy = PolicyModule(self.paths["decisions"], decision_sink=getattr(self, "_decision_sink", None))
        self.mainspace = Mainspace(policy=self.policy)
        self.metrics = MetricsCollector(sticky_cache=self.mainspace.sticky)
        self.mainspace.metrics = self.metrics
        self.session_mgr = SessionManager()
        self.wire_host = None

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
        self.last_decision_append = append_decision_record(
            self._decision_sink, actor="runtime.supervisor", rule=rule,
            trigger=trigger, from_state=from_state, to_state=dst.value,
            inputs=inputs, result=result, reversible=reversible,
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
        if self.state == RuntimeState.STOPPED_UNCLEAN:
            return {"ok": False, "state": self.state.value,
                    "reason": "unclean previous generation requires recovery; restart refused"}
        if self.state in (RuntimeState.STOPPED, RuntimeState.FAILED):
            self._reset_runtime_generation()
            self.state = RuntimeState.OFFLINE
        if self.state != RuntimeState.OFFLINE:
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
            self.wire_host = WireHost(
                self.mainspace, self.socket_path,
                identity_policy=SameUidPeerIdentityPolicy(self.mainspace),
            )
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
        if self.state == RuntimeState.STOPPED:
            return {"ok": True, "state": self.state.value, "clean": True,
                    "reason": "already stopped"}
        if mode not in ("soft", "drain", "force"):
            return {"ok": False, "state": self.state.value, "clean": False,
                    "reason": f"unknown mode: {mode}"}
        if (not isinstance(timeout_ms, int) or isinstance(timeout_ms, bool)
                or timeout_ms < 0 or timeout_ms > 30000):
            return {"ok": False, "state": self.state.value, "clean": False,
                    "reason": "timeout_ms must be an integer in [0, 30000]"}
        if self.state not in (RuntimeState.READY, RuntimeState.DEGRADED,
                              RuntimeState.STOPPED_UNCLEAN, RuntimeState.DRAINING):
            return {"ok": False, "state": self.state.value, "clean": False,
                    "reason": "runtime is not in a stoppable state"}

        deadline = time.monotonic() + timeout_ms / 1000.0

        # Close Gate admission before touching external ingress. This is an
        # in-process supervisor barrier; it is not a kernel/process boundary.
        admission_closed = self.mainspace.begin_job_drain("boot")
        draining_transition_ok = True
        if self.state != RuntimeState.DRAINING:
            try:
                draining_transition_ok = bool(self._transition(
                    RuntimeState.DRAINING, trigger="stop",
                    inputs={"mode": mode, "timeout_ms": timeout_ms},
                    result="gate admission closed; draining", reversible=False,
                    rule="lifecycle.drain"))
            except Exception:  # noqa: BLE001
                # State may already be DRAINING even if its status/journal write failed.
                draining_transition_ok = False

        wire_stopped = True
        if self.wire_host is not None:
            try:
                wire_stopped = bool(self.wire_host.stop(
                    timeout_s=max(0.0, deadline - time.monotonic())))
            except Exception:  # noqa: BLE001
                wire_stopped = False
            if wire_stopped:
                self.wire_host = None

        # soft performs a non-waiting drain attempt; drain spends the remaining
        # shared deadline waiting for leases; force is always classified unclean.
        drain_timeout_s = (max(0.0, deadline - time.monotonic())
                           if mode == "drain" else 0.0)
        try:
            job_drained = bool(self.mainspace.destroy_job("boot", timeout_s=drain_timeout_s))
        except Exception:  # noqa: BLE001
            job_drained = False

        self.session_mgr.close("boot")
        for sid in list(self.session_mgr.list_ids()):
            self.session_mgr.close(sid)

        drain_candidate = (admission_closed and wire_stopped and job_drained
                           and mode != "force" and draining_transition_ok)
        persistence_ok = True
        # These are outcome records, not a claim of durable transactionality.
        try:
            cp = read_checkpoint(self.paths["checkpoint"]) or {}
            cp_state = cp.get("state", {})
            if not isinstance(cp_state, dict):
                cp_state = {}
            cp_state.update({"stopped_at": time.time(),
                             "shutdown_candidate_clean": drain_candidate,
                             "shutdown_mode": mode,
                             "wire_stopped": wire_stopped,
                             "job_drained": job_drained})
            write_checkpoint(self.paths["checkpoint"], {"state": cp_state})
        except Exception:  # noqa: BLE001
            persistence_ok = False
        try:
            append(self.paths["journal"], {"kind": "runtime_stop", "mode": mode,
                                          "reason": reason,
                                          "candidate_clean": drain_candidate,
                                          "wire_stopped": wire_stopped,
                                          "job_drained": job_drained})
        except Exception:  # noqa: BLE001
            persistence_ok = False

        clean = drain_candidate and persistence_ok
        final = RuntimeState.STOPPED if clean else RuntimeState.STOPPED_UNCLEAN
        final_transition_ok = False
        try:
            final_transition_ok = bool(self._transition(
                final, trigger="stop_complete",
                inputs={"mode": mode, "wire_stopped": wire_stopped,
                        "job_drained": job_drained, "persistence_ok": persistence_ok},
                result=f"stopped: {final.value}", reversible=False))
        except Exception:  # noqa: BLE001
            final_transition_ok = False
        if not final_transition_ok:
            clean = False
            self.state = RuntimeState.STOPPED_UNCLEAN
            try:
                self._persist_status()
            except Exception:  # noqa: BLE001
                pass

        try:
            event(self.paths["events"], event_id="runtime.stop",
                  summary=f"runtime stopped in state {self.state.value}",
                  severity="info", details={"mode": mode, "reason": reason,
                                             "clean": clean, "wire_stopped": wire_stopped,
                                             "job_drained": job_drained})
        except Exception:  # noqa: BLE001
            # Event telemetry is best-effort and does not change the drain result.
            pass

        # Retain the exclusive runtime lock after an unclean stop: another
        # generation must not boot while old workers/leases may still exist.
        if clean:
            try:
                lock_released = bool(self._release_lock())
            except Exception:  # noqa: BLE001
                lock_released = False
            if not lock_released:
                clean = False
                self.state = RuntimeState.STOPPED_UNCLEAN
                try:
                    self._persist_status()
                except Exception:  # noqa: BLE001
                    pass
        return {"ok": True, "state": self.state.value, "clean": clean,
                "mode": mode, "wire_stopped": wire_stopped,
                "job_drained": job_drained, "persistence_ok": persistence_ok}

    def restart(self, *, mode: str = "drain", timeout_ms: int = 5000) -> dict[str, Any]:
        r1 = self.stop(mode=mode, timeout_ms=timeout_ms, reason="restart")
        if not r1.get("clean", False):
            return {"stop": r1,
                    "start": {"ok": False, "reason": "restart refused: previous generation did not drain cleanly"},
                    "state": self.state.value}
        self._reset_runtime_generation()
        self.state = RuntimeState.OFFLINE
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
