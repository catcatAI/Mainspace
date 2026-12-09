# W7.10-D6.8 Provider Proposal Write-Back — Source Readiness

- Date: 2026-12-09
- Status: SOURCE REVIEW COMPLETE; IMPLEMENTATION ALLOWLIST FROZEN (companion record)
- Predecessors: D6.6 consent/invocation accepted bounded; D6.7 live transport accepted bounded (stub-verified); first real Google call verified 2026-12-09 (gemini-3.5-flash-lite, see acceptance addendum).
- Demo B gate addressed: proposed edits must be previewed/confirmed before execution, with execution provenance retained.

## Exact source findings

- `ProviderInvocationOwner.invoke()` returns proposal-grade text but retains nothing server-side; Settings shows the returned text only. There is no write-back path, proposal id, or confirmation step, and `workspace.write` consent scope currently authorizes nothing.
- The invocation owner is cached per profile on the server and cleared with session state (logout/reset/coordinator), so an in-memory proposal store on that owner naturally dies with the session — acceptable and documented for this slice.
- Workspace writes in the product go through `DemoWorkspace.write_file` (temp+fsync+replace, parent fsync, 1 MiB cap) followed by checkpoint `important-workspace-commit` on mutating routes. A write-back must reuse exactly that path, never raw filesystem writes.
- Consent re-authorization at write time is possible with the existing `authorize(provider, purpose, {workspace.write}, receipt_id)` API; revocation/expiry between invoke and confirm is therefore enforceable.

## Design decisions for this slice

1. The invocation owner stores each successful invocation as a single-use proposal (`proposal-{hex}`, provider/purpose/receipt/model/text, monotonic expiry 10 minutes, consumed flag) in a bounded in-memory store (max 16 live proposals; expired/consumed pruned on access, oldest evicted when full). `InvocationResult` gains `proposal_id`.
2. `confirm_write(proposal_id, target_components, write_fn)` re-authorizes consent for `workspace.write` against the proposal's own receipt, validates target components (non-empty, safe names, no separators/dot segments), encodes the exact proposal text as UTF-8, and calls the injected `write_fn(components, data)` — the server supplies a closure over the active host's DemoWorkspace. The proposal is marked consumed only after a successful write; unknown/expired/consumed proposals fail closed.
3. New private route `POST /api/providers/write-proposal {proposal_id, path_components}` reuses existing session+CSRF gates, resolves the profile snapshot, delegates to the invoker, then checkpoints (`important-workspace-commit`) and returns provenance (proposal id, provider, model, receipt id, destination relative path, bytes written). No proposal text is echoed back.
4. UI: the invoke result panel gains a write-back path input (default empty) and confirm button, enabled only while a fresh proposal lives in page memory; the proposal id is cleared on lock, on a new invoke attempt, and after a successful write. Copy states the proposal expires and that nothing is written without confirmation.
5. Threat-model note (bounded): within one authenticated session the confirming user can edit the displayed proposal text in their own browser before confirming; the server writes the stored proposal text, not browser-supplied text, so the written bytes always equal the provider-returned bytes for that proposal id. Cross-session proposals do not exist (owner cache cleared on logout/reset).

## Acceptance matrix to execute

- Owner: invoke→confirm writes exact proposal bytes via injected write_fn; second confirm denied; expired proposal denied (injected monotonic advance); revoked/expired consent between invoke and confirm denied with no write; read-only consent (no workspace.write) denied at confirm; unsafe/empty components denied with no write; write_fn failure leaves proposal unconsumed for retry; result carries proposal_id.
- HTTP: grant scopes [read, write] → fake invoke → write-back → file readable via workspace route with exact text + checkpoint advances; replay same proposal → 400; revoke between invoke and write-back → 403 consent_revoked and no file.
- Browser: write-back controls present and confirm disabled before any proposal (real-server E2E cannot reach proposal creation without a credential, so UI presence/state only).

## Explicit exclusions

- No automatic write-back from invocation output; no patch/diff engine (whole-file proposal text only); no cross-session or on-disk proposals; no destructive/multi-file writes; no external call in tests (fake transport + loopback stub only).
