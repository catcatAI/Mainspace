"""Versioned, typed contracts for Mainspace-native Unified AI.

These contracts are pure software data structures. They do not perform I/O,
load models, spawn tasks, or access hardware.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import hashlib
import json
import math
import re
from types import MappingProxyType
from typing import Any, Mapping


class ContractError(ValueError):
    """Invalid or incompatible Unified AI contract data."""


_PATH_RE = re.compile(r"^[a-z][a-z0-9_-]*(\.[a-z][a-z0-9_-]*)+$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _timestamp(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise ContractError("timestamp must be a non-empty ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError("timestamp must be valid ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractError("timestamp must include a timezone")
    return parsed.isoformat()


def _scalar(value: Any) -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float) and math.isfinite(value):
        return
    raise ContractError("state values must be finite JSON scalars")


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


@dataclass(frozen=True)
class StateDatum:
    value: Any
    source: str
    observed_at: str
    confidence: float | None = None
    unit: str | None = None

    def __post_init__(self) -> None:
        _scalar(self.value)
        if not isinstance(self.source, str) or not self.source.strip():
            raise ContractError("state datum source must be non-empty")
        object.__setattr__(self, "observed_at", _timestamp(self.observed_at))
        if self.confidence is not None:
            if (isinstance(self.confidence, bool) or
                    not isinstance(self.confidence, (int, float)) or
                    not math.isfinite(self.confidence) or
                    not 0.0 <= self.confidence <= 1.0):
                raise ContractError("confidence must be finite and between 0 and 1")
            object.__setattr__(self, "confidence", float(self.confidence))
        if self.unit is not None and not isinstance(self.unit, str):
            raise ContractError("unit must be a string or None")

    def to_dict(self) -> dict[str, Any]:
        return {"value": self.value, "source": self.source,
                "observed_at": self.observed_at, "confidence": self.confidence,
                "unit": self.unit}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "StateDatum":
        if not isinstance(value, Mapping):
            raise ContractError("state datum must be an object")
        try:
            return cls(value=value["value"], source=value["source"],
                       observed_at=value["observed_at"],
                       confidence=value.get("confidence"), unit=value.get("unit"))
        except (KeyError, TypeError) as exc:
            raise ContractError("state datum is missing required fields") from exc


class ChangeAction(str, Enum):
    SET = "set"
    DELETE = "delete"


@dataclass(frozen=True)
class StateChange:
    path: str
    action: ChangeAction
    datum: StateDatum | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.path, str) or not _PATH_RE.fullmatch(self.path):
            raise ContractError("state path must be a dotted lowercase namespace")
        try:
            object.__setattr__(self, "action", ChangeAction(self.action))
        except ValueError as exc:
            raise ContractError("unsupported state change action") from exc
        if self.action == ChangeAction.SET and not isinstance(self.datum, StateDatum):
            raise ContractError("SET change requires a StateDatum")
        if self.action == ChangeAction.DELETE and self.datum is not None:
            raise ContractError("DELETE change cannot carry a StateDatum")

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "action": self.action.value,
                "datum": self.datum.to_dict() if self.datum else None}


@dataclass(frozen=True)
class StateDelta:
    state_id: str
    base_revision: int
    changes: tuple[StateChange, ...]
    created_at: str

    def __post_init__(self) -> None:
        if not isinstance(self.state_id, str) or not self.state_id.strip():
            raise ContractError("state_id must be non-empty")
        if isinstance(self.base_revision, bool) or not isinstance(self.base_revision, int) or self.base_revision < 0:
            raise ContractError("base_revision must be a non-negative integer")
        try:
            changes = tuple(self.changes)
        except TypeError as exc:
            raise ContractError("delta changes must be iterable") from exc
        if not changes or any(not isinstance(change, StateChange) for change in changes):
            raise ContractError("delta requires one or more StateChange values")
        paths = [change.path for change in changes]
        if len(paths) != len(set(paths)):
            raise ContractError("delta cannot modify the same path more than once")
        object.__setattr__(self, "changes", changes)
        object.__setattr__(self, "created_at", _timestamp(self.created_at))

    def to_dict(self) -> dict[str, Any]:
        return {"state_id": self.state_id, "base_revision": self.base_revision,
                "changes": [change.to_dict() for change in self.changes],
                "created_at": self.created_at}


@dataclass(frozen=True)
class UnifiedAIState:
    state_id: str
    revision: int = 0
    schema_version: str = "1"
    values: Mapping[str, StateDatum] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.state_id, str) or not self.state_id.strip():
            raise ContractError("state_id must be non-empty")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 0:
            raise ContractError("revision must be a non-negative integer")
        if not isinstance(self.schema_version, str) or not self.schema_version:
            raise ContractError("schema_version must be non-empty")
        copied = dict(self.values or {})
        for path, datum in copied.items():
            if not isinstance(path, str) or not _PATH_RE.fullmatch(path):
                raise ContractError(f"invalid state path: {path!r}")
            if not isinstance(datum, StateDatum):
                raise ContractError(f"state value at {path} must be StateDatum")
        object.__setattr__(self, "values", MappingProxyType(copied))

    def apply(self, delta: StateDelta) -> "UnifiedAIState":
        if delta.state_id != self.state_id:
            raise ContractError("delta targets a different state container")
        if delta.base_revision != self.revision:
            raise ContractError(
                f"stale delta: base revision {delta.base_revision}, current {self.revision}"
            )
        updated = dict(self.values)
        for change in delta.changes:
            if change.action == ChangeAction.SET:
                updated[change.path] = change.datum
            else:
                updated.pop(change.path, None)
        return UnifiedAIState(self.state_id, self.revision + 1,
                              self.schema_version, updated)

    def to_dict(self) -> dict[str, Any]:
        return {"format": "mainspace.unified-ai-state/1",
                "state_id": self.state_id, "revision": self.revision,
                "schema_version": self.schema_version,
                "values": {key: value.to_dict() for key, value in sorted(self.values.items())}}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "UnifiedAIState":
        if not isinstance(payload, Mapping):
            raise ContractError("UnifiedAIState payload must be an object")
        if payload.get("format") != "mainspace.unified-ai-state/1":
            raise ContractError("unsupported UnifiedAIState format")
        values = payload.get("values")
        if not isinstance(values, Mapping):
            raise ContractError("state values must be an object")
        try:
            return cls(state_id=payload["state_id"], revision=payload["revision"],
                       schema_version=payload["schema_version"],
                       values={key: StateDatum.from_dict(value) for key, value in values.items()})
        except KeyError as exc:
            raise ContractError("UnifiedAIState payload is missing required fields") from exc

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(_canonical(self.to_dict())).hexdigest()


@dataclass(frozen=True)
class StateSnapshot:
    state: UnifiedAIState

    @property
    def revision(self) -> int:
        return self.state.revision

    @property
    def content_hash(self) -> str:
        return self.state.content_hash

    def to_bytes(self) -> bytes:
        return _canonical(self.state.to_dict())

    @classmethod
    def from_bytes(cls, payload: bytes) -> "StateSnapshot":
        try:
            decoded = json.loads(payload)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ContractError("snapshot payload is not valid UTF-8 JSON") from exc
        state = UnifiedAIState.from_dict(decoded)
        return cls(state)


class LearningTarget(str, Enum):
    MODEL_PARAMETER = "model_parameter"
    MEMORY_RECORD = "memory_record"
    RETRIEVAL_INDEX = "retrieval_index"
    CONFIGURATION = "configuration"


@dataclass(frozen=True)
class LearningEvent:
    event_id: str
    target: LearningTarget
    target_id: str
    method: str
    observed_at: str
    evidence_hash: str | None = None
    before_hash: str | None = None
    after_hash: str | None = None

    def __post_init__(self) -> None:
        for name in ("event_id", "target_id", "method"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ContractError(f"{name} must be non-empty")
        try:
            object.__setattr__(self, "target", LearningTarget(self.target))
        except ValueError as exc:
            raise ContractError("unsupported learning target") from exc
        object.__setattr__(self, "observed_at", _timestamp(self.observed_at))
        for name in ("evidence_hash", "before_hash", "after_hash"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not _SHA256_RE.fullmatch(value)):
                raise ContractError(f"{name} must be a lowercase SHA-256 digest or None")

    def to_dict(self) -> dict[str, Any]:
        return {"event_id": self.event_id, "target": self.target.value,
                "target_id": self.target_id, "method": self.method,
                "observed_at": self.observed_at, "evidence_hash": self.evidence_hash,
                "before_hash": self.before_hash, "after_hash": self.after_hash}


__all__ = [
    "ContractError", "StateDatum", "ChangeAction", "StateChange", "StateDelta",
    "UnifiedAIState", "StateSnapshot", "LearningTarget", "LearningEvent",
]
