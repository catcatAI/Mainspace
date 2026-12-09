# W7.10-D6.6 Demo B Prerequisite Slice — Source Readiness

- Date: 2026-12-09
- Status: SOURCE REVIEW COMPLETE; IMPLEMENTATION ALLOWLIST FROZEN (companion record)
- Scope decision (user, this session): D6.3 live vault round-trip approved and executed; **no external provider call for now**; future credentials only via the local UI.
- Predecessors: D6.3 accepted live round-trip (Linux Secret Service, `records/W7_10_D6_3_PROVIDER_SECRETSTORE_IMPLEMENTATION_PROGRESS_2026-12-09.md` section 5); Demo A accepted bounded.

## Exact source findings

- `SecretStore.status()` always reports `operation_status: not_verified` when a backend exists; the Settings UI hardcodes `liveVaultAccepted = false` and disables credential save/delete regardless of backend. The D6.3 code path (explicit per-platform keyring backend, profile-scoped opaque accounts, no fallback) is otherwise complete and mock/HTTP tested, and the Linux live round-trip now passes.
- `ProviderConnectionOwner` persists only metadata (`connections.json`: opaque secret_ref + generation, never secret bytes) under `profiles/<id>/<gen>/providers/` with private-dir/file checks and atomic save; `set_credential`/`delete_credential` already route through `SecretStore.put/delete`. There is no public accessor for the current secret_ref.
- No consent owner, receipt, authorization check, provider invocation path, live transport, or AI context route exists anywhere in `runtime/` or `ui/` (searched). Provider UI is a disabled write-only key form plus status list.
- Private routes enforce session + Origin + session CSRF; `DemoHTTPServer` already accepts an injected `secret_store_factory` for tests. The server is single-threaded per process (plus the D6.5.1 instance lock), so a synchronous invocation blocks the loop: cancellation is therefore an owner-level event contract in this slice, not a concurrently-servable HTTP cancel endpoint.
- `_resolve_for_provider_execution` is the existing internal-only secret-read hook (never exposed over HTTP by prior slices); invocation must use it without ever returning/logging the secret.

## Design decisions for this slice

1. **Credential-save enablement (platform-honest):** `SecretStore.status()` gains `live_roundtrip_verified`, true only when the explicit backend is the freedesktop Secret Service backend (the platform/backend combination actually round-trip-verified). Settings enables save/delete only when `backend_available && live_roundtrip_verified`; other platforms remain disabled with an explicit unverified message. No fallback is introduced.
2. **Consent owner** (new `runtime/provider_consent.py`): durable receipts in the same private provider metadata directory (`consents.json`, strict schema, atomic save, fail-closed on corruption), bound to profile ID/generation, provider, bounded purpose, bounded data scopes (`workspace.read`, `workspace.write`), grant/expiry instants (expiry required, injected clock), and revocation. Grant requires no credential; authorize requires an active (unrevoked, unexpired) receipt matching provider + purpose + required scopes.
3. **Invocation interface** (new `runtime/provider_invocation.py`): consent-checked, credential-resolved (internal hook, secret never in results/logs), bounded prompt/context, transport-injected. Default transport is fail-closed unavailable — no live network code in this slice. `FakeEchoTransport` exists for tests/E2E-style verification only and is never wired as the server default. Cancellation is a caller-supplied `threading.Event` checked before/after transport; timeout is a monotonic deadline. Workspace context is read by the server through the active profile DemoWorkspace (bounded count/total, UTF-8 strict) only when consent grants `workspace.read`; provenance returns receipt id + relative context refs only.
4. **Routes/UI:** private `GET /api/providers/consents`, `POST /api/providers/consents`, `POST /api/providers/consents/revoke`, `POST /api/providers/invoke` behind existing gates, with a distinct HTTP error map (consent_required/revoked/expired 403, invalid consent 400, credential/provider/timeout 503, cancelled 409). Settings provider card gains consent grant/list/revoke and an invoke panel whose copy states plainly that no live transport is configured in this build.
5. **Out of scope honoured:** no external call, no real key handling by the agent, no automatic workspace write-back (write proposals remain text-only output), no consent for destructive actions (none exist here), no Demo B completion claim.

## Acceptance matrix to execute

- SecretStore: status flag true only for the verified backend name; injected fake backend false; existing fail-closed tests unchanged.
- Consent owner: grant/list/authorize happy path; wrong provider/purpose/scope denied; revoked denied; expired denied (injected clock); corrupt/oversized metadata fail-closed; persistence across owner reconstruction; profile mismatch rejected; scope/purpose/provider validation bounds.
- Invocation owner (fake transport): success with provenance and no secret in result; missing credential denied; missing/revoked/expired consent denied before transport; context scope required only when context present; cancel-before and cancel-during denied/discarded; timeout denied; default transport unavailable; transport exception sanitized (no secret/exception text leak).
- HTTP/UI: unauthenticated denied; grant→invoke(fail-closed unavailable)→revoke→invoke(consent denied) sequence with injected fake transport succeeding in between; credential save/delete enablement markers updated (no hardcoded false gate); consent/invoke UI markers present; E2E browser consent flow (grant, invoke-unavailable message, revoke) without any credential save.
