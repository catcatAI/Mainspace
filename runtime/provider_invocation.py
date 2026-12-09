"""Consent-gated provider invocation interface (fake-first).

The owner enforces, in order: bounded request validation, an active consent
receipt covering provider + purpose + required scopes, and a credential
resolved through the internal SecretStore hook. The resolved secret is passed
only to the injected transport and never appears in results or errors. The
default transport is fail-closed unavailable: this slice contains no live
network/provider code and makes no external call.
"""
from __future__ import annotations

from dataclasses import dataclass
import secrets
import threading
import time
from typing import Any, Callable, Sequence

from runtime.provider_connections import PROVIDERS, ProviderConnectionOwner
from runtime.provider_consent import ALLOWED_SCOPES, ProviderConsentOwner
from runtime.secret_store import SecretStore, SecretStoreError


MAX_PROMPT_CHARS = 16384
MAX_CONTEXT_BLOCKS = 16
MAX_CONTEXT_CHARS = 262144
MAX_TIMEOUT_SECONDS = 120
MAX_RESULT_CHARS = 32768


class ProviderInvocationError(RuntimeError):
    pass


class ProviderInvocationValidationError(ProviderInvocationError, ValueError):
    pass


class CredentialUnavailableError(ProviderInvocationError):
    pass


class ProviderUnavailableError(ProviderInvocationError):
    pass


class ProviderTimeoutError(ProviderInvocationError):
    pass


class ProviderCancelledError(ProviderInvocationError):
    pass


@dataclass(frozen=True, slots=True)
class InvocationResult:
    provider_id: str
    model: str
    text: str
    consent_receipt_id: str
    context_refs: tuple[str, ...]
    prompt_chars: int
    proposal_id: str = ""

    def public_dict(self) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "model": self.model,
            "text": self.text,
            "consent_receipt_id": self.consent_receipt_id,
            "context_refs": list(self.context_refs),
            "prompt_chars": self.prompt_chars,
            "context_blocks": len(self.context_refs),
            "proposal_id": self.proposal_id,
        }


@dataclass
class _Proposal:
    proposal_id: str
    provider_id: str
    purpose: str
    consent_receipt_id: str
    model: str
    text: str
    expires_at_monotonic: float
    consumed: bool = False


PROPOSAL_TTL_SECONDS = 600
MAX_PROPOSALS = 16


class NullProviderTransport:
    """Default transport: fail-closed; performs no network activity."""

    def complete(self, **_kwargs):
        raise ProviderUnavailableError("live provider transport is not configured in this build")


class FakeEchoTransport:
    """Deterministic test transport. Ignores the credential entirely."""

    def complete(self, *, provider_id, prompt, context_texts, credential,
                 deadline_monotonic, cancel_event):
        if cancel_event is not None and cancel_event.is_set():
            raise ProviderCancelledError("provider invocation cancelled")
        if time.monotonic() >= deadline_monotonic:
            raise ProviderTimeoutError("provider invocation timed out")
        # Deliberately echo only counts: even the fake transport must not
        # bounce context content back as if it had been sent anywhere.
        text = (
            f"[fake provider:{provider_id} model=fake-echo/1] "
            f"Echo ({len(prompt)} prompt chars, {len(context_texts)} context block(s))"
        )
        return text, "fake-echo/1"


class ProviderInvocationOwner:
    def __init__(
        self,
        *,
        consent_owner: ProviderConsentOwner,
        connections_owner: ProviderConnectionOwner,
        secret_store: SecretStore,
        profile_id: str,
        profile_generation: int,
        transport=None,
    ) -> None:
        if not isinstance(consent_owner, ProviderConsentOwner):
            raise TypeError("consent_owner must be a ProviderConsentOwner")
        if not isinstance(connections_owner, ProviderConnectionOwner):
            raise TypeError("connections_owner must be a ProviderConnectionOwner")
        if profile_id != consent_owner.profile_id or profile_generation != consent_owner.profile_generation:
            raise ProviderInvocationValidationError("consent owner profile mismatch")
        if profile_id != connections_owner.profile_id or profile_generation != connections_owner.profile_generation:
            raise ProviderInvocationValidationError("provider connections profile mismatch")
        self.consent_owner = consent_owner
        self._connections = connections_owner
        self._secret_store = secret_store
        self.profile_id = profile_id
        self.profile_generation = profile_generation
        self._transport = transport if transport is not None else NullProviderTransport()
        self._monotonic = time.monotonic
        self._proposals: dict[str, _Proposal] = {}
        self._proposal_lock = threading.RLock()

    def invoke(
        self,
        *,
        provider_id: str,
        purpose: str,
        prompt: str,
        required_scopes=frozenset(),
        consent_receipt_id: str | None = None,
        context_blocks: Sequence[tuple[tuple[str, ...], str]] = (),
        timeout_seconds: float = 30,
        cancel_event: threading.Event | None = None,
    ) -> InvocationResult:
        if not isinstance(provider_id, str) or provider_id not in PROVIDERS:
            raise ProviderInvocationValidationError("unsupported provider")
        if not isinstance(prompt, str) or not prompt or len(prompt) > MAX_PROMPT_CHARS:
            raise ProviderInvocationValidationError("prompt must be 1..16384 characters")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)):
            raise ProviderInvocationValidationError("timeout must be a number of seconds")
        if not 0 < float(timeout_seconds) <= MAX_TIMEOUT_SECONDS:
            raise ProviderInvocationValidationError("timeout exceeds the supported bound")
        blocks = list(context_blocks or ())
        if len(blocks) > MAX_CONTEXT_BLOCKS:
            raise ProviderInvocationValidationError("too many context blocks")
        context_texts: list[str] = []
        context_refs: list[str] = []
        total_chars = 0
        for components, text in blocks:
            if (
                not isinstance(components, tuple) or not components
                or any(not isinstance(c, str) or not c or "/" in c or "\\" in c or c in {".", ".."} for c in components)
                or not isinstance(text, str)
            ):
                raise ProviderInvocationValidationError("invalid context block")
            total_chars += len(text)
            if total_chars > MAX_CONTEXT_CHARS:
                raise ProviderInvocationValidationError("context exceeds the total character bound")
            context_refs.append("/".join(components))
            context_texts.append(text)
        required = frozenset(required_scopes or frozenset())
        if not required <= ALLOWED_SCOPES:
            raise ProviderInvocationValidationError("unsupported required scope")
        # Consent first: no credential resolution or transport call without it.
        consent = self.consent_owner.authorize(
            provider_id, purpose, required, receipt_id=consent_receipt_id
        )
        secret_ref = self._connections.secret_ref_for(provider_id)
        if not secret_ref:
            raise CredentialUnavailableError("no credential is configured for this provider")
        try:
            credential = self._secret_store._resolve_for_provider_execution(
                self.profile_id, self.profile_generation, provider_id, secret_ref
            )
        except SecretStoreError:
            raise CredentialUnavailableError("credential for this provider is unavailable") from None
        event = cancel_event if cancel_event is not None else threading.Event()
        if event.is_set():
            raise ProviderCancelledError("provider invocation cancelled")
        deadline = self._monotonic() + float(timeout_seconds)
        try:
            outcome = self._transport.complete(
                provider_id=provider_id,
                prompt=prompt,
                context_texts=context_texts,
                credential=credential,
                deadline_monotonic=deadline,
                cancel_event=event,
            )
        except ProviderInvocationError:
            raise
        except Exception:
            raise ProviderUnavailableError("provider transport failed") from None
        if event.is_set():
            raise ProviderCancelledError("provider invocation cancelled")
        if self._monotonic() > deadline:
            raise ProviderTimeoutError("provider invocation timed out")
        try:
            text, model = outcome
        except (TypeError, ValueError):
            raise ProviderUnavailableError("provider transport returned an invalid result") from None
        if not isinstance(text, str) or not text or len(text) > MAX_RESULT_CHARS:
            raise ProviderUnavailableError("provider transport returned an invalid result")
        if not isinstance(model, str) or not model or len(model) > 128:
            raise ProviderUnavailableError("provider transport returned an invalid result")
        result = InvocationResult(
            provider_id=provider_id,
            model=model,
            text=text,
            consent_receipt_id=consent["receipt_id"],
            context_refs=tuple(context_refs),
            prompt_chars=len(prompt),
        )
        proposal_id = self._store_proposal(result, purpose)
        return InvocationResult(
            provider_id=result.provider_id,
            model=result.model,
            text=result.text,
            consent_receipt_id=result.consent_receipt_id,
            context_refs=result.context_refs,
            prompt_chars=result.prompt_chars,
            proposal_id=proposal_id,
        )

    def _store_proposal(self, result: InvocationResult, purpose: str) -> str:
        proposal_id = "proposal-" + secrets.token_hex(16)
        now = self._monotonic()
        with self._proposal_lock:
            expired = [
                key for key, proposal in self._proposals.items()
                if proposal.consumed or now >= proposal.expires_at_monotonic
            ]
            for key in expired:
                del self._proposals[key]
            while len(self._proposals) >= MAX_PROPOSALS:
                oldest = next(iter(self._proposals))
                del self._proposals[oldest]
            self._proposals[proposal_id] = _Proposal(
                proposal_id=proposal_id,
                provider_id=result.provider_id,
                purpose=purpose,
                consent_receipt_id=result.consent_receipt_id,
                model=result.model,
                text=result.text,
                expires_at_monotonic=now + PROPOSAL_TTL_SECONDS,
            )
        return proposal_id

    def confirm_write(self, proposal_id: str, target_components, write_fn) -> dict:
        """Write a stored invocation proposal after re-authorizing consent.

        ``write_fn(components, data)`` performs the actual workspace write
        (supplied by the server over the profile DemoWorkspace). The bytes
        written are always the stored proposal text, never caller-supplied
        replacement text. The proposal is single-use: it is consumed only
        after a successful write.
        """
        if not isinstance(proposal_id, str) or not proposal_id:
            raise ProviderInvocationValidationError("proposal_id is required")
        components = self._validate_target_components(target_components)
        if not callable(write_fn):
            raise ProviderInvocationValidationError("write function is required")
        with self._proposal_lock:
            proposal = self._proposals.get(proposal_id)
            if (
                proposal is None or proposal.consumed
                or self._monotonic() >= proposal.expires_at_monotonic
            ):
                raise ProviderInvocationValidationError(
                    "proposal is unknown, expired, or already written"
                )
            self.consent_owner.authorize(
                proposal.provider_id, proposal.purpose, {"workspace.write"},
                receipt_id=proposal.consent_receipt_id,
            )
            data = proposal.text.encode("utf-8")
            if len(data) > 1024 * 1024:
                raise ProviderInvocationValidationError("proposal exceeds the write size bound")
            write_fn(components, data)
            proposal.consumed = True
            return {
                "proposal_id": proposal.proposal_id,
                "provider_id": proposal.provider_id,
                "model": proposal.model,
                "consent_receipt_id": proposal.consent_receipt_id,
                "destination_relative_path": "/".join(components),
                "bytes_written": len(data),
                "written": True,
            }

    @staticmethod
    def _validate_target_components(value) -> tuple[str, ...]:
        if not isinstance(value, (tuple, list)) or not value or len(value) > 64:
            raise ProviderInvocationValidationError("target path components are required")
        components = tuple(value)
        for component in components:
            if (
                not isinstance(component, str) or not component
                or "/" in component or "\\" in component
                or component in {".", ".."}
                or len(component.encode("utf-8")) > 255
            ):
                raise ProviderInvocationValidationError("target path component is unsafe")
        return components


__all__ = [
    "CredentialUnavailableError",
    "FakeEchoTransport",
    "InvocationResult",
    "NullProviderTransport",
    "ProviderCancelledError",
    "ProviderInvocationError",
    "ProviderInvocationOwner",
    "ProviderInvocationValidationError",
    "ProviderTimeoutError",
    "ProviderUnavailableError",
]
