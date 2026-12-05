import json

import pytest

from runtime.cas import CASStore, MAX_MANIFEST_BYTES, sha256


def test_bounded_reader_loads_raw_blob_and_enforces_limit(tmp_path):
    store = CASStore(tmp_path / "cas")
    payload = b"raw-artifact"
    digest = store.put_blob(payload)
    assert store.get_bounded(digest, len(payload)) == payload
    with pytest.raises(ValueError, match="bounded read limit"):
        store.get_bounded(digest, len(payload) - 1)


def test_bounded_reader_loads_chunk_manifest_and_enforces_aggregate_limit(tmp_path):
    store = CASStore(tmp_path / "cas")
    payload = b"0123456789abcdef"
    manifest = store.put(payload, chunk_size=4)
    assert store.get_bounded(manifest["digest"], len(payload)) == payload
    with pytest.raises(ValueError, match="exceeds bounded read limit"):
        store.get_bounded(manifest["digest"], len(payload) - 1)


def test_bounded_reader_rejects_chunk_hash_mismatch(tmp_path):
    store = CASStore(tmp_path / "cas")
    payload = b"abcdefgh"
    manifest = store.put(payload, chunk_size=4)
    first_chunk = manifest["chunks"][0]
    store._blob_path(first_chunk).write_bytes(b"WXYZ")
    with pytest.raises(ValueError, match="chunk hash mismatch"):
        store.get_bounded(manifest["digest"], len(payload))


def test_bounded_reader_rejects_manifest_digest_and_shape_mismatch(tmp_path):
    store = CASStore(tmp_path / "cas")
    payload = b"abcdefgh"
    manifest = store.put(payload, chunk_size=4)
    path = store.manifests_dir / (manifest["digest"] + ".json")
    value = json.loads(path.read_text())
    value["chunk_count"] = 1
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="count"):
        store.get_bounded(manifest["digest"], len(payload))


def test_bounded_reader_rejects_manifest_symlink(tmp_path):
    store = CASStore(tmp_path / "cas")
    payload = b"symlink-manifest"
    digest = sha256(payload)
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps({
        "digest": digest,
        "size": len(payload),
        "chunk_size": len(payload),
        "chunks": [digest],
        "chunk_count": 1,
    }))
    (store.manifests_dir / (digest + ".json")).symlink_to(outside)
    with pytest.raises(OSError):
        store.get_bounded(digest, len(payload))


def test_bounded_reader_rejects_oversized_manifest_before_parsing(tmp_path):
    store = CASStore(tmp_path / "cas")
    digest = "a" * 64
    path = store.manifests_dir / (digest + ".json")
    path.write_bytes(b" " * (MAX_MANIFEST_BYTES + 1))
    with pytest.raises(ValueError, match="metadata exceeds"):
        store.get_bounded(digest, 1)
