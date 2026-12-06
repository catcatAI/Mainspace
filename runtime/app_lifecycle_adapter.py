"""Read-only, bounded bridge from Supervisor lifecycle facts to WindowManager states."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from runtime.graph.application_supervisor import (
    AppLifecycleEvent,
    AppLifecycleRecord,
    AppLifecycleEventBatch,
    AppLifecycleSnapshot,
    InstanceState,
    LifecycleReadStatus,
)
from runtime.spatial_contracts import AppInstanceRef, AppRuntimeState


class AppLifecycleAdapterError(ValueError):
    pass


class AdapterApplyStatus(str, Enum):
    APPLIED = "applied"
    DUPLICATE = "duplicate"
    RESET_REQUIRED = "reset_required"


@dataclass(frozen=True, slots=True)
class AdaptedAppLifecycle:
    app_instance: AppInstanceRef
    runtime_state: AppRuntimeState
    source_revision: int


@dataclass(frozen=True, slots=True)
class AppLifecycleAdapterSnapshot:
    owner_id: str
    owner_generation: int
    source_revision: int
    records: tuple[AdaptedAppLifecycle, ...]


_STATE_MAP = {
    InstanceState.STARTING: AppRuntimeState.STARTING,
    InstanceState.RUNNING: AppRuntimeState.RUNNING,
    InstanceState.STOPPING: AppRuntimeState.STOPPING,
    InstanceState.FAILED: AppRuntimeState.FAILED,
    InstanceState.STOPPED: AppRuntimeState.STOPPED,
}


class AppLifecycleAdapter:
    """Consumes only immutable lifecycle values; it never calls the Supervisor."""

    MAX_RECORDS = 256
    MAX_SEEN_EVENTS = 256

    def __init__(self) -> None:
        self._owner_id: str | None = None
        self._owner_generation: int | None = None
        self._source_revision = 0
        self._records: dict[AppInstanceRef, AdaptedAppLifecycle] = {}
        self._seen: dict[int, AppLifecycleEvent] = {}

    @property
    def source_revision(self) -> int:
        return self._source_revision

    def snapshot(self) -> AppLifecycleAdapterSnapshot:
        records = tuple(sorted(
            self._records.values(),
            key=lambda x: (x.app_instance.application_id, x.app_instance.instance_id),
        ))
        return AppLifecycleAdapterSnapshot(
            self._owner_id or "", self._owner_generation or 0,
            self._source_revision, records,
        )

    def apply_snapshot(self, snapshot: AppLifecycleSnapshot) -> AdapterApplyStatus:
        if not isinstance(snapshot, AppLifecycleSnapshot):
            raise AppLifecycleAdapterError("expected AppLifecycleSnapshot")
        if (not isinstance(snapshot.owner_id, str) or not snapshot.owner_id.strip()
                or not isinstance(snapshot.owner_generation, int)
                or isinstance(snapshot.owner_generation, bool) or snapshot.owner_generation <= 0
                or not isinstance(snapshot.source_revision, int) or isinstance(snapshot.source_revision, bool)
                or snapshot.source_revision < 0 or not isinstance(snapshot.records, tuple)):
            raise AppLifecycleAdapterError("malformed or mutable snapshot owner, revision or records")
        if len(snapshot.records) > self.MAX_RECORDS:
            raise AppLifecycleAdapterError("snapshot exceeds lifecycle record capacity")
        candidate: dict[AppInstanceRef, AdaptedAppLifecycle] = {}
        for record in snapshot.records:
            if not isinstance(record, AppLifecycleRecord) or not isinstance(record.app_instance, AppInstanceRef):
                raise AppLifecycleAdapterError("malformed lifecycle record")
            if not isinstance(record.revision, int) or isinstance(record.revision, bool):
                raise AppLifecycleAdapterError("malformed lifecycle record revision")
            if record.app_instance.owner_id != snapshot.owner_id:
                raise AppLifecycleAdapterError("snapshot contains a foreign AppInstanceRef")
            if record.revision < 1 or record.revision > snapshot.source_revision:
                raise AppLifecycleAdapterError("record revision is outside snapshot revision")
            if record.state not in _STATE_MAP:
                raise AppLifecycleAdapterError("unknown App lifecycle state")
            for existing_ref in candidate:
                if (existing_ref.owner_id, existing_ref.instance_id, existing_ref.generation) == (
                    record.app_instance.owner_id, record.app_instance.instance_id,
                    record.app_instance.generation,
                ) and existing_ref != record.app_instance:
                    raise AppLifecycleAdapterError("conflicting AppInstanceRef identity")
            if record.app_instance in candidate:
                raise AppLifecycleAdapterError("duplicate AppInstanceRef")
            candidate[record.app_instance] = AdaptedAppLifecycle(
                record.app_instance, _STATE_MAP[record.state], record.revision
            )
        if self._owner_id is not None:
            if (snapshot.owner_id, snapshot.owner_generation) != (
                self._owner_id, self._owner_generation
            ):
                raise AppLifecycleAdapterError("foreign owner generation requires a new adapter")
            if snapshot.source_revision < self._source_revision:
                raise AppLifecycleAdapterError("stale lifecycle snapshot")
            if snapshot.source_revision == self._source_revision:
                if candidate != self._records:
                    raise AppLifecycleAdapterError("conflicting snapshot at identical revision")
                return AdapterApplyStatus.DUPLICATE
        self._owner_id = snapshot.owner_id
        self._owner_generation = snapshot.owner_generation
        self._source_revision = snapshot.source_revision
        self._records = candidate
        self._seen.clear()
        return AdapterApplyStatus.APPLIED

    def apply_events(self, batch: AppLifecycleEventBatch) -> AdapterApplyStatus:
        if not isinstance(batch, AppLifecycleEventBatch):
            raise AppLifecycleAdapterError("expected AppLifecycleEventBatch")
        if (not isinstance(batch.owner_id, str) or not batch.owner_id.strip()
                or not isinstance(batch.owner_generation, int) or isinstance(batch.owner_generation, bool)
                or batch.owner_generation <= 0
                or not isinstance(batch.since_revision, int) or isinstance(batch.since_revision, bool)
                or batch.since_revision < 0 or not isinstance(batch.latest_revision, int)
                or isinstance(batch.latest_revision, bool) or batch.latest_revision < batch.since_revision
                or not isinstance(batch.events, tuple) or not isinstance(batch.status, LifecycleReadStatus)):
            raise AppLifecycleAdapterError("malformed or mutable lifecycle event batch")
        if self._owner_id is None:
            raise AppLifecycleAdapterError("initial full snapshot is required")
        if (batch.owner_id, batch.owner_generation) != (
            self._owner_id, self._owner_generation
        ):
            raise AppLifecycleAdapterError("foreign or stale owner generation")
        if batch.status in {LifecycleReadStatus.GAP, LifecycleReadStatus.STALE}:
            return AdapterApplyStatus.RESET_REQUIRED
        if batch.since_revision > self._source_revision:
            raise AppLifecycleAdapterError("event cursor is ahead of adapter state")
        if batch.latest_revision < self._source_revision:
            raise AppLifecycleAdapterError("event batch is stale")
        expected_batch_revision = batch.since_revision + 1
        for batch_event in batch.events:
            if not isinstance(batch_event, AppLifecycleEvent) or batch_event.revision != expected_batch_revision:
                return AdapterApplyStatus.RESET_REQUIRED
            expected_batch_revision += 1
        if expected_batch_revision - 1 != batch.latest_revision:
            return AdapterApplyStatus.RESET_REQUIRED
        if len(batch.events) > self.MAX_SEEN_EVENTS:
            return AdapterApplyStatus.RESET_REQUIRED

        candidate = dict(self._records)
        seen = dict(self._seen)
        revision = self._source_revision
        changed = False
        for event in batch.events:
            if not isinstance(event, AppLifecycleEvent) or not isinstance(event.app_instance, AppInstanceRef):
                raise AppLifecycleAdapterError("malformed lifecycle event")
            if (not isinstance(event.owner_id, str) or not event.owner_id.strip()
                    or not isinstance(event.owner_generation, int) or isinstance(event.owner_generation, bool)
                    or event.owner_generation <= 0 or not isinstance(event.revision, int)
                    or isinstance(event.revision, bool)):
                raise AppLifecycleAdapterError("malformed lifecycle event owner or revision")
            if (event.owner_id, event.owner_generation) != (
                self._owner_id, self._owner_generation
            ):
                raise AppLifecycleAdapterError("event owner mismatch")
            if event.app_instance.owner_id != self._owner_id:
                raise AppLifecycleAdapterError("event AppInstanceRef owner mismatch")
            if event.state not in _STATE_MAP or event.revision <= 0:
                raise AppLifecycleAdapterError("malformed lifecycle event")
            if event.revision <= revision:
                if seen.get(event.revision) != event:
                    raise AppLifecycleAdapterError("conflicting or unrecognized replay")
                continue
            if event.revision != revision + 1:
                return AdapterApplyStatus.RESET_REQUIRED
            for existing_ref in candidate:
                if (existing_ref.owner_id, existing_ref.instance_id, existing_ref.generation) == (
                    event.app_instance.owner_id, event.app_instance.instance_id,
                    event.app_instance.generation,
                ) and existing_ref != event.app_instance:
                    raise AppLifecycleAdapterError("conflicting AppInstanceRef identity")
            if event.app_instance not in candidate and len(candidate) >= self.MAX_RECORDS:
                return AdapterApplyStatus.RESET_REQUIRED
            candidate[event.app_instance] = AdaptedAppLifecycle(
                event.app_instance, _STATE_MAP[event.state], event.revision
            )
            seen[event.revision] = event
            revision = event.revision
            changed = True
        if revision != batch.latest_revision:
            return AdapterApplyStatus.RESET_REQUIRED
        self._records = candidate
        self._source_revision = revision
        self._seen = dict(sorted(seen.items())[-self.MAX_SEEN_EVENTS:])
        return AdapterApplyStatus.APPLIED if changed else AdapterApplyStatus.DUPLICATE


__all__ = [
    "AppLifecycleAdapterError", "AdapterApplyStatus", "AdaptedAppLifecycle",
    "AppLifecycleAdapterSnapshot", "AppLifecycleAdapter",
]
