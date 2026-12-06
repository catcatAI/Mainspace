# W4.11-D3D0 — Capability Policy Owner Scope Acceptance

**Date:** 2026-12-06
**Result:** ACCEPTED — exact pure-software D3D1 scope
**Next:** W4.11-D3D1 — Capability Policy adapter/rules implementation
**Hardware/backend:** NOT AUTHORIZED

## 1. Static review

Reviewed PolicyModule, PolicyReply, DecisionSink, WindowManager CapabilityDecision/CapabilityId, WorkspaceDecision/WorkspaceCapabilityId, consumer guards and prior policy ownership findings.

Findings:
- PolicyModule remains the only existing canonical policy authority.
- PO_WINDOW_* and PO_WORKSPACE_* are not implemented and correctly DEFER as unknown PO points.
- PolicyReply is a legacy string reply and lacks typed requester/subject/request binding and policy generation.
- WindowManager and WorkspaceService already enforce exact typed decision binding and policy-generation freshness.
- Path-backed PolicyModule decision sinks can write files; pure tests must use PolicyModule(None).
- Unknown non-PO point names currently default ALLOW. The new adapter is restricted to registered PO_* capability IDs and must never pass unvalidated point strings.

## 2. Accepted D3D1 design

- Extend PolicyModule as the single policy authority with stable owner_id, exact in-memory capability grants/denials and monotonic policy generation.
- Add a narrow PolicyCapabilityAdapter that converts typed WindowManager/Workspace requests into allowlisted PolicyModule queries and maps replies to the exact consumer decision classes.
- Grant matching binds requester owner/generation, capability ID, subject owner/ID/generation. No wildcards or implicit trust.
- Only exact grant ALLOW/DENY; missing or unknown grants DEFER.
- Policy generation advances on effective grant/revoke and execution trust/deny state changes. Old consumer decisions are fenced through existing generation update APIs.
- ALLOW_ONCE maps to DEFER until a separate single-use protocol exists. Legacy ttl_ms is not authorization expiry.
- PolicyModule(None) and in-memory sinks only for D3D1 tests; no path-backed evidence or persistence.

Exact contract and source/test allowlist: docs/CAPABILITY_POLICY_OWNER_SCOPE.md.

## 3. Exact D3D1 allowlist

Allowed: runtime/policy.py (narrow capability grant/generation extension), new runtime/policy_capability.py, new tests/test_policy_capability.py, architecture/plan/status/acceptance/index documentation.

Read-only: WindowManager model/runtime, Workspace service, resmgr_evidence, selected WindowManager/Workspace tests and tests/test_policy.py (static compatibility only).

No consumer schema/reducer edits, no Mainspace Gate/L5/filesystem/Supervisor/Graph/Input/Display/Presentation integration, no persistent grant store, JSONL file-backed tests, IPC, process, network, device, kernel, VM/Guest or hardware.

## 4. Safety

D3D0 is documentation/static-source review only. No PolicyModule rule or grant code was changed or executed. No filesystem, process, network, display probe, device, kernel, VM/Guest/KVM, GPU/display/audio/input hardware, firmware/driver or physical storage operation. Local Codebuff automation created commit a6d2339 for this package. The local branch is 11 commits ahead of origin/master; no push, reset, rebase or history rewrite was performed in this work session. A-grade daily-host protection preserved.
