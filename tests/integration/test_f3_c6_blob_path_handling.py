"""F3-C6 raw/chunk blob path handling; execute only in an approved disposable VM."""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

from runtime.cas import CASStore


def _run_bounded_reader_subprocess(root, digest: str, *, chunked: bool) -> subprocess.CompletedProcess:
    if chunked:
        code = (
            "import sys; from runtime.cas import CASStore; "
            "CASStore(sys.argv[1]).get_bounded(sys.argv[2], 64)"
        )
    else:
        code = (
            "import sys; from runtime.cas import CASStore; "
            "CASStore(sys.argv[1]).get_blob_bounded(sys.argv[2], 64)"
        )
    return subprocess.run(
        [sys.executable, "-c", code, str(root), digest],
        capture_output=True,
        text=True,
        timeout=3,
        check=False,
    )


def test_f3_c6_raw_blob_symlink_is_rejected(tmp_path):
    store = CASStore(tmp_path / "raw-symlink-cas")
    payload = b"raw-blob-symlink-target"
    digest = store.put_blob(payload)
    outside = tmp_path / "outside-raw.bin"
    outside.write_bytes(payload)
    blob_path = store._blob_path(digest)
    blob_path.unlink()
    blob_path.symlink_to(outside)

    with pytest.raises(OSError):
        store.get_blob_bounded(digest, len(payload))


def test_f3_c6_chunk_blob_symlink_is_rejected(tmp_path):
    store = CASStore(tmp_path / "chunk-symlink-cas")
    payload = b"chunked-blob-symlink-target"
    manifest = store.put(payload, chunk_size=5)
    chunk_digest = manifest["chunks"][0]
    outside = tmp_path / "outside-chunk.bin"
    outside.write_bytes(payload[:5])
    chunk_path = store._blob_path(chunk_digest)
    chunk_path.unlink()
    chunk_path.symlink_to(outside)

    with pytest.raises(OSError):
        store.get_bounded(manifest["digest"], len(payload))


def test_f3_c6_raw_blob_fifo_is_rejected_without_blocking(tmp_path):
    store = CASStore(tmp_path / "raw-fifo-cas")
    digest = store.put_blob(b"raw-fifo-target")
    blob_path = store._blob_path(digest)
    blob_path.unlink()
    os.mkfifo(blob_path)

    result = _run_bounded_reader_subprocess(store.root, digest, chunked=False)
    assert result.returncode != 0
    assert "CAS blob is not a regular file" in result.stderr


def test_f3_c6_chunk_blob_fifo_is_rejected_without_blocking(tmp_path):
    store = CASStore(tmp_path / "chunk-fifo-cas")
    payload = b"chunk-fifo-target-payload"
    manifest = store.put(payload, chunk_size=5)
    chunk_digest = manifest["chunks"][0]
    chunk_path = store._blob_path(chunk_digest)
    chunk_path.unlink()
    os.mkfifo(chunk_path)

    result = _run_bounded_reader_subprocess(
        store.root, manifest["digest"], chunked=True,
    )
    assert result.returncode != 0
    assert "CAS blob is not a regular file" in result.stderr
