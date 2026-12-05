"""Pure in-memory tests for the FS-C1 behavioral model."""
import pytest

from runtime.services.fs_backend import (
    DirectoryDescription, FsBackendError, MockFsBackend,
)


def backend(**limits):
    fs = MockFsBackend(**limits)
    root = fs.root_capability
    fs.mkdir(root, "work")
    return fs, root


def test_open_descriptions_have_independent_offsets_and_rights():
    fs, root = backend()
    writer = fs.open(root, "work/data.bin", write=True, create=True)
    assert writer.write(b"abcdef") == 6
    reader_a = fs.open(root, "work/data.bin", read=True)
    reader_b = fs.open(root, "work/data.bin", read=True)
    assert reader_a.read(2) == b"ab"
    assert reader_a.read(2) == b"cd"
    assert reader_b.read(3) == b"abc"
    with pytest.raises(FsBackendError) as exc:
        reader_a.write(b"x")
    assert exc.value.code == "RIGHTS"
    assert fs.active_descriptions == 3


def test_append_uses_current_end_and_updates_that_description_offset():
    fs, root = backend()
    first = fs.open(root, "work/log", write=True, create=True)
    first.write(b"one")
    second = fs.open(root, "work/log", read=True, write=True)
    second.write(b"two", append=True)
    assert second.offset == 6
    second.seek(0)
    assert second.read(6) == b"onetwo"


def test_seek_sparse_write_and_fstat_are_bounded_and_deterministic():
    fs, root = backend(max_file_bytes=8)
    desc = fs.open(root, "work/blob", read=True, write=True, create=True)
    assert desc.seek(3) == 3
    desc.write(b"xy")
    assert desc.fstat() == {"size": 5, "is_dir": False, "offset": 5}
    desc.seek(0)
    assert desc.read(8) == b"\x00\x00\x00xy"
    with pytest.raises(FsBackendError) as exc:
        desc.write(b"1234")
    assert exc.value.code == "NO_SPACE"


def test_directory_listing_is_sorted_and_bounded():
    fs, root = backend(max_dir_entries=2)
    fs.open(root, "work/z", write=True, create=True).close()
    fs.open(root, "work/a", write=True, create=True).close()
    directory = fs.open(root, "work", read=True)
    assert isinstance(directory, DirectoryDescription)
    assert [entry.name for entry in directory.listdir()] == ["a", "z"]
    fs.open(root, "work/m", write=True, create=True).close()
    with pytest.raises(FsBackendError) as exc:
        directory.listdir()
    assert exc.value.code == "LIMIT"


def test_path_and_root_capability_validation():
    fs, root = backend(max_path_bytes=16, max_path_components=2)
    for invalid in ("../escape", "/absolute", "a/../../b", "x/y/z"):
        with pytest.raises(FsBackendError):
            fs.stat(root, invalid)
    with pytest.raises(FsBackendError) as exc:
        fs.stat(type(root)("forged"), "work")
    assert exc.value.code == "INVALID_ROOT"
    with pytest.raises(FsBackendError) as exc:
        fs.stat(root, "a" * 17)
    assert exc.value.code == "LIMIT"


def test_close_is_idempotent_and_use_after_close_fails():
    fs, root = backend()
    desc = fs.open(root, "work/item", write=True, create=True)
    assert fs.active_descriptions == 1
    assert desc.close() is True
    assert desc.close() is False
    assert fs.active_descriptions == 0
    with pytest.raises(FsBackendError) as exc:
        desc.write(b"late")
    assert exc.value.code == "CLOSED"


def test_create_requires_existing_directory_and_truncate_requires_write():
    fs, root = backend()
    with pytest.raises(FsBackendError) as exc:
        fs.open(root, "missing/file", write=True, create=True)
    assert exc.value.code == "NOT_FOUND"
    with pytest.raises(FsBackendError) as exc:
        fs.open(root, "work/file", read=True, create=True, truncate=True)
    assert exc.value.code == "RIGHTS"


def test_read_and_write_limits_are_enforced():
    fs, root = backend(max_read_bytes=3, max_write_bytes=3)
    desc = fs.open(root, "work/data", read=True, write=True, create=True)
    with pytest.raises(FsBackendError) as exc:
        desc.write(b"four")
    assert exc.value.code == "LIMIT"
    desc.write(b"abc")
    desc.seek(0)
    with pytest.raises(FsBackendError) as exc:
        desc.read(4)
    assert exc.value.code == "LIMIT"
    assert desc.read(3) == b"abc"


def test_directory_response_byte_budget_is_enforced():
    fs, root = backend(max_dir_bytes=40)
    fs.open(root, "work/long-filename", write=True, create=True).close()
    directory = fs.open(root, "work", read=True)
    with pytest.raises(FsBackendError) as exc:
        directory.listdir()
    assert exc.value.code == "LIMIT"
