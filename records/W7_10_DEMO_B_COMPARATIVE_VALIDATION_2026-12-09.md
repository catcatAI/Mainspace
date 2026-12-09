# W7.10 Demo B — Comparative Validation (Protocol + Native Arm)

- Date: 2026-12-09
- Status: **PROTOCOL RECORDED; GATE NOT PASSED** — the native arm is measured; the IDE-AI and external-AI+VM arms are blocked on environments this session does not have (no IDE client is installed on the host; no VM approval/environment exists). No superiority claim is made.

## Protocol (same task across arms)

Task: "Say hello and identify yourself in one sentence." (no workspace context), plus the follow-up task defined for the write-back slice: draft a short reply file and write it after confirmation.

Metrics per arm: task completion, user steps (counted UI actions), wall-clock latency, recovery behavior (retry after induced failure), context continuity (same workspace file read), authorization clarity (what the user had to approve), data movement (what left the machine).

## Native arm (measured 2026-12-09)

- First real Google call via consent+credential gates: success, model `gemini-3.5-flash-lite`, 1.57s elapsed, 61-char response (see `records/W7_10_D6_7_FIRST_REAL_CALL_2026-12-09.md`).
- User steps for that call in the product UI: save key (1), grant consent (purpose/scope/duration + 1 click), invoke (prompt + 1 click) = authorize-before-send is explicit and revocable; nothing is sent on login or key-save.
- Fake/stub arm timings are not comparable evidence and are excluded from latency claims.

## Blocked arms

- **IDE-built-in AI arm**: no IDE client (code/codium/cursor/windsurf/intellij) is installed on this host (checked `which` 2026-12-09); measuring one requires the user to provide that environment and the same task/prompt.
- **External-AI + VM/remote-desktop arm**: requires a disposable VM with its own approval/resources (W7.4/W7.5 gates) plus a remote-desktop operator path; not attempted and not approximated.
- Until both arms are measured with the same task, RG-19 stays open and no comparative-superiority statement is supportable.
