from types import SimpleNamespace

from runtime.contract.errors import MsError, code_of
from runtime.contract.gate import GateCall
from runtime.mainspace import Mainspace
from runtime.services.fs import FsService, GATE_FS, OPEN, F_READ, F_WRITE, F_CREATE, F_TRUNC


class DenyHandleGrant:
    def query(self, point, **_kwargs):
        decision = "DENY" if point == "PO_HANDLE_GRANT" else "ALLOW"
        return SimpleNamespace(decision=decision, policy_id="test", ttl_ms=0)


def test_fs_open_grant_denial_does_not_create_file_or_leave_object(tmp_path):
    ms = Mainspace(policy=DenyHandleGrant())
    fs = FsService(tmp_path)
    ms.register_service(GATE_FS, fs.make_handler(ms))
    job = ms.create_job("fs-open-denied")

    result = ms.gate(
        GateCall(gate_id=GATE_FS, method=OPEN,
                 args=[F_READ | F_WRITE | F_CREATE, 0, 0, 0],
                 payload=b"new.txt"),
        job_id=job,
    )
    assert result.status == code_of(MsError.MS_E_POLICY)
    assert not (tmp_path / "new.txt").exists()
    assert ms.objects == {}


def test_fs_truncate_grant_denial_preserves_existing_file(tmp_path):
    target = tmp_path / "existing.txt"
    target.write_bytes(b"preserve-me")
    ms = Mainspace(policy=DenyHandleGrant())
    fs = FsService(tmp_path)
    ms.register_service(GATE_FS, fs.make_handler(ms))
    job = ms.create_job("fs-truncate-denied")

    result = ms.gate(
        GateCall(gate_id=GATE_FS, method=OPEN,
                 args=[F_WRITE | F_TRUNC, 0, 0, 0],
                 payload=b"existing.txt"),
        job_id=job,
    )
    assert result.status == code_of(MsError.MS_E_POLICY)
    assert target.read_bytes() == b"preserve-me"
    assert ms.objects == {}


def test_fs_truncate_requires_write_right(tmp_path):
    target = tmp_path / "existing.txt"
    target.write_bytes(b"preserve-me")
    ms = Mainspace()
    fs = FsService(tmp_path)
    ms.register_service(GATE_FS, fs.make_handler(ms))
    job = ms.create_job("fs-truncate-read-only")

    result = ms.gate(
        GateCall(gate_id=GATE_FS, method=OPEN,
                 args=[F_READ | F_TRUNC, 0, 0, 0],
                 payload=b"existing.txt"),
        job_id=job,
    )
    assert result.status == code_of(MsError.MS_E_RIGHTS)
    assert target.read_bytes() == b"preserve-me"


def test_object_service_grant_denial_discards_unpublished_object():
    from types import SimpleNamespace
    from runtime.contract.errors import MsError, code_of
    from runtime.contract.gate import GateCall
    from runtime.mainspace import Mainspace
    from runtime.services.objects import GATE_OBJECT, METHOD_OPEN, make_handler

    class Policy:
        def query(self, point, **_kwargs):
            decision = "DENY" if point == "PO_HANDLE_GRANT" else "ALLOW"
            return SimpleNamespace(decision=decision, policy_id="test", ttl_ms=0)

    ms = Mainspace(policy=Policy())
    ms.register_service(GATE_OBJECT, make_handler(ms))
    job = ms.create_job("object-open-denied")
    result = ms.gate(
        GateCall(gate_id=GATE_OBJECT, method=METHOD_OPEN, args=[0, 0, 0, 0]),
        job_id=job,
    )
    assert result.status == code_of(MsError.MS_E_POLICY)
    assert ms.objects == {}
    assert ms.name_index == {}


def test_open_same_path_twice_creates_independent_open_descriptions(tmp_path):
    from runtime.services.fs import READ, CLOSE

    target = tmp_path / "shared.txt"
    target.write_bytes(b"independent")
    ms = Mainspace()
    fs = FsService(tmp_path)
    ms.register_service(GATE_FS, fs.make_handler(ms))
    job = ms.create_job("same-path-opens")

    first = ms.gate(
        GateCall(gate_id=GATE_FS, method=OPEN, args=[F_READ, 0, 0, 0],
                 payload=b"shared.txt"), job_id=job,
    )
    second = ms.gate(
        GateCall(gate_id=GATE_FS, method=OPEN, args=[F_READ, 0, 0, 0],
                 payload=b"shared.txt"), job_id=job,
    )
    assert first.ok and second.ok
    assert first.handle_out != second.handle_out
    object_a = ms.handle_tables[job].inspect(first.handle_out).object_ref
    object_b = ms.handle_tables[job].inspect(second.handle_out).object_ref
    assert object_a != object_b

    assert ms.gate(GateCall(gate_id=GATE_FS, method=CLOSE,
                            args=[first.handle_out, 0, 0, 0]), job_id=job).ok
    assert ms.handle_tables[job].inspect(second.handle_out).state.value == "VALID"
    read = ms.gate(GateCall(gate_id=GATE_FS, method=READ,
                            args=[second.handle_out, 64, 0, 0]), job_id=job)
    assert read.ok and read.payload == b"independent"
    assert ms.gate(GateCall(gate_id=GATE_FS, method=CLOSE,
                            args=[second.handle_out, 0, 0, 0]), job_id=job).ok
    assert ms.objects == {}
