# W7.10 Demo B — First Real Provider Invocation (Google)

- Date: 2026-12-09
- Status: **VERIFIED (bounded, owner-level execution)** — one authorized real Google call succeeded through the shipped consent+credential+live-transport chain. This verifies the Google shape/model below only; OpenAI/Anthropic live shapes remain stub-verified only.
- Authorization: user saved their own Google credential through the local UI (generation 1, verified by metadata inspection without reading the secret), granted consent `demo-b-first-call` (workspace.read, active) in the UI, and explicitly authorized the minimal prompt below via the session questionnaire. No credential was handled by the agent, printed, or logged.

## Execution

Executed through `ProviderInvocationOwner` with `LiveProviderTransport` (the same gates as the HTTP route, minus the session layer the agent cannot hold):

- Attempt 1: default model `gemini-1.5-flash` → HTTP 404 in 0.17s, sanitized error only. Root cause: that model is shut down (official models page, fetched 2026-12-09, lists `gemini-1.5-flash` under shut-down previous models).
- Fix: default Google model changed to `gemini-3.5-flash-lite` (stable, listed on the official models page as a current fast model; 2.5-flash deprecation notes also route to it). User's running server was restarted gracefully (SIGINT clean shutdown, same data root) to pick up the fixed default.
- Attempt 2 (same authorized prompt/purpose/receipt): **success in 1.57s**, model returned `gemini-3.5-flash-lite`, response text 61 chars identifying as Gemini. No context files were sent; prompt was exactly the authorized sentence.

## Limitations

- Owner-level execution, not a browser HTTP round-trip (the agent hold no user session/password). The HTTP/UI path to the same owner chain is covered by stub tests and the E2E consent scenario.
- One call, one provider, one model. OpenAI/Anthropic request/response shapes and default models remain stub-verified only and may need the same model-id refresh at their first calls.
- Timing is a single-sample observation on this host/network, not a performance benchmark.
