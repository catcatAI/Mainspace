# W4.11-D3E0 — FocusPolicy Owner Scope Review

**Date:** 2026-12-06
**Result:** ACCEPTED — static review complete; implementation BLOCKED pending shared FocusTarget contract
**Next:** W4.11-D3E0A — FocusTarget / FocusScope shared contract extension scope review
**Hardware/backend:** NOT AUTHORIZED

## 1. Static review

Reviewed shared FocusRequest/FocusOutcome, WindowManager activation and outcome validation, FakeFocusPolicy replay, legacy InputRouter/DisplayBroker focus fields, Spatial State & Focus semantics, canonical owner matrix and WindowManager architecture.

Findings:
- No canonical FocusPolicy runtime exists.
- WindowManager correctly emits focus requests and validates separate focus outcomes.
- Existing FocusRequest/FocusOutcome can identify only WindowManager-owned WindowRef targets.
- Spatial State & Focus requires SystemTray and OS safe-anchor focus targets owned by OS Shell. The current WindowRef-only contract cannot represent them without owner/identity misuse.
- Focus restoration token and modal FocusScope are semantic requirements but have no shared typed values.
- InputRouter and DisplayBroker retain legacy mutable focus; both remain outside this work package and require W4.13 migration.

## 2. Accepted decision

FocusPolicy remains the sole global keyboard-focus authority. It consumes WindowManager state and trusted Shell focus-scope snapshots, then returns typed decisions. It does not own WindowManager state, Shell surface lifecycle, pointer capture, normalized input, Accessibility cursor or Presentation continuity.

D3E1 implementation is deliberately blocked until a new neutral shared contract can represent both WindowManager windows and OS Shell focus targets.

Exact review and sequencing: docs/FOCUS_POLICY_OWNER_SCOPE.md.

## 3. Safety

D3E0 was documentation/static-source review only. No runtime code, tests, InputRouter or DisplayBroker files were changed or executed. No filesystem, process, network, display probe, device, kernel, VM/Guest/KVM, GPU/display/audio/input hardware, firmware/driver or physical storage operation. Local Codebuff automation created commit 89b448b for this package. The local branch is 11 commits ahead of origin/master; no push, reset, rebase or history rewrite was performed in this work session. A-grade daily-host protection preserved.
