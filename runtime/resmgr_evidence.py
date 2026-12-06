"""Typed decision/event evidence ports and bounded in-process diagnostics.

JSONL adapters preserve the legacy record field shapes. They provide append
receipts only; they do not provide fsync, atomicity, hash chaining or recovery.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import Enum
import json
from pathlib import Path
from types import MappingProxyType
import time
from typing import Any, Mapping, Protocol


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, set):
        return frozenset(_freeze(item) for item in value)
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_thaw(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return [_thaw(item) for item in value]
    return value


class AppendStatus(str, Enum):
    APPENDED = "appended"
    FAILED = "failed"
    NOT_CONFIGURED = "not_configured"
    REJECTED = "rejected"


@dataclass(frozen=True)
class AppendReceipt:
    status: AppendStatus
    record_id: str | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.status in (AppendStatus.APPENDED, AppendStatus.NOT_CONFIGURED)


@dataclass(frozen=True)
class DecisionRecord:
    actor: str
    rule: str
    trigger: str
    from_state: str
    to_state: str
    inputs: Mapping[str, Any]
    result: str
    reversible: bool
    policy_id: str = ""
    decision: str = "recorded"
    timestamp: float | None = None

    def __post_init__(self) -> None:
        for name in ("actor", "rule", "trigger", "from_state", "to_state", "result"):
            value = getattr(self, name)
            if not isinstance(value, str):
                raise TypeError(f"{name} must be a string")
            if name in ("actor", "rule", "trigger") and not value.strip():
                raise ValueError(f"{name} must be non-empty")
        if not isinstance(self.inputs, Mapping):
            raise TypeError("inputs must be a mapping")
        object.__setattr__(self, "inputs", _freeze(self.inputs))
        if self.timestamp is not None and (isinstance(self.timestamp, bool)
                or not isinstance(self.timestamp, (int, float))):
            raise TypeError("timestamp must be numeric")


@dataclass(frozen=True)
class EventRecord:
    event_id: str
    event_type: str
    title: str
    detail: str
    dedup_key: str
    created_at: float
    decision_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not all(isinstance(v, str) and v for v in
                   (self.event_id, self.event_type, self.title, self.dedup_key)):
            raise ValueError("event identity/type/title/dedup_key are required")
        if isinstance(self.created_at, bool) or not isinstance(self.created_at, (int, float)):
            raise TypeError("created_at must be numeric")
        if not isinstance(self.decision_refs, tuple) or any(
                not isinstance(ref, str) for ref in self.decision_refs):
            raise TypeError("decision_refs must be a tuple of strings")


class DecisionSink(Protocol):
    def append(self, record: DecisionRecord) -> AppendReceipt: ...


class EventStore(Protocol):
    def append(self, record: EventRecord) -> AppendReceipt: ...


class JsonlDecisionSink:
    """Legacy decisions.jsonl writer with explicit best-effort receipt."""
    def __init__(self, path: Path | None):
        self.path = Path(path) if path is not None else None

    def append(self, record: DecisionRecord) -> AppendReceipt:
        if self.path is None:
            return AppendReceipt(AppendStatus.NOT_CONFIGURED)
        try:
            from runtime.diag import decision_record
            rid = decision_record(
                self.path, actor=record.actor, rule=record.rule,
                trigger=record.trigger, from_state=record.from_state,
                to_state=record.to_state, inputs=_thaw(record.inputs),
                result=record.result, reversible=record.reversible,
                policy_id=record.policy_id, decision=record.decision,
            )
            return AppendReceipt(AppendStatus.APPENDED, rid)
        except Exception as exc:  # diagnostic append must not masquerade as operation failure
            return AppendReceipt(AppendStatus.FAILED, error=f"{type(exc).__name__}: {exc}")


class JsonlEventStore:
    """events.jsonl adapter preserving the existing event record fields."""
    def __init__(self, path: Path | None):
        self.path = Path(path) if path is not None else None

    @staticmethod
    def encode(record: EventRecord) -> dict[str, Any]:
        """Return the exact legacy events.jsonl payload without performing I/O."""
        return {
            "event_id": record.event_id,
            "type": record.event_type,
            "title": record.title,
            "detail": record.detail,
            "dedup_key": record.dedup_key,
            "created_at": record.created_at,
            "decision_refs": list(record.decision_refs),
        }

    def append(self, record: EventRecord) -> AppendReceipt:
        if self.path is None:
            return AppendReceipt(AppendStatus.NOT_CONFIGURED)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(self.encode(record), ensure_ascii=False) + "\n")
            return AppendReceipt(AppendStatus.APPENDED, record.event_id)
        except Exception as exc:  # best effort; caller receives explicit failure
            return AppendReceipt(AppendStatus.FAILED, record.event_id,
                                 f"{type(exc).__name__}: {exc}")


class BoundedEvidenceBuffer:
    """Bounded diagnostic ring; refuses overflow instead of evicting evidence."""
    def __init__(self, max_records: int = 2048):
        if isinstance(max_records, bool) or not isinstance(max_records, int) or max_records < 1:
            raise ValueError("max_records must be a positive integer")
        self.max_records = max_records
        self._records: deque[Any] = deque()
        self.rejected = 0

    def append(self, record: Any) -> AppendReceipt:
        if len(self._records) >= self.max_records:
            self.rejected += 1
            return AppendReceipt(AppendStatus.REJECTED, error="evidence buffer full; no eviction")
        self._records.append(record)
        return AppendReceipt(AppendStatus.APPENDED)

    def snapshot(self) -> tuple[Any, ...]:
        return tuple(self._records)

    @property
    def remaining(self) -> int:
        return self.max_records - len(self._records)


def append_decision_record(sink: DecisionSink, *, actor: str, rule: str,
                           trigger: str, from_state: str, to_state: str,
                           inputs: Mapping[str, Any], result: str,
                           reversible: bool, policy_id: str = "PO_RESOURCE",
                           decision: str = "recorded") -> AppendReceipt:
    """Call an injected sink and normalize raised failures into a receipt."""
    try:
        return sink.append(DecisionRecord(
            actor=actor, rule=rule, trigger=trigger,
            from_state=from_state, to_state=to_state, inputs=inputs,
            result=result, reversible=reversible, policy_id=policy_id,
            decision=decision,
        ))
    except Exception as exc:  # evidence failure is not operation authority
        return AppendReceipt(AppendStatus.FAILED,
                             error=f"{type(exc).__name__}: {exc}")

# Operation evidence exports are snapshots, not a new operation authority.
from dataclasses import fields, is_dataclass
from enum import Enum
import hashlib


def _canonical_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {item.name: _canonical_value(getattr(value, item.name))
                for item in fields(value)}
    if isinstance(value, Mapping):
        return {str(key): _canonical_value(item)
                for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))}
    if isinstance(value, (tuple, list)):
        return [_canonical_value(item) for item in value]
    if isinstance(value, (set, frozenset)):
        items = [_canonical_value(item) for item in value]
        return sorted(items, key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False))
    if isinstance(value, bytes):
        return {"$bytes_sha256": hashlib.sha256(value).hexdigest(), "length": len(value)}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"unsupported evidence value type: {type(value).__name__}")


@dataclass(frozen=True)
class OperationEvidenceBundle:
    lifecycle_records: tuple[Any, ...]
    child_events: Mapping[str, tuple[Any, ...]]
    child_observations: tuple[Any, ...]
    reconciliation: Any
    schema_version: int = 1
    exported_at: float = 0.0
    export_id: str = ""
    content_digest: str = ""

    def __post_init__(self) -> None:
        if self.schema_version != 1:
            raise ValueError("unsupported evidence export schema")
        if not isinstance(self.lifecycle_records, tuple) or not isinstance(self.child_observations, tuple):
            raise TypeError("evidence records/observations must be tuples")
        frozen_events = {str(key): tuple(value) for key, value in self.child_events.items()}
        object.__setattr__(self, "child_events", MappingProxyType(frozen_events))
        payload = {
            "schema_version": self.schema_version,
            "lifecycle_records": _canonical_value(self.lifecycle_records),
            "child_events": _canonical_value(frozen_events),
            "child_observations": _canonical_value(self.child_observations),
            "reconciliation": _canonical_value(self.reconciliation),
        }
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False).encode("utf-8")
        digest = hashlib.sha256(encoded).hexdigest()
        object.__setattr__(self, "content_digest", digest)
        object.__setattr__(self, "export_id", f"evidence:{digest}")
        if self.exported_at == 0.0:
            object.__setattr__(self, "exported_at", time.time())


class ArchiveReceiptStatus(str, Enum):
    ACCEPTED = "accepted"
    FAILED = "failed"


@dataclass(frozen=True)
class EvidenceArchiveReceipt:
    export_id: str
    content_digest: str
    status: ArchiveReceiptStatus
    durable: bool
    archive_ref: str | None = None
    error: str | None = None


class EvidenceArchive(Protocol):
    def append(self, bundle: OperationEvidenceBundle) -> EvidenceArchiveReceipt: ...


class EvidencePinRegistry:
    """Tracks export pins; only a matching durable archive receipt can authorize release."""
    def __init__(self, *, max_pins: int = 1024, max_archive_receipts: int = 4096):
        if any(isinstance(value, bool) or not isinstance(value, int) or value < 1
               for value in (max_pins, max_archive_receipts)):
            raise ValueError("pin/archive limits must be positive integers")
        self.max_pins = max_pins
        self.max_archive_receipts = max_archive_receipts
        self._pins: dict[str, tuple[str, str]] = {}
        self._archives: dict[str, str] = {}
        self._next_pin = 1

    def pin(self, bundle: OperationEvidenceBundle) -> str:
        if not isinstance(bundle, OperationEvidenceBundle):
            raise TypeError("bundle must be OperationEvidenceBundle")
        if len(self._pins) >= self.max_pins:
            raise RuntimeError("evidence pin capacity reached")
        token = f"evidence-pin:{self._next_pin}"
        self._next_pin += 1
        self._pins[token] = (bundle.export_id, bundle.content_digest)
        return token

    def release_pin(self, token: str) -> bool:
        return self._pins.pop(token, None) is not None

    def acknowledge_archive(self, receipt: EvidenceArchiveReceipt) -> bool:
        if not isinstance(receipt, EvidenceArchiveReceipt):
            raise TypeError("receipt must be EvidenceArchiveReceipt")
        if (receipt.status is not ArchiveReceiptStatus.ACCEPTED or not receipt.durable
                or not receipt.export_id.startswith("evidence:")
                or len(receipt.content_digest) != 64):
            return False
        # An archive acknowledgement is meaningful only for an export currently
        # pinned by this registry, and must match the exact pinned digest.
        if not any(export_id == receipt.export_id and digest == receipt.content_digest
                   for export_id, digest in self._pins.values()):
            return False
        if len(self._archives) >= self.max_archive_receipts and receipt.export_id not in self._archives:
            return False
        self._archives[receipt.export_id] = receipt.content_digest
        return True

    def can_release(self, bundle: OperationEvidenceBundle) -> bool:
        if not isinstance(bundle, OperationEvidenceBundle):
            raise TypeError("bundle must be OperationEvidenceBundle")
        if self._archives.get(bundle.export_id) != bundle.content_digest:
            return False
        return not any(export_id == bundle.export_id and digest == bundle.content_digest
                       for export_id, digest in self._pins.values())

    def pin_count(self, export_id: str) -> int:
        return sum(1 for item, _digest in self._pins.values() if item == export_id)
