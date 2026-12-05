"""Canonical serialization primitives shared by graph and catalog layers.

This module is deliberately storage- and runtime-independent. The exact JSON
encoding is part of the graph identity and persisted catalog compatibility
contract; changes require golden-vector review.
"""
from __future__ import annotations

import json
from typing import Any


def canonical_json(value: Any) -> str:
    """Encode JSON with the stable Mainspace graph canonicalization rules."""
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


__all__ = ["canonical_json"]
