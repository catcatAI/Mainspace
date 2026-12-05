"""Durable, versioned application definitions pinned to immutable CAS catalogs.

Registry snapshots are immutable CAS objects. The pointer selects the current
snapshot; each application retains multiple named versions and one active
version. Runtime state is never serialized here.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any

from runtime.cas import CASStore
from runtime.graph import GraphError
from runtime.graph_codec import canonical_json
from runtime.graph_store import CASGraphCatalog


class ApplicationRegistryError(RuntimeError):
    pass


def _serialize_snapshot(snapshot: dict[str, Any]) -> bytes:
    return canonical_json(snapshot).encode("utf-8")


class ApplicationRegistry:
    FORMAT = "mainspace.application-registry/2"
    LEGACY_FORMAT = "mainspace.application-registry/1"

    def __init__(self, store: CASStore, pointer_path: Path | str | None = None) -> None:
        self.store = store
        self.pointer_path = Path(pointer_path) if pointer_path else store.root / "applications.json"
        self.pointer_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path = self.pointer_path.with_suffix(self.pointer_path.suffix + ".lock")
        self.pointer_path.touch(exist_ok=True)

    def _locked(self):
        class _Lock:
            def __init__(inner, path):
                inner.path, inner.fd = path, None
            def __enter__(inner):
                flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
                inner.fd = os.open(inner.path, flags, 0o600)
                fcntl.flock(inner.fd, fcntl.LOCK_EX)
                return inner
            def __exit__(inner, exc_type, exc, tb):
                fcntl.flock(inner.fd, fcntl.LOCK_UN)
                os.close(inner.fd)
        return _Lock(self.lock_path)

    def _read_pointer(self) -> str | None:
        try:
            raw = self.pointer_path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise ApplicationRegistryError("cannot read application registry pointer") from exc
        if not raw:
            return None
        if not re.fullmatch(r"[0-9a-f]{64}", raw):
            raise ApplicationRegistryError("application registry pointer is corrupt")
        return raw

    @staticmethod
    def _validate_definition(definition: dict[str, Any]) -> None:
        if not isinstance(definition, dict):
            raise ValueError("application version definition must be an object")
        for key in ("catalog_hash",):
            if not isinstance(definition.get(key), str) or not re.fullmatch(r"[0-9a-f]{64}", definition[key]):
                raise ValueError(f"invalid {key}")
        if not isinstance(definition.get("root_node_id"), str) or not definition["root_node_id"]:
            raise ValueError("invalid root_node_id")
        if not isinstance(definition.get("plan_hash"), str) or not definition["plan_hash"]:
            raise ValueError("invalid plan_hash")

    def _read_snapshot(self, digest: str | None) -> dict[str, Any]:
        if digest is None:
            return {"format": self.FORMAT, "revision": 0, "applications": {}}
        raw = self.store.get_blob(digest)
        if raw is None or hashlib.sha256(raw).hexdigest() != digest:
            raise ApplicationRegistryError("application registry snapshot missing or corrupt")
        try:
            value = json.loads(raw)
            if not isinstance(value, dict) or not isinstance(value.get("applications"), dict):
                raise ValueError("invalid registry schema")
            if not isinstance(value.get("revision"), int) or value["revision"] < 0:
                raise ValueError("invalid registry revision")
            if value.get("format") == self.LEGACY_FORMAT:
                # Read-only migration: v1 single-version entries become v2
                # entries in memory. First successful mutation publishes v2.
                migrated = {}
                for app_id, old in value["applications"].items():
                    if not isinstance(app_id, str) or not app_id or not isinstance(old, dict):
                        raise ValueError("invalid legacy application entry")
                    self._validate_definition(old)
                    migrated[app_id] = {
                        "active_version": "1",
                        "previous_active_version": None,
                        "versions": {"1": dict(old)},
                    }
                return {"format": self.FORMAT, "revision": value["revision"],
                        "applications": migrated}
            if value.get("format") != self.FORMAT:
                raise ValueError("unsupported registry format")
            for app_id, entry in value["applications"].items():
                if not isinstance(app_id, str) or not app_id or not isinstance(entry, dict):
                    raise ValueError("invalid application entry")
                versions = entry.get("versions")
                active = entry.get("active_version")
                if not isinstance(versions, dict) or not versions:
                    raise ValueError("application has no versions")
                if not isinstance(active, str) or active not in versions:
                    raise ValueError("active version is missing")
                previous = entry.get("previous_active_version")
                if previous is not None and previous not in versions:
                    raise ValueError("previous active version is missing")
                for version, definition in versions.items():
                    if not isinstance(version, str) or not version or len(version) > 128:
                        raise ValueError("invalid application version label")
                    self._validate_definition(definition)
            return value
        except (ValueError, TypeError, AttributeError, json.JSONDecodeError) as exc:
            raise ApplicationRegistryError("malformed application registry snapshot") from exc

    def _write_pointer(self, digest: str) -> None:
        fd, name = tempfile.mkstemp(prefix=".applications.", suffix=".tmp", dir=self.pointer_path.parent)
        tmp = Path(name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(digest + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, self.pointer_path)
            directory_fd = os.open(self.pointer_path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            tmp.unlink(missing_ok=True)

    def _publish(self, current_digest: str | None, snapshot: dict[str, Any]) -> str:
        snapshot["format"] = self.FORMAT
        payload = _serialize_snapshot(snapshot)
        new_digest = self.store.put_pinned_blob(payload)
        try:
            self._write_pointer(new_digest)
        except BaseException:
            self.store.unpin_root(new_digest)
            raise
        if current_digest and current_digest != new_digest:
            self.store.unpin_root(current_digest)
        return new_digest

    def _resolve_definition(self, catalog_hash: str, root_node_id: str) -> dict[str, Any]:
        catalog = CASGraphCatalog.open(self.store, catalog_hash)
        plan = catalog.resolve(root_node_id)
        return {"catalog_hash": catalog_hash, "root_node_id": root_node_id,
                "plan_hash": plan.plan_hash, "registered_at": time.time()}

    def register_version(self, application_id: str, version: str,
                         catalog_hash: str, root_node_id: str) -> dict[str, Any]:
        if not isinstance(application_id, str) or not application_id:
            raise ValueError("application_id must be non-empty")
        if not isinstance(version, str) or not version or len(version) > 128:
            raise ValueError("version must be a non-empty label up to 128 characters")
        try:
            temporary_lease = self.store.acquire_root_lease(catalog_hash)
        except (ValueError, OSError) as exc:
            raise ApplicationRegistryError("catalog root is missing or cannot be leased") from exc

        # The Registry owns a separate temporary lease before any catalog
        # resolution. Keep it through persistent snapshot pin + pointer replace.
        with temporary_lease:
            definition = self._resolve_definition(catalog_hash, root_node_id)
            with self._locked():
                old_digest = self._read_pointer()
                snapshot = self._read_snapshot(old_digest)
                entry = snapshot["applications"].get(application_id)
                if entry is None:
                    entry = {"active_version": version, "previous_active_version": None, "versions": {}}
                    snapshot["applications"][application_id] = entry
                existing = entry["versions"].get(version)
                if existing:
                    same = all(existing.get(k) == definition.get(k)
                               for k in ("catalog_hash", "root_node_id", "plan_hash"))
                    if same:
                        return dict(existing)
                    raise ApplicationRegistryError(
                        f"version is immutable once registered: {application_id}@{version}"
                    )
                entry["versions"][version] = definition
                snapshot["revision"] += 1
                self._publish(old_digest, snapshot)
                return dict(definition)

    def register(self, application_id: str, catalog_hash: str, root_node_id: str) -> dict[str, Any]:
        """Compatibility API: register the application as version '1'."""
        return self.register_version(application_id, "1", catalog_hash, root_node_id)

    def activate_version(self, application_id: str, version: str) -> dict[str, Any]:
        with self._locked():
            old_digest = self._read_pointer()
            snapshot = self._read_snapshot(old_digest)
            try:
                entry = snapshot["applications"][application_id]
                if version not in entry["versions"]:
                    raise KeyError(version)
            except KeyError as exc:
                raise ApplicationRegistryError(
                    f"application version is not registered: {application_id}@{version}"
                ) from exc
            if entry["active_version"] == version:
                return dict(entry["versions"][version])
            entry["previous_active_version"] = entry["active_version"]
            entry["active_version"] = version
            snapshot["revision"] += 1
            self._publish(old_digest, snapshot)
            return dict(entry["versions"][version])

    def rollback(self, application_id: str) -> dict[str, Any]:
        with self._locked():
            old_digest = self._read_pointer()
            snapshot = self._read_snapshot(old_digest)
            try:
                entry = snapshot["applications"][application_id]
                target = entry["previous_active_version"]
                if target is None or target not in entry["versions"]:
                    raise KeyError(application_id)
            except KeyError as exc:
                raise ApplicationRegistryError(
                    f"no retained previous version to roll back: {application_id}"
                ) from exc
            current = entry["active_version"]
            entry["active_version"] = target
            entry["previous_active_version"] = current
            snapshot["revision"] += 1
            self._publish(old_digest, snapshot)
            return dict(entry["versions"][target])

    def remove_version(self, application_id: str, version: str) -> bool:
        with self._locked():
            old_digest = self._read_pointer()
            snapshot = self._read_snapshot(old_digest)
            entry = snapshot["applications"].get(application_id)
            if entry is None or version not in entry["versions"]:
                return False
            if entry["active_version"] == version:
                raise ApplicationRegistryError("cannot remove the active application version")
            del entry["versions"][version]
            if entry.get("previous_active_version") == version:
                entry["previous_active_version"] = None
            if not entry["versions"]:
                del snapshot["applications"][application_id]
            snapshot["revision"] += 1
            self._publish(old_digest, snapshot)
            return True

    def unregister(self, application_id: str) -> bool:
        with self._locked():
            old_digest = self._read_pointer()
            snapshot = self._read_snapshot(old_digest)
            if application_id not in snapshot["applications"]:
                return False
            del snapshot["applications"][application_id]
            snapshot["revision"] += 1
            self._publish(old_digest, snapshot)
            return True

    def get(self, application_id: str, version: str | None = None) -> dict[str, Any]:
        with self._locked():
            snapshot = self._read_snapshot(self._read_pointer())
            try:
                entry = snapshot["applications"][application_id]
                selected = version or entry["active_version"]
                definition = dict(entry["versions"][selected])
                definition.update({
                    "active_version": entry["active_version"],
                    "selected_version": selected,
                    "previous_active_version": entry["previous_active_version"],
                    "versions": sorted(entry["versions"]),
                })
                return definition
            except KeyError as exc:
                raise ApplicationRegistryError(
                    f"application/version is not registered: {application_id}@{version or 'active'}"
                ) from exc

    def list(self) -> dict[str, Any]:
        with self._locked():
            digest = self._read_pointer()
            snapshot = self._read_snapshot(digest)
            apps = {}
            for app_id, entry in snapshot["applications"].items():
                active = dict(entry["versions"][entry["active_version"]])
                active.update({
                    "active_version": entry["active_version"],
                    "previous_active_version": entry["previous_active_version"],
                    "versions": {version: dict(definition)
                                 for version, definition in entry["versions"].items()},
                })
                apps[app_id] = active
            return {"revision": snapshot["revision"], "registry_hash": digest,
                    "applications": apps}

    def resolve(self, application_id: str, version: str | None = None):
        entry = self.get(application_id, version)
        catalog = CASGraphCatalog.open(self.store, entry["catalog_hash"])
        plan = catalog.resolve(entry["root_node_id"])
        if plan.plan_hash != entry["plan_hash"]:
            raise ApplicationRegistryError("resolved ExecutionPlan hash differs from registered plan")
        return catalog, plan


__all__ = ["ApplicationRegistry", "ApplicationRegistryError"]
