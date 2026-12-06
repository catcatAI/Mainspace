# W4.12-A4.0 — Accessibility Navigation Cursor Scope Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — static owner/API scope review only  
**Next:** W4.12-A4.1 — bounded in-process Accessibility Navigation cursor owner

## Findings

1. A2 exposes immutable tree/node refs, logical order, children, typed states and quotas; A3.1 exposes only immutable full snapshots and bounded internal model state, not a public event cursor API.
2. A4.1 will consume explicit full snapshots and perform deterministic full-snapshot rebase; it will not inspect A3.1 private state or add a second event authority.
3. FocusPolicy remains sole keyboard-focus authority; Accessibility cursor is an independent state and never implicitly moves focus.
4. InputRouter/W4.13 owns normalized input/device identity/pointer capture/IME; A4.1 consumes typed navigation requests only.
5. Target owners remain action authorities; A4.1 emits no action requests. A5 owns target revalidation bridge.
6. Audio/W4.14 owns speech/device output; A4.1 emits no announcement intents. A6 owns that bridge.
7. OS SystemRail/SystemTray/recovery landmarks must be supplied as exact trusted node refs; the navigation owner must not fabricate them or rebind by label.
8. Tree generation replacement, stale cursor/tree requests, deterministic fallback, non-wrapping boundaries and bounded replay are frozen in `docs/ACCESSIBILITY_NAVIGATION_CURSOR_SCOPE.md`.

## A4.1 exact allowlist

New: `runtime/accessibility_navigation.py`, `tests/test_accessibility_navigation.py`, `docs/ACCESSIBILITY_NAVIGATION_ARCHITECTURE.md`, `records/W4_12_A4_1_ACCESSIBILITY_NAVIGATION_ACCEPTANCE_2026-12-07.md`.

Documentation tracking only: `plans/MAINSPACE_ACCESSIBILITY_PLAN.md`, `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`, `PROJECT_STATUS.md`, `docs/README.md`, `records/README.md`.

No A2/A3.1/FocusPolicy/InputRouter/WindowManager or existing test modifications. Pure in-process cursor owner only.

## Verification

- Static review only; no runtime/test changes and no pytest/py_compile.
- `git diff --check` and Markdown link audit passed.
- No filesystem/device/process/IPC/network/VM/kernel/hardware operation; no commit/push.

**Acceptance:** A4.0 is ACCEPTED. A4.1 is unblocked only within the exact allowlist above.
