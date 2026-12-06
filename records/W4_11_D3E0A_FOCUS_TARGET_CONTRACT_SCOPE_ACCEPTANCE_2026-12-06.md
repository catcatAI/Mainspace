# W4.11-D3E0A — FocusTarget / FocusScope Shared Contract Scope Acceptance

**Date:** 2026-12-06
**Result:** ACCEPTED — exact additive D3E0B shared-contract scope
**Next:** W4.11-D3E1 — FocusPolicy pure software owner
**Hardware/backend:** NOT AUTHORIZED

## 1. Static design decision

Existing FocusRequest/FocusOutcome target only WindowRef, but accepted focus semantics require OS Shell surfaces (SystemTray and safe focus anchor). Existing state contract also requires modal scope and bounded restoration tokens without shared typed values.

D3E0A freezes an additive neutral contract:
- FocusTargetKind/FocusTargetRef for WindowManager windows and OS Shell surfaces;
- FocusScopeKind/FocusScopeSnapshot for immutable Shell-owned modal/eligible/allowed target context;
- FocusTransitionIntent/FocusTransitionRequest for request identity, requester, source revision and scope binding;
- FocusTransitionOutcome for exact request/source/scope/policy generation binding using existing FocusOutcomeKind;
- FocusRestorationToken for identifier-only, generation-fenced focus restoration.

## 2. Compatibility

Existing FocusRequest, FocusOutcome and FocusOutcomeKind remain unchanged. WindowRef may be adapted to/from a WINDOW FocusTargetRef only. SHELL_SURFACE is never coerced to WindowRef. Generic Shell focus outcomes do not pass through WindowManager.apply_focus_outcome.

Exact contract, import direction and D3E0B allowlist: docs/FOCUS_TARGET_CONTRACT_EXTENSION_SCOPE.md.

## 3. Safety

D3E0A is documentation/static design review only. No shared type or runtime code was changed. No tests, filesystem, process, network, display probe, device, kernel, VM/Guest/KVM, GPU/display/audio/input hardware, firmware/driver or physical storage operations. Local Codebuff automation created commit c703df7 for this package. The local branch is 11 commits ahead of origin/master; no push, reset, rebase or history rewrite was performed in this work session. A-grade daily-host protection preserved.
