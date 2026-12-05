import pytest

from runtime.cas import sha256, validate_chunk_manifest_v0


def test_legacy_chunk_manifest_v0_validates_exact_size_and_chunk_sequence():
    data = b"abcdefghij"
    digest = sha256(data)
    chunks = [sha256(b"abcd"), sha256(b"efgh"), sha256(b"ij")]
    manifest = {
        "digest": digest,
        "size": len(data),
        "chunk_size": 4,
        "chunks": chunks,
        "chunk_count": 3,
    }
    assert validate_chunk_manifest_v0(manifest, digest, 10) == (
        10, 4, tuple(chunks)
    )


@pytest.mark.parametrize(
    "mutator,limit",
    [
        (lambda m: {**m, "digest": "A" * 64}, 10),
        (lambda m: {**m, "size": True}, 10),
        (lambda m: {**m, "size": 11}, 10),
        (lambda m: {**m, "chunk_size": 0}, 10),
        (lambda m: {**m, "chunk_count": 2}, 10),
        (lambda m: {**m, "chunks": ["not-a-digest"]}, 10),
        (lambda m: {**m, "format": "future"}, 10),
    ],
)
def test_legacy_chunk_manifest_rejects_malformed_or_oversized_fields(mutator, limit):
    data = b"abcdefghij"
    digest = sha256(data)
    manifest = {
        "digest": digest,
        "size": len(data),
        "chunk_size": 4,
        "chunks": [sha256(b"abcd"), sha256(b"efgh"), sha256(b"ij")],
        "chunk_count": 3,
    }
    with pytest.raises(ValueError):
        validate_chunk_manifest_v0(mutator(manifest), digest, limit)


def test_legacy_chunk_manifest_rejects_noncanonical_digest_and_boolean_limit():
    data = b"x"
    manifest = {
        "digest": sha256(data),
        "size": 1,
        "chunk_size": 4,
        "chunks": [sha256(data)],
        "chunk_count": 1,
    }
    with pytest.raises(ValueError):
        validate_chunk_manifest_v0(manifest, "A" * 64, 1)
    with pytest.raises(ValueError):
        validate_chunk_manifest_v0(manifest, sha256(data), True)
