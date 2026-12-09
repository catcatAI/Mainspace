# W7.10-D6.7 Live Provider Transport (Code-First) — Implementation Allowlist

Status: FROZEN BEFORE RUNTIME CHANGES — 2026-12-09
Source review: records/W7_10_D6_7_LIVE_TRANSPORT_SOURCE_READINESS_2026-12-09.md
User decision this session: write live transport code now; local stub verification only; no real external call until user-entered credential + explicit authorization.

Allowed:
- NEW `runtime/live_provider_transport.py` — stdlib-only live transport for the three fixed providers (fixed HTTPS defaults, loopback-only HTTP override, no redirects, bounded reads, cancel/deadline-aware, sanitized errors).
- `ui/server.py` — default transport wiring to `LiveProviderTransport()` when none is injected (injection still wins in tests); no route/gate/schema changes.
- `ui/index.html` — invoke-panel copy updates (live transport configured behind consent+credential; still no auto write-back).
- NEW `tests/test_live_provider_transport.py` — loopback stub-server transport tests for all three providers and failure rails.
- `tests/test_demo_server.py` — one HTTP consent+credential+live-transport-to-stub flow and updated UI copy markers.
- `tests/demo_browser_e2e.py` — only if copy assertions require it (consent scenario otherwise unchanged).
- D6.7 acceptance record, architecture section, master plan, PROJECT_STATUS, demo release definition + gap matrix sync, docs/records README indexes.

Forbidden:
- Any real external provider call or contact with non-loopback hosts in tests or manual runs; any handling of a real user API key by the agent.
- Credential transmission anywhere except the fixed provider's HTTPS endpoint headers (loopback stub excepted for tests); redirect following; credential in URL/query/fragment.
- Streaming UI, model discovery, automatic workspace write-back, new third-party dependencies, commit/push.

Acceptance follows the source-readiness matrix. Any file beyond this list requires a revised allowlist before editing.
