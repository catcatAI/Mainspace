# W7.10-D6.7 Live Provider Transport (Code-First) — Source Readiness

- Date: 2026-12-09
- Status: SOURCE REVIEW COMPLETE; IMPLEMENTATION ALLOWLIST FROZEN (companion record)
- User decision this session: write the live transport code now, verify against a local stub server only; **no real external call** until the user enters their own credential via the local UI and explicitly authorizes the specific call.
- Predecessors: D6.6 accepted bounded (consent + gated invocation interface with fail-closed default transport).

## Exact source findings

- `ProviderInvocationOwner` already enforces consent → credential resolution → injected transport with cancel/deadline checks and sanitized errors; the transport contract is `complete(provider_id, prompt, context_texts, credential, deadline_monotonic, cancel_event) -> (text, model)`. No live transport exists; the server default is `NullProviderTransport`.
- Fixed provider metadata exists in `runtime/provider_connections.PROVIDERS` (google/openai/anthropic with endpoint ids). No base URLs, model ids, HTTP client code, or provider response parsing exists in the repo.
- Settings copy currently states no live transport is configured; that copy becomes false once this slice wires a default transport and must be updated in the same slice.
- The Demo server is single-threaded; a live call blocks the loop until response/timeout/cancel-check boundaries. Bounded timeouts (owner deadline ≤120s) and bounded response reads are therefore mandatory, and credential headers must never follow redirects to another host.

## Design decisions for this slice

1. New `runtime/live_provider_transport.py`: `LiveProviderTransport` implementing the existing transport contract for the three fixed providers over stdlib `urllib` only. Fixed HTTPS base URLs by default; HTTP allowed **only** for loopback hosts (local stub tests), never with credentials in the URL, query, or fragment. Model ids and base URLs are constructor-configurable (used by tests to point at a loopback stub); defaults are starting points explicitly unverified against live services in this slice.
2. Requests: OpenAI chat-completions shape, Anthropic messages shape, Google generateContent shape, each with the credential in its provider header (never query string). Response parsing extracts text only; malformed/oversized/empty results fail sanitized `ProviderUnavailableError`.
3. Safety rails: no redirect following (any redirect is refused), response body cap 1 MiB read in chunks with cancel+deadline checks, per-request timeout derived from the owner deadline, upstream HTTP errors mapped by status code only (401/403 auth, 429 rate, other sanitized) with upstream body text never propagated.
4. Server default wiring changes from `NullProviderTransport` to `LiveProviderTransport()`; injected transports (tests/e2e fakes) still take precedence. A live call remains impossible without the full chain: private session + CSRF → active consent receipt → user-saved credential in the OS vault → bounded prompt/context. Output remains proposal text; no auto write-back.
5. Verification is stub-only: a loopback HTTP stub in tests captures requests (asserting header credential presence, absence of credential in result/exceptions, redirect refusal, error sanitization, timeout/cancel behavior) for all three providers, plus one server-level HTTP flow through consent+fake vault+live transport-to-stub. No external host is contacted in any test.

## Acceptance matrix to execute

- Transport unit/stub: openai/anthropic/google request shapes and parsed replies; non-loopback http base refused; credentials-in-URL refused; redirect refused; 401 body marker never leaks into exception text; malformed JSON/empty text refused; slow stub + short deadline → timeout; preset cancel → cancelled with zero stub hits; oversized response refused.
- HTTP flow: consent grant → invoke via live transport to stub → stub text returned with provenance, credential absent from response; without credential still denied before transport.
- UI: updated copy no longer claims no live transport; write-back still absent; existing E2E consent scenario still passes (denied at credential stage, no external contact).

## Explicit exclusions

- No real external call, no real API key handling by the agent, no key entry assistance beyond the existing Settings UI.
- No streaming token-by-token UI, no auto write-back/proposal execution, no model discovery/listing calls, no new dependencies.
- Model ids/defaults are unverified until the first authorized real call slice; do not claim live provider compatibility from stub evidence.
