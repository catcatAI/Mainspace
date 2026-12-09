# W7.10-D6.8 Provider Proposal Write-Back — Acceptance

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)** — invocation proposals are single-use, expiring, consent-re-authorized, and written only on explicit confirmation through the profile DemoWorkspace.
- Source review + allowlist: `records/W7_10_D6_8_WRITE_BACK_SOURCE_READINESS_2026-12-09.md`, `records/W7_10_D6_8_IMPLEMENTATION_ALLOWLIST_2026-12-09.md`

## Implemented

- `ProviderInvocationOwner` stores each successful invocation as a single-use proposal (10-minute monotonic expiry, max 16 live, pruned on access); results carry `proposal_id`. Proposals live only in the per-profile cached invoker and die with session-bound state clearing.
- `confirm_write()` re-authorizes consent for `workspace.write` against the proposal's own receipt at write time, validates target components (non-empty, safe names, depth ≤64), and writes the exact stored proposal bytes via the injected write function — browser-supplied replacement text is impossible. The proposal is consumed only after a successful write.
- Route `POST /api/providers/write-proposal {proposal_id, path_components}` behind existing private gates; the server closure creates intermediate directories (bounded, DemoWorkspace API only), writes through the active host workspace owner, checkpoints `important-workspace-commit`, and returns provenance without echoing the text.
- UI: invoke result retains the proposal id; a write path + confirm button (disabled until a live proposal exists) writes only on click; cleared on lock, new invoke, and settings close.

## Evidence

```
python3 -m pytest -q (selected files incl. test_provider_invocation.py + test_demo_server.py write-back flow)
# included in the 166-test selected regression run for this slice (see master plan record)

PYTHONPATH=/tmp/opencode/pw python3 tests/demo_browser_e2e.py
# E2E_ALL_OK (23 steps; write-confirm disabled assertion in consent scenario)
```

Gate mapping: owner success/single-use (`test_proposal_confirm_write_success_and_single_use`); write-scope + surviving-consent re-authorization (`test_proposal_write_requires_write_scope_and_surviving_consent`); expiry via injected monotonic advance + write-failure retry (`test_proposal_expiry_and_write_failure_retry`); component validation (`test_proposal_component_validation`); HTTP flow incl. checkpoint advance, exact-byte read-back and replay rejection (`test_provider_write_back_http_flow`); UI markers in the provider UI contract test.

## Limitations

- Whole-file proposal text only (no patch/diff engine); proposals are memory-only (process restart or logout discards them — a deliberate fail-closed bound, documented in the readiness record).
- Real-provider write-back with the live Google model was not exercised in this slice (fake transport at owner/HTTP level; the first real invocation verification is recorded separately).
