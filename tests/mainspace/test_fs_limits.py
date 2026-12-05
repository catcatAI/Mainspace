from runtime.contract.errors import MsError, code_of
from runtime.contract.gate import GateCall
from runtime.mainspace import Mainspace
from runtime.services.fs import (
    FsService, GATE_FS, OPEN, READ, WRITE, LISTDIR,
    F_READ, F_WRITE, F_CREATE,
)


def _setup(root, **limits):
    ms = Mainspace()
    fs = FsService(root, **limits)
    ms.register_service(GATE_FS, fs.make_handler(ms))
    job = ms.create_job("bounded-fs")
    return ms, job


def _open(ms, job, path, flags):
    return ms.gate(
        GateCall(gate_id=GATE_FS, method=OPEN, args=[flags, 0, 0, 0],
                 payload=path.encode()),
        job_id=job,
    )


def test_read_is_bounded_and_streamed(tmp_path):
    target = tmp_path / "large.bin"
    target.write_bytes(b"abcdefghij")
    ms, job = _setup(tmp_path, max_read_bytes=4)
    opened = _open(ms, job, "large.bin", F_READ)
    assert opened.ok

    too_large = ms.gate(
        GateCall(gate_id=GATE_FS, method=READ,
                 args=[opened.handle_out, 5, 0, 0]),
        job_id=job,
    )
    assert too_large.status == code_of(MsError.MS_E_NOTSUP)

    first = ms.gate(
        GateCall(gate_id=GATE_FS, method=READ,
                 args=[opened.handle_out, 4, 0, 0]),
        job_id=job,
    )
    second = ms.gate(
        GateCall(gate_id=GATE_FS, method=READ,
                 args=[opened.handle_out, 4, 0, 0]),
        job_id=job,
    )
    assert first.payload == b"abcd"
    assert second.payload == b"efgh"


def test_write_chunk_and_file_size_limits(tmp_path):
    ms, job = _setup(
        tmp_path, max_write_bytes=4, max_file_bytes=6,
    )
    opened = _open(ms, job, "bounded.bin", F_WRITE | F_CREATE)
    assert opened.ok

    oversized = ms.gate(
        GateCall(gate_id=GATE_FS, method=WRITE,
                 args=[opened.handle_out, 0, 0, 0], payload=b"12345"),
        job_id=job,
    )
    assert oversized.status == code_of(MsError.MS_E_NOTSUP)

    first = ms.gate(
        GateCall(gate_id=GATE_FS, method=WRITE,
                 args=[opened.handle_out, 0, 0, 0], payload=b"1234"),
        job_id=job,
    )
    assert first.ok
    exceeds_file_cap = ms.gate(
        GateCall(gate_id=GATE_FS, method=WRITE,
                 args=[opened.handle_out, 1, 0, 0], payload=b"567"),
        job_id=job,
    )
    assert exceeds_file_cap.status == code_of(MsError.MS_E_NOSPACE)
    assert (tmp_path / "bounded.bin").read_bytes() == b"1234"


def test_listdir_is_bounded_without_materializing_unbounded_directory(tmp_path):
    (tmp_path / "dir").mkdir()
    (tmp_path / "dir" / "a").write_text("a")
    (tmp_path / "dir" / "b").write_text("b")
    ms, job = _setup(tmp_path, max_dir_entries=1)
    opened = _open(ms, job, "dir", F_READ)
    assert opened.ok
    result = ms.gate(
        GateCall(gate_id=GATE_FS, method=LISTDIR,
                 args=[opened.handle_out, 0, 0, 0]),
        job_id=job,
    )
    assert result.status == code_of(MsError.MS_E_NOSPACE)


def test_path_length_and_component_limits(tmp_path):
    ms, job = _setup(
        tmp_path, max_path_bytes=8, max_path_components=2,
    )
    too_long = ms.gate(
        GateCall(gate_id=GATE_FS, method=OPEN,
                 args=[F_READ, 0, 0, 0], payload=b"123456789"),
        job_id=job,
    )
    too_deep = ms.gate(
        GateCall(gate_id=GATE_FS, method=OPEN,
                 args=[F_READ, 0, 0, 0], payload=b"a/b/c"),
        job_id=job,
    )
    assert too_long.status == code_of(MsError.MS_E_POLICY)
    assert too_deep.status == code_of(MsError.MS_E_POLICY)


def test_open_requires_an_access_mode(tmp_path):
    ms, job = _setup(tmp_path)
    result = _open(ms, job, "create-only.txt", F_CREATE)
    assert result.status == code_of(MsError.MS_E_RIGHTS)
    assert not (tmp_path / "create-only.txt").exists()
    assert ms.objects == {}
