"""Storage capability protocols shared by software-only runtime components.

These protocols describe callable contracts only. They do not provide process
isolation, durable fencing, or a guarantee about the underlying filesystem.
"""
from __future__ import annotations

from typing import Protocol


class BoundedBlobReader(Protocol):
    """Read a verified content-addressed blob without exceeding a byte limit."""

    def get_bounded(self, digest: str, max_bytes: int) -> bytes | None:
        """Return verified bytes, None if absent, or reject malformed content."""


__all__ = ["BoundedBlobReader"]
