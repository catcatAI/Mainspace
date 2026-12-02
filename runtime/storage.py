"""Runtime on-disk layout (all under one root; never system paths)."""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_ROOT = Path(".runtime-state")


def root_dir(root: Path | None = None) -> Path:
    r = root or DEFAULT_ROOT
    r.mkdir(parents=True, exist_ok=True)
    return r


def paths(root: Path | None = None) -> dict[str, Path]:
    r = root_dir(root)
    d = {
        "root": r,
        "journal": r / "journal.jsonl",
        "checkpoint": r / "checkpoint.json",
        "decisions": r / "decisions.jsonl",
        "events": r / "events.jsonl",
        "lock": r / "runtime.lock",
        "status": r / "status.json",
    }
    return d
