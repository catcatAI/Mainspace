import os, tempfile

from runtime.cas import CASStore, sha256, CHUNK_SIZE


def test_put_get_roundtrip(tmp_path):
    store = CASStore(str(tmp_path / "cas"))
    data = b"hello world " * 100
    m = store.put(data)
    assert m["digest"] == sha256(data)
    got = store.get(m["digest"])
    assert got == data


def test_dedup(tmp_path):
    store = CASStore(str(tmp_path / "cas"))
    data = b"dup data" * 50
    m1 = store.put(data)
    m2 = store.put(data)
    assert m1["digest"] == m2["digest"]
    assert m1["chunks"] == m2["chunks"]
    # blob count should not double
    assert store.stats()["blob_count"] == len(m1["chunks"])


def test_chunk_large(tmp_path):
    store = CASStore(str(tmp_path / "cas"))
    data = os.urandom(200 * 1024)
    m = store.put(data, chunk_size=64 * 1024)
    assert m["chunk_count"] == 4  # 200KB / 64KB = 3.125 -> 4
    got = store.get(m["digest"])
    assert got == data


def test_has(tmp_path):
    store = CASStore(str(tmp_path / "cas"))
    data = b"has test"
    m = store.put(data)
    assert store.has(m["digest"]) is True
    assert store.has("0" * 64) is False


def test_gc(tmp_path):
    store = CASStore(str(tmp_path / "cas"))
    data = b"gc test data " * 100
    m = store.put(data)
    # manually create an orphan blob
    orphan_digest = sha256(b"orphan")
    store.put_blob(b"orphan")
    assert store.has_blob(orphan_digest)
    res = store.gc()
    assert res["removed_blobs"] >= 1
    assert not store.has_blob(orphan_digest)
    # manifest data still intact
    assert store.get(m["digest"]) == data


def test_delete_manifest(tmp_path):
    store = CASStore(str(tmp_path / "cas"))
    data = b"delete me"
    m = store.put(data)
    assert store.delete_manifest(m["digest"]) is True
    assert store.delete_manifest(m["digest"]) is False


def test_empty_data(tmp_path):
    store = CASStore(str(tmp_path / "cas"))
    m = store.put(b"")
    assert m["size"] == 0
    got = store.get(m["digest"])
    assert got == b""


def test_stats(tmp_path):
    store = CASStore(str(tmp_path / "cas"))
    s = store.stats()
    assert "blob_count" in s
    assert "manifest_count" in s
    assert "total_bytes" in s