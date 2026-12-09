"""OS-backed provider credential storage. No plaintext fallback is permitted."""
from __future__ import annotations

import os
import re
import sys
from typing import Protocol


SERVICE_NAME = "org.mainspace.provider-credential.v1"


class SecretStoreError(RuntimeError):
    pass


class SecretStoreUnavailable(SecretStoreError):
    pass


class SecretStoreOperationError(SecretStoreError):
    pass


class SecretBackend(Protocol):
    priority: float

    def get_password(self, service: str, username: str) -> str | None: ...
    def set_password(self, service: str, username: str, password: str) -> None: ...
    def delete_password(self, service: str, username: str) -> None: ...


def _build_explicit_os_backend():
    """Load one trusted platform backend; never use keyring's auto selector."""
    if ("KEYCHAIN_PATH" in os.environ
            or any(name.startswith("KEYRING_PROPERTY_") for name in os.environ)):
        raise SecretStoreUnavailable("custom keyring backend properties are disabled")
    if sys.platform.startswith("linux"):
        from keyring.backends.SecretService import Keyring

        return "freedesktop-secret-service", Keyring()
    if sys.platform == "darwin":
        from keyring.backends.macOS import Keyring

        return "macos-keychain", Keyring()
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        return "windows-credential-locker", WinVaultKeyring()
    raise SecretStoreUnavailable("no supported OS credential vault for this platform")


class SecretStore:
    """Narrow owner for opaque provider secrets stored in the OS credential vault.

    The only public mutations are put/delete. Secret resolution is deliberately
    private and is not wired to HTTP or any provider invocation in D6.3.
    """

    def __init__(self, *, backend: SecretBackend | None = None, backend_name: str | None = None):
        self._backend: SecretBackend | None = None
        self._backend_name = "unavailable"
        self._unavailable_reason = "os_vault_backend_unavailable"
        try:
            if backend is None:
                backend_name, backend = _build_explicit_os_backend()
            priority = getattr(backend, "priority", 0)
            if not isinstance(priority, (int, float)) or priority <= 0:
                raise SecretStoreUnavailable("explicit OS credential backend is not viable")
            self._backend = backend
            self._backend_name = backend_name or "injected-test-backend"
            self._unavailable_reason = ""
        except Exception as exc:
            # Do not expose exception text: backend errors may contain details
            # about service paths, usernames or provider identifiers.
            self._unavailable_reason = type(exc).__name__

    @property
    def available(self) -> bool:
        return self._backend is not None

    def status(self) -> dict[str, object]:
        return {
            "backend_available": self.available,
            "backend": self._backend_name,
            # The freedesktop Secret Service backend passed a live
            # put/read/delete round-trip on Linux (D6.3 acceptance
            # 2026-12-09). Other platform backends share the code path but
            # are not verified by that evidence, so they stay False.
            "live_roundtrip_verified": bool(
                self.available and self._backend_name == "freedesktop-secret-service"
            ),
            "operation_status": "not_verified" if self.available else "unavailable",
            "reason": self._unavailable_reason or None,
        }

    @staticmethod
    def _account(profile_id: str, profile_generation: int, provider_id: str, secret_ref: str) -> str:
        if not isinstance(profile_id, str) or not re.fullmatch(r"profile_[A-Za-z0-9_-]{1,64}", profile_id):
            raise SecretStoreOperationError("invalid profile identity")
        if isinstance(profile_generation, bool) or not isinstance(profile_generation, int) or profile_generation < 1:
            raise SecretStoreOperationError("invalid profile identity")
        if not isinstance(provider_id, str) or provider_id not in {"google", "openai", "anthropic"}:
            raise SecretStoreOperationError("unsupported provider")
        if not isinstance(secret_ref, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", secret_ref):
            raise SecretStoreOperationError("invalid secret reference")
        return f"{profile_id}:{profile_generation}:{provider_id}:{secret_ref}"

    def put(self, profile_id: str, profile_generation: int, provider_id: str,
            secret_ref: str, secret_value: str) -> None:
        account = self._account(profile_id, profile_generation, provider_id, secret_ref)
        if self._backend is None:
            raise SecretStoreUnavailable("OS credential vault is unavailable")
        if not isinstance(secret_value, str) or not secret_value or len(secret_value) > 8192:
            raise SecretStoreOperationError("invalid credential value")
        try:
            self._backend.set_password(SERVICE_NAME, account, secret_value)
        except Exception as exc:
            raise SecretStoreOperationError("OS credential vault write failed") from None

    def delete(self, profile_id: str, profile_generation: int, provider_id: str,
               secret_ref: str) -> None:
        account = self._account(profile_id, profile_generation, provider_id, secret_ref)
        if self._backend is None:
            raise SecretStoreUnavailable("OS credential vault is unavailable")
        try:
            existing = self._backend.get_password(SERVICE_NAME, account)
            if existing is None:
                return
            self._backend.delete_password(SERVICE_NAME, account)
        except Exception:
            raise SecretStoreOperationError("OS credential vault delete failed") from None

    def _resolve_for_provider_execution(self, profile_id: str, profile_generation: int,
                                        provider_id: str, secret_ref: str) -> str:
        """Internal-only future provider adapter hook; never expose over HTTP."""
        account = self._account(profile_id, profile_generation, provider_id, secret_ref)
        if self._backend is None:
            raise SecretStoreUnavailable("OS credential vault is unavailable")
        try:
            value = self._backend.get_password(SERVICE_NAME, account)
        except Exception:
            raise SecretStoreOperationError("OS credential vault read failed") from None
        if value is None:
            raise SecretStoreOperationError("credential is unavailable")
        return value
