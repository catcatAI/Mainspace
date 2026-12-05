import io
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

from runtime.cas import CASStore


HASH = "a" * 64


def store_stub():
    store = object.__new__(CASStore)
    store._blob_path = lambda digest: Path("synthetic-cas-blob")
    return store


def test_bounded_raw_blob_read_uses_declared_maximum(monkeypatch):
    payload = b"bounded"
    reads = []

    class TrackingBytesIO(io.BytesIO):
        def read(self, size=-1):
            reads.append(size)
            return super().read(size)

    monkeypatch.setattr("runtime.cas.os.open", lambda *args: 91)
    monkeypatch.setattr(
        "runtime.cas.os.fstat",
        lambda fd: SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_size=len(payload)),
    )
    monkeypatch.setattr("runtime.cas.os.fdopen", lambda fd, mode: TrackingBytesIO(payload))
    result = store_stub().get_blob_bounded(HASH, len(payload))
    assert result == payload
    assert reads == [len(payload) + 1]


def test_bounded_raw_blob_rejects_oversized_file_before_read(monkeypatch):
    closed = []
    monkeypatch.setattr("runtime.cas.os.open", lambda *args: 92)
    monkeypatch.setattr(
        "runtime.cas.os.fstat",
        lambda fd: SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_size=100),
    )
    monkeypatch.setattr("runtime.cas.os.close", lambda fd: closed.append(fd))
    monkeypatch.setattr(
        "runtime.cas.os.fdopen",
        lambda fd, mode: (_ for _ in ()).throw(AssertionError("must not read")),
    )
    with pytest.raises(ValueError, match="bounded"):
        store_stub().get_blob_bounded(HASH, 10)
    assert closed == [92]


def test_bounded_raw_blob_detects_growth_after_fstat(monkeypatch):
    monkeypatch.setattr("runtime.cas.os.open", lambda *args: 93)
    monkeypatch.setattr(
        "runtime.cas.os.fstat",
        lambda fd: SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_size=5),
    )
    monkeypatch.setattr("runtime.cas.os.fdopen", lambda fd, mode: io.BytesIO(b"123456"))
    with pytest.raises(ValueError, match="grew"):
        store_stub().get_blob_bounded(HASH, 5)


def test_bounded_raw_blob_rejects_invalid_digest_without_open(monkeypatch):
    monkeypatch.setattr(
        "runtime.cas.os.open",
        lambda *args: (_ for _ in ()).throw(AssertionError("must not open")),
    )
    with pytest.raises(ValueError, match="digest"):
        store_stub().get_blob_bounded("../escape", 10)
