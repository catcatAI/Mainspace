# W7.10 — Demo Release Baseline Definition Record

Date: 2026-12-09
Status: BASELINE DEFINED — NOT RELEASE ACCEPTANCE
Scope: Documentation/governance only. No runtime or test implementation changed.

## Decision

Separated the bounded local software demo into three release tracks:
- Demo A: Local Runnable System, independent of cloud and external AI.
- Demo B: AI-integrated System, requiring accepted OS SecretStore round-trip, explicit data consent and authorized provider invocation.
- Demo C: Public Demonstration Candidate, adding browser E2E, installation/update lifecycle, accessibility/localization and release audit.

This prevents a partially implemented AI/security feature or future hardware integration from silently blocking all local-system progress, while preserving the relevant safety gates for any release that exposes those features.

## Important boundary decisions

- D6.5.1 remains NOT ACCEPTED. Demo A cannot claim recovery works without HTTP route/failure-injection acceptance. A release candidate that excludes recovery must verify both UI and route are disabled/fail-closed; hiding the UI alone is insufficient.
- D6.3 remains an independent Demo B release blocker. No plaintext/environment/YAML/null/in-memory substitute is acceptable.
- D6.4 settings placeholders must be visibly unavailable, not represented as functioning privacy/permission/storage controls.
- Checkpoint is not a complete backup or a power-loss guarantee.
- Current bundled applications are a fixed trusted pilot, not a general app ecosystem.
- Same-UID hostile-process isolation, system-wide resource fairness, installer/update lifecycle and hardware/kernel/driver integration are not to be claimed as completed.
- Demo A/B do not require cloud, AWS E0, VM, hardware boot or kernel/driver work.

## Evidence and existing sources

- Existing W7.10 D0–D5 implementation/acceptance records.
- records/W7_10_D6_CROSS_CUTTING_DEMO_READINESS_GAP_AUDIT_2026-12-09.md
- records/W7_10_D6_5_1_RECOVERY_OWNER_IMPLEMENTATION_PROGRESS_2026-12-09.md
- records/W7_10_D6_3_PROVIDER_SECRETSTORE_IMPLEMENTATION_PROGRESS_2026-12-09.md
- records/W7_10_D6_4_ONBOARDING_SETTINGS_UI_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md
- docs/LOCAL_ACCOUNT_AUTHENTICATION_AND_PROVIDER_CREDENTIAL_ARCHITECTURE.md
- docs/LOCAL_ACCOUNT_RECOVERY_AND_LEGACY_IMPORT_CONTRACT.md

## Not done / not claimed

- No runtime or test changes.
- No HTTP recovery integration tests added or executed.
- No real OS SecretStore write/read/delete performed.
- No browser E2E or installer/update implementation.
- No host/device/hardware/kernel/VM integration.
- No release track accepted.

## Ordering

This baseline is a release-definition artifact under W7.10, not a second global NEXT. The single master-plan NEXT remains D6.5.1 until its acceptance gate is met or the master plan is explicitly rebaselined with dependency-preserving rationale. D6.5.2 remains gated. The next implementation decision must use the A/B/C scope and release blockers defined in docs/MAINSPACE_DEMO_RELEASE_DEFINITION.md.
