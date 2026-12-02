"""最小 FS 服務（卷十四 Phase 1 目標的軟體骨架）。

gate_id = GATE_FS
Methods:
  OPEN  (0): payload=path utf-8, args[0]=flags(1=read,2=write,4=create,8=trunc) -> handle_out
  READ  (1): args[0]=handle, args[1]=max_len -> payload bytes
  WRITE (2): args[0]=handle, payload=data -> aux=bytes_written
  STAT  (3): payload=path utf-8 -> payload json
  CLOSE (4): args[0]=handle

所有路徑限制在 sandbox root 內，拒絕越界。
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from runtime.contract.gate import GateCall, GateResult
from runtime.contract.errors import MsError, code_of
from runtime.contract.handle import HandleState, RIGHT_READ, RIGHT_WRITE
from runtime.mainspace.objects import ObjectType, Namespace, ObjectTraits, Intent

GATE_FS = 1
OPEN = 0
READ = 1
WRITE = 2
STAT = 3
CLOSE = 4

F_READ = 1
F_WRITE = 2
F_CREATE = 4
F_TRUNC = 8


class FsService:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, rel: str) -> Path | None:
        # Normalize and confine to root
        rel = rel.lstrip("/").replace("\\", "/")
        p = (self.root / rel).resolve()
        try:
            p.relative_to(self.root)
        except ValueError:
            return None
        return p

    def make_handler(self, ms):
        def handler(call: GateCall, ctx: dict) -> GateResult:
            job_id = ctx.get("job_id", "")
            ht = ms.handle_tables.get(job_id)
            if call.method == OPEN:
                path = call.payload.decode("utf-8", errors="replace")
                flags = call.args[0]
                p = self._resolve(path)
                if p is None:
                    return GateResult(status=code_of(MsError.MS_E_POLICY))
                if flags & F_CREATE:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    if flags & F_TRUNC:
                        p.write_bytes(b"")
                    elif not p.exists():
                        p.write_bytes(b"")
                if not p.exists():
                    return GateResult(status=code_of(MsError.MS_E_IO))
                obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB, str(p),
                                       ObjectTraits(regenerable=False, intent=Intent.DURABLE),
                                       data={"path": str(p), "flags": flags})
                rights = 0
                if flags & F_READ:
                    rights |= RIGHT_READ
                if flags & F_WRITE:
                    rights |= RIGHT_WRITE
                if rights == 0:
                    rights = RIGHT_READ
                h = ms.grant_handle(obj.obj_id, job_id, rights)
                return GateResult(status=0, handle_out=h)

            if call.method == READ:
                handle = call.args[0]
                max_len = call.args[1] or 65536
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.lookup(handle)
                if entry is None or entry.state != HandleState.VALID:
                    return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
                if not (entry.rights & RIGHT_READ):
                    return GateResult(status=code_of(MsError.MS_E_RIGHTS))
                obj = ms.get_object(entry.object_ref)
                if obj is None:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                p = Path(obj.data["path"])
                data = p.read_bytes()[:max_len]
                return GateResult(status=0, out_len=len(data), payload=data)

            if call.method == WRITE:
                handle = call.args[0]
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.lookup(handle)
                if entry is None or entry.state != HandleState.VALID:
                    return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
                if not (entry.rights & RIGHT_WRITE):
                    return GateResult(status=code_of(MsError.MS_E_RIGHTS))
                obj = ms.get_object(entry.object_ref)
                if obj is None:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                p = Path(obj.data["path"])
                data = call.payload
                if call.args[1] == 1:  # append mode flag
                    with p.open("ab") as f:
                        f.write(data)
                else:
                    p.write_bytes(data)
                return GateResult(status=0, out_len=len(data), aux=len(data))

            if call.method == STAT:
                path = call.payload.decode("utf-8", errors="replace")
                p = self._resolve(path)
                if p is None:
                    return GateResult(status=code_of(MsError.MS_E_POLICY))
                if not p.exists():
                    return GateResult(status=code_of(MsError.MS_E_IO))
                st = p.stat()
                info = {"path": str(p.relative_to(self.root)), "size": st.st_size,
                        "is_dir": p.is_dir(), "mtime": st.st_mtime}
                payload = json.dumps(info).encode("utf-8")
                return GateResult(status=0, out_len=len(payload), payload=payload)

            if call.method == CLOSE:
                handle = call.args[0]
                return ms.close_handle(handle, job_id)

            return GateResult(status=code_of(MsError.MS_E_NOTSUP))
        return handler
