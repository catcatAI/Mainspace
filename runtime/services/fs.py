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
import threading
import uuid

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
SEEK = 5
FSTAT = 6
LISTDIR = 7

F_READ = 1
F_WRITE = 2
F_CREATE = 4
F_TRUNC = 8


class FsService:
    def __init__(self, root: Path, *, max_read_bytes: int = 1 << 20,
                 max_write_bytes: int = 1 << 20, max_file_bytes: int = 64 << 20,
                 max_dir_entries: int = 4096, max_path_bytes: int = 4096,
                 max_path_components: int = 128) -> None:
        self._lock = threading.RLock()
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.max_read_bytes = max(1, int(max_read_bytes))
        self.max_write_bytes = max(1, int(max_write_bytes))
        self.max_file_bytes = max(1, int(max_file_bytes))
        self.max_dir_entries = max(1, int(max_dir_entries))
        self.max_path_bytes = max(1, int(max_path_bytes))
        self.max_path_components = max(1, int(max_path_components))

    def _resolve(self, rel: str) -> Path | None:
        # Normalize and confine to root. This path-based model is not TOCTOU-safe.
        if not isinstance(rel, str) or "\x00" in rel:
            return None
        rel = rel.lstrip("/").replace("\\", "/")
        if len(rel.encode("utf-8", errors="replace")) > self.max_path_bytes:
            return None
        if len([part for part in rel.split("/") if part not in ("", ".")]) > self.max_path_components:
            return None
        p = (self.root / rel).resolve()
        try:
            p.relative_to(self.root)
        except ValueError:
            return None
        return p

    def make_handler(self, ms):
        def dispatch(call: GateCall, ctx: dict) -> GateResult:
            job_id = ctx.get("job_id", "")
            ht = ms.handle_tables.get(job_id)
            if call.method == OPEN:
                path = call.payload.decode("utf-8", errors="replace")
                flags = call.args[0]
                if isinstance(flags, bool) or not isinstance(flags, int) or flags < 0:
                    return GateResult(status=code_of(MsError.MS_E_NOTSUP))
                p = self._resolve(path)
                if p is None:
                    return GateResult(status=code_of(MsError.MS_E_POLICY))
                if flags & ~(F_READ | F_WRITE | F_CREATE | F_TRUNC):
                    return GateResult(status=code_of(MsError.MS_E_NOTSUP))
                if not (flags & (F_READ | F_WRITE)):
                    return GateResult(status=code_of(MsError.MS_E_RIGHTS))
                if (flags & F_TRUNC) and not (flags & F_WRITE):
                    return GateResult(status=code_of(MsError.MS_E_RIGHTS))
                if not p.exists() and not (flags & F_CREATE):
                    return GateResult(status=code_of(MsError.MS_E_IO))
                # Multiple OPEN calls may target the same path; each open description
                # is a distinct Mainspace object with its own offset/rights.
                obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB,
                                       f"{p}#open-{uuid.uuid4().hex}",
                                       ObjectTraits(regenerable=False, intent=Intent.DURABLE),
                                       data={"path": str(p), "flags": flags, "pos": 0}, job_id=job_id)
                rights = 0
                if flags & F_READ:
                    rights |= RIGHT_READ
                if flags & F_WRITE:
                    rights |= RIGHT_WRITE
                if rights == 0:
                    rights = RIGHT_READ
                h = ms.grant_handle(obj.obj_id, job_id, rights)
                if h == 0:
                    ms.discard_unreferenced_object(obj.obj_id)
                    return GateResult(status=code_of(MsError.MS_E_POLICY))
                # Filesystem mutation occurs only after both OPEN and Handle-grant policy pass.
                try:
                    if flags & F_CREATE:
                        p.parent.mkdir(parents=True, exist_ok=True)
                        if not p.exists():
                            p.write_bytes(b"")
                    if flags & F_TRUNC:
                        p.write_bytes(b"")
                except OSError:
                    ms.close_handle(h, job_id, policy_checked=True)
                    return GateResult(status=code_of(MsError.MS_E_IO))
                return GateResult(status=0, handle_out=h)

            if call.method == READ:
                handle = call.args[0]
                max_len = call.args[1] or min(65536, self.max_read_bytes)
                if isinstance(max_len, bool) or not isinstance(max_len, int) or max_len < 0 or max_len > self.max_read_bytes:
                    return GateResult(status=code_of(MsError.MS_E_NOTSUP))
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.inspect(handle)
                if entry is None or entry.state != HandleState.VALID:
                    return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
                if not (entry.rights & RIGHT_READ):
                    return GateResult(status=code_of(MsError.MS_E_RIGHTS))
                obj = ms.get_object(entry.object_ref)
                if obj is None:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                p = Path(obj.data["path"])
                pos = obj.data.get("pos", 0)
                try:
                    if p.is_dir():
                        return GateResult(status=code_of(MsError.MS_E_IO))
                    with p.open("rb") as stream:
                        stream.seek(pos)
                        data = stream.read(max_len)
                except OSError:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                obj.data["pos"] = pos + len(data)
                return GateResult(status=0, out_len=len(data), payload=data)

            if call.method == WRITE:
                handle = call.args[0]
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.inspect(handle)
                if entry is None or entry.state != HandleState.VALID:
                    return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
                if not (entry.rights & RIGHT_WRITE):
                    return GateResult(status=code_of(MsError.MS_E_RIGHTS))
                obj = ms.get_object(entry.object_ref)
                if obj is None:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                p = Path(obj.data["path"])
                data = call.payload
                append_mode = call.args[1]
                if (len(data) > self.max_write_bytes
                        or isinstance(append_mode, bool)
                        or not isinstance(append_mode, int)
                        or append_mode not in (0, 1)):
                    return GateResult(status=code_of(MsError.MS_E_NOTSUP))
                pos = obj.data.get("pos", 0)
                try:
                    if p.is_dir():
                        return GateResult(status=code_of(MsError.MS_E_IO))
                    current_size = p.stat().st_size if p.exists() else 0
                    if append_mode == 1:  # append mode flag
                        end_pos = current_size + len(data)
                    else:
                        end_pos = max(current_size, pos + len(data))
                    if end_pos > self.max_file_bytes:
                        return GateResult(status=code_of(MsError.MS_E_NOSPACE))
                    mode = "r+b" if p.exists() else "w+b"
                    with p.open(mode) as stream:
                        if append_mode == 1:
                            stream.seek(0, os.SEEK_END)
                            obj.data["pos"] = end_pos
                        else:
                            stream.seek(pos)
                            obj.data["pos"] = pos + len(data)
                        stream.write(data)
                except OSError:
                    return GateResult(status=code_of(MsError.MS_E_IO))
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

            if call.method == FSTAT:
                handle = call.args[0]
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.inspect(handle)
                if entry is None or entry.state != HandleState.VALID:
                    return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
                obj = ms.get_object(entry.object_ref)
                if obj is None:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                p = Path(obj.data["path"])
                if not p.exists():
                    return GateResult(status=code_of(MsError.MS_E_IO))
                st = p.stat()
                info = {"size": st.st_size, "mode": st.st_mode,
                        "is_dir": p.is_dir(), "pos": obj.data.get("pos", 0)}
                payload = json.dumps(info).encode("utf-8")
                return GateResult(status=0, out_len=len(payload), payload=payload)

            if call.method == SEEK:
                handle = call.args[0]
                offset = call.args[1]
                whence = call.args[2]
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.inspect(handle)
                if entry is None or entry.state != HandleState.VALID:
                    return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
                obj = ms.get_object(entry.object_ref)
                if obj is None:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                p = Path(obj.data["path"])
                size = p.stat().st_size if p.exists() else 0
                pos = obj.data.get("pos", 0)
                if whence == 0:  # SEEK_SET
                    newpos = offset
                elif whence == 1:  # SEEK_CUR
                    newpos = pos + offset
                elif whence == 2:  # SEEK_END
                    newpos = size + offset
                else:
                    return GateResult(status=code_of(MsError.MS_E_NOTSUP))
                if newpos < 0:
                    return GateResult(status=code_of(MsError.MS_E_NOTSUP))
                obj.data["pos"] = newpos
                return GateResult(status=0, aux=newpos)

            if call.method == LISTDIR:
                # args[0] = handle (directory)
                handle = call.args[0]
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.inspect(handle)
                if entry is None or entry.state != HandleState.VALID:
                    return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
                obj = ms.get_object(entry.object_ref)
                if obj is None:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                p = Path(obj.data["path"])
                if not p.exists() or not p.is_dir():
                    return GateResult(status=code_of(MsError.MS_E_IO))
                entries = []
                try:
                    for child in p.iterdir():
                        if len(entries) >= self.max_dir_entries:
                            return GateResult(status=code_of(MsError.MS_E_NOSPACE))
                        st = child.stat()
                        entries.append({"name": child.name, "is_dir": child.is_dir(), "size": st.st_size})
                    entries.sort(key=lambda item: item["name"])
                except OSError:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                payload = json.dumps(entries).encode()
                if len(payload) > self.max_read_bytes:
                    return GateResult(status=code_of(MsError.MS_E_NOSPACE))
                return GateResult(status=0, out_len=len(payload), payload=payload)

            if call.method == CLOSE:
                handle = call.args[0]
                return ms.close_handle(handle, job_id, policy_checked=True)

            return GateResult(status=code_of(MsError.MS_E_NOTSUP))
        def handler(call: GateCall, ctx: dict) -> GateResult:
            # Different object handles may refer to the same sandbox path.
            # Serialize filesystem mutations until path-level locks are introduced.
            with self._lock:
                return dispatch(call, ctx)

        handler.__mainspace_contracts__ = {
            READ: (0, RIGHT_READ), WRITE: (0, RIGHT_WRITE),
            CLOSE: (0, 0), SEEK: (0, 0), FSTAT: (0, RIGHT_READ), LISTDIR: (0, RIGHT_READ),
        }
        handler.__mainspace_policy_points__ = {
            OPEN: ("PO_OPEN", "file", RIGHT_READ),
            READ: ("PO_HANDLE_USE", "", 0), WRITE: ("PO_HANDLE_USE", "", 0),
            SEEK: ("PO_HANDLE_USE", "", 0), FSTAT: ("PO_HANDLE_USE", "", 0),
            LISTDIR: ("PO_HANDLE_USE", "", 0), STAT: ("PO_FS_STAT", "file", RIGHT_READ),
            CLOSE: ("PO_HANDLE_CLOSE", "", 0),
        }
        return handler
