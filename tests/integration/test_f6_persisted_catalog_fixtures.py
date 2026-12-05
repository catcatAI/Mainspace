"""F6 persisted graph-catalog /1 fixtures; execute only in an approved disposable VM."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from runtime.cas import CASStore
from runtime.graph import GraphError
from runtime.graph_codec import canonical_json
from runtime.graph_store import CASGraphCatalog


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "graph_catalog_v1"
APP_NODE_ID = "node:276d51ee79eb67475d1dc05f180e3c3508b1ddcc66344b0408f605e093c920d3"
LIB_NODE_ID = "node:cebc2a37833335b1525d2de3801c537aa5a95567961265eadca263c60ab368ef"
GRAPH_HASH = "af8eaf896392d598a8aaa273d6d0059c175f121e81db74905dfe2ed0b844c011"
ROOT_HASH = "a14e3d1b58a1c00dee68841a4815fe805a39cea290d3ef0e99990548dcf35b0e"
SHARD_HASHES = {
    "5a": "e952f5fc295d4084a1353902229329bfa8614d8695dcd582a2ea7341f6fbc9e5",
    "c8": "271d13449909c74a44a5ae9ed3401c94a25ed75639ff8451d8bbfa7937b04bc2",
}


def test_f6_persisted_valid_catalog_v1_golden_fixture_reopens_and_resolves(tmp_path):
    root = tmp_path / "valid-catalog-cas"
    writer = CASStore(root)
    for key, expected_digest in SHARD_HASHES.items():
        payload = (FIXTURES / "valid" / f"shard-{key}.json").read_bytes()
        assert hashlib.sha256(payload).hexdigest() == expected_digest
        assert writer.put_blob(payload) == expected_digest
    root_payload = (FIXTURES / "valid" / "root.json").read_bytes()
    assert hashlib.sha256(root_payload).hexdigest() == ROOT_HASH
    assert writer.put_blob(root_payload) == ROOT_HASH

    # A new store instance proves the bytes are reopened from persisted CAS paths.
    reopened_store = CASStore(root)
    catalog = CASGraphCatalog.open(reopened_store, ROOT_HASH)
    plan = catalog.resolve(APP_NODE_ID)

    assert catalog.graph_hash == GRAPH_HASH
    assert catalog.revision == 3
    assert catalog.node(LIB_NODE_ID).name == "golden.lib"
    assert catalog.outgoing(APP_NODE_ID)[0].target == LIB_NODE_ID
    assert plan.plan_hash == (
        "46a34a25925309e46a80469e56af53425830c0b975b97e17b8f6f133125b12f4"
    )
    assert set(catalog.loaded_shards) == set(SHARD_HASHES)


@pytest.mark.parametrize(
    "fixture_name",
    [
        "invalid-json",
        "unsupported-format",
        "boolean-revision",
        "uppercase-graph-hash",
        "invalid-shard-key",
    ],
)
def test_f6_persisted_malformed_root_fixtures_fail_closed(tmp_path, fixture_name):
    root = tmp_path / f"malformed-root-{fixture_name}"
    writer = CASStore(root)
    payload = (FIXTURES / "malformed" / "root" / f"{fixture_name}.json").read_bytes()
    digest = writer.put_blob(payload)

    reopened_store = CASStore(root)
    with pytest.raises(GraphError):
        CASGraphCatalog.open(reopened_store, digest)


@pytest.mark.parametrize(
    "fixture_name",
    [
        "wrong-shard-owner",
        "unowned-outgoing-source",
        "duplicate-node",
        "invalid-edge-relation",
    ],
)
def test_f6_persisted_malformed_shard_fixtures_fail_closed(tmp_path, fixture_name):
    root = tmp_path / f"malformed-shard-{fixture_name}"
    writer = CASStore(root)
    shard_payload = (
        FIXTURES / "malformed" / "shard" / f"{fixture_name}.json"
    ).read_bytes()
    shard_digest = writer.put_blob(shard_payload)
    root_payload = {
        "format": "mainspace.graph-catalog/1",
        "revision": 3,
        "graph_hash": GRAPH_HASH,
        "shards": {"c8": shard_digest},
    }
    root_digest = writer.put_blob(canonical_json(root_payload).encode("utf-8"))

    reopened_store = CASStore(root)
    catalog = CASGraphCatalog.open(reopened_store, root_digest)
    with pytest.raises(GraphError):
        catalog.node(APP_NODE_ID)
