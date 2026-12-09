"""Profile-owned provider connection metadata; secret bytes stay in SecretStore."""
from __future__ import annotations

import json
import os
import re
import secrets
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from runtime.secret_store import SecretStore, SecretStoreError


PROVIDERS = {
    "google": {"display_name": "Google Gemini", "endpoint_id": "google-generative-language-api"},
    "openai": {"display_name": "OpenAI", "endpoint_id": "openai-api"},
    "anthropic": {"display_name": "Anthropic", "endpoint_id": "anthropic-api"},
}
_PROFILE_ID = re.compile(r"profile_[A-Za-z0-9_-]{1,64}\Z")


class ProviderConnectionError(RuntimeError):
    pass


class ProviderConnectionOwner:
    SCHEMA_VERSION = 1

    def __init__(self, state_root: str | Path, profile_id: str, profile_generation: int,
                 secret_store: SecretStore):
        if not isinstance(profile_id, str) or not _PROFILE_ID.fullmatch(profile_id):
            raise ProviderConnectionError("invalid profile identity")
        if isinstance(profile_generation, bool) or not isinstance(profile_generation, int) or profile_generation < 1:
            raise ProviderConnectionError("invalid profile generation")
        self.profile_id = profile_id
        self.profile_generation = profile_generation
        self.secret_store = secret_store
        profile_root = Path(state_root).absolute() / "profiles" / profile_id / str(profile_generation)
        if profile_root.is_symlink() or not profile_root.is_dir():
            raise ProviderConnectionError("profile root is unavailable")
        stat = profile_root.stat()
        if stat.st_uid != os.getuid() or stat.st_mode & 0o077:
            raise ProviderConnectionError("profile root is not private")
        self.root = profile_root / "providers"
        self.root.mkdir(mode=0o700, exist_ok=True)
        if self.root.is_symlink():
            raise ProviderConnectionError("provider metadata root cannot be a symlink")
        root_stat = self.root.stat()
        if root_stat.st_uid != os.getuid() or root_stat.st_mode & 0o077:
            raise ProviderConnectionError("provider metadata root is not private")
        self.path = self.root / "connections.json"
        self._state = self._load()

    def _empty_state(self) -> dict[str, Any]:
        return {"schema_version": self.SCHEMA_VERSION, "profile_id": self.profile_id,
                "profile_generation": self.profile_generation, "connections": {},
                "pending": [], "orphans": []}

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return self._empty_state()
        if self.path.is_symlink():
            raise ProviderConnectionError("provider metadata cannot be a symlink")
        stat = self.path.stat()
        if stat.st_uid != os.getuid() or stat.st_mode & 0o077 or not self.path.is_file():
            raise ProviderConnectionError("provider metadata permissions are unsafe")
        if stat.st_size > 64 * 1024:
            raise ProviderConnectionError("provider metadata exceeds size limit")
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            raise ProviderConnectionError("provider metadata is unreadable") from None
        if not isinstance(value, dict) or set(value) != {
            "schema_version", "profile_id", "profile_generation", "connections", "pending", "orphans"
        }:
            raise ProviderConnectionError("provider metadata schema mismatch")
        if (isinstance(value["schema_version"], bool) or value["schema_version"] != self.SCHEMA_VERSION
                or value["profile_id"] != self.profile_id
                or isinstance(value["profile_generation"], bool)
                or value["profile_generation"] != self.profile_generation):
            raise ProviderConnectionError("provider metadata owner mismatch")
        if not isinstance(value["connections"], dict) or not isinstance(value["pending"], list) or not isinstance(value["orphans"], list):
            raise ProviderConnectionError("provider metadata shape mismatch")
        for provider_id, record in value["connections"].items():
            if (not isinstance(provider_id, str) or provider_id not in PROVIDERS
                    or not isinstance(record, dict) or set(record) != {
                "connection_id", "secret_ref", "credential_generation", "endpoint_id", "updated_at"
            }):
                raise ProviderConnectionError("provider metadata entry invalid")
            if (not isinstance(record["connection_id"], str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", record["connection_id"])
                    or not isinstance(record["secret_ref"], str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", record["secret_ref"])
                    or isinstance(record["credential_generation"], bool)
                    or not isinstance(record["credential_generation"], int)
                    or record["credential_generation"] < 1
                    or record["endpoint_id"] != PROVIDERS[provider_id]["endpoint_id"]
                    or not isinstance(record["updated_at"], str)):
                raise ProviderConnectionError("provider metadata entry invalid")
        for entry in value["pending"] + value["orphans"]:
            if (not isinstance(entry, dict) or set(entry) != {"provider_id", "secret_ref"}
                    or not isinstance(entry["provider_id"], str)
                    or entry["provider_id"] not in PROVIDERS
                    or not isinstance(entry["secret_ref"], str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", entry["secret_ref"])):
                raise ProviderConnectionError("provider cleanup metadata invalid")
        return value

    def _save(self) -> None:
        data = json.dumps(self._state, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        if len(data) > 64 * 1024:
            raise ProviderConnectionError("provider metadata exceeds size limit")
        fd, temp_name = tempfile.mkstemp(prefix=".connections-", suffix=".tmp", dir=self.root)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, self.path)
            dir_fd = os.open(self.root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except Exception:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise ProviderConnectionError("provider metadata commit failed") from None

    def list_status(self) -> dict[str, Any]:
        rows = []
        for provider_id, provider in PROVIDERS.items():
            record = self._state["connections"].get(provider_id)
            rows.append({"provider_id": provider_id, "display_name": provider["display_name"],
                         "endpoint_id": provider["endpoint_id"],
                         "credential_present": record is not None,
                         "credential_generation": record["credential_generation"] if record else 0,
                         "updated_at": record["updated_at"] if record else None})
        return {"providers": rows, "secret_store": self.secret_store.status(),
                "cleanup_pending": bool(self._state["pending"] or self._state["orphans"])}

    def secret_ref_for(self, provider_id: str) -> str | None:
        """Opaque current secret reference for a provider (never the secret)."""
        if not isinstance(provider_id, str) or provider_id not in PROVIDERS:
            raise ProviderConnectionError("unsupported provider")
        record = self._state["connections"].get(provider_id)
        return record["secret_ref"] if record else None

    def _copy_state(self):
        return json.loads(json.dumps(self._state))

    def set_credential(self, provider_id: str, secret_value: str) -> dict[str, Any]:
        if not isinstance(provider_id, str) or provider_id not in PROVIDERS:
            raise ProviderConnectionError("unsupported provider")
        if not isinstance(secret_value, str) or not secret_value or len(secret_value) > 8192 or secret_value != secret_value.strip():
            raise ProviderConnectionError("invalid credential value")
        previous = self._state["connections"].get(provider_id)
        generation = (previous["credential_generation"] if previous else 0) + 1
        secret_ref = secrets.token_urlsafe(32)
        pending = {"provider_id": provider_id, "secret_ref": secret_ref}
        before_pending = self._copy_state()
        self._state["pending"].append(pending)
        try:
            self._save()
        except ProviderConnectionError:
            self._state = before_pending
            raise
        try:
            self.secret_store.put(self.profile_id, self.profile_generation, provider_id, secret_ref, secret_value)
        except SecretStoreError:
            # Keep the pending opaque reference: a vault backend may report an
            # ambiguous write failure after the OS service accepted the item.
            # A later explicit cleanup can safely delete it idempotently.
            raise
        before_publish = self._copy_state()
        record = {"connection_id": secrets.token_urlsafe(18), "secret_ref": secret_ref,
                  "credential_generation": generation, "endpoint_id": PROVIDERS[provider_id]["endpoint_id"],
                  "updated_at": datetime.now(timezone.utc).isoformat()}
        if previous:
            self._state["orphans"].append({"provider_id": provider_id, "secret_ref": previous["secret_ref"]})
        self._state["pending"].remove(pending)
        self._state["connections"][provider_id] = record
        try:
            self._save()
        except ProviderConnectionError:
            self._state = before_publish
            raise
        self.cleanup_orphans()
        return self.list_status()

    def delete_credential(self, provider_id: str) -> dict[str, Any]:
        if not isinstance(provider_id, str) or provider_id not in PROVIDERS:
            raise ProviderConnectionError("unsupported provider")
        before_delete = self._copy_state()
        previous = self._state["connections"].pop(provider_id, None)
        if previous:
            self._state["orphans"].append({"provider_id": provider_id, "secret_ref": previous["secret_ref"]})
            try:
                self._save()
            except ProviderConnectionError:
                self._state = before_delete
                raise
            self.cleanup_orphans()
        return self.list_status()

    def cleanup_orphans(self) -> None:
        before_cleanup = self._copy_state()
        remaining = []
        for entry in self._state["orphans"] + self._state["pending"]:
            try:
                self.secret_store.delete(self.profile_id, self.profile_generation,
                                         entry["provider_id"], entry["secret_ref"])
            except SecretStoreError:
                remaining.append(entry)
        self._state["orphans"] = remaining
        self._state["pending"] = []
        try:
            self._save()
        except ProviderConnectionError:
            self._state = before_cleanup
            raise
