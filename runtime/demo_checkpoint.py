"""Bounded local-process Demo checkpoint publication and autosave policy.

This store provides local publication/read-back integrity only. It does not
claim cross-process fencing or power-loss durability.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import threading
import time
import uuid
from typing import Any, Callable

from runtime.demo_contracts import (
    DEMO_CHECKPOINT_SCHEMA, DemoAppCheckpoint, DemoCheckpointEnvelope,
    canonical_bytes,
)


_MAX_STORE_FILE_BYTES = 5 << 20
_GENERATION_RE = re.compile(r"^generation-([0-9]{20})\.json$")


class DemoCheckpointError(RuntimeError):
    pass


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    offset = 0
    while offset < len(view):
        count = os.write(fd, view[offset:])
        if count <= 0:
            raise OSError("short checkpoint write")
        offset += count


def _decode_envelope(data: bytes) -> tuple[DemoCheckpointEnvelope, str]:
    if len(data) > _MAX_STORE_FILE_BYTES:
        raise DemoCheckpointError("checkpoint file exceeds storage limit")
    try:
        outer = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise DemoCheckpointError("checkpoint file is not valid bounded JSON") from exc
    if not isinstance(outer, dict) or set(outer) != {"envelope", "fingerprint"}:
        raise DemoCheckpointError("checkpoint file envelope fields are invalid")
    raw = outer["envelope"]
    if not isinstance(raw, dict):
        raise DemoCheckpointError("checkpoint envelope must be an object")
    expected = {
        "schema_version", "owner_id", "owner_generation", "generation",
        "created_at_unix_ns", "workspace_revision", "workspace_manifest_sha256",
        "app_states", "previous_generation",
    }
    if set(raw) != expected or not isinstance(raw["app_states"], list):
        raise DemoCheckpointError("checkpoint schema fields are invalid")
    states = []
    for item in raw["app_states"]:
        if not isinstance(item, dict) or set(item) != {
            "application_id", "application_version", "data_schema_version",
            "payload", "payload_sha256",
        }:
            raise DemoCheckpointError("checkpoint app state fields are invalid")
        payload_record = item["payload"]
        if not isinstance(payload_record, dict) or set(payload_record) != {"$bytes_b64"}:
            raise DemoCheckpointError("checkpoint app payload encoding is invalid")
        encoded = payload_record["$bytes_b64"]
        if not isinstance(encoded, str):
            raise DemoCheckpointError("checkpoint app payload must be base64 text")
        try:
            payload = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise DemoCheckpointError("checkpoint app payload base64 is invalid") from exc
        states.append(DemoAppCheckpoint(
            item["application_id"], item["application_version"],
            item["data_schema_version"], payload, item["payload_sha256"],
        ))
    envelope = DemoCheckpointEnvelope(
        schema_version=raw["schema_version"],
        owner_id=raw["owner_id"],
        owner_generation=raw["owner_generation"],
        generation=raw["generation"],
        created_at_unix_ns=raw["created_at_unix_ns"],
        workspace_revision=raw["workspace_revision"],
        workspace_manifest_sha256=raw["workspace_manifest_sha256"],
        app_states=tuple(states),
        previous_generation=raw["previous_generation"],
    )
    fingerprint = outer["fingerprint"]
    if not isinstance(fingerprint, str) or fingerprint != envelope.fingerprint:
        raise DemoCheckpointError("checkpoint canonical fingerprint mismatch")
    return envelope, fingerprint


def _encode_envelope(envelope: DemoCheckpointEnvelope) -> bytes:
    payload = canonical_bytes(envelope)
    outer = json.dumps(
        {"envelope": json.loads(payload.decode("utf-8")),
         "fingerprint": envelope.fingerprint},
        ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("ascii")
    if len(outer) > _MAX_STORE_FILE_BYTES:
        raise DemoCheckpointError("serialized checkpoint exceeds storage limit")
    return outer


class DemoCheckpointStore:
    """Single-process owner for immutable generations and an atomic latest pointer."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).absolute()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        info = self.root.lstat()
        if (not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode)
                or info.st_uid != os.geteuid() or info.st_mode & 0o077):
            raise DemoCheckpointError("checkpoint root must be a private current-user directory")
        self._lock = threading.RLock()

    def _read(self, path: Path) -> bytes:
        flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        try:
            fd = os.open(path, flags)
        except OSError as exc:
            raise DemoCheckpointError("cannot open checkpoint file safely") from exc
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_STORE_FILE_BYTES:
                raise DemoCheckpointError("checkpoint file type or size is invalid")
            chunks, total = [], 0
            while True:
                block = os.read(fd, min(65536, _MAX_STORE_FILE_BYTES + 1 - total))
                if not block:
                    break
                total += len(block)
                if total > _MAX_STORE_FILE_BYTES:
                    raise DemoCheckpointError("checkpoint file grew beyond size limit")
                chunks.append(block)
            return b"".join(chunks)
        finally:
            os.close(fd)

    def _atomic_publish(self, final_path: Path, data: bytes, *, exclusive: bool) -> None:
        temp_path = self.root / (".checkpoint-" + uuid.uuid4().hex + ".tmp")
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(temp_path, flags, 0o600)
        try:
            _write_all(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)
        try:
            if exclusive:
                os.link(temp_path, final_path, follow_symlinks=False)
                os.unlink(temp_path)
            else:
                os.replace(temp_path, final_path)
            dir_fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        finally:
            try:
                os.unlink(temp_path)
            except FileNotFoundError:
                pass

    def next_generation_number(self) -> int:
        """Return a never-reused generation number, including orphan candidates."""
        numbers = []
        for path in self.root.iterdir():
            match = _GENERATION_RE.fullmatch(path.name)
            if match:
                numbers.append(int(match.group(1)))
        return max(numbers, default=0) + 1

    def _read_generation(self, generation: int) -> tuple[DemoCheckpointEnvelope, str]:
        if isinstance(generation, bool) or not isinstance(generation, int) or generation <= 0:
            raise DemoCheckpointError("generation pointer is invalid")
        path = self.root / f"generation-{generation:020d}.json"
        envelope, fingerprint = _decode_envelope(self._read(path))
        if envelope.generation != generation:
            raise DemoCheckpointError("generation filename and envelope differ")
        return envelope, fingerprint

    def _read_pointer(self, name: str) -> tuple[DemoCheckpointEnvelope, str] | None:
        try:
            pointer = json.loads(self._read(self.root / name).decode("utf-8"))
        except (DemoCheckpointError, UnicodeDecodeError, json.JSONDecodeError, RecursionError):
            return None
        if not isinstance(pointer, dict) or set(pointer) != {
            "generation", "fingerprint", "previous_generation",
        }:
            return None
        if pointer["generation"] is None:
            return None
        try:
            envelope, fingerprint = self._read_generation(pointer["generation"])
            if fingerprint != pointer["fingerprint"]:
                return None
            return envelope, fingerprint
        except (DemoCheckpointError, TypeError, ValueError):
            return None

    def load_latest(self) -> DemoCheckpointEnvelope | None:
        with self._lock:
            current = self._read_pointer("latest.json")
            if current is not None:
                return current[0]
            previous = self._read_pointer("previous.json")
            return previous[0] if previous is not None else None

    def publish(self, envelope: DemoCheckpointEnvelope) -> DemoCheckpointEnvelope:
        if not isinstance(envelope, DemoCheckpointEnvelope):
            raise TypeError("publish requires DemoCheckpointEnvelope")
        with self._lock:
            current = self.load_latest()
            expected_generation = self.next_generation_number()
            expected_previous = current.generation if current else None
            if envelope.generation != expected_generation:
                raise DemoCheckpointError("checkpoint generation is not the next generation")
            if envelope.previous_generation != expected_previous:
                raise DemoCheckpointError("checkpoint previous-generation reference is stale")
            data = _encode_envelope(envelope)
            generation_path = self.root / f"generation-{envelope.generation:020d}.json"
            self._atomic_publish(generation_path, data, exclusive=True)
            readback, fingerprint = _decode_envelope(self._read(generation_path))
            if readback != envelope or fingerprint != envelope.fingerprint:
                raise DemoCheckpointError("checkpoint candidate read-back mismatch")
            pointer = json.dumps(
                {"generation": envelope.generation, "fingerprint": fingerprint,
                 "previous_generation": expected_previous},
                ensure_ascii=True, sort_keys=True, separators=(",", ":"),
            ).encode("ascii")
            if current is not None:
                previous_pointer = json.dumps(
                    {"generation": current.generation,
                     "fingerprint": current.fingerprint,
                     "previous_generation": current.previous_generation},
                    ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                ).encode("ascii")
            else:
                previous_pointer = json.dumps(
                    {"generation": None, "fingerprint": None, "previous_generation": None},
                    sort_keys=True, separators=(",", ":"),
                ).encode("ascii")
            self._atomic_publish(self.root / "previous.json", previous_pointer, exclusive=False)
            self._atomic_publish(self.root / "latest.json", pointer, exclusive=False)
            latest = self.load_latest()
            if latest != envelope:
                raise DemoCheckpointError("published latest checkpoint failed read-back")
            # Retain the latest two verified generations; cleanup is after publication.
            keep = {envelope.generation}
            if expected_previous is not None:
                keep.add(expected_previous)
            for path in self.root.iterdir():
                match = _GENERATION_RE.fullmatch(path.name)
                if match and int(match.group(1)) not in keep:
                    try:
                        path.unlink()
                    except OSError:
                        pass
            return latest

    def load_settings(self) -> dict[str, Any]:
        with self._lock:
            try:
                data = json.loads(self._read(self.root / "autosave-settings.json").decode("utf-8"))
                if (not isinstance(data, dict) or set(data) != {"enabled", "interval_minutes"}
                        or not isinstance(data["enabled"], bool)
                        or isinstance(data["interval_minutes"], bool)
                        or not isinstance(data["interval_minutes"], int)
                        or not 10 <= data["interval_minutes"] <= 60):
                    raise DemoCheckpointError("autosave settings are invalid")
                return data
            except FileNotFoundError:
                return {"enabled": True, "interval_minutes": 30}
            except (DemoCheckpointError, UnicodeDecodeError, json.JSONDecodeError, RecursionError):
                return {"enabled": True, "interval_minutes": 30}

    def save_settings(self, enabled: bool, interval_minutes: int) -> None:
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be boolean")
        if (isinstance(interval_minutes, bool) or not isinstance(interval_minutes, int)
                or not 10 <= interval_minutes <= 60):
            raise ValueError("interval_minutes must be a whole number from 10 to 60")
        data = json.dumps(
            {"enabled": enabled, "interval_minutes": interval_minutes},
            sort_keys=True, separators=(",", ":"),
        ).encode("ascii")
        with self._lock:
            self._atomic_publish(self.root / "autosave-settings.json", data, exclusive=False)


class DemoCheckpointManager:
    """Owner-thread checkpoint coordinator; tick() is called by the HTTP loop."""

    def __init__(
        self, host, root: Path | str, *,
        wall_clock_ns: Callable[[], int] = time.time_ns,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.host = host
        self.store = DemoCheckpointStore(root)
        self._wall_clock_ns = wall_clock_ns
        self._monotonic = monotonic
        settings = self.store.load_settings()
        self.enabled = settings["enabled"]
        self.interval_minutes = settings["interval_minutes"]
        self._next_due = self._monotonic() + self.interval_minutes * 60
        self._saving = False
        self.pending = False
        self.dirty = True
        self.last_error: str | None = None
        self.last_success_at_unix_ns: int | None = None
        self.generation = 0
        self.recovery_status = "no_checkpoint"
        self.workspace_manifest_sha256: str | None = None
        self.workspace_revision: int | None = None
        self._blocked_owner = False
        latest = self.store.load_latest()
        if latest is not None:
            if (latest.owner_id != host.workspace_ref.owner_id
                    or latest.owner_generation != host.workspace_ref.generation):
                self._blocked_owner = True
                self.last_error = "checkpoint owner identity mismatch; writes are blocked"
                self.recovery_status = "owner_mismatch"
            else:
                self.generation = latest.generation
                self.last_success_at_unix_ns = latest.created_at_unix_ns
                self.workspace_manifest_sha256 = latest.workspace_manifest_sha256
                self.workspace_revision = latest.workspace_revision
                current = host.workspace_owner.snapshot_manifest()
                current_apps = {
                    item.application_id: (item.version, item.data_schema_version)
                    for item in host.bundled_descriptors
                }
                saved_apps = {
                    item.application_id: (item.application_version, item.data_schema_version)
                    for item in latest.app_states
                }
                if current.sha256 != latest.workspace_manifest_sha256:
                    self.recovery_status = "workspace_changed_since_checkpoint"
                    self.dirty = True
                    self.last_error = (
                        "workspace changed since checkpoint; current documents were preserved, not rolled back"
                    )
                elif saved_apps != current_apps:
                    self.recovery_status = "app_schema_mismatch"
                    self.dirty = True
                    self.last_error = "checkpoint app versions/schemas differ from the current bundle table"
                else:
                    self.recovery_status = "verified"
                    self.dirty = False
                elapsed_seconds = max(
                    0.0,
                    (self._wall_clock_ns() - latest.created_at_unix_ns) / 1_000_000_000,
                )
                remaining_seconds = max(
                    0.0, self.interval_minutes * 60 - elapsed_seconds,
                )
                self._next_due = self._monotonic() + remaining_seconds

    def _make_envelope(self) -> DemoCheckpointEnvelope:
        manifest = self.host.workspace_owner.snapshot_manifest()
        states = []
        for descriptor in sorted(self.host.bundled_descriptors, key=lambda item: item.application_id):
            payload = b"{}"
            states.append(DemoAppCheckpoint(
                descriptor.application_id, descriptor.version,
                descriptor.data_schema_version, payload, hashlib.sha256(payload).hexdigest(),
            ))
        return DemoCheckpointEnvelope(
            schema_version=DEMO_CHECKPOINT_SCHEMA,
            owner_id=self.host.workspace_ref.owner_id,
            owner_generation=self.host.workspace_ref.generation,
            generation=self.store.next_generation_number(),
            created_at_unix_ns=self._wall_clock_ns(),
            workspace_revision=manifest.revision,
            workspace_manifest_sha256=manifest.sha256,
            app_states=tuple(states),
            previous_generation=self.generation or None,
        )

    def save_now(self, reason: str = "manual") -> dict[str, Any]:
        if self._saving:
            self.pending = True
            return self.status()
        if self._blocked_owner:
            self.last_error = "checkpoint owner mismatch blocks publication"
            self.pending = True
            return self.status()
        self._saving = True
        self.pending = True
        envelope = None
        try:
            envelope = self._make_envelope()
            self.store.publish(envelope)
            self.generation = envelope.generation
            self.last_success_at_unix_ns = envelope.created_at_unix_ns
            self.workspace_manifest_sha256 = envelope.workspace_manifest_sha256
            self.workspace_revision = envelope.workspace_revision
            self.recovery_status = "verified"
            self.last_error = None
            self.pending = False
            self.dirty = False
            self._next_due = self._monotonic() + self.interval_minutes * 60
        except Exception as exc:
            # Reconcile a pointer publication whose final directory sync/readback
            # returned an error; never blindly reuse a generation number.
            try:
                visible = self.store.load_latest()
            except Exception:
                visible = None
            if envelope is not None and visible == envelope:
                self.generation = envelope.generation
                self.last_success_at_unix_ns = envelope.created_at_unix_ns
                self.workspace_manifest_sha256 = envelope.workspace_manifest_sha256
                self.workspace_revision = envelope.workspace_revision
                self.recovery_status = "verified_with_publication_warning"
                self.last_error = f"publication outcome reconciled: {type(exc).__name__}"[:256]
                self.pending = True
            else:
                self.last_error = f"{type(exc).__name__}: {exc}"[:256]
                self.pending = True
                self.dirty = True
        finally:
            self._saving = False
        return self.status()

    def mark_dirty(self) -> None:
        self.dirty = True
        self.pending = True

    def tick(self) -> dict[str, Any] | None:
        if not self.enabled or self._monotonic() < self._next_due:
            return None
        if not self.dirty and not self.pending:
            self._next_due = self._monotonic() + self.interval_minutes * 60
            return None
        result = self.save_now("periodic")
        if result["pending"]:
            self._next_due = self._monotonic() + 60
        return result

    def configure(self, *, enabled: bool, interval_minutes: int) -> dict[str, Any]:
        self.store.save_settings(enabled, interval_minutes)
        self.enabled = enabled
        self.interval_minutes = interval_minutes
        self._next_due = self._monotonic() + interval_minutes * 60
        return self.status()

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "interval_minutes": self.interval_minutes,
            "generation": self.generation,
            "last_success_at_unix_ns": self.last_success_at_unix_ns,
            "pending": self.pending,
            "dirty": self.dirty,
            "last_error": self.last_error,
            "recovery_status": self.recovery_status,
            "workspace_revision": self.workspace_revision,
            "workspace_manifest_sha256": self.workspace_manifest_sha256,
            "guarantee": "local checkpoint publication only; not power-loss durable or cross-process safe",
        }


__all__ = ["DemoCheckpointError", "DemoCheckpointStore", "DemoCheckpointManager"]
