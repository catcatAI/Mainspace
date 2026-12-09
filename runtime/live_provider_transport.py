"""Live provider transport for the three fixed Demo providers (stdlib only).

This transport is code-complete but stub-verified only: no test or this
slice's acceptance evidence contacts a real external host. A real call can
happen only through the consent+credential-gated invocation owner after the
user saves their own credential in the OS vault and authorizes the specific
call. Credentials are sent only in provider auth headers to the fixed
provider base URL (HTTPS; HTTP is refused except for loopback stub hosts),
redirects are never followed, and upstream error bodies are never propagated.
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from runtime.provider_connections import PROVIDERS
from runtime.provider_invocation import (
    ProviderCancelledError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)


MAX_RESPONSE_BYTES = 1024 * 1024
MAX_RESULT_CHARS = 32768
_MODEL_RE = re.compile(r"[A-Za-z0-9._-]{1,128}\Z")

_DEFAULT_BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com",
    "google": "https://generativelanguage.googleapis.com",
}

# Starting-point model ids. These are configuration, not verified live
# compatibility: they must be confirmed at the first authorized real call.
_DEFAULT_MODELS = {
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-sonnet-latest",
    "google": "gemini-3.5-flash-lite",  # stable model per ai.google.dev models page (checked 2026-12-09); gemini-1.5-flash is shut down
}

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _validate_base_url(provider_id: str, value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ProviderUnavailableError("provider base URL is not configured")
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise ProviderUnavailableError("provider base URL scheme is unsupported")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ProviderUnavailableError("provider base URL must not embed credentials or parameters")
    if parsed.scheme == "http" and parsed.hostname not in _LOOPBACK_HOSTS:
        raise ProviderUnavailableError("plaintext provider endpoints are refused except on loopback")
    return value.strip().rstrip("/")


def _validate_model(value: object) -> str:
    if not isinstance(value, str) or not _MODEL_RE.fullmatch(value):
        raise ProviderUnavailableError("provider model id is invalid")
    return value


def _combined_text(prompt: str, context_texts) -> str:
    if not context_texts:
        return prompt
    blocks = "\n\n---\n".join(context_texts)
    return f"{prompt}\n\nContext:\n{blocks}"


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LiveProviderTransport:
    """HTTPS transport for the fixed providers; loopback HTTP for stubs only."""

    def __init__(self, *, base_url_overrides=None, model_overrides=None, max_tokens: int = 1024):
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or not 1 <= max_tokens <= 8192:
            raise ProviderUnavailableError("provider max_tokens configuration is invalid")
        self._max_tokens = max_tokens
        overrides = dict(base_url_overrides or {})
        unknown = set(overrides) - set(PROVIDERS)
        if unknown:
            raise ProviderUnavailableError("unknown provider base URL override")
        self._base_urls = {
            provider_id: _validate_base_url(provider_id, overrides.get(provider_id, default))
            for provider_id, default in _DEFAULT_BASE_URLS.items()
        }
        model_overrides = dict(model_overrides or {})
        if set(model_overrides) - set(PROVIDERS):
            raise ProviderUnavailableError("unknown provider model override")
        self._models = {
            provider_id: _validate_model(model_overrides.get(provider_id, default))
            for provider_id, default in _DEFAULT_MODELS.items()
        }
        self._opener = urllib.request.build_opener(_NoRedirectHandler())

    # -- request construction -------------------------------------------------

    def _build_request(self, provider_id: str, combined: str, credential: str):
        base = self._base_urls[provider_id]
        model = self._models[provider_id]
        headers = {"Content-Type": "application/json"}
        if provider_id == "openai":
            url = f"{base}/chat/completions"
            headers["Authorization"] = f"Bearer {credential}"
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": combined}],
                "max_tokens": self._max_tokens,
            }
        elif provider_id == "anthropic":
            url = f"{base}/v1/messages"
            headers["x-api-key"] = credential
            headers["anthropic-version"] = "2023-06-01"
            payload = {
                "model": model,
                "max_tokens": self._max_tokens,
                "messages": [{"role": "user", "content": combined}],
            }
        elif provider_id == "google":
            url = f"{base}/v1beta/models/{model}:generateContent"
            headers["x-goog-api-key"] = credential
            payload = {"contents": [{"parts": [{"text": combined}]}]}
        else:  # pragma: no cover - provider validated by owner before call
            raise ProviderUnavailableError("unsupported provider")
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        return urllib.request.Request(url, data=data, headers=headers, method="POST")

    # -- response parsing -------------------------------------------------------

    @staticmethod
    def _parse_text(provider_id: str, payload: object) -> str:
        try:
            if provider_id == "openai":
                text = payload["choices"][0]["message"]["content"]
            elif provider_id == "anthropic":
                parts = [block.get("text", "") for block in payload["content"] if isinstance(block, dict)]
                text = "".join(parts)
            elif provider_id == "google":
                candidates = payload["candidates"]
                parts = []
                for candidate in candidates:
                    for part in candidate.get("content", {}).get("parts", []):
                        if isinstance(part, dict) and isinstance(part.get("text"), str):
                            parts.append(part["text"])
                text = "".join(parts)
            else:  # pragma: no cover
                raise ProviderUnavailableError("unsupported provider")
        except ProviderUnavailableError:
            raise
        except Exception:
            raise ProviderUnavailableError("provider returned an unreadable response") from None
        if not isinstance(text, str) or not text or len(text) > MAX_RESULT_CHARS:
            raise ProviderUnavailableError("provider returned an unreadable response")
        return text

    # -- transport contract -------------------------------------------------------

    def complete(self, *, provider_id, prompt, context_texts, credential,
                 deadline_monotonic, cancel_event):
        if provider_id not in PROVIDERS:
            raise ProviderUnavailableError("unsupported provider")
        if not isinstance(credential, str) or not credential:
            raise ProviderUnavailableError("provider credential is unavailable")
        event = cancel_event if cancel_event is not None else threading.Event()
        if event.is_set():
            raise ProviderCancelledError("provider invocation cancelled")
        remaining = deadline_monotonic - time.monotonic()
        if remaining <= 0:
            raise ProviderTimeoutError("provider invocation timed out")
        combined = _combined_text(prompt, context_texts)
        request = self._build_request(provider_id, combined, credential)
        try:
            response = self._opener.open(request, timeout=remaining)
        except urllib.error.HTTPError as exc:
            # Status-only mapping; the upstream body is never propagated.
            if exc.code in (401, 403):
                detail = "provider authentication was rejected"
            elif exc.code == 429:
                detail = "provider rate limit reached"
            elif 300 <= exc.code < 400:
                detail = "provider redirect refused"
            else:
                detail = f"provider returned HTTP {exc.code}"
            raise ProviderUnavailableError(detail) from None
        except TimeoutError:
            raise ProviderTimeoutError("provider invocation timed out") from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise ProviderTimeoutError("provider invocation timed out") from None
            raise ProviderUnavailableError("provider endpoint could not be reached") from None
        except ProviderUnavailableError:
            raise
        except Exception:
            raise ProviderUnavailableError("provider transport failed") from None
        chunks: list[bytes] = []
        total = 0
        try:
            while True:
                if event.is_set():
                    raise ProviderCancelledError("provider invocation cancelled")
                if time.monotonic() >= deadline_monotonic:
                    raise ProviderTimeoutError("provider invocation timed out")
                try:
                    block = response.read(65536)
                except TimeoutError:
                    raise ProviderTimeoutError("provider invocation timed out") from None
                except Exception:
                    raise ProviderUnavailableError("provider response could not be read") from None
                if not block:
                    break
                total += len(block)
                if total > MAX_RESPONSE_BYTES:
                    raise ProviderUnavailableError("provider response exceeded the size bound")
                chunks.append(block)
        finally:
            try:
                response.close()
            except Exception:
                pass
        try:
            payload = json.loads(b"".join(chunks).decode("utf-8"))
        except Exception:
            raise ProviderUnavailableError("provider returned an unreadable response") from None
        return self._parse_text(provider_id, payload), self._models[provider_id]


__all__ = ["LiveProviderTransport"]
