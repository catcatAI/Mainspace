"""Durable, profile-bound consent receipts for provider data disclosure.

A receipt binds one profile identity, one provider, one bounded purpose, a
bounded set of data scopes, a grant instant and a mandatory expiry, plus
optional revocation. Authorization fails closed: unknown, revoked, expired,
scope-mismatched or profile-mismatched requests are all denied. Receipts
contain no credential material.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
import re
import secrets
import stat
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable

from runtime.provider_connections import PROVIDERS


_PROFILE_ID = re.compile(r"profile_[A-Za-z0-9_-]{1,64}\Z")
_RECEIPT_ID = re.compile(r"consent-[0-9a-f]{32}\Z")
ALLOWED_SCOPES = frozenset({"workspace.read", "workspace.write"})
MAX_RECEIPTS = 64
MAX_PURPOSE_CHARS = 128
MAX_TTL_SECONDS = 30 * 24 * 60 * 60
_SCHEMA_FIELDS = {"schema_version", "profile_id", "profile_generation", "receipts"}
_RECEIPT_FIELDS = {
    "receipt_id", "provider_id", "purpose", "data_scopes",
    "granted_at_unix_ns", "expires_at_unix_ns", "revoked_at_unix_ns",
}


class ConsentError(RuntimeError):
    pass


class ConsentValidationError(ConsentError, ValueError):
    pass


class ConsentRequiredError(ConsentError):
    pass


class ConsentRevokedError(ConsentError):
    pass


class ConsentExpiredError(ConsentError):
    pass


class ConsentNotFoundError(ConsentError):
    pass


def _valid_purpose(value: object) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ConsentValidationError("purpose must be a non-empty normalized string")
    if value != unicodedata.normalize("NFC", value):
        raise ConsentValidationError("purpose must be NFC-normalized")
    try:
        encoded = value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ConsentValidationError("purpose must be valid UTF-8") from exc
    if len(value) > MAX_PURPOSE_CHARS or len(encoded) > 512:
        raise ConsentValidationError("purpose exceeds limits")
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value):
        raise ConsentValidationError("purpose contains control characters")
    return value


def _valid_scopes(value: object) -> tuple[str, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple, set, frozenset)):
        raise ConsentValidationError("data scopes must be a collection of strings")
    scopes = set(value)
    if not scopes or any(not isinstance(s, str) for s in scopes):
        raise ConsentValidationError("at least one data scope is required")
    if not scopes <= ALLOWED_SCOPES:
        raise ConsentValidationError("unsupported data scope")
    return tuple(sorted(scopes))


def _valid_provider(value: object) -> str:
    if not isinstance(value, str) or value not in PROVIDERS:
        raise ConsentValidationError("unsupported provider")
    return value


@dataclass(frozen=True, slots=True)
class ConsentReceipt:
    receipt_id: str
    provider_id: str
    purpose: str
    data_scopes: tuple[str, ...]
    granted_at_unix_ns: int
    expires_at_unix_ns: int
    revoked_at_unix_ns: int | None

    def status_at(self, now_ns: int) -> str:
        if self.revoked_at_unix_ns is not None:
            return "revoked"
        if now_ns >= self.expires_at_unix_ns:
            return "expired"
        return "active"

    def public_dict(self, now_ns: int) -> dict[str, Any]:
        return {
            "receipt_id": self.receipt_id,
            "provider_id": self.provider_id,
            "purpose": self.purpose,
            "data_scopes": list(self.data_scopes),
            "granted_at_unix_ns": self.granted_at_unix_ns,
            "expires_at_unix_ns": self.expires_at_unix_ns,
            "revoked_at_unix_ns": self.revoked_at_unix_ns,
            "status": self.status_at(now_ns),
        }


class ProviderConsentOwner:
    """Durable consent receipts for one profile/provider metadata directory."""

    SCHEMA_VERSION = 1

    def __init__(
        self,
        state_root: str | Path,
        profile_id: str,
        profile_generation: int,
        *,
        wall_clock_ns: Callable[[], int] = time.time_ns,
    ) -> None:
        if not isinstance(profile_id, str) or not _PROFILE_ID.fullmatch(profile_id):
            raise ConsentValidationError("invalid profile identity")
        if isinstance(profile_generation, bool) or not isinstance(profile_generation, int) or profile_generation < 1:
            raise ConsentValidationError("invalid profile generation")
        self.profile_id = profile_id
        self.profile_generation = profile_generation
        self._wall_clock_ns = wall_clock_ns
        self._lock = threading.RLock()
        profile_root = Path(state_root).absolute() / "profiles" / profile_id / str(profile_generation)
        if profile_root.is_symlink() or not profile_root.is_dir():
            raise ConsentError("profile root is unavailable")
        root_stat = profile_root.stat()
        if root_stat.st_uid != os.getuid() or root_stat.st_mode & 0o077:
            raise ConsentError("profile root is not private")
        self.root = profile_root / "providers"
        self.root.mkdir(mode=0o700, exist_ok=True)
        if self.root.is_symlink():
            raise ConsentError("provider metadata root cannot be a symlink")
        dir_stat = self.root.stat()
        if dir_stat.st_uid != os.getuid() or dir_stat.st_mode & 0o077:
            raise ConsentError("provider metadata root is not private")
        self.path = self.root / "consents.json"
        self._receipts: list[ConsentReceipt] = self._load()

    # -- persistence ---------------------------------------------------------

    def _load(self) -> list[ConsentReceipt]:
        if not self.path.exists():
            return []
        if self.path.is_symlink():
            raise ConsentError("consent metadata cannot be a symlink")
        info = self.path.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077 or not self.path.is_file():
            raise ConsentError("consent metadata permissions are unsafe")
        if info.st_size > 64 * 1024:
            raise ConsentError("consent metadata exceeds size limit")
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            raise ConsentError("consent metadata is unreadable") from None
        if not isinstance(value, dict) or set(value) != _SCHEMA_FIELDS:
            raise ConsentError("consent metadata schema mismatch")
        if (
            isinstance(value["schema_version"], bool)
            or value["schema_version"] != self.SCHEMA_VERSION
            or value["profile_id"] != self.profile_id
            or isinstance(value["profile_generation"], bool)
            or value["profile_generation"] != self.profile_generation
            or not isinstance(value["receipts"], list)
            or len(value["receipts"]) > MAX_RECEIPTS
        ):
            raise ConsentError("consent metadata owner or shape mismatch")
        receipts: list[ConsentReceipt] = []
        seen: set[str] = set()
        for raw in value["receipts"]:
            receipt = self._parse_receipt(raw)
            if receipt.receipt_id in seen:
                raise ConsentError("duplicate consent receipt id")
            seen.add(receipt.receipt_id)
            receipts.append(receipt)
        return receipts

    @staticmethod
    def _parse_receipt(raw: object) -> ConsentReceipt:
        if not isinstance(raw, dict) or set(raw) != _RECEIPT_FIELDS:
            raise ConsentError("consent receipt schema mismatch")
        receipt_id = raw["receipt_id"]
        if not isinstance(receipt_id, str) or not _RECEIPT_ID.fullmatch(receipt_id):
            raise ConsentError("consent receipt id invalid")
        scopes = raw["data_scopes"]
        if not isinstance(scopes, list) or not scopes or scopes != sorted(set(scopes)):
            raise ConsentError("consent receipt scopes invalid")
        granted = raw["granted_at_unix_ns"]
        expires = raw["expires_at_unix_ns"]
        revoked = raw["revoked_at_unix_ns"]
        for stamp in (granted, expires):
            if isinstance(stamp, bool) or not isinstance(stamp, int) or stamp < 0:
                raise ConsentError("consent receipt timestamps invalid")
        if revoked is not None and (
            isinstance(revoked, bool) or not isinstance(revoked, int) or revoked < granted
        ):
            raise ConsentError("consent receipt revocation invalid")
        if expires <= granted:
            raise ConsentError("consent receipt expiry invalid")
        return ConsentReceipt(
            receipt_id=receipt_id,
            provider_id=_valid_provider(raw["provider_id"]),
            purpose=_valid_purpose(raw["purpose"]),
            data_scopes=_valid_scopes(scopes),
            granted_at_unix_ns=granted,
            expires_at_unix_ns=expires,
            revoked_at_unix_ns=revoked,
        )

    def _save_locked(self) -> None:
        state = {
            "schema_version": self.SCHEMA_VERSION,
            "profile_id": self.profile_id,
            "profile_generation": self.profile_generation,
            "receipts": [
                {
                    "receipt_id": r.receipt_id,
                    "provider_id": r.provider_id,
                    "purpose": r.purpose,
                    "data_scopes": list(r.data_scopes),
                    "granted_at_unix_ns": r.granted_at_unix_ns,
                    "expires_at_unix_ns": r.expires_at_unix_ns,
                    "revoked_at_unix_ns": r.revoked_at_unix_ns,
                }
                for r in self._receipts
            ],
        }
        data = json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        if len(data) > 64 * 1024:
            raise ConsentError("consent metadata exceeds size limit")
        fd, temp_name = tempfile.mkstemp(prefix=".consents-", suffix=".tmp", dir=self.root)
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
            raise ConsentError("consent metadata commit failed") from None

    # -- operations ------------------------------------------------------------

    def grant(
        self,
        provider_id: str,
        purpose: str,
        data_scopes,
        expires_in_seconds: int,
    ) -> dict[str, Any]:
        provider = _valid_provider(provider_id)
        purpose = _valid_purpose(purpose)
        scopes = _valid_scopes(data_scopes)
        if (
            isinstance(expires_in_seconds, bool)
            or not isinstance(expires_in_seconds, int)
            or not 1 <= expires_in_seconds <= MAX_TTL_SECONDS
        ):
            raise ConsentValidationError("expiry must be between 1 and 2592000 seconds")
        with self._lock:
            if len(self._receipts) >= MAX_RECEIPTS:
                raise ConsentValidationError("too many consent receipts; revoke an existing receipt first")
            now = self._wall_clock_ns()
            receipt = ConsentReceipt(
                receipt_id="consent-" + secrets.token_hex(16),
                provider_id=provider,
                purpose=purpose,
                data_scopes=scopes,
                granted_at_unix_ns=now,
                expires_at_unix_ns=now + expires_in_seconds * 1_000_000_000,
                revoked_at_unix_ns=None,
            )
            before = list(self._receipts)
            self._receipts.append(receipt)
            try:
                self._save_locked()
            except ConsentError:
                self._receipts = before
                raise
            return receipt.public_dict(now)

    def list_receipts(self) -> list[dict[str, Any]]:
        with self._lock:
            now = self._wall_clock_ns()
            return [r.public_dict(now) for r in reversed(self._receipts)]

    def revoke(self, receipt_id: str) -> dict[str, Any]:
        if not isinstance(receipt_id, str) or not _RECEIPT_ID.fullmatch(receipt_id):
            raise ConsentNotFoundError("unknown consent receipt")
        with self._lock:
            now = self._wall_clock_ns()
            for index, receipt in enumerate(self._receipts):
                if receipt.receipt_id != receipt_id:
                    continue
                if receipt.revoked_at_unix_ns is None:
                    revoked = ConsentReceipt(
                        receipt_id=receipt.receipt_id,
                        provider_id=receipt.provider_id,
                        purpose=receipt.purpose,
                        data_scopes=receipt.data_scopes,
                        granted_at_unix_ns=receipt.granted_at_unix_ns,
                        expires_at_unix_ns=receipt.expires_at_unix_ns,
                        revoked_at_unix_ns=now,
                    )
                    before = list(self._receipts)
                    self._receipts[index] = revoked
                    try:
                        self._save_locked()
                    except ConsentError:
                        self._receipts = before
                        raise
                    return revoked.public_dict(now)
                return receipt.public_dict(now)
            raise ConsentNotFoundError("unknown consent receipt")

    def authorize(
        self,
        provider_id: str,
        purpose: str,
        required_scopes=frozenset(),
        *,
        receipt_id: str | None = None,
    ) -> dict[str, Any]:
        provider = _valid_provider(provider_id)
        purpose = _valid_purpose(purpose)
        required = frozenset(_valid_scopes(required_scopes)) if required_scopes else frozenset()
        with self._lock:
            now = self._wall_clock_ns()
            if receipt_id is not None:
                if not isinstance(receipt_id, str) or not _RECEIPT_ID.fullmatch(receipt_id):
                    raise ConsentRequiredError("consent receipt is required")
                matched = [r for r in self._receipts if r.receipt_id == receipt_id]
                if not matched:
                    raise ConsentRequiredError("consent receipt is required")
                candidates = matched
                explicit = True
            else:
                candidates = [
                    r for r in reversed(self._receipts)
                    if r.provider_id == provider and r.purpose == purpose
                ]
                explicit = False
            saw_revoked = False
            saw_expired = False
            for receipt in candidates:
                status = receipt.status_at(now)
                if status == "revoked":
                    saw_revoked = True
                    continue
                if status == "expired":
                    saw_expired = True
                    continue
                if not required <= set(receipt.data_scopes):
                    continue
                return receipt.public_dict(now)
            if explicit and candidates:
                receipt = candidates[0]
                if receipt.provider_id != provider or receipt.purpose != purpose:
                    raise ConsentRequiredError("consent receipt does not cover this provider and purpose")
                if receipt.status_at(now) == "revoked":
                    raise ConsentRevokedError("consent has been revoked")
                if receipt.status_at(now) == "expired":
                    raise ConsentExpiredError("consent has expired")
                raise ConsentRequiredError("consent does not cover the required data scopes")
            if saw_revoked and not candidates:
                raise ConsentRevokedError("consent has been revoked")
            if saw_expired and not any(r.status_at(now) == "active" for r in candidates):
                # A matching but expired receipt is more informative than a
                # bare missing-consent error.
                if candidates and all(r.status_at(now) != "active" for r in candidates):
                    raise ConsentExpiredError("consent has expired")
            if saw_revoked:
                raise ConsentRevokedError("consent has been revoked")
            raise ConsentRequiredError("active consent is required for this provider and purpose")


__all__ = [
    "ALLOWED_SCOPES",
    "ConsentError",
    "ConsentExpiredError",
    "ConsentNotFoundError",
    "ConsentReceipt",
    "ConsentRequiredError",
    "ConsentRevokedError",
    "ConsentValidationError",
    "ProviderConsentOwner",
]
