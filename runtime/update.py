"""Atomic update — vol 6 §6 (three-stage: stage / verify / commit).

Software-level implementation: no real fsync/rename, but the ordering and
rollback semantics are preserved. A new version is staged (CAS, doesn't touch
the current root), verified (hash + optional verifier), then committed (atomic
root-pointer switch). On any failure the current root stays authoritative and
staged bytes are released.
"""

from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Optional

from runtime.resmgr_contracts import (
    AccountingAction, AccountingCommand, AccountingDomain, AccountingPort,
)


@dataclass
class RootRecord:
    generation: int
    roots: dict[str, str]          # name -> version_id/blob_ref
    prev: Optional[int]             # previous generation number
    created: float
    verified: bool = True


@dataclass
class StagedVersion:
    version_id: str
    roots: dict[str, str]
    data: bytes
    size: int
    stage_hash: str
    staged_at: float
    verified: bool = False
    verify_error: Optional[str] = None
    status: str = "staged"          # staged/verified/committed/failed/rolled_back
    committed_at: Optional[float] = None
    generation: Optional[int] = None
    reservation_released: bool = False
    committed_accounted: bool = False


class UpdateManager:
    def __init__(self, *, current_root: Optional[RootRecord] = None,
                 decisions_path: Any = None,
                 reserve_fn: Optional[Callable[[int], None]] = None,
                 release_fn: Optional[Callable[[int], None]] = None,
                 commit_fn: Optional[Callable[[int], None]] = None,
                 rollback_commit_fn: Optional[Callable[[int], None]] = None,
                 accounting_operation_fn: Optional[Callable[[str, str, int], None]] = None,
                 retain_generations: int = 3,
                 accounting_port: Optional[AccountingPort] = None) -> None:
        self.decisions_path = decisions_path
        self.reserve_fn = reserve_fn
        self.release_fn = release_fn
        self.commit_fn = commit_fn
        self.rollback_commit_fn = rollback_commit_fn
        self.accounting_operation_fn = accounting_operation_fn
        self.accounting_port = accounting_port
        self.retain_generations = retain_generations
        if current_root is None:
            current_root = RootRecord(generation=0, roots={}, prev=None,
                                      created=time.time(), verified=True)
        self.current: RootRecord = current_root
        self.versions: dict[str, StagedVersion] = {}
        self._order: list[str] = []
        self.generations: list[RootRecord] = [self.current]
        self._max_gen_retained = retain_generations
        from runtime.child_operation_journal import ChildOperationJournal
        self.operation_journal = ChildOperationJournal("update")

    # ---- stage ----
    def stage(self, *, roots: dict[str, str], data: bytes, version_id: Optional[str] = None,
              size: Optional[int] = None) -> dict[str, Any]:
        vid = version_id or f"ver-{uuid.uuid4().hex[:8]}"
        if vid in self.versions:
            return {"ok": False, "reason": "version already staged"}
        sz = size if size is not None else len(data)
        if sz < 0:
            return {"ok": False, "reason": "negative size"}
        h = hashlib.sha256(data).hexdigest()
        v = StagedVersion(version_id=vid, roots=dict(roots), data=data, size=sz,
                          stage_hash=h, staged_at=time.time())
        # reserve space (PO_RESERVE) before staging
        if self.accounting_port is not None:
            command = AccountingCommand(
                operation_id=f"update:{vid}:reserve", action=AccountingAction.RESERVE,
                amount_bytes=int(sz), domain=AccountingDomain.RESERVATION,
                reservation_id=f"update:{vid}",
            )
            try:
                result = self.accounting_port.execute(command)
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "reason": f"reserve failed: {exc}"}
            if not result.ok:
                return {"ok": False, "reason": f"reserve failed: {result.reason or result.error_code}"}
        elif self.accounting_operation_fn is not None:
            try:
                self.accounting_operation_fn(f"update:{vid}:reserve", "reserve", int(sz))
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "reason": f"reserve failed: {e}"}
        elif self.reserve_fn is not None:
            try:
                self.reserve_fn(sz)
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "reason": f"reserve failed: {e}"}
        if self.accounting_port is not None:
            self.operation_journal.append(
                f"update:{vid}:reserve", "reserve", int(sz),
                from_state="absent", to_state="reserved",
            )
        self.versions[vid] = v
        self._order.append(vid)
        self._record("update.stage", trigger="stage", inputs={
            "version_id": vid, "size": sz, "hash": h, "roots": roots,
        }, from_state=f"gen{self.current.generation}", to_state="staged",
            result="staged", reversible=True)
        return {"ok": True, "version_id": vid, "size": sz, "hash": h,
                "generation_pending": self.current.generation + 1}

    def capture_verification_snapshot(self, version_id: str):
        """Return a detached staged version and an identity token for revalidation."""
        live = self.versions.get(version_id)
        if live is None:
            return None, None, {"ok": False, "reason": "unknown version"}
        if live.status not in ("staged", "verified"):
            return None, None, {"ok": False, "reason": f"cannot verify in state {live.status}"}
        token = (id(live), live.status, live.stage_hash, live.size, live.data)
        snapshot = replace(live, roots=dict(live.roots), data=bytes(live.data))
        return snapshot, token, None

    def apply_verification_result(self, version_id: str, token, accepted: bool,
                                  callback_error: str | None = None) -> dict[str, Any]:
        current = self.versions.get(version_id)
        if current is None or (id(current), current.status, current.stage_hash,
                               current.size, current.data) != token:
            return {"ok": False, "reason": "staged version changed while verifier was running"}
        if not accepted:
            if callback_error is not None:
                def raise_callback_error(_snapshot):
                    raise RuntimeError(callback_error)
                return self.verify(version_id, verifier=raise_callback_error)
            return self.verify(version_id, verifier=lambda _snapshot: False)
        return self.verify(version_id, verifier=lambda _snapshot: True)

    def operation_events(self):
        return self.operation_journal.events()

    def operation_observations(self):
        return self.operation_journal.observations()

    # ---- verify ----
    def verify(self, version_id: str, verifier: Optional[Callable[[StagedVersion], bool]] = None) -> dict[str, Any]:
        v = self.versions.get(version_id)
        if v is None:
            return {"ok": False, "reason": "unknown version"}
        if v.status not in ("staged", "verified"):
            return {"ok": False, "reason": f"cannot verify in state {v.status}"}
        # re-hash
        actual = hashlib.sha256(v.data).hexdigest()
        if actual != v.stage_hash:
            v.verified = False
            v.verify_error = "hash mismatch"
            v.status = "failed"
            self._release_version_reservation(v)
            self._record("update.verify", trigger="verify", inputs={
                "version_id": version_id, "expected": v.stage_hash, "actual": actual,
            }, from_state="staged", to_state="failed", result="hash_mismatch",
                reversible=True)
            return {"ok": False, "reason": "hash mismatch"}
        # optional verifier (signature/deps/sandbox self-test)
        if verifier is not None:
            try:
                ok = bool(verifier(v))
            except Exception as e:  # noqa: BLE001
                ok = False
                v.verify_error = str(e)
            if not ok:
                v.verified = False
                v.status = "failed"
                if v.verify_error is None:
                    v.verify_error = "verifier rejected"
                self._release_version_reservation(v)
                self._record("update.verify", trigger="verify", inputs={
                    "version_id": version_id, "verifier": "rejected",
                    "error": v.verify_error,
                }, from_state="staged", to_state="failed", result="verify_failed",
                    reversible=True)
                return {"ok": False, "reason": v.verify_error}
        v.verified = True
        v.status = "verified"
        self._record("update.verify", trigger="verify", inputs={
            "version_id": version_id, "hash": v.stage_hash,
        }, from_state="staged", to_state="verified", result="verified", reversible=True)
        return {"ok": True, "version_id": version_id}

    # ---- commit ----
    def commit(self, version_id: str) -> dict[str, Any]:
        v = self.versions.get(version_id)
        if v is None:
            return {"ok": False, "reason": "unknown version"}
        if v.status != "verified":
            return {"ok": False, "reason": f"not verified (state={v.status})"}
        # atomic switch of root pointer
        old_gen = self.current.generation
        new_gen = old_gen + 1
        new_root = RootRecord(
            generation=new_gen,
            roots=dict(v.roots),
            prev=old_gen,
            created=time.time(),
            verified=True,
        )
        try:
            # 1) content already staged+verified; 2) fsync dir (simulated); 3) rename root
            self.current = new_root
            self.generations.append(new_root)
            # retain only last N generations
            if len(self.generations) > self.retain_generations:
                self.generations = self.generations[-self.retain_generations:]
            v.status = "committed"
            v.committed_at = time.time()
            v.generation = new_gen
            # space accounting: committed bytes now in U, release reservation
            if self.accounting_port is not None:
                # Mark intent before invoking: the port may apply then lose its response.
                v.committed_accounted = True
                result = self.accounting_port.execute(AccountingCommand(
                    operation_id=f"update:{version_id}:commit",
                    action=AccountingAction.APPLY_DELTA,
                    amount_bytes=int(v.size),
                    domain=AccountingDomain.UPDATE_COMMITTED,
                ))
                if not result.ok:
                    raise RuntimeError(result.reason or str(result.error_code))
            elif self.accounting_operation_fn is not None:
                v.committed_accounted = True
                self.accounting_operation_fn(f"update:{version_id}:commit", "commit", int(v.size))
            elif self.commit_fn is not None:
                self.commit_fn(v.size)
                v.committed_accounted = True
            if self.accounting_port is not None:
                self.operation_journal.append(
                    f"update:{version_id}:commit", "commit", int(v.size),
                    from_state="verified", to_state="committed",
                )
            self._release_version_reservation(v)
        except Exception as e:  # noqa: BLE001
            # Restore the root pointer, but do not release P while U commit
            # outcome remains ambiguous or compensation has failed.
            self.current = self.generations[-2] if len(self.generations) >= 2 else self.generations[0]
            compensation_resolved = not v.committed_accounted
            compensation_error = None
            if v.committed_accounted:
                try:
                    if self.accounting_port is not None:
                        result = self.accounting_port.execute(AccountingCommand(
                            operation_id=f"update:{version_id}:rollback-commit",
                            action=AccountingAction.COMPENSATE,
                            amount_bytes=-int(v.size),
                            domain=AccountingDomain.UPDATE_COMMITTED,
                            related_operation_id=f"update:{version_id}:commit",
                        ))
                        if not result.ok:
                            raise RuntimeError(result.reason or str(result.error_code))
                        self.operation_journal.append(
                            f"update:{version_id}:rollback-commit", "rollback_commit", int(v.size),
                            from_state="committed", to_state="applied",
                            related_operation_id=f"update:{version_id}:commit",
                        )
                    elif self.accounting_operation_fn is not None:
                        self.accounting_operation_fn(
                            f"update:{version_id}:rollback-commit", "rollback_commit", int(v.size))
                    elif self.rollback_commit_fn is not None:
                        self.rollback_commit_fn(v.size)
                    v.committed_accounted = False
                    compensation_resolved = True
                except Exception as compensation_exc:  # noqa: BLE001
                    compensation_error = str(compensation_exc)
                    compensation_resolved = False

            reservation_error = None
            if compensation_resolved:
                try:
                    self._release_version_reservation(v)
                except Exception as release_exc:  # noqa: BLE001
                    reservation_error = str(release_exc)
            else:
                reservation_error = "reservation retained because commit compensation is unresolved"

            v.status = "failed"
            details = [str(e)]
            if compensation_error:
                details.append(f"compensation unresolved: {compensation_error}")
            if reservation_error:
                details.append(f"reservation cleanup: {reservation_error}")
            v.verify_error = "; ".join(details)
            self._record("update.commit", trigger="commit", inputs={
                "version_id": version_id, "error": v.verify_error,
            }, from_state=f"gen{old_gen}", to_state=f"gen{old_gen}", result="commit_failed",
                reversible=True)
            return {"ok": False, "reason": f"commit failed: {v.verify_error}"}
        self._record("update.commit", trigger="commit", inputs={
            "version_id": version_id, "from_gen": old_gen, "to_gen": new_gen,
            "roots": v.roots,
        }, from_state=f"gen{old_gen}", to_state=f"gen{new_gen}", result="committed",
            reversible=True)
        return {"ok": True, "version_id": version_id, "from_generation": old_gen,
                "to_generation": new_gen}

    # ---- rollback ----
    def rollback(self, version_id: Optional[str] = None) -> dict[str, Any]:
        if version_id is not None:
            v = self.versions.get(version_id)
            if v is None:
                return {"ok": False, "reason": "unknown version"}
            if v.status == "committed":
                # revert root pointer to prev generation
                if v.generation is None or len(self.generations) < 2:
                    return {"ok": False, "reason": "cannot rollback committed (no prev)"}
                prev_gen_num = v.generation - 1
                # find prev root record
                prev_root = None
                for gr in reversed(self.generations):
                    if gr.generation == prev_gen_num:
                        prev_root = gr
                        break
                if prev_root is None:
                    return {"ok": False, "reason": "prev generation not retained"}
                if v.committed_accounted:
                    if (self.accounting_port is None and self.accounting_operation_fn is None
                            and self.rollback_commit_fn is None):
                        return {"ok": False, "reason": "committed accounting rollback unavailable"}
                    try:
                        if self.accounting_port is not None:
                            result = self.accounting_port.execute(AccountingCommand(
                                operation_id=f"update:{version_id}:rollback-commit",
                                action=AccountingAction.COMPENSATE,
                                amount_bytes=-int(v.size),
                                domain=AccountingDomain.UPDATE_COMMITTED,
                                related_operation_id=f"update:{version_id}:commit",
                            ))
                            if not result.ok:
                                raise RuntimeError(result.reason or str(result.error_code))
                            self.operation_journal.append(
                                f"update:{version_id}:rollback-commit", "rollback_commit", int(v.size),
                                from_state="committed", to_state="applied",
                                related_operation_id=f"update:{version_id}:commit",
                            )
                        elif self.accounting_operation_fn is not None:
                            self.accounting_operation_fn(f"update:{version_id}:rollback-commit", "rollback_commit", int(v.size))
                        else:
                            self.rollback_commit_fn(v.size)
                    except Exception as e:  # noqa: BLE001
                        return {"ok": False, "reason": f"accounting rollback failed: {e}"}
                    v.committed_accounted = False
                self.current = prev_root
                v.status = "rolled_back"
                self._record("update.rollback", trigger="rollback", inputs={
                    "version_id": version_id, "to_gen": prev_gen_num,
                }, from_state=f"gen{v.generation}", to_state=f"gen{prev_gen_num}",
                    result="rolled_back", reversible=True)
                return {"ok": True, "version_id": version_id, "generation": prev_gen_num}
            # non-committed: release reservation
            if v.status in ("staged", "verified", "failed"):
                previous_status = v.status
                self._release_version_reservation(v)
                v.status = "rolled_back"
                self._record("update.rollback", trigger="rollback", inputs={
                    "version_id": version_id,
                }, from_state=previous_status, to_state="rolled_back", result="rolled_back",
                    reversible=True)
                return {"ok": True, "version_id": version_id}
            return {"ok": False, "reason": f"cannot rollback in state {v.status}"}
        # no version: boot-style revert to prev generation
        if len(self.generations) < 2:
            return {"ok": False, "reason": "no previous generation"}
        prev = self.generations[-2]
        self.current = prev
        self._record("update.rollback", trigger="rollback", inputs={
            "to_gen": prev.generation,
        }, from_state=f"gen{self.generations[-1].generation if len(self.generations)>1 else '?'}",
            to_state=f"gen{prev.generation}", result="rolled_back", reversible=True)
        return {"ok": True, "generation": prev.generation}

    def _release_version_reservation(self, version: StagedVersion) -> None:
        if version.reservation_released:
            return
        try:
            if self.accounting_port is not None:
                result = self.accounting_port.execute(AccountingCommand(
                    operation_id=f"update:{version.version_id}:release-reservation",
                    action=AccountingAction.RELEASE_RESERVATION,
                    amount_bytes=int(version.size),
                    domain=AccountingDomain.RESERVATION,
                    reservation_id=f"update:{version.version_id}",
                ))
                if not result.ok:
                    raise RuntimeError(result.reason or str(result.error_code))
                self.operation_journal.append(
                    f"update:{version.version_id}:release-reservation", "release", int(version.size),
                    from_state="reserved", to_state="released",
                )
            elif self.accounting_operation_fn is not None:
                self.accounting_operation_fn(
                    f"update:{version.version_id}:release-reservation", "release", int(version.size))
            elif not self._release(version.size):
                raise RuntimeError("reservation release failed")
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"reservation release failed: {exc}") from exc
        version.reservation_released = True

    def _release(self, size: int) -> bool:
        if self.release_fn is None:
            return True
        try:
            self.release_fn(size)
            return True
        except Exception:  # noqa: BLE001
            return False

    # ---- boot check ----
    def boot_check(self) -> dict[str, Any]:
        # if current root unverified, revert to prev
        if not self.current.verified:
            if len(self.generations) >= 2:
                self.current = self.generations[-2]
                self._record("update.boot_check", trigger="boot_check", inputs={
                    "reverted_to": self.current.generation,
                }, from_state="unverified", to_state=f"gen{self.current.generation}",
                    result="reverted", reversible=True)
                return {"ok": True, "action": "reverted", "generation": self.current.generation}
            self._record("update.boot_check", trigger="boot_check", inputs={},
                         from_state="unverified", to_state="unverified",
                         result="no_prev", reversible=True)
            return {"ok": False, "reason": "unverified current with no prev generation"}
        self._record("update.boot_check", trigger="boot_check", inputs={
            "generation": self.current.generation,
        }, from_state="verified", to_state="verified", result="ok", reversible=True)
        return {"ok": True, "action": "none", "generation": self.current.generation}

    # ---- status ----
    def status(self, version_id: Optional[str] = None) -> dict[str, Any]:
        if version_id is not None:
            v = self.versions.get(version_id)
            if v is None:
                return {"ok": False, "reason": "unknown version"}
            return {
                "ok": True,
                "version_id": v.version_id,
                "status": v.status,
                "verified": v.verified,
                "size": v.size,
                "hash": v.stage_hash,
                "verify_error": v.verify_error,
                "generation": v.generation,
                "committed_at": v.committed_at,
            }
        return {
            "ok": True,
            "current_generation": self.current.generation,
            "current_roots": self.current.roots,
            "current_verified": self.current.verified,
            "retained_generations": [g.generation for g in self.generations],
            "staged_versions": [self.status(v) for v in self._order],
        }

    def list_versions(self) -> list[str]:
        return list(self._order)

    def _record(self, rule: str, *, trigger: str, inputs: dict[str, Any],
                from_state: str, to_state: str, result: str, reversible: bool) -> None:
        if self.decisions_path is None:
            return
        try:
            from runtime.diag import decision_record
            decision_record(
                self.decisions_path,
                actor="update",
                rule=rule,
                trigger=trigger,
                from_state=from_state,
                to_state=to_state,
                inputs=inputs,
                result=result,
                reversible=reversible,
                policy_id="PO_RESOURCE",
            )
        except Exception:  # noqa: BLE001
            pass
