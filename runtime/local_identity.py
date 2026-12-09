"""Local single-installation account, profile, pair, recovery and sessions.

This is a software-level local identity owner. It is not an OS login, hostile
same-UID process boundary, remote identity provider or HTTP authentication
middleware. HTTP authentication and recovery routes are owned by ui.server;
this module provides the local identity, recovery and session primitives.
"""
from __future__ import annotations

from dataclasses import dataclass
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import time
import unicodedata
from typing import Callable

STORE_SCHEMA_V1 = "mainspace.local-account/1"
STORE_SCHEMA = "mainspace.local-account/2"
RECOVERY_KDF_NAME = "scrypt"
RECOVERY_KDF_VERSION = 1
KDF_NAME = "scrypt"
KDF_VERSION = 1
_SCRYPT_N = 1 << 15
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_SCRYPT_MAXMEM = 64 * 1024 * 1024
_MAX_STORE_BYTES = 64 * 1024
_MAX_NAME_BYTES = 128
_MAX_PASSWORD_BYTES = 1024
_MAX_OPERATION_ID_BYTES = 128
_TOKEN_BYTES = 32
_DEFAULT_SESSION_TTL = 12 * 60 * 60
_FAILURE_LIMIT = 5
_FAILURE_COOLDOWN = 30.0
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class LocalIdentityError(RuntimeError):
    """Base error for local identity operations."""


class LocalIdentityStoreError(LocalIdentityError):
    pass


class LocalIdentityCommitUncertainError(LocalIdentityStoreError):
    """An account update may be published, but durability/read-back is uncertain."""


class LocalIdentityConflictError(LocalIdentityStoreError):
    """The account record changed after a recovery operation was prepared."""


class LocalIdentityAlreadyInitialized(LocalIdentityError):
    pass


class LocalIdentityNotInitialized(LocalIdentityError):
    pass


class LocalIdentityAuthenticationError(LocalIdentityError):
    """Generic credential failure; does not reveal account state."""


class LocalIdentityRateLimited(LocalIdentityAuthenticationError):
    pass


class LocalIdentityValidationError(LocalIdentityError, ValueError):
    pass


@dataclass(frozen=True, slots=True)
class LocalAccountRef:
    account_id: str
    generation: int


@dataclass(frozen=True, slots=True)
class UserProfileRef:
    profile_id: str
    generation: int


@dataclass(frozen=True, slots=True)
class PersonalAIRef:
    personal_ai_id: str
    generation: int


@dataclass(frozen=True, slots=True)
class PersonalPairRef:
    pair_id: str
    generation: int
    profile: UserProfileRef
    personal_ai: PersonalAIRef


@dataclass(frozen=True, slots=True)
class LocalAccountSnapshot:
    account: LocalAccountRef
    profile: UserProfileRef
    pair: PersonalPairRef
    display_name: str
    created_at_unix_ns: int


@dataclass(frozen=True, slots=True)
class AuthenticatedSession:
    session_id: str
    account: LocalAccountRef
    profile: UserProfileRef
    pair: PersonalPairRef
    issued_at_monotonic: float
    expires_at_monotonic: float


@dataclass(frozen=True, slots=True)
class LoginResult:
    token: str
    session: AuthenticatedSession


@dataclass(frozen=True, slots=True)
class RecoveryEnrollmentResult:
    snapshot: LocalAccountSnapshot
    recovery_code: str


@dataclass(frozen=True, slots=True)
class RecoveryResetPlan:
    owner_token: str
    expected_record: bytes
    replacement_record: bytes


def _valid_text(value: object, label: str, max_bytes: int) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise LocalIdentityValidationError(f"{label} must be a non-empty normalized string")
    if value != unicodedata.normalize("NFC", value):
        raise LocalIdentityValidationError(f"{label} must be NFC-normalized")
    try:
        raw = value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise LocalIdentityValidationError(f"{label} must be valid UTF-8") from exc
    if len(raw) > max_bytes or any(ord(ch) < 0x20 or ord(ch) == 0x7f for ch in value):
        raise LocalIdentityValidationError(f"{label} exceeds limits or contains control characters")
    return value


def _password_bytes(password: object) -> bytes:
    if not isinstance(password, str):
        raise LocalIdentityValidationError("password must be text")
    try:
        raw = password.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise LocalIdentityValidationError("password must be valid UTF-8") from exc
    if len(password) < 12 or len(raw) > _MAX_PASSWORD_BYTES:
        raise LocalIdentityValidationError("password does not meet length limits")
    return raw


def _scrypt(password: bytes, salt: bytes) -> bytes:
    try:
        return hashlib.scrypt(
            password, salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P,
            dklen=_SCRYPT_DKLEN, maxmem=_SCRYPT_MAXMEM,
        )
    except (ValueError, MemoryError) as exc:
        raise LocalIdentityStoreError("password KDF is unavailable within configured resource limits") from exc


class _AtomicAccountStore:
    """One bounded record; a single atomic replace commits first-run identity."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path).absolute()
        self.root = self.path.parent
        if not self.root.name:
            raise LocalIdentityStoreError("account store cannot be placed at filesystem root")
        self._lock = threading.RLock()
        self._ensure_root()

    def _ensure_root(self) -> None:
        path = self.root
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        current = os.open(path.anchor, flags)
        try:
            components = path.parts[1:]
            for index, component in enumerate(components):
                final = index == len(components) - 1
                try:
                    next_fd = os.open(component, flags, dir_fd=current)
                except FileNotFoundError:
                    try:
                        os.mkdir(component, 0o700, dir_fd=current)
                    except FileExistsError:
                        pass
                    next_fd = os.open(component, flags, dir_fd=current)
                except OSError as exc:
                    raise LocalIdentityStoreError("account store path contains a symlink or non-directory") from exc
                info = os.fstat(next_fd)
                if not stat.S_ISDIR(info.st_mode):
                    os.close(next_fd)
                    raise LocalIdentityStoreError("account store path component is not a directory")
                if final and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
                    os.close(next_fd)
                    raise LocalIdentityStoreError("account store directory must be private and owned by current user")
                os.close(current)
                current = next_fd
        finally:
            os.close(current)

    def _read(self) -> dict | None:
        flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        try:
            fd = os.open(self.path, flags)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise LocalIdentityStoreError("cannot safely open local account record") from exc
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077 or info.st_size > _MAX_STORE_BYTES):
                raise LocalIdentityStoreError("local account record type, owner, mode or size is invalid")
            chunks, total = [], 0
            while True:
                block = os.read(fd, min(16384, _MAX_STORE_BYTES + 1 - total))
                if not block:
                    break
                total += len(block)
                if total > _MAX_STORE_BYTES:
                    raise LocalIdentityStoreError("local account record exceeds size limit")
                chunks.append(block)
        finally:
            os.close(fd)
        try:
            value = json.loads(b"".join(chunks).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
            raise LocalIdentityStoreError("local account record is corrupt") from exc
        self._validate_record(value)
        return value

    @staticmethod
    def _validate_record(record: object) -> None:
        v1_fields = {
            "schema", "operation_id", "account_id", "account_generation",
            "profile_id", "profile_generation", "personal_ai_id", "personal_ai_generation",
            "pair_id", "pair_generation", "display_name", "created_at_unix_ns",
            "password_kdf", "password_kdf_version", "password_salt", "password_hash",
        }
        v2_fields = v1_fields | {
            "record_revision", "recovery_generation", "recovery_kdf",
            "recovery_kdf_version", "recovery_salt", "recovery_verifier",
        }
        if not isinstance(record, dict):
            raise LocalIdentityStoreError("local account record schema fields are invalid")
        schema = record.get("schema")
        expected_fields = v1_fields if schema == STORE_SCHEMA_V1 else v2_fields if schema == STORE_SCHEMA else None
        if expected_fields is None or set(record) != expected_fields:
            raise LocalIdentityStoreError("local account record schema fields are invalid")
        if record["password_kdf"] != KDF_NAME or record["password_kdf_version"] != KDF_VERSION:
            raise LocalIdentityStoreError("local account KDF version is unsupported")
        for key in ("operation_id", "account_id", "profile_id", "personal_ai_id", "pair_id"):
            _valid_text(record[key], key, _MAX_OPERATION_ID_BYTES)
        _valid_text(record["display_name"], "display_name", _MAX_NAME_BYTES)
        for key in ("account_generation", "profile_generation", "personal_ai_generation",
                    "pair_generation", "created_at_unix_ns"):
            value = record[key]
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise LocalIdentityStoreError(f"{key} must be a positive integer")
        try:
            salt = bytes.fromhex(record["password_salt"])
            digest = bytes.fromhex(record["password_hash"])
        except (TypeError, ValueError) as exc:
            raise LocalIdentityStoreError("password verifier encoding is invalid") from exc
        if len(salt) != 16 or len(digest) != _SCRYPT_DKLEN or not _HEX64.fullmatch(record["password_hash"]):
            raise LocalIdentityStoreError("password verifier length is invalid")
        if schema == STORE_SCHEMA:
            for key in ("record_revision", "recovery_generation"):
                value = record[key]
                if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                    raise LocalIdentityStoreError(f"{key} must be a positive integer")
            enabled = record["recovery_kdf"] is not None
            if enabled:
                if (record["recovery_kdf"] != RECOVERY_KDF_NAME
                        or record["recovery_kdf_version"] != RECOVERY_KDF_VERSION):
                    raise LocalIdentityStoreError("recovery KDF version is unsupported")
                try:
                    recovery_salt = bytes.fromhex(record["recovery_salt"])
                    recovery_digest = bytes.fromhex(record["recovery_verifier"])
                except (TypeError, ValueError) as exc:
                    raise LocalIdentityStoreError("recovery verifier encoding is invalid") from exc
                if (len(recovery_salt) != 16 or len(recovery_digest) != _SCRYPT_DKLEN
                        or not _HEX64.fullmatch(record["recovery_verifier"])):
                    raise LocalIdentityStoreError("recovery verifier length is invalid")
            elif any(record[key] is not None for key in (
                "recovery_kdf_version", "recovery_salt", "recovery_verifier"
            )):
                raise LocalIdentityStoreError("disabled recovery state must not contain verifier material")

    def load(self) -> dict | None:
        with self._lock:
            return self._read()

    def publish_first(self, record: dict) -> None:
        self._validate_record(record)
        data = json.dumps(record, ensure_ascii=True, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("ascii")
        if len(data) > _MAX_STORE_BYTES:
            raise LocalIdentityStoreError("serialized account record exceeds size limit")
        with self._lock:
            if self._read() is not None:
                raise LocalIdentityAlreadyInitialized("local account already exists")
            temp = self.root / (".local-account-" + secrets.token_hex(16) + ".tmp")
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
            fd = os.open(temp, flags, 0o600)
            try:
                view = memoryview(data)
                offset = 0
                while offset < len(view):
                    count = os.write(fd, view[offset:])
                    if count <= 0:
                        raise LocalIdentityStoreError("short local account write")
                    offset += count
                os.fsync(fd)
            finally:
                os.close(fd)
            try:
                os.link(temp, self.path, follow_symlinks=False)
                directory_fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except FileExistsError as exc:
                raise LocalIdentityAlreadyInitialized("local account already exists") from exc
            except OSError as exc:
                raise LocalIdentityStoreError("local account publication failed") from exc
            finally:
                try:
                    os.unlink(temp)
                except FileNotFoundError:
                    pass
            if self._read() != record:
                raise LocalIdentityStoreError("local account publication read-back mismatch")

    def replace(self, expected_record: dict, replacement_record: dict) -> None:
        self._validate_record(expected_record)
        self._validate_record(replacement_record)
        data = json.dumps(replacement_record, ensure_ascii=True, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("ascii")
        if len(data) > _MAX_STORE_BYTES:
            raise LocalIdentityStoreError("serialized account record exceeds size limit")
        with self._lock:
            current = self._read()
            if current != expected_record:
                raise LocalIdentityConflictError("local account revision changed")
            temp = self.root / (".local-account-update-" + secrets.token_hex(16) + ".tmp")
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
            fd = None
            published = False
            try:
                fd = os.open(temp, flags, 0o600)
                view = memoryview(data)
                offset = 0
                while offset < len(view):
                    count = os.write(fd, view[offset:])
                    if count <= 0:
                        raise LocalIdentityStoreError("short local account update write")
                    offset += count
                os.fsync(fd)
                os.close(fd)
                fd = None
                os.replace(temp, self.path)
                published = True
                directory_fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
                if self._read() != replacement_record:
                    raise LocalIdentityCommitUncertainError("local account update read-back mismatch")
            except LocalIdentityError:
                if published:
                    try:
                        if self._read() == replacement_record:
                            raise LocalIdentityCommitUncertainError("local account update durability is uncertain")
                    except LocalIdentityStoreError:
                        raise
                    except Exception:
                        raise LocalIdentityCommitUncertainError("local account update outcome is uncertain") from None
                raise
            except Exception:
                if published:
                    try:
                        if self._read() == replacement_record:
                            raise LocalIdentityCommitUncertainError("local account update durability is uncertain") from None
                    except LocalIdentityCommitUncertainError:
                        raise
                    except Exception:
                        raise LocalIdentityCommitUncertainError("local account update outcome is uncertain") from None
                raise LocalIdentityStoreError("local account update publication failed") from None
            finally:
                if fd is not None:
                    os.close(fd)
                try:
                    os.unlink(temp)
                except FileNotFoundError:
                    pass
                except OSError:
                    pass


class LocalAccountOwner:
    def __init__(self, store_path: Path | str, *, wall_clock_ns: Callable[[], int] = time.time_ns) -> None:
        self._store = _AtomicAccountStore(store_path)
        self._wall_clock_ns = wall_clock_ns
        self._lock = threading.RLock()
        self._failure_count = 0
        self._blocked_until = 0.0
        self._recovery_failure_count = 0
        self._recovery_blocked_until = 0.0
        self._monotonic = time.monotonic
        self._recovery_owner_token = secrets.token_urlsafe(24)

    def initialized(self) -> bool:
        return self._store.load() is not None

    def register(self, display_name: str, password: str, *, operation_id: str) -> LocalAccountSnapshot:
        display_name = _valid_text(display_name, "display_name", _MAX_NAME_BYTES)
        operation_id = _valid_text(operation_id, "operation_id", _MAX_OPERATION_ID_BYTES)
        password_raw = _password_bytes(password)
        with self._lock:
            existing = self._store.load()
            if existing is not None:
                if (existing["operation_id"] == operation_id
                        and existing["display_name"] == display_name
                        and self._verify(existing, password_raw)):
                    return self._snapshot(existing)
                raise LocalIdentityAlreadyInitialized("local account already exists")
            salt = secrets.token_bytes(16)
            verifier = _scrypt(password_raw, salt)
            record = {
                "schema": STORE_SCHEMA, "operation_id": operation_id,
                "account_id": "acct_" + secrets.token_urlsafe(18), "account_generation": 1,
                "profile_id": "profile_" + secrets.token_urlsafe(18), "profile_generation": 1,
                "personal_ai_id": "pai_" + secrets.token_urlsafe(18), "personal_ai_generation": 1,
                "pair_id": "pair_" + secrets.token_urlsafe(18), "pair_generation": 1,
                "display_name": display_name, "created_at_unix_ns": self._wall_clock_ns(),
                "password_kdf": KDF_NAME, "password_kdf_version": KDF_VERSION,
                "password_salt": salt.hex(), "password_hash": verifier.hex(),
                "record_revision": 1, "recovery_generation": 1,
                "recovery_kdf": None, "recovery_kdf_version": None,
                "recovery_salt": None, "recovery_verifier": None,
            }
            self._store.publish_first(record)
            return self._snapshot(record)

    def verify_password(self, password: str) -> LocalAccountSnapshot:
        raw = _password_bytes(password)
        now = self._monotonic()
        with self._lock:
            if now < self._blocked_until:
                raise LocalIdentityRateLimited("authentication temporarily unavailable")
            record = self._store.load()
            if record is None:
                raise LocalIdentityNotInitialized("local account is not initialized")
            if not self._verify(record, raw):
                self._failure_count += 1
                if self._failure_count >= _FAILURE_LIMIT:
                    self._blocked_until = now + _FAILURE_COOLDOWN
                    self._failure_count = 0
                raise LocalIdentityAuthenticationError("credentials could not be verified")
            self._failure_count = 0
            self._blocked_until = 0.0
            return self._snapshot(record)

    def recovery_status(self) -> dict:
        with self._lock:
            record = self._store.load()
            if record is None:
                return {"enabled": False, "generation": 0}
            if record["schema"] == STORE_SCHEMA_V1:
                return {"enabled": False, "generation": 0}
            return {
                "enabled": record["recovery_kdf"] is not None,
                "generation": record["recovery_generation"],
            }

    @staticmethod
    def _new_recovery_code() -> tuple[str, str]:
        payload = base64.b32encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")
        grouped = "-".join(payload[index:index + 4] for index in range(0, len(payload), 4))
        return "MSR1-" + grouped, payload

    @staticmethod
    def _recovery_payload(value: object) -> str:
        if not isinstance(value, str) or len(value) > 128:
            raise LocalIdentityAuthenticationError("recovery authentication failed")
        normalized = "".join(value.strip().upper().split())
        if not normalized.startswith("MSR1-"):
            raise LocalIdentityAuthenticationError("recovery authentication failed")
        payload = normalized[5:].replace("-", "")
        if not re.fullmatch(r"[A-Z2-7]{52}", payload):
            raise LocalIdentityAuthenticationError("recovery authentication failed")
        return payload

    def enroll_recovery(self, current_password: str) -> RecoveryEnrollmentResult:
        _password_bytes(current_password)
        with self._lock:
            self.verify_password(current_password)
            record = self._store.load()
            if record is None:
                raise LocalIdentityAuthenticationError("credentials could not be verified")
            code, payload = self._new_recovery_code()
            salt = secrets.token_bytes(16)
            verifier = _scrypt(payload.encode("ascii"), salt)
            replacement = dict(record)
            replacement["schema"] = STORE_SCHEMA
            replacement["record_revision"] = record.get("record_revision", 1) + 1
            replacement["recovery_generation"] = record.get("recovery_generation", 1) + 1
            replacement["recovery_kdf"] = RECOVERY_KDF_NAME
            replacement["recovery_kdf_version"] = RECOVERY_KDF_VERSION
            replacement["recovery_salt"] = salt.hex()
            replacement["recovery_verifier"] = verifier.hex()
            self._store.replace(record, replacement)
            return RecoveryEnrollmentResult(self._snapshot(replacement), code)

    def _record_recovery_failure(self, now: float) -> None:
        self._recovery_failure_count += 1
        if self._recovery_failure_count >= _FAILURE_LIMIT:
            self._recovery_blocked_until = now + _FAILURE_COOLDOWN
            self._recovery_failure_count = 0

    def prepare_recovery_reset(self, recovery_code: str, new_password: str) -> RecoveryResetPlan:
        now = self._monotonic()
        with self._lock:
            if now < self._recovery_blocked_until:
                raise LocalIdentityRateLimited("recovery temporarily unavailable")
            try:
                password_raw = _password_bytes(new_password)
            except LocalIdentityValidationError:
                self._record_recovery_failure(now)
                raise
            try:
                payload = self._recovery_payload(recovery_code)
            except LocalIdentityAuthenticationError:
                self._record_recovery_failure(now)
                raise
            record = self._store.load()
            if (record is None or record.get("schema") != STORE_SCHEMA
                    or record.get("recovery_kdf") is None):
                self._record_recovery_failure(now)
                raise LocalIdentityAuthenticationError("recovery authentication failed")
            actual = _scrypt(payload.encode("ascii"), bytes.fromhex(record["recovery_salt"]))
            expected = bytes.fromhex(record["recovery_verifier"])
            if not hmac.compare_digest(actual, expected):
                self._record_recovery_failure(now)
                raise LocalIdentityAuthenticationError("recovery authentication failed")
            self._recovery_failure_count = 0
            self._recovery_blocked_until = 0.0
            password_salt = secrets.token_bytes(16)
            password_verifier = _scrypt(password_raw, password_salt)
            replacement = dict(record)
            replacement["account_generation"] += 1
            replacement["record_revision"] += 1
            replacement["recovery_generation"] += 1
            replacement["password_salt"] = password_salt.hex()
            replacement["password_hash"] = password_verifier.hex()
            replacement["recovery_kdf"] = None
            replacement["recovery_kdf_version"] = None
            replacement["recovery_salt"] = None
            replacement["recovery_verifier"] = None
            expected_bytes = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
            replacement_bytes = json.dumps(replacement, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
            return RecoveryResetPlan(self._recovery_owner_token, expected_bytes, replacement_bytes)

    def commit_recovery_reset(self, plan: RecoveryResetPlan) -> LocalAccountSnapshot:
        if not isinstance(plan, RecoveryResetPlan) or not secrets.compare_digest(
            plan.owner_token, self._recovery_owner_token
        ):
            raise LocalIdentityConflictError("recovery reset plan is invalid")
        try:
            expected = json.loads(plan.expected_record.decode("ascii"))
            replacement = json.loads(plan.replacement_record.decode("ascii"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise LocalIdentityConflictError("recovery reset plan is invalid") from None
        with self._lock:
            self._store.replace(expected, replacement)
            return self._snapshot(replacement)

    @staticmethod
    def _verify(record: dict, password: bytes) -> bool:
        expected = bytes.fromhex(record["password_hash"])
        actual = _scrypt(password, bytes.fromhex(record["password_salt"]))
        return hmac.compare_digest(actual, expected)

    @staticmethod
    def _snapshot(record: dict) -> LocalAccountSnapshot:
        profile = UserProfileRef(record["profile_id"], record["profile_generation"])
        personal_ai = PersonalAIRef(record["personal_ai_id"], record["personal_ai_generation"])
        pair = PersonalPairRef(record["pair_id"], record["pair_generation"], profile, personal_ai)
        return LocalAccountSnapshot(
            LocalAccountRef(record["account_id"], record["account_generation"]),
            profile, pair, record["display_name"], record["created_at_unix_ns"],
        )


class UserProfileOwner:
    def __init__(self, account_owner: LocalAccountOwner) -> None:
        self._account_owner = account_owner

    def resolve_authenticated(self, token: str, sessions: "AuthSessionOwner") -> LocalAccountSnapshot:
        if not isinstance(sessions, AuthSessionOwner):
            raise LocalIdentityAuthenticationError("authenticated session authority is required")
        session = sessions.authenticate(token)
        current = self._account_owner._store.load()
        if current is None:
            raise LocalIdentityNotInitialized("local account is not initialized")
        snapshot = self._account_owner._snapshot(current)
        if (snapshot.account != session.account or snapshot.profile != session.profile
                or snapshot.pair != session.pair):
            raise LocalIdentityAuthenticationError("session profile generation is stale")
        return snapshot


class AuthSessionOwner:
    def __init__(self, account_owner: LocalAccountOwner, *, session_ttl_seconds: int = _DEFAULT_SESSION_TTL,
                 monotonic: Callable[[], float] = time.monotonic) -> None:
        if isinstance(session_ttl_seconds, bool) or not isinstance(session_ttl_seconds, int) or not 60 <= session_ttl_seconds <= 7 * 24 * 60 * 60:
            raise ValueError("session_ttl_seconds must be between 60 seconds and 7 days")
        self._accounts = account_owner
        self._ttl = session_ttl_seconds
        self._monotonic = monotonic
        self._lock = threading.RLock()
        self._sessions: dict[str, AuthenticatedSession] = {}
        self._max_sessions = 8

    def login(self, password: str) -> LoginResult:
        snapshot = self._accounts.verify_password(password)
        now = self._monotonic()
        token = secrets.token_urlsafe(_TOKEN_BYTES)
        session_id = hashlib.sha256(token.encode("ascii")).hexdigest()
        session = AuthenticatedSession(session_id, snapshot.account, snapshot.profile, snapshot.pair, now, now + self._ttl)
        with self._lock:
            expired = [key for key, value in self._sessions.items() if now >= value.expires_at_monotonic]
            for key in expired:
                del self._sessions[key]
            if len(self._sessions) >= self._max_sessions:
                raise LocalIdentityRateLimited("too many active local sessions")
            self._sessions[session_id] = session
        return LoginResult(token, session)

    def authenticate(self, token: str) -> AuthenticatedSession:
        verifier = self._token_verifier(token)
        now = self._monotonic()
        with self._lock:
            session = self._sessions.get(verifier)
            if session is None or now >= session.expires_at_monotonic:
                self._sessions.pop(verifier, None)
                raise LocalIdentityAuthenticationError("authenticated session is invalid or expired")
            return session

    def logout(self, token: str) -> bool:
        verifier = self._token_verifier(token)
        with self._lock:
            return self._sessions.pop(verifier, None) is not None

    def lock(self) -> int:
        with self._lock:
            count = len(self._sessions)
            self._sessions.clear()
            return count

    def revoke_all(self) -> int:
        return self.lock()

    @staticmethod
    def _token_verifier(token: str) -> str:
        if not isinstance(token, str) or not token or len(token) > 256:
            raise LocalIdentityAuthenticationError("authenticated session is required")
        try:
            return hashlib.sha256(token.encode("ascii")).hexdigest()
        except UnicodeEncodeError as exc:
            raise LocalIdentityAuthenticationError("authenticated session is required") from exc

    def active_count(self) -> int:
        now = self._monotonic()
        with self._lock:
            expired = [key for key, value in self._sessions.items() if now >= value.expires_at_monotonic]
            for key in expired:
                del self._sessions[key]
            return len(self._sessions)


__all__ = [
    "AuthSessionOwner", "AuthenticatedSession", "LocalAccountOwner", "LocalAccountRef",
    "LocalAccountSnapshot", "LocalIdentityAlreadyInitialized", "LocalIdentityAuthenticationError",
    "LocalIdentityCommitUncertainError", "LocalIdentityConflictError",
    "LocalIdentityError", "LocalIdentityNotInitialized", "LocalIdentityRateLimited",
    "LocalIdentityStoreError", "LocalIdentityValidationError", "LoginResult",
    "PersonalAIRef", "PersonalPairRef", "RecoveryEnrollmentResult", "RecoveryResetPlan",
    "UserProfileOwner", "UserProfileRef",
]
