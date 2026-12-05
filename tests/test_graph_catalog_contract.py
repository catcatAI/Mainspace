import hashlib

import pytest

from runtime.graph import GraphError, GraphNode, NodeKind, Relation
from runtime.graph_codec import canonical_json
from runtime.graph_store import (
    _node_to_dict,
    _shard_key,
    _validate_catalog_root,
    _validate_shard,
)


def test_canonical_json_golden_vector_is_stable():
    value = {"z": 1, "a": "é", "nested": [True, None]}
    encoded = canonical_json(value)
    assert encoded == '{"a":"é","nested":[true,null],"z":1}'
    assert hashlib.sha256(encoded.encode("utf-8")).hexdigest() == (
        "2cb9df358552b2816b9be95d33a8b968beff2fd11a89752ade463fe77c08272e"
    )


def test_catalog_root_requires_lowercase_graph_hash_and_non_boolean_revision():
    good = {
        "format": "mainspace.graph-catalog/1",
        "revision": 1,
        "graph_hash": "a" * 64,
        "shards": {},
    }
    revision, graph_hash, shards = _validate_catalog_root(good)
    assert revision == 1
    assert graph_hash == "a" * 64
    assert dict(shards) == {}

    for invalid in (
        {**good, "graph_hash": "A" * 64},
        {**good, "revision": True},
        {**good, "shards": {"GG": "b" * 64}},
    ):
        with pytest.raises(GraphError):
            _validate_catalog_root(invalid)


def test_shard_requires_node_identity_and_outgoing_source_ownership():
    node = GraphNode.create(NodeKind.LIBRARY, "codec-contract", "1")
    key = _shard_key(node.node_id)
    valid = {
        "nodes": [_node_to_dict(node)],
        "outgoing": {
            node.node_id: [{
                "source": node.node_id,
                "target": "node:" + "b" * 64,
                "relation": Relation.REQUIRES.value,
                "constraint": None,
            }]
        },
    }
    assert _validate_shard(key, valid) is valid

    wrong_source = {
        "nodes": [_node_to_dict(node)],
        "outgoing": {
            "node:" + "c" * 64: [{
                "source": "node:" + "c" * 64,
                "target": "node:" + "b" * 64,
                "relation": Relation.REQUIRES.value,
                "constraint": None,
            }]
        },
    }
    with pytest.raises(GraphError):
        _validate_shard(key, wrong_source)

    wrong_shard = {"nodes": [_node_to_dict(node)], "outgoing": {}}
    with pytest.raises(GraphError):
        _validate_shard("00" if key != "00" else "01", wrong_shard)
