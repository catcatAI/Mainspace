# W7.10-D6.7 Live Provider Transport (Code-First) — Acceptance

- Date: 2026-12-09
- Status: **ACCEPTED (bounded, stub-verified)** — live transport code implemented for the three fixed providers and verified only against a loopback stub; **no real external call was made** and live provider compatibility/model ids remain unverified until the first user-authorized call.
- Source review + allowlist: `records/W7_10_D6_7_LIVE_TRANSPORT_SOURCE_READINESS_2026-12-09.md`, `records/W7_10_D6_7_IMPLEMENTATION_ALLOWLIST_2026-12-09.md`
- User decision preserved: credentials only via the local UI; real invocation only after explicit authorization for the specific call.

## Implemented

- `LiveProviderTransport` (`runtime/live_provider_transport.py`, stdlib urllib only): fixed HTTPS base URLs per provider (configurable overrides for tests), HTTP refused except loopback, credentials refused in URL/userinfo/query/fragment, provider auth headers only (Bearer / x-api-key / x-goog-api-key), no redirect following, 1 MiB bounded chunked response reads with cancel+deadline checks, per-request timeout derived from the owner deadline, status-only sanitized error mapping (auth rejected / rate limited / redirect refused / HTTP code), malformed/empty/oversized responses refused.
- Server default wiring: `DemoHTTPServer` now defaults to `LiveProviderTransport()` when no transport is injected (tests still inject fakes); the full gate chain is unchanged — private session+CSRF → active consent receipt → user-saved credential → bounded prompt/context → transport.
- Settings invoke copy updated: calls go to the provider only with valid consent + saved credential, and invocation output is still text-only with no automatic write-back.

## Evidence — exact commands and results

```
python3 -m pytest -q tests/test_local_identity.py tests/test_demo_server.py tests/test_legacy_workspace_import.py tests/test_provider_consent.py tests/test_provider_invocation.py tests/test_live_provider_transport.py tests/test_secret_store.py tests/test_provider_connections.py tests/test_supervisor_compat.py
# 161 passed

PYTHONPATH=/tmp/opencode/pw python3 tests/demo_browser_e2e.py
# E2E_ALL_OK (23 steps, incl. consent grant/invoke-denied/revoke; root /tmp/mainspace-e2e-0qguvg8f)

py_compile (server/live transport + tests) passed; extracted UI node --check passed; git diff --check passed
```

Gate mapping: three-provider stub round-trips with header/URL assertions (`test_live_transport_round_trips_against_stub` ×3); plaintext-nonloopback / credentialed-URL / bad-model refusals; redirect refusal; 401 sanitization (upstream marker and credential absent from exception text); garbage/empty/oversized refusal; slow-stub timeout; preset-cancel zero requests; missing-credential refusal (`tests/test_live_provider_transport.py`, 12 tests). Server-level chain: `test_provider_live_transport_to_stub_http_flow` (consent + fake-vault credential + live transport to loopback stub, credential seen only in stub Authorization header, absent from HTTP response). UI copy markers updated in `test_provider_key_ui_is_write_only_and_gated_by_verified_vault`.

## Limitations and remaining Demo B work

- Default model ids and base URLs are configuration starting points, **not** live-verified; the first authorized real call must confirm model availability and response shapes per provider.
- No real external call has been made from this codebase; nothing here proves a live provider accepts the requests.
- Invocation output remains proposal text; write-back preview/confirmation under `workspace.write` is a separate slice.
- Comparative Demo B validation (same task vs IDE AI / external-AI-VM / native) not started.
- Windows/macOS vault/lock execution and human manual runbook remain unclaimed.

D6.7 gates are satisfied within this bounded scope. Sole NEXT is the first-real-invocation slice, BLOCKED pending the user entering their own credential through the local UI and explicitly authorizing the specific provider/purpose/recipient call.
