# W7.10-D6.6 Demo B Prerequisites (Credential Enablement + Consent + Fake-First Invocation) — Acceptance

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)** — credential save is enabled only on the live-round-trip-verified Linux Secret Service backend; consent receipts are durable/enforceable; invocation is consent+credential gated with a fail-closed default transport. **No external provider call was made** (user decision this session); Demo B is not complete.
- Source review + allowlist: `records/W7_10_D6_6_DEMO_B_PREREQUISITE_SOURCE_READINESS_2026-12-09.md`, `records/W7_10_D6_6_IMPLEMENTATION_ALLOWLIST_2026-12-09.md`

## Implemented

- `SecretStore.status()` gains `live_roundtrip_verified` (true only for the freedesktop Secret Service backend, the combination actually round-trip-verified in D6.3). Settings enables credential save/delete only when `backend_available && live_roundtrip_verified`; other platforms remain disabled with an explicit unverified message. No fallback introduced.
- `ProviderConnectionOwner.secret_ref_for()` exposes only the opaque reference (never the secret) for the invocation owner.
- `ProviderConsentOwner` (`runtime/provider_consent.py`): durable `consents.json` in the private provider metadata directory with strict bounded schema and atomic save; grant requires provider/purpose/scopes/mandatory expiry (injected clock); authorize fails closed on unknown/revoked/expired/scope/profile mismatch; revoke is idempotent and persisted.
- `ProviderInvocationOwner` (`runtime/provider_invocation.py`): consent first, then credential resolution via the internal SecretStore hook (secret passed only to the transport, never in results/errors), bounded prompt/context (workspace context read by the server through the profile DemoWorkspace, UTF-8 strict, count/total bounded, `workspace.read` scope required), cancel-event and monotonic deadline checks. Default `NullProviderTransport` fails closed unavailable; `FakeEchoTransport` (counts only, never echoes prompt/context/credential) is test-only and is not the server default.
- Routes behind existing private session+CSRF gates: `GET /api/providers/consents`, `POST /api/providers/consents`, `POST /api/providers/consents/revoke`, `POST /api/providers/invoke`, with distinct error mapping (consent_required/revoked/expired 403, invalid consent/request 400, credential/provider/timeout 503, cancelled 409).
- Settings UI: verified-vault gating replaces the hardcoded disabled constant; consent grant/list/revoke (DOM text-only rendering) and an invoke panel that states plainly no live transport is configured; transient provider/consent inputs cleared on lock.

## Evidence — exact commands and results

```
python3 -m pytest -q tests/test_local_identity.py tests/test_demo_server.py tests/test_legacy_workspace_import.py tests/test_provider_consent.py tests/test_provider_invocation.py tests/test_secret_store.py tests/test_provider_connections.py tests/test_supervisor_compat.py
# 148 passed

PYTHONPATH=/tmp/opencode/pw python3 tests/demo_browser_e2e.py
# E2E_ALL_OK — 23 steps including consent_grant_ui, consent_invoke_without_credential_denied, consent_revoke_ui_then_invoke_denied (root /tmp/mainspace-e2e-z38ozk1p)

py_compile (server/secret_store/provider_connections/provider_consent/provider_invocation + tests) passed
extracted inline UI script: node --check passed
git diff --check passed
```

Gate mapping: status flag (`test_status_live_roundtrip_verified_only_for_secret_service_backend`); consent grant/persistence/validation/capacity/corruption (`tests/test_provider_consent.py`, 9 tests); invocation consent/credential/scope/cancel/timeout/sanitization/validation (`tests/test_provider_invocation.py`, 11 tests); HTTP flow with fake vault + fake transport including credential non-echo, context invoke, revoke denial (`test_provider_consent_and_fake_invoke_http_flow`); UI markers (`test_provider_key_ui_is_write_only_and_gated_by_verified_vault`, updated onboarding contract); browser consent flow (E2E steps above, no credential saved in browser).

## Limitations and remaining Demo B work

- No live transport/provider call exists in this build; invocation with a real user-entered credential still returns `provider_unavailable` by design until the follow-up slice wires a transport — that slice requires the user's own credential entered via the local UI plus explicit per-purpose authorization, and was explicitly deferred by the user.
- Cancellation is an owner-level event contract; the single-threaded server cannot serve a concurrent cancel HTTP request while an invocation blocks (documented in source readiness).
- Invocation output is proposal text only; no automatic workspace write-back exists (workspace.write scope can be granted but writes nothing yet).
- Windows/macOS vault round-trip and lock execution remain unverified; credential save stays disabled there.
- Comparative Demo B proof (same task vs IDE AI / external-AI-VM / native) not started.

D6.6 gates are satisfied within this bounded scope. Sole NEXT is the Demo B real-invocation slice, BLOCKED on a user-entered credential and explicit authorization for the specific call(s); the comparative-validation slice follows it.
