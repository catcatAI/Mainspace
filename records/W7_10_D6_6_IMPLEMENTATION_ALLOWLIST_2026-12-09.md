# W7.10-D6.6 Demo B Prerequisite Slice — Implementation Allowlist

Status: FROZEN BEFORE RUNTIME CHANGES — 2026-12-09
Source review: records/W7_10_D6_6_DEMO_B_PREREQUISITE_SOURCE_READINESS_2026-12-09.md
User decisions this session: D6.3 live vault round-trip approved+executed; no external provider call for now; credentials only via local UI.

Allowed:
- `runtime/secret_store.py` — add platform-honest `live_roundtrip_verified` to `status()` only (true only for the freedesktop Secret Service backend); no API/storage/behaviour change otherwise.
- `runtime/provider_connections.py` — add opaque `secret_ref_for(provider_id)` accessor only; no schema/behaviour change otherwise.
- NEW `runtime/provider_consent.py` — durable consent receipt owner (grant/list/authorize/revoke, injected clock, strict bounded schema).
- NEW `runtime/provider_invocation.py` — consent+credential-gated invocation interface with injected transport (default fail-closed unavailable; fake echo transport for tests), cancel/deadline handling.
- `ui/server.py` — provider_transport injection point, consent/invoke routes behind existing private gates, HTTP error mapping, per-profile owner wiring cleared with session state. No account/workspace/checkpoint/instance-lock changes.
- `ui/index.html` — enable credential save/delete from verified vault status; consent grant/list/revoke + invoke panel with honest no-live-transport copy; clear transient provider inputs on lock.
- NEW `tests/test_provider_consent.py` and `tests/test_provider_invocation.py` — owner-level consent/invocation/fake-transport tests.
- `tests/test_secret_store.py` — status-flag assertions.
- `tests/test_demo_server.py` — consent/invoke HTTP flow with injected fake transport + fake vault; updated UI contract markers.
- `tests/demo_browser_e2e.py` — browser consent grant/invoke-unavailable/revoke scenario (no credential save).
- D6.6 acceptance record, architecture progress section, master plan, PROJECT_STATUS, docs/README.md, records/README.md, demo release definition + gap matrix status sync.

Forbidden:
- Any external provider/network call or live transport implementation; any handling of a real user API key by the agent; enabling credential save on unverified platforms.
- Exposing resolved secrets over HTTP/logs/results; automatic workspace write-back from invocation output; destructive-action execution.
- New third-party dependencies; schema changes to account/workspace/provider-connection formats; hardware/kernel/VM work; commit/push.

Acceptance follows the source-readiness matrix. Any file beyond this list requires a revised allowlist before editing.
