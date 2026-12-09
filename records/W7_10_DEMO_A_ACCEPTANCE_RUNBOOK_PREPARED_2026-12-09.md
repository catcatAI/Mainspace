# W7.10 — Demo A Acceptance Runbook Prepared

Date: 2026-12-09
Status: PREPARED — NOT EXECUTED; NOT RELEASE ACCEPTANCE
Scope: Documentation-only. No runtime or tests changed.

## Work completed

Prepared `docs/MAINSPACE_DEMO_A_ACCEPTANCE_RUNBOOK.md` from the accepted D0–D5 real-host integration evidence, D6.2 authentication/profile boundary, D6.4 onboarding/Settings UI acceptance and the current D6.5.1 recovery gap.

The runbook covers:
- Safe clean-state setup with a unique temporary data root and loopback-only launch.
- First-run registration, login, session reload, logout and private-surface checks.
- Engineering Calculator, Text Editor and File Manager workflows using a shared profile Workspace.
- Checkpoint, orderly shutdown, fresh process restart and data continuity.
- Settings truthfulness and provider-key fail-closed presentation.
- An explicit recovery gate: D6.5.1 must pass HTTP acceptance, or a Demo A candidate must prove both recovery UI and public routes are disabled/fail-closed. Hiding the UI alone is insufficient.
- Evidence bundle, secret redaction, pass/fail rules and separate test-maturity labels.

## Source evidence

- `records/W7_10_D5_LOCAL_DEMO_INTEGRATION_ACCEPTANCE_2026-12-09.md`
- `ui/README.md`
- `records/W7_10_D6_2_HTTP_AUTH_AND_PROFILE_BINDING_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md`
- `records/W7_10_D6_4_ONBOARDING_SETTINGS_UI_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md`
- `records/W7_10_D6_5_1_RECOVERY_OWNER_IMPLEMENTATION_PROGRESS_2026-12-09.md`
- `docs/MAINSPACE_DEMO_RELEASE_DEFINITION.md`
- `records/W7_10_DEMO_CROSS_CUTTING_RELEASE_GAP_MATRIX_2026-12-09.md`

## Not done / not claimed

- The full Demo A runbook was not executed.
- No recovery HTTP tests were added or run; D6.5.1 remains NOT ACCEPTED.
- No provider SecretStore round-trip, browser E2E, installer/update, host-wide network isolation, hardware/kernel/driver/VM work.
- No runtime/test changes, no commit/push.
- The sole master-plan NEXT remains D6.5.1. This runbook is a supporting acceptance artifact, not a second work package.
