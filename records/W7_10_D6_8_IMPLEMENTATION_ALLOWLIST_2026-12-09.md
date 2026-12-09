# W7.10-D6.8 Provider Proposal Write-Back — Implementation Allowlist

Status: FROZEN BEFORE RUNTIME CHANGES — 2026-12-09
Source review: records/W7_10_D6_8_WRITE_BACK_SOURCE_READINESS_2026-12-09.md

Allowed:
- `runtime/provider_invocation.py` — in-memory single-use proposal store on the invocation owner, `proposal_id` on results, `confirm_write()` with consent re-authorization and injected write function.
- `ui/server.py` — private `POST /api/providers/write-proposal` route (existing gates), workspace write through the active host DemoWorkspace, checkpoint after successful write.
- `ui/index.html` — write-back path input + confirm button wired to the in-memory proposal; cleared on lock/new invoke.
- `tests/test_provider_invocation.py` — proposal lifecycle owner tests.
- `tests/test_demo_server.py` — write-back HTTP flow (fake transport) and UI markers.
- `tests/demo_browser_e2e.py` — write-back control presence/disabled assertion in the consent scenario.
- D6.8 acceptance record, first-real-call addendum record, comparative-validation and release-audit records, architecture/master/status/gap-matrix/release-definition sync, README indexes.

Forbidden:
- Automatic or unconfirmed write-back; browser-supplied replacement text; writing outside the profile DemoWorkspace; multi-file or destructive operations; proposals persisting across sessions.
- Any external provider call in tests (fake/stub only); handling a real user key by the agent; new dependencies; commit/push.

Acceptance follows the source-readiness matrix. Any file beyond this list requires a revised allowlist before editing.
