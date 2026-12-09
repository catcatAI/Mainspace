#!/usr/bin/env python3
"""Local Mainspace Demo UI: single-threaded, loopback-only, standard library."""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import hashlib
import os
import secrets
import signal
import stat
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows has no fcntl
    fcntl = None
try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX has no msvcrt
    msvcrt = None
from pathlib import Path
from urllib.parse import urlsplit

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from runtime.demo_contracts import DemoWorkspacePath
from runtime.demo_host import DemoHostError, DemoHostNotReadyError, DemoHostStartupError, MainspaceDemoHost
from runtime.demo_bundled_apps_v2 import BUILTIN_DEMO_APPS
from runtime.demo_checkpoint import DemoCheckpointManager
from runtime.legacy_workspace_import import (
    LegacyImportCollisionError, LegacyImportCommitUncertainError, LegacyImportError,
    LegacyImportLimitError, LegacyImportNotAvailableError, LegacyImportPreviewStaleError,
    LegacyImportUnsupportedError, LegacyWorkspaceImportOwner,
)
from runtime.provider_consent import (
    ConsentError, ConsentExpiredError, ConsentNotFoundError, ConsentRequiredError,
    ConsentRevokedError, ConsentValidationError, ProviderConsentOwner,
)
from runtime.provider_connections import ProviderConnectionError, ProviderConnectionOwner
from runtime.ui_resource_package import UiPackageError, resolve_ui_package
from runtime.live_provider_transport import LiveProviderTransport
from runtime.provider_invocation import (
    CredentialUnavailableError, ProviderCancelledError,
    ProviderInvocationError, ProviderInvocationOwner, ProviderInvocationValidationError,
    ProviderTimeoutError, ProviderUnavailableError,
)
from runtime.secret_store import SecretStoreError, SecretStoreUnavailable
from runtime.secret_store import SecretStore
from runtime.local_identity import (
    AuthSessionOwner, LocalAccountOwner, LocalIdentityAlreadyInitialized,
    LocalIdentityAuthenticationError, LocalIdentityCommitUncertainError,
    LocalIdentityConflictError, LocalIdentityNotInitialized, LocalIdentityRateLimited,
    LocalIdentityStoreError, LocalIdentityValidationError, UserProfileOwner,
)
from runtime.demo_workspace import (
    DemoWorkspaceCommitUncertainError,
    DemoWorkspaceError,
    DemoWorkspaceExistsError,
    DemoWorkspaceLimitError,
    DemoWorkspaceNotFoundError,
    DemoWorkspacePathError,
    DemoWorkspaceUnsupportedEntryError,
)

STATIC_DIR = Path(__file__).resolve().parent
MAX_REQUEST_BODY_BYTES = 2 * 1024 * 1024
MAX_RESPONSE_BODY_BYTES = 2 * 1024 * 1024
SESSION_TTL_SECONDS = 8 * 60 * 60
INSTANCE_LOCK_FILENAME = ".mainspace-instance.lock"


class DemoInstanceLockError(RuntimeError):
    """Exclusive Demo instance ownership cannot be established or proven."""


_INSTANCE_LOCK_REGISTRY: set[str] = set()
_INSTANCE_LOCK_REGISTRY_LOCK = threading.Lock()


def _canonical_state_root(value: Path | str) -> Path:
    """Resolve existing parent aliases without requiring the leaf to exist."""
    try:
        return Path(value).resolve(strict=False)
    except (OSError, RuntimeError, ValueError) as exc:
        raise DemoInstanceLockError("state root cannot be canonicalized") from exc


class _DemoInstanceLock:
    """One exclusive Demo owner per canonical state root (local filesystem only).

    The lock file is a permanent inode on purpose: it is never unlinked, so two
    processes cannot end up locking different inodes. The OS releases the
    advisory lock when the holding process exits or crashes; there is no PID
    or stale-file heuristic.
    """

    def __init__(self, canonical_root: Path):
        self.root = canonical_root
        self.registry_key = os.path.normcase(str(canonical_root))
        self.path = canonical_root / INSTANCE_LOCK_FILENAME
        self._fd: int | None = None
        self.acquired = False
        self._registry_claimed = False

    def _release_registry_claim(self) -> None:
        with _INSTANCE_LOCK_REGISTRY_LOCK:
            _INSTANCE_LOCK_REGISTRY.discard(self.registry_key)
        self._registry_claimed = False

    def _close_descriptor(self) -> None:
        if self._fd is not None:
            fd, self._fd = self._fd, None
            os.close(fd)

    def acquire(self) -> "_DemoInstanceLock":
        if fcntl is None and msvcrt is None:
            raise DemoInstanceLockError("no supported OS file-lock API is available")
        with _INSTANCE_LOCK_REGISTRY_LOCK:
            if self.registry_key in _INSTANCE_LOCK_REGISTRY:
                raise DemoInstanceLockError(
                    "another Demo server already owns this state root in this process"
                )
            _INSTANCE_LOCK_REGISTRY.add(self.registry_key)
            self._registry_claimed = True
        try:
            self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
            if not self.root.is_dir() or self.root.is_symlink():
                raise DemoInstanceLockError("state root is not a directory")
            flags = (
                os.O_RDWR | os.O_CREAT
                | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
            )
            fd = os.open(self.path, flags, 0o600)
            self._fd = fd
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise DemoInstanceLockError("instance lock path is not a regular file")
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            elif msvcrt is not None:
                if info.st_size < 1:
                    if os.write(fd, b"\x00") != 1:
                        raise DemoInstanceLockError("instance lock byte could not be created")
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except DemoInstanceLockError:
            # Acquisition failed: the descriptor and registry claim are ours
            # alone, so closing/unclaiming here cannot release anyone else.
            try:
                self._close_descriptor()
            except OSError:
                pass
            self._release_registry_claim()
            raise
        except OSError as exc:
            try:
                self._close_descriptor()
            except OSError:
                pass
            self._release_registry_claim()
            raise DemoInstanceLockError(
                "exclusive Demo instance lock could not be acquired"
            ) from exc
        except BaseException:
            try:
                self._close_descriptor()
            except OSError:
                pass
            self._release_registry_claim()
            raise
        self.acquired = True
        return self

    def release(self) -> bool:
        """Release only when unlock and descriptor close are both proven."""
        if self._fd is None:
            released = not self.acquired and not self._registry_claimed
            if released:
                return True
            return False
        fd = self._fd
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            elif msvcrt is not None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            return False
        try:
            os.close(fd)
        except OSError:
            return False
        self._fd = None
        self.acquired = False
        self._release_registry_claim()
        return True


def _close_active_demo_host(server) -> bool:
    """Checkpoint and close the published Host; never infer success from absence."""
    host = server.demo_host
    if host is None:
        # A prior startup/teardown failure may leave no published Host
        # reference while cleanup is still known to be incomplete. Never
        # treat that state as a successful close (notably during public
        # recovery reset and instance-lock release).
        return not server.host_cleanup_failed
    manager = server.checkpoint_manager
    if manager is not None:
        try:
            result = manager.save_now("session-lock")
        except Exception:
            server.host_cleanup_failed = True
            return False
        if result.get("last_error"):
            server.host_cleanup_failed = True
            return False
    try:
        shutdown = host.close()
    except Exception:
        server.host_cleanup_failed = True
        return False
    if not shutdown.clean:
        server.host_cleanup_failed = True
        return False
    server.demo_host = None
    server.checkpoint_manager = None
    server.host_cleanup_failed = False
    return True


class DemoHTTPServer(HTTPServer):
    """Single-threaded, locked-by-default server with lazy profile Host activation."""

    allow_reuse_address = True

    def __init__(self, server_address, handler_class, *, host: MainspaceDemoHost | None = None,
                 state_root: Path | str | None = None, host_factory=None, secret_store_factory=None,
                 provider_transport=None, ui_package_dir=None):
        if server_address[0] != "127.0.0.1":
            raise ValueError("the first Demo HTTP adapter may bind only to 127.0.0.1")
        if host is not None and host_factory is not None:
            raise ValueError("provide host or host_factory, not both")
        if state_root is None:
            if host is not None:
                state_root = host.paths.root
            else:
                raise ValueError("state_root is required for lazy Demo host activation")
        # Shutdown/lock state must exist before HTTPServer.__init__ can fail
        # and invoke the overridden server_close() during its own rollback.
        self._instance_lock: _DemoInstanceLock | None = None
        self._shutdown_started = False
        self._listener_closed = False
        self._host_cleanup_complete = False
        self._sessions_revoked = False
        self._shutdown_complete = False
        self._shutdown_failed = False
        self._ui_package = None
        self.ui_package_status = "traditional:unresolved"
        canonical_root = _canonical_state_root(state_root)
        instance_lock = _DemoInstanceLock(canonical_root)
        try:
            # Ownership precedes any account/session/profile owner or bind:
            # canonicalize -> registry + OS lock -> owners -> listener bind.
            instance_lock.acquire()
            self._instance_lock = instance_lock
            if ui_package_dir is not None:
                try:
                    self._ui_package = resolve_ui_package(ui_package_dir)
                    self.ui_package_status = f"packaged:{self._ui_package.ref} profile:{self._ui_package.profile_id}"
                except UiPackageError as exc:
                    self._ui_package = None
                    self.ui_package_status = f"traditional:{type(exc).__name__}"
            self.state_root = canonical_root
            self._host_factory = host_factory or ((lambda _snapshot: host) if host is not None else None)
            if self._host_factory is None:
                self._host_factory = lambda snapshot: MainspaceDemoHost(
                    self.state_root, bundled_apps=BUILTIN_DEMO_APPS,
                    profile_id=snapshot.profile.profile_id,
                    profile_generation=snapshot.profile.generation,
                )
            self.demo_host = None
            self.checkpoint_manager = None
            self.account_owner = LocalAccountOwner(self.state_root / "identity" / "account.json")
            self.session_ttl_seconds = SESSION_TTL_SECONDS
            self.auth_sessions = AuthSessionOwner(
                self.account_owner, session_ttl_seconds=self.session_ttl_seconds,
            )
            self.profile_owner = UserProfileOwner(self.account_owner)
            self._active_session_id = None
            self._csrf_by_session = {}
            self.host_cleanup_failed = False
            self._session_cookie_name = "mainspace_session"
            self._bootstrap_csrf_token = secrets.token_urlsafe(32)
            self._secret_store_factory = secret_store_factory or SecretStore
            self._provider_transport = provider_transport
            self._provider_owner = None
            self._provider_owner_identity = None
            self._legacy_import_owner = None
            self._legacy_import_identity = None
            self._provider_invoker = None
            self._provider_invoker_identity = None
            self.shutdown_requested = False
            super().__init__(server_address, handler_class)
        except BaseException:
            self._rollback_constructor(instance_lock)
            raise
        self.timeout = 0.25

    # -- Installation-instance ownership and shutdown ---------------------

    @property
    def lock_acquired(self) -> bool:
        lock = getattr(self, "_instance_lock", None)
        return bool(lock is not None and lock.acquired)

    @property
    def listener_closed(self) -> bool:
        return bool(getattr(self, "_listener_closed", False))

    @property
    def host_cleanup_complete(self) -> bool:
        return bool(getattr(self, "_host_cleanup_complete", False))

    @property
    def sessions_revoked(self) -> bool:
        return bool(getattr(self, "_sessions_revoked", False))

    @property
    def shutdown_complete(self) -> bool:
        return bool(getattr(self, "_shutdown_complete", False))

    @property
    def shutdown_failed(self) -> bool:
        return bool(getattr(self, "_shutdown_failed", False))

    def server_close(self) -> None:
        """Close only the listener; never release installation ownership."""
        if getattr(self, "_listener_closed", False):
            return
        if getattr(self, "socket", None) is None:
            self._listener_closed = True
            return
        try:
            super().server_close()
        except Exception:
            self._shutdown_failed = True
            raise
        self._listener_closed = True

    def _rollback_constructor(self, instance_lock: _DemoInstanceLock) -> bool:
        listener_closed = getattr(self, "_listener_closed", False)
        if not listener_closed:
            try:
                self.server_close()
            except Exception:
                listener_closed = False
            else:
                listener_closed = getattr(self, "_listener_closed", False)
        if not listener_closed:
            self._shutdown_failed = True
            return False
        if instance_lock.acquired and not instance_lock.release():
            self._shutdown_failed = True
            return False
        return True

    def shutdown_and_release_instance_lock(self) -> bool:
        """The only normal path allowed to release the instance lock.

        Order: stop admissions -> close listener -> checkpoint/close Host
        (or never-activated Host, honoring the cleanup-failure latch) ->
        revoke sessions and clear session-bound state -> release registry
        and OS lock. Any failure retains ownership until process exit and
        is latched in ``shutdown_failed``; repeated clean calls are no-ops.
        """
        if getattr(self, "_shutdown_complete", False):
            return True
        self._shutdown_started = True
        self.shutdown_requested = True
        if not self._listener_closed:
            try:
                self.server_close()
            except Exception:
                self._shutdown_failed = True
        listener_ok = self._listener_closed
        if self._host_cleanup_complete:
            host_ok = True
        elif self.demo_host is None and not self.host_cleanup_failed:
            host_ok = True
            self._host_cleanup_complete = True
        else:
            host_ok = _close_active_demo_host(self)
            if host_ok:
                self._host_cleanup_complete = True
            else:
                self._shutdown_failed = True
        if self._sessions_revoked:
            sessions_ok = True
        else:
            try:
                self.auth_sessions.revoke_all()
                sessions_ok = True
                self._sessions_revoked = True
            except Exception:
                sessions_ok = False
                self._shutdown_failed = True
            finally:
                self._csrf_by_session.clear()
                self._active_session_id = None
                self._provider_owner = None
                self._provider_owner_identity = None
                self._legacy_import_owner = None
                self._legacy_import_identity = None
                self._provider_invoker = None
                self._provider_invoker_identity = None
        if not (listener_ok and host_ok and sessions_ok):
            self._shutdown_failed = True
            return False
        lock = getattr(self, "_instance_lock", None)
        if lock is not None and lock.acquired and not lock.release():
            self._shutdown_failed = True
            return False
        self._shutdown_complete = True
        self._shutdown_failed = False
        return True

    @property
    def expected_host(self) -> str:
        return f"127.0.0.1:{self.server_address[1]}"

    @property
    def expected_origin(self) -> str:
        return f"http://{self.expected_host}"


class Handler(BaseHTTPRequestHandler):
    server: DemoHTTPServer
    protocol_version = "HTTP/1.0"
    server_version = "MainspaceDemo"
    sys_version = ""

    def log_message(self, fmt, *args):
        sys.stderr.write("MainspaceDemo %s - %s\n" % (self.address_string(), fmt % args))

    def send_error(self, code, message=None, explain=None):
        self._send_json(code, {
            "ok": False,
            "error": "http_error",
            "status": int(code),
        })

    def handle_expect_100(self):
        self._send_json(417, {"ok": False, "error": "expect_continue_not_supported"})
        return False

    def _send_bytes(self, status: int, content_type: str, data: bytes, *, csp_nonce: str | None = None, extra_headers=None):
        if len(data) > MAX_RESPONSE_BODY_BYTES:
            status = 500
            content_type = "application/json; charset=utf-8"
            data = b'{"ok":false,"error":"response_limit_exceeded"}'
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        if csp_nonce:
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; "
                f"script-src 'nonce-{csp_nonce}'; "
                f"style-src 'nonce-{csp_nonce}'; "
                "connect-src 'self'; img-src 'self' data:; "
                "base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            )
        else:
            self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        for name, value in (extra_headers or []):
            self.send_header(name, value)
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass
        self.close_connection = True

    def _send_json(self, status: int, payload: object, *, extra_headers=None):
        try:
            data = json.dumps(
                payload, ensure_ascii=True, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
        except (TypeError, ValueError, UnicodeEncodeError):
            status = 500
            data = b'{"ok":false,"error":"response_encoding_failed"}'
        self._send_bytes(status, "application/json; charset=utf-8", data, extra_headers=extra_headers)

    def _validate_host(self) -> bool:
        return self.headers.get("Host", "") == self.server.expected_host

    def _validate_origin(self) -> bool:
        return self.headers.get("Origin", "") == self.server.expected_origin

    def _validate_bootstrap_csrf(self) -> bool:
        return self._validate_origin() and secrets.compare_digest(
            self.headers.get("X-Mainspace-Bootstrap-CSRF", ""),
            self.server._bootstrap_csrf_token,
        )

    def _cookie_token(self):
        raw = self.headers.get("Cookie", "")
        for part in raw.split(";"):
            name, sep, value = part.strip().partition("=")
            if sep and name == self.server._session_cookie_name:
                return value
        return None

    def _activate_host(self, snapshot):
        if getattr(self.server, "_shutdown_started", False):
            raise RuntimeError("Demo server shutdown has started; host activation is refused")
        if self.server.host_cleanup_failed:
            raise RuntimeError("previous profile host cleanup failed; restart is required")
        if self.server.demo_host is not None:
            current = self.server.demo_host
            if (current.profile_id != snapshot.profile.profile_id
                    or current.profile_generation != snapshot.profile.generation):
                raise RuntimeError("active Demo host profile mismatch")
            return
        host = self.server._host_factory(snapshot)
        host.start()
        try:
            checkpoint_root = (self.server.state_root / "profiles" /
                               snapshot.profile.profile_id / str(snapshot.profile.generation) / "checkpoints")
            manager = DemoCheckpointManager(host, checkpoint_root)
            if manager.recovery_status == "no_checkpoint" and manager.generation == 0:
                manager.save_now("startup")
        except Exception:
            try:
                shutdown = host.close()
            except Exception:
                self.server.host_cleanup_failed = True
                raise
            if not shutdown.clean:
                self.server.host_cleanup_failed = True
            raise
        self.server.demo_host = host
        self.server.checkpoint_manager = manager

    def _close_active_host(self):
        return _close_active_demo_host(self.server)

    def _require_private_session(self):
        token = self._cookie_token()
        try:
            snapshot = self.server.profile_owner.resolve_authenticated(token, self.server.auth_sessions)
        except LocalIdentityAuthenticationError:
            # An unauthenticated request must not be able to tear down another
            # browser's live Host. Clean up only when this cookie maps to the
            # currently active session verifier (including an expired token).
            try:
                presented_id = hashlib.sha256(token.encode("ascii")).hexdigest() if token else None
            except (AttributeError, UnicodeEncodeError):
                presented_id = None
            if presented_id is not None and presented_id == self.server._active_session_id:
                if self._close_active_host():
                    self.server._active_session_id = None
                    self.server._csrf_by_session.clear()
                    self.server._provider_owner = None
                    self.server._provider_owner_identity = None
                    self.server._legacy_import_owner = None
                    self.server._legacy_import_identity = None
                    self.server._provider_invoker = None
                    self.server._provider_invoker_identity = None
            self._send_json(401, {"ok": False, "error": "authentication_required"},
                            extra_headers=[("Set-Cookie", self.server._session_cookie_name + "=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")])
            return False
        session = self.server.auth_sessions.authenticate(token)
        if self.server.host_cleanup_failed:
            self._send_json(503, {"ok": False, "error": "host_cleanup_failed"})
            return False
        if self.server.demo_host is None or self.server._active_session_id != session.session_id:
            self._activate_host(snapshot)
            self.server._active_session_id = session.session_id
        if session.session_id not in self.server._csrf_by_session:
            self.server._csrf_by_session[session.session_id] = secrets.token_urlsafe(32)
        self._authenticated_session = session
        return True

    def _get_provider_owner(self):
        snapshot = self.server.profile_owner.resolve_authenticated(
            self._cookie_token(), self.server.auth_sessions
        )
        identity = (snapshot.profile.profile_id, snapshot.profile.generation)
        if self.server._provider_owner is None or self.server._provider_owner_identity != identity:
            store = self.server._secret_store_factory()
            self.server._provider_owner = ProviderConnectionOwner(
                self.server.state_root, identity[0], identity[1], store
            )
            self.server._provider_owner_identity = identity
        return self.server._provider_owner

    def _get_legacy_import_owner(self, snapshot):
        identity = (snapshot.profile.profile_id, snapshot.profile.generation)
        owner = getattr(self.server, "_legacy_import_owner", None)
        if owner is None or getattr(self.server, "_legacy_import_identity", None) != identity:
            owner = LegacyWorkspaceImportOwner(
                self.server.state_root / "workspace",
                self.server.demo_host.workspace_owner,
                profile_id=identity[0],
                profile_generation=identity[1],
            )
            self.server._legacy_import_owner = owner
            self.server._legacy_import_identity = identity
        return owner

    def _get_provider_invoker(self, snapshot):
        identity = (snapshot.profile.profile_id, snapshot.profile.generation)
        invoker = getattr(self.server, "_provider_invoker", None)
        if invoker is None or getattr(self.server, "_provider_invoker_identity", None) != identity:
            connections = self._get_provider_owner()
            consent = ProviderConsentOwner(
                self.server.state_root, identity[0], identity[1]
            )
            invoker = ProviderInvocationOwner(
                consent_owner=consent,
                connections_owner=connections,
                secret_store=connections.secret_store,
                profile_id=identity[0],
                profile_generation=identity[1],
                transport=getattr(self.server, "_provider_transport", None) or LiveProviderTransport(),
            )
            self.server._provider_invoker = invoker
            self.server._provider_invoker_identity = identity
        return invoker

    def _validate_private_csrf(self):
        session = getattr(self, "_authenticated_session", None)
        expected = self.server._csrf_by_session.get(session.session_id) if session else None
        return self._validate_origin() and expected is not None and secrets.compare_digest(
            self.headers.get("X-Mainspace-CSRF", ""), expected
        )

    @staticmethod
    def _unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON object key")
            result[key] = value
        return result

    def _read_json_body(self) -> dict:
        if self.headers.get("Transfer-Encoding"):
            raise ValueError("transfer encoding is not supported")
        content_type = self.headers.get("Content-Type", "").strip().lower()
        if content_type != "application/json":
            raise ValueError("Content-Type must be application/json")
        raw_length = self.headers.get("Content-Length")
        if raw_length is None or not raw_length.isdigit():
            raise ValueError("a valid Content-Length is required")
        length = int(raw_length)
        if length > MAX_REQUEST_BODY_BYTES:
            raise OverflowError("request body exceeds byte limit")
        raw = self.rfile.read(length) if length else b""
        if len(raw) != length:
            raise ValueError("request body is incomplete")
        try:
            body = json.loads(
                raw.decode("utf-8"),
                object_pairs_hook=self._unique_object,
                parse_constant=lambda value: (_ for _ in ()).throw(ValueError("invalid JSON constant")),
            ) if raw else {}
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
            raise ValueError("request body is not valid bounded UTF-8 JSON") from exc
        if not isinstance(body, dict):
            raise ValueError("request JSON must be an object")
        return body

    @staticmethod
    def _exact_fields(body: dict, required: set[str], optional: set[str] = frozenset()) -> None:
        keys = set(body)
        if not required <= keys or keys - required - optional:
            raise ValueError("request fields do not match route schema")

    def _workspace_path(self, components) -> DemoWorkspacePath:
        if not isinstance(components, list) or any(not isinstance(x, str) for x in components):
            raise ValueError("components must be an array of strings")
        return DemoWorkspacePath(self.server.demo_host.workspace_ref, tuple(components))

    @staticmethod
    def _entry_json(entry) -> dict:
        return {
            "name": entry.name,
            "kind": entry.kind.value,
            "size_bytes": entry.size_bytes,
            "modified_at_ns": entry.modified_at_ns,
        }

    def _public_status(self) -> dict:
        raw = self.server.demo_host.status()
        app_runtime = raw.get("application_runtime") or {}
        instances = []
        for item in app_runtime.get("instances", []):
            instances.append({
                key: item.get(key) for key in (
                    "instance_id", "application_id", "application_version", "state",
                    "plan_hash", "active_plan_hash", "active_node_count",
                    "loaded_node_count", "inflight", "started_at", "stopped_at",
                )
            })
        checkpoint = (
            self.server.checkpoint_manager.status()
            if self.server.checkpoint_manager is not None else None
        )
        return {
            "host_state": raw.get("host_state"),
            "checkpoint": checkpoint,
            "runtime_state": raw.get("runtime_state"),
            "registry_revision": raw.get("registry_revision"),
            "application_count": raw.get("application_count"),
            "workspace_namespace": raw.get("workspace_namespace"),
            "workspace_generation": raw.get("workspace_generation"),
            "application_runtime": {
                "execution_mode": app_runtime.get("execution_mode"),
                "instance_count": app_runtime.get("instance_count"),
                "running": app_runtime.get("running"),
                "failed": app_runtime.get("failed"),
                "instances": instances,
            },
        }

    def _handle_exception(self, exc: Exception):
        if isinstance(exc, DemoWorkspaceNotFoundError):
            self._send_json(404, {"ok": False, "error": "not_found"})
        elif isinstance(exc, DemoWorkspaceExistsError):
            self._send_json(409, {"ok": False, "error": "already_exists"})
        elif isinstance(exc, DemoWorkspaceLimitError):
            self._send_json(413, {"ok": False, "error": "workspace_limit"})
        elif isinstance(exc, DemoWorkspaceCommitUncertainError):
            self._send_json(503, {"ok": False, "error": "commit_outcome_uncertain"})
        elif isinstance(exc, (DemoWorkspacePathError, DemoWorkspaceUnsupportedEntryError)):
            self._send_json(400, {"ok": False, "error": "invalid_workspace_path_or_entry"})
        elif isinstance(exc, DemoWorkspaceError):
            self._send_json(400, {"ok": False, "error": "workspace_operation_failed"})
        elif isinstance(exc, DemoHostStartupError):
            payload = {"ok": False, "error": "demo_host_startup_failed"}
            # The runtime lock is a kernel lock now, so this only happens while
            # another live process owns the same data root. Say so plainly.
            if "another runtime instance holds the lock" in str(exc):
                payload["reason"] = "runtime_lock_held"
                payload["data_root"] = str(getattr(self.server, "state_root", ""))
            self._send_json(503, payload)
        elif isinstance(exc, DemoHostNotReadyError):
            self._send_json(503, {"ok": False, "error": "demo_host_not_ready"})
        elif isinstance(exc, DemoHostError):
            self._send_json(404, {"ok": False, "error": "application_not_available"})
        elif isinstance(exc, SecretStoreUnavailable):
            self._send_json(503, {"ok": False, "error": "secret_store_unavailable"})
        elif isinstance(exc, SecretStoreError):
            self._send_json(503, {"ok": False, "error": "secret_store_operation_failed"})
        elif isinstance(exc, ProviderConnectionError):
            self._send_json(400, {"ok": False, "error": "provider_connection_invalid"})
        elif isinstance(exc, ConsentRevokedError):
            self._send_json(403, {"ok": False, "error": "consent_revoked"})
        elif isinstance(exc, ConsentExpiredError):
            self._send_json(403, {"ok": False, "error": "consent_expired"})
        elif isinstance(exc, ConsentRequiredError):
            self._send_json(403, {"ok": False, "error": "consent_required"})
        elif isinstance(exc, ConsentNotFoundError):
            self._send_json(404, {"ok": False, "error": "consent_not_found"})
        elif isinstance(exc, ConsentValidationError):
            self._send_json(400, {"ok": False, "error": "invalid_consent_request"})
        elif isinstance(exc, CredentialUnavailableError):
            self._send_json(503, {"ok": False, "error": "credential_unavailable"})
        elif isinstance(exc, ProviderCancelledError):
            self._send_json(409, {"ok": False, "error": "provider_invocation_cancelled"})
        elif isinstance(exc, ProviderTimeoutError):
            self._send_json(503, {"ok": False, "error": "provider_timeout"})
        elif isinstance(exc, ProviderUnavailableError):
            self._send_json(503, {"ok": False, "error": "provider_unavailable"})
        elif isinstance(exc, ProviderInvocationValidationError):
            self._send_json(400, {"ok": False, "error": "invalid_provider_request"})
        elif isinstance(exc, ProviderInvocationError):
            self._send_json(503, {"ok": False, "error": "provider_invocation_failed"})
        elif isinstance(exc, ConsentError):
            self._send_json(503, {"ok": False, "error": "consent_failed"})
        elif isinstance(exc, LegacyImportCommitUncertainError):
            self._send_json(503, {"ok": False, "error": "legacy_import_outcome_uncertain"})
        elif isinstance(exc, LegacyImportCollisionError):
            self._send_json(409, {"ok": False, "error": "legacy_import_collision"})
        elif isinstance(exc, LegacyImportPreviewStaleError):
            self._send_json(409, {"ok": False, "error": "legacy_import_preview_stale"})
        elif isinstance(exc, LegacyImportLimitError):
            self._send_json(413, {"ok": False, "error": "legacy_import_limit_exceeded"})
        elif isinstance(exc, LegacyImportUnsupportedError):
            self._send_json(400, {"ok": False, "error": "legacy_import_source_invalid"})
        elif isinstance(exc, LegacyImportNotAvailableError):
            self._send_json(404, {"ok": False, "error": "legacy_import_source_not_available"})
        elif isinstance(exc, LegacyImportError):
            self._send_json(503, {"ok": False, "error": "legacy_import_failed"})
        elif isinstance(exc, LocalIdentityCommitUncertainError):
            self._send_json(503, {"ok": False, "error": "account_update_outcome_uncertain"})
        elif isinstance(exc, LocalIdentityConflictError):
            self._send_json(409, {"ok": False, "error": "account_state_changed"})
        elif isinstance(exc, LocalIdentityStoreError):
            self._send_json(503, {"ok": False, "error": "account_store_unavailable"})
        elif isinstance(exc, LocalIdentityNotInitialized):
            self._send_json(409, {"ok": False, "error": "account_not_initialized"})
        elif isinstance(exc, LocalIdentityAlreadyInitialized):
            self._send_json(409, {"ok": False, "error": "account_already_initialized"})
        elif isinstance(exc, LocalIdentityRateLimited):
            self._send_json(429, {"ok": False, "error": "authentication_rate_limited"})
        elif isinstance(exc, LocalIdentityAuthenticationError):
            self._send_json(401, {"ok": False, "error": "authentication_failed"})
        elif isinstance(exc, LocalIdentityValidationError):
            self._send_json(400, {"ok": False, "error": "invalid_credentials"})
        elif isinstance(exc, ValueError):
            self._send_json(400, {"ok": False, "error": "invalid_request"})
        else:
            self._send_json(500, {"ok": False, "error": "internal_error"})

    def do_GET(self):
        if not self._validate_host():
            self._send_json(400, {"ok": False, "error": "invalid_host"})
            return
        parsed = urlsplit(self.path)
        if parsed.scheme or parsed.netloc or not parsed.path.startswith("/"):
            self._send_json(400, {"ok": False, "error": "invalid_request_target"})
            return
        if parsed.query:
            self._send_json(400, {"ok": False, "error": "query_parameters_not_supported"})
            return
        try:
            if parsed.path in ("/", "/index.html"):
                nonce = secrets.token_urlsafe(18)
                packaged = getattr(self.server, "_ui_package", None)
                if packaged is not None:
                    html = packaged.asset_bytes.decode("utf-8")
                else:
                    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
                html = html.replace("__CSP_NONCE__", nonce)
                self._send_bytes(
                    200, "text/html; charset=utf-8", html.encode("utf-8"),
                    csp_nonce=nonce,
                )
                return
            if parsed.path == "/api/bootstrap":
                legacy_paths = (self.server.state_root / "workspace",
                                self.server.state_root / "checkpoints")
                legacy_available = any(path.exists() or path.is_symlink() for path in legacy_paths)
                self._send_json(200, {"ok": True,
                    "account_initialized": self.server.account_owner.initialized(),
                    "legacy_data_available": legacy_available,
                    "bootstrap_csrf_token": self.server._bootstrap_csrf_token})
                return
            if parsed.path == "/api/session":
                if not self._require_private_session():
                    return
                csrf = self.server._csrf_by_session[self._authenticated_session.session_id]
                snap = self.server.profile_owner.resolve_authenticated(
                    self._cookie_token(), self.server.auth_sessions
                )
                self._send_json(200, {"ok": True, "csrf_token": csrf,
                    "profile": {"display_name": snap.display_name,
                               "profile_id": snap.profile.profile_id,
                               "profile_generation": snap.profile.generation},
                    "personal_pair": {"pair_id": snap.pair.pair_id,
                                      "pair_generation": snap.pair.generation}})
                return
            if parsed.path not in {"/api/checkpoint", "/api/status", "/api/apps", "/api/workspace", "/api/doctor", "/api/metrics", "/api/events", "/api/why", "/api/providers", "/api/auth/recovery/status", "/api/legacy-import/preview", "/api/providers/consents"}:
                self._send_json(404, {"ok": False, "error": "route_not_found"})
                return
            if not self._require_private_session():
                return
            host = self.server.demo_host
            if parsed.path == "/api/auth/recovery/status":
                self._send_json(200, {"ok": True, **self.server.account_owner.recovery_status()})
                return
            if parsed.path == "/api/legacy-import/preview":
                snapshot = self.server.profile_owner.resolve_authenticated(
                    self._cookie_token(), self.server.auth_sessions
                )
                preview = self._get_legacy_import_owner(snapshot).preview(
                    snapshot.profile.profile_id, snapshot.profile.generation
                )
                self._send_json(200, {"ok": True, "preview_id": preview.preview_id,
                    "entry_count": preview.entry_count, "total_bytes": preview.total_bytes,
                    "manifest_sha256": preview.manifest_sha256})
                return
            if parsed.path == "/api/providers":
                payload = self._get_provider_owner().list_status()
                self._send_json(200, {"ok": True, **payload})
                return
            if parsed.path == "/api/providers/consents":
                snapshot = self.server.profile_owner.resolve_authenticated(
                    self._cookie_token(), self.server.auth_sessions
                )
                consents = self._get_provider_invoker(snapshot).consent_owner.list_receipts()
                self._send_json(200, {"ok": True, "consents": consents})
                return
            if parsed.path == "/api/checkpoint":
                manager = self.server.checkpoint_manager
                if manager is None:
                    self._send_json(503, {"ok": False, "error": "checkpoint_unavailable"})
                else:
                    self._send_json(200, {"ok": True, "checkpoint": manager.status()})
                return
            if parsed.path == "/api/status":
                self._send_json(200, {"ok": True, **self._public_status()})
                return
            if parsed.path == "/api/apps":
                apps = [{
                    "application_id": item.application_id,
                    "version": item.version,
                    "title_key": item.title_key,
                    "icon_key": item.icon_key,
                    "category": item.category,
                } for item in host.list_applications()]
                self._send_json(200, {"ok": True, "applications": apps})
                return
            if parsed.path == "/api/workspace":
                entries = host.workspace_owner.list_directory(
                    DemoWorkspacePath(host.workspace_ref, ())
                )
                self._send_json(200, {
                    "ok": True,
                    "components": [],
                    "entries": [self._entry_json(item) for item in entries],
                })
                return
            if parsed.path == "/api/doctor":
                self._send_json(200, {"ok": True, "doctor": host.runtime_supervisor.doctor()})
                return
            if parsed.path == "/api/metrics":
                metrics = getattr(host.runtime_supervisor.mainspace, "metrics", None)
                self._send_json(200, {"ok": True, "metrics": metrics.snapshot() if metrics else {}})
                return
            if parsed.path == "/api/events":
                resmgr = host.runtime_supervisor.resmgr
                self._send_json(200, {
                    "ok": True, "events": resmgr.list_events(),
                    "active_count": resmgr.active_event_count(),
                })
                return
            if parsed.path == "/api/why":
                self._send_json(200, {"ok": True, "why": host.runtime_supervisor.resmgr.why()})
                return
            self._send_json(404, {"ok": False, "error": "route_not_found"})
        except Exception as exc:
            self._handle_exception(exc)

    def do_POST(self):
        if not self._validate_host():
            self._send_json(400, {"ok": False, "error": "invalid_host"})
            return
        if not self._validate_origin():
            self._send_json(403, {"ok": False, "error": "origin_rejected"})
            return
        try:
            body = self._read_json_body()
        except OverflowError:
            self._send_json(413, {"ok": False, "error": "request_body_too_large"})
            return
        except ValueError:
            self._send_json(400, {"ok": False, "error": "invalid_json_request"})
            return

        parsed = urlsplit(self.path)
        if parsed.scheme or parsed.netloc or not parsed.path.startswith("/"):
            self._send_json(400, {"ok": False, "error": "invalid_request_target"})
            return
        if parsed.query:
            self._send_json(400, {"ok": False, "error": "query_parameters_not_supported"})
            return
        try:
            if parsed.path == "/api/auth/register":
                if not self._validate_bootstrap_csrf():
                    self._send_json(403, {"ok": False, "error": "bootstrap_csrf_rejected"})
                    return
                self._exact_fields(body, {"display_name", "password", "operation_id"})
                snapshot = self.server.account_owner.register(
                    body["display_name"], body["password"], operation_id=body["operation_id"]
                )
                self.server._bootstrap_csrf_token = secrets.token_urlsafe(32)
                self._send_json(201, {"ok": True, "account_initialized": True,
                    "profile_id": snapshot.profile.profile_id})
                return
            if parsed.path == "/api/auth/login":
                if not self._validate_bootstrap_csrf():
                    self._send_json(403, {"ok": False, "error": "bootstrap_csrf_rejected"})
                    return
                self._exact_fields(body, {"password"})
                result = self.server.auth_sessions.login(body["password"])
                try:
                    snapshot = self.server.profile_owner.resolve_authenticated(result.token, self.server.auth_sessions)
                    self._activate_host(snapshot)
                except Exception:
                    self.server.auth_sessions.logout(result.token)
                    raise
                previous_token = self._cookie_token()
                if previous_token:
                    self.server.auth_sessions.logout(previous_token)
                self.server._active_session_id = result.session.session_id
                csrf = secrets.token_urlsafe(32)
                self.server._csrf_by_session[result.session.session_id] = csrf
                self.server._bootstrap_csrf_token = secrets.token_urlsafe(32)
                self._send_json(200, {"ok": True, "csrf_token": csrf,
                    "profile": {"display_name": snapshot.display_name,
                               "profile_id": snapshot.profile.profile_id,
                               "profile_generation": snapshot.profile.generation}},
                    extra_headers=[("Set-Cookie", f"{self.server._session_cookie_name}={result.token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={self.server.session_ttl_seconds}")])
                return
            if parsed.path == "/api/auth/recovery/reset":
                if not self._validate_bootstrap_csrf():
                    self._send_json(403, {"ok": False, "error": "bootstrap_csrf_rejected"})
                    return
                self._exact_fields(body, {"recovery_code", "new_password"})
                plan = self.server.account_owner.prepare_recovery_reset(
                    body["recovery_code"], body["new_password"]
                )
                if not self._close_active_host():
                    self._send_json(503, {"ok": False, "error": "host_cleanup_failed"})
                    return
                try:
                    self.server.account_owner.commit_recovery_reset(plan)
                except LocalIdentityStoreError as exc:
                    # Host teardown has already succeeded. Any failed or uncertain
                    # account publication therefore invalidates all prior sessions.
                    self.server.auth_sessions.revoke_all()
                    self.server._csrf_by_session.clear()
                    self.server._active_session_id = None
                    self.server._provider_owner = None
                    self.server._provider_owner_identity = None
                    self.server._legacy_import_owner = None
                    self.server._legacy_import_identity = None
                    self.server._provider_invoker = None
                    self.server._provider_invoker_identity = None
                    self.server._bootstrap_csrf_token = secrets.token_urlsafe(32)
                    if isinstance(exc, LocalIdentityCommitUncertainError):
                        status, error = 503, "account_update_outcome_uncertain"
                    elif isinstance(exc, LocalIdentityConflictError):
                        status, error = 409, "account_state_changed"
                    else:
                        status, error = 503, "account_reset_not_completed"
                    self._send_json(status, {"ok": False, "error": error},
                        extra_headers=[("Set-Cookie", f"{self.server._session_cookie_name}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")])
                    return
                self.server.auth_sessions.revoke_all()
                self.server._csrf_by_session.clear()
                self.server._active_session_id = None
                self.server._provider_owner = None
                self.server._provider_owner_identity = None
                self.server._legacy_import_owner = None
                self.server._legacy_import_identity = None
                self.server._provider_invoker = None
                self.server._provider_invoker_identity = None
                self.server._bootstrap_csrf_token = secrets.token_urlsafe(32)
                self._send_json(200, {"ok": True, "recovery_completed": True},
                    extra_headers=[("Set-Cookie", f"{self.server._session_cookie_name}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")])
                return
            if parsed.path not in {"/api/checkpoint/save", "/api/checkpoint/configure", "/api/apps/start", "/api/apps/invoke", "/api/apps/stop", "/api/workspace/list", "/api/workspace/read", "/api/workspace/write", "/api/workspace/create-file", "/api/workspace/create-directory", "/api/workspace/rename", "/api/workspace/delete", "/api/shutdown", "/api/auth/logout", "/api/auth/recovery/enroll", "/api/providers/credential", "/api/providers/credential/delete", "/api/legacy-import", "/api/legacy-import/cancel", "/api/providers/consents", "/api/providers/consents/revoke", "/api/providers/invoke", "/api/providers/write-proposal"}:
                self._send_json(404, {"ok": False, "error": "route_not_found"})
                return
            if not self._require_private_session():
                return
            if not self._validate_private_csrf():
                self._send_json(403, {"ok": False, "error": "origin_or_csrf_rejected"})
                return
            host = self.server.demo_host
            if parsed.path == "/api/auth/recovery/enroll":
                self._exact_fields(body, {"current_password"})
                result = self.server.account_owner.enroll_recovery(body["current_password"])
                self._send_json(200, {"ok": True, "recovery_code": result.recovery_code,
                    "recovery_generation": self.server.account_owner.recovery_status()["generation"]})
                return
            if parsed.path in ("/api/legacy-import", "/api/legacy-import/cancel"):
                self._exact_fields(body, {"preview_id"})
                if not isinstance(body["preview_id"], str) or not body["preview_id"]:
                    raise ValueError("preview_id must be a non-empty string")
                snapshot = self.server.profile_owner.resolve_authenticated(
                    self._cookie_token(), self.server.auth_sessions
                )
                owner = self._get_legacy_import_owner(snapshot)
                if parsed.path == "/api/legacy-import/cancel":
                    owner.cancel(body["preview_id"], snapshot.profile.profile_id,
                                 snapshot.profile.generation)
                    self._send_json(200, {"ok": True, "cancelled": True})
                    return
                receipt = owner.import_preview(
                    body["preview_id"], snapshot.profile.profile_id, snapshot.profile.generation
                )
                if self.server.checkpoint_manager is not None:
                    self.server.checkpoint_manager.save_now("important-workspace-commit")
                self._send_json(200, {"ok": True, "preview_id": receipt.preview_id,
                    "manifest_sha256": receipt.manifest_sha256,
                    "entry_count": receipt.entry_count, "total_bytes": receipt.total_bytes,
                    "destination_relative_path": receipt.destination_relative_path,
                    "profile_id": receipt.profile_id,
                    "profile_generation": receipt.profile_generation,
                    "published": receipt.published})
                return
            if parsed.path == "/api/providers/consents":
                self._exact_fields(body, {"provider_id", "purpose", "data_scopes", "expires_in_seconds"})
                snapshot = self.server.profile_owner.resolve_authenticated(
                    self._cookie_token(), self.server.auth_sessions
                )
                receipt = self._get_provider_invoker(snapshot).consent_owner.grant(
                    body["provider_id"], body["purpose"], body["data_scopes"],
                    body["expires_in_seconds"],
                )
                self._send_json(200, {"ok": True, "consent": receipt})
                return
            if parsed.path == "/api/providers/consents/revoke":
                self._exact_fields(body, {"receipt_id"})
                if not isinstance(body["receipt_id"], str) or not body["receipt_id"]:
                    raise ValueError("receipt_id must be a non-empty string")
                snapshot = self.server.profile_owner.resolve_authenticated(
                    self._cookie_token(), self.server.auth_sessions
                )
                receipt = self._get_provider_invoker(snapshot).consent_owner.revoke(body["receipt_id"])
                self._send_json(200, {"ok": True, "consent": receipt})
                return
            if parsed.path == "/api/providers/invoke":
                self._exact_fields(body, {"provider_id", "purpose", "prompt"},
                                   {"context_components", "consent_receipt_id", "timeout_seconds"})
                snapshot = self.server.profile_owner.resolve_authenticated(
                    self._cookie_token(), self.server.auth_sessions
                )
                context_blocks = []
                raw_context = body.get("context_components") or []
                if not isinstance(raw_context, list) or len(raw_context) > 16:
                    raise ValueError("context_components must be a bounded list")
                for components in raw_context:
                    if (not isinstance(components, list) or not components
                            or any(not isinstance(c, str) for c in components)):
                        raise ValueError("context_components entries must be path component lists")
                    data = host.workspace_owner.read_file(
                        DemoWorkspacePath(host.workspace_ref, tuple(components))
                    )
                    try:
                        text_value = data.decode("utf-8")
                    except UnicodeDecodeError as exc:
                        raise ValueError("context file is not valid UTF-8 text") from exc
                    context_blocks.append((tuple(components), text_value))
                if sum(len(text_value) for _comps, text_value in context_blocks) > 262144:
                    raise ValueError("context exceeds the total character bound")
                receipt_id = body.get("consent_receipt_id")
                if receipt_id is not None and (not isinstance(receipt_id, str) or not receipt_id):
                    raise ValueError("consent_receipt_id must be a non-empty string when present")
                result = self._get_provider_invoker(snapshot).invoke(
                    provider_id=body["provider_id"],
                    purpose=body["purpose"],
                    prompt=body["prompt"],
                    required_scopes={"workspace.read"} if context_blocks else frozenset(),
                    consent_receipt_id=receipt_id,
                    context_blocks=tuple(context_blocks),
                    timeout_seconds=body.get("timeout_seconds", 30),
                )
                self._send_json(200, {"ok": True, **result.public_dict()})
                return
            if parsed.path == "/api/providers/write-proposal":
                self._exact_fields(body, {"proposal_id", "path_components"})
                snapshot = self.server.profile_owner.resolve_authenticated(
                    self._cookie_token(), self.server.auth_sessions
                )
                def _write_proposal_file(components, data):
                    # Create intermediate directories (bounded by the owner's
                    # component validation) so a confirmed proposal path like
                    # proposals/reply.txt works without manual mkdir steps.
                    for depth in range(1, len(components)):
                        try:
                            host.workspace_owner.create_directory(
                                DemoWorkspacePath(host.workspace_ref, tuple(components[:depth]))
                            )
                        except DemoWorkspaceExistsError:
                            pass
                    host.workspace_owner.write_file(
                        DemoWorkspacePath(host.workspace_ref, tuple(components)), data
                    )
                outcome = self._get_provider_invoker(snapshot).confirm_write(
                    body["proposal_id"], body["path_components"], _write_proposal_file
                )
                if self.server.checkpoint_manager is not None:
                    self.server.checkpoint_manager.save_now("important-workspace-commit")
                self._send_json(200, {"ok": True, **outcome})
                return
            if parsed.path == "/api/providers/credential":
                self._exact_fields(body, {"provider_id", "api_key"})
                provider_id = body.get("provider_id")
                credential = body.get("api_key")
                if not isinstance(credential, str) or not credential or len(credential) > 8192:
                    self._send_json(400, {"ok": False, "error": "invalid_credential"})
                    return
                payload = self._get_provider_owner().set_credential(provider_id, credential)
                self._send_json(200, {"ok": True, **payload})
                return
            if parsed.path == "/api/providers/credential/delete":
                self._exact_fields(body, {"provider_id"})
                payload = self._get_provider_owner().delete_credential(body.get("provider_id"))
                self._send_json(200, {"ok": True, **payload})
                return
            if parsed.path == "/api/auth/logout":
                self._exact_fields(body, set())
                token = self._cookie_token()
                if not self._close_active_host():
                    self._send_json(503, {"ok": False, "error": "host_cleanup_failed"})
                    return
                self.server.auth_sessions.revoke_all()
                self.server._csrf_by_session.clear()
                self.server._active_session_id = None
                self.server._provider_owner = None
                self.server._provider_owner_identity = None
                self.server._legacy_import_owner = None
                self.server._legacy_import_identity = None
                self.server._provider_invoker = None
                self.server._provider_invoker_identity = None
                self._send_json(200, {"ok": True, "logged_out": True}, extra_headers=[("Set-Cookie", f"{self.server._session_cookie_name}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")])
                return
            if parsed.path == "/api/checkpoint/save":
                self._exact_fields(body, set())
                manager = self.server.checkpoint_manager
                if manager is None:
                    self._send_json(503, {"ok": False, "error": "checkpoint_unavailable"})
                else:
                    result = manager.save_now("manual")
                    self._send_json(200, {"ok": not bool(result["last_error"]), "checkpoint": result})
                return
            if parsed.path == "/api/checkpoint/configure":
                self._exact_fields(body, {"enabled", "interval_minutes"})
                manager = self.server.checkpoint_manager
                if manager is None:
                    self._send_json(503, {"ok": False, "error": "checkpoint_unavailable"})
                else:
                    result = manager.configure(
                        enabled=body["enabled"], interval_minutes=body["interval_minutes"]
                    )
                    self._send_json(200, {"ok": True, "checkpoint": result})
                return
            if parsed.path == "/api/apps/start":
                self._exact_fields(body, {"application_id"}, {"version"})
                app_id, version = body["application_id"], body.get("version")
                if not isinstance(app_id, str) or (version is not None and not isinstance(version, str)):
                    raise ValueError("invalid app identity")
                instance_id = host.launch_app(app_id, version)
                self._send_json(200, {"ok": True, "instance_id": instance_id})
                return
            if parsed.path == "/api/apps/invoke":
                self._exact_fields(body, {"instance_id", "operation", "payload"})
                if (not isinstance(body["instance_id"], str)
                        or not isinstance(body["operation"], str)
                        or not isinstance(body["payload"], dict)):
                    raise ValueError("invalid app invocation")
                result = host.invoke_app(
                    body["instance_id"], body["operation"], body["payload"]
                )
                if (isinstance(result, dict) and result.get("ok") is not False
                        and body["operation"] in {
                            "document.new", "document.save", "workspace.create_file",
                            "workspace.create_directory", "workspace.write",
                            "workspace.rename", "workspace.delete",
                        } and self.server.checkpoint_manager is not None):
                    self.server.checkpoint_manager.save_now("important-app-commit")
                self._send_json(200, {"ok": True, "result": result})
                return
            if parsed.path == "/api/apps/stop":
                self._exact_fields(body, {"instance_id"})
                if not isinstance(body["instance_id"], str):
                    raise ValueError("invalid instance_id")
                host.stop_app(body["instance_id"])
                self._send_json(200, {"ok": True})
                return
            if parsed.path == "/api/workspace/list":
                self._exact_fields(body, {"components"})
                path = self._workspace_path(body["components"])
                entries = host.workspace_owner.list_directory(path)
                self._send_json(200, {
                    "ok": True, "components": list(path.components),
                    "entries": [self._entry_json(item) for item in entries],
                })
                return
            if parsed.path == "/api/workspace/read":
                self._exact_fields(body, {"components"})
                path = self._workspace_path(body["components"])
                data = host.workspace_owner.read_file(path)
                self._send_json(200, {
                    "ok": True, "components": list(path.components),
                    "data_base64": base64.b64encode(data).decode("ascii"),
                })
                return
            if parsed.path == "/api/workspace/write":
                self._exact_fields(body, {"components", "data_base64"})
                if not isinstance(body["data_base64"], str):
                    raise ValueError("data_base64 must be a string")
                try:
                    data = base64.b64decode(body["data_base64"], validate=True)
                except (binascii.Error, ValueError) as exc:
                    raise ValueError("data_base64 is invalid") from exc
                path = self._workspace_path(body["components"])
                entry = host.workspace_owner.write_file(path, data)
                if self.server.checkpoint_manager is not None:
                    self.server.checkpoint_manager.save_now("important-workspace-commit")
                self._send_json(200, {"ok": True, "entry": self._entry_json(entry)})
                return
            if parsed.path == "/api/workspace/create-file":
                self._exact_fields(body, {"components"})
                path = self._workspace_path(body["components"])
                entry = host.workspace_owner.create_file(path)
                if self.server.checkpoint_manager is not None:
                    self.server.checkpoint_manager.save_now("important-workspace-commit")
                self._send_json(201, {"ok": True, "entry": self._entry_json(entry)})
                return
            if parsed.path == "/api/workspace/create-directory":
                self._exact_fields(body, {"components"})
                path = self._workspace_path(body["components"])
                entry = host.workspace_owner.create_directory(path)
                if self.server.checkpoint_manager is not None:
                    self.server.checkpoint_manager.save_now("important-workspace-commit")
                self._send_json(201, {"ok": True, "entry": self._entry_json(entry)})
                return
            if parsed.path == "/api/workspace/rename":
                self._exact_fields(body, {"source_components", "target_components"})
                source = self._workspace_path(body["source_components"])
                target = self._workspace_path(body["target_components"])
                entry = host.workspace_owner.rename(source, target)
                if self.server.checkpoint_manager is not None:
                    self.server.checkpoint_manager.save_now("important-workspace-commit")
                self._send_json(200, {"ok": True, "entry": self._entry_json(entry)})
                return
            if parsed.path == "/api/workspace/delete":
                self._exact_fields(body, {"components"})
                path = self._workspace_path(body["components"])
                host.workspace_owner.delete(path)
                if self.server.checkpoint_manager is not None:
                    self.server.checkpoint_manager.save_now("important-workspace-commit")
                self._send_json(200, {"ok": True})
                return
            if parsed.path == "/api/shutdown":
                self._exact_fields(body, {"confirm"})
                if body["confirm"] is not True:
                    raise ValueError("explicit shutdown confirmation is required")
                self.server.shutdown_requested = True
                self._send_json(202, {"ok": True, "shutdown": "accepted"})
                return
            self._send_json(404, {"ok": False, "error": "route_not_found"})
        except Exception as exc:
            self._handle_exception(exc)


def validate_bind_host(host: str) -> None:
    if host != "127.0.0.1":
        raise ValueError("the first Demo may bind only to 127.0.0.1")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="ms-runtime-ui")
    parser.add_argument("--root", default=".runtime-state/demo")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--ui-package", default=None,
                        help="Native UI resource package directory (default: $MAINSPACE_UI_PACKAGE or repo ui-package/ when present; Traditional UI is the fallback)")
    args = parser.parse_args(argv)
    try:
        validate_bind_host(args.host)
        if isinstance(args.port, bool) or not 1 <= args.port <= 65535:
            raise ValueError("port must be between 1 and 65535")
    except ValueError as exc:
        parser.error(str(exc))

    def _request_clean_stop(signum, frame):
        # SIGTERM/SIGHUP must take the same drain path as Ctrl+C. Without this a
        # plain kill leaves runtime/runtime.lock behind and the next login fails.
        raise KeyboardInterrupt

    for signal_name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, signal_name):
            try:
                signal.signal(getattr(signal, signal_name), _request_clean_stop)
            except (ValueError, OSError):  # pragma: no cover - unsupported platform/thread
                pass

    httpd = None
    return_code = 0
    try:
        ui_package_dir = args.ui_package or os.environ.get("MAINSPACE_UI_PACKAGE")
        if ui_package_dir is None and (ROOT_DIR / "ui-package").is_dir():
            ui_package_dir = str(ROOT_DIR / "ui-package")
        httpd = DemoHTTPServer(
            ("127.0.0.1", args.port), Handler, state_root=args.root,
            ui_package_dir=ui_package_dir,
        )
        if ui_package_dir is not None:
            if httpd._ui_package is not None:
                print(f"Mainspace Demo UI package active: {httpd._ui_package.ref}", flush=True)
            else:
                print(f"Mainspace Demo UI package rejected ({httpd.ui_package_status}); serving Traditional UI", file=sys.stderr, flush=True)
        print(
            f"Mainspace Local Demo listening on http://127.0.0.1:{httpd.server_address[1]}/",
            flush=True,
        )
        while not httpd.shutdown_requested:
            httpd.handle_request()
            if httpd.checkpoint_manager is not None:
                httpd.checkpoint_manager.tick()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print(f"Mainspace Demo failed: {type(exc).__name__}", file=sys.stderr)
        return_code = 1
    else:
        return_code = 0
    finally:
        if httpd is not None and not httpd.shutdown_and_release_instance_lock():
            print("Mainspace Demo shutdown was not clean", file=sys.stderr)
            return_code = 1
    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
