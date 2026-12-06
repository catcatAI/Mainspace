# W4.12-A5.1 — Typed Assistive Action Bridge Acceptance

**Date:** 2026-12-07  
**Status:** ACCEPTED — bounded protocol/reference bridge only  
**Implementation:** runtime/accessibility_action_bridge.py  
**Tests:** tests/test_accessibility_action_bridge.py  
**Architecture:** docs/ACCESSIBILITY_ASSISTIVE_ACTION_ARCHITECTURE.md

## Delivered

Added immutable assistive-action/1 request, policy decision, resolved-target, target-ack and bridge-ack records plus a per-session SemanticActionBridge.

The bridge is bound to the canonical A3.1 SemanticTreeOwner and reads its current snapshot internally. It validates exact tree/node/action membership, binds requester identity/generation, derives request identity from monotonic sequence, computes a canonical SHA-256 fingerprint, and applies bounded idempotency/in-flight/receipt admission and action identity/parameter size checks. It rechecks the canonical tree revision and exact action immediately before dispatch.

Only ACTIVATE can enter the target-port path. The resolved target must carry an exact shared WindowRef matching owner/object/generation. Policy decisions must bind the exact request, requester, target and PO_WINDOW_ACTIVATE; DENY/DEFER/malformed decisions and exceptions fail closed. Target acknowledgements are typed and exact-bound; no success is synthesized. External ports execute outside bridge locks.

## Acceptance evidence

- python3 -m pytest -q tests/test_accessibility_action_bridge.py: **13 passed**.
- python3 -m py_compile runtime/accessibility_action_bridge.py tests/test_accessibility_action_bridge.py: passed.
- git diff --check: passed at implementation checkpoint; repeated after documentation/index updates.
- Test fixtures cover exact dispatch/pass-through, unconfigured unavailable, deny/defer, unsupported action, exact replay/conflicting key, sequence high-water, current tree revision change, target mismatch, malformed acknowledgement, bounded receipt backpressure and session isolation.

## Explicit limitations / not accepted

No production trusted WindowRef resolver or WindowManager adapter currently exists. Consequently the bridge is not yet wired to WindowManagerService.activate_window; no live ACTIVATE operation is claimed. Policy/target ports in tests are fakes and do not establish real PolicyModule authorization. The bridge does not orchestrate Workspace prerequisites or FocusPolicy transfer. Other semantic action kinds remain unavailable. Deadline is a bounded budget contract only, not cancellation/preemption. No cross-owner atomicity, platform accessibility, InputRouter, Audio, Privacy/Consent runtime, IPC, process, filesystem, persistence or hardware behavior is claimed.

This package accepts the bridge protocol and fail-closed reference implementation, not production assistive action execution.

## Scope and repository hygiene

Only the A5.1 allowlist was modified:
- New runtime and focused test modules.
- New architecture and acceptance documents.
- Accessibility/master plans, project status and docs/records indexes.

No existing A2/A3.1/A4.1 tree/navigation code, WindowManager/Workspace/Policy/Focus owner, shared contract or existing test module was modified. No commit, push, reset, rebase or history rewrite was performed.

## Next

**W4.12-A5.2 — Trusted WindowRef resolver and WindowManager activation adapter scope review (static/API review first).** If no canonical resolver or safe existing API path is found, keep live activation blocked and scope the missing owner export separately.
