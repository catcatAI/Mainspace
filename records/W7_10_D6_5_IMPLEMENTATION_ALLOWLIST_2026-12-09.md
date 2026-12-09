# W7.10-D6.5 Implementation Allowlist

Status: FROZEN FOR D6.5.0 DOCS-ONLY WORK — 2026-12-09
Source review: records/W7_10_D6_5_RECOVERY_LEGACY_BROWSER_SOURCE_READINESS_2026-12-09.md

Current allowed scope:
- D6.5.0 only: documentation contracts, state/schema decision records, acceptance matrix and dependency mapping.
- Allowed files: the D6.5 source-readiness record; this allowlist; a new D6.5.0 contract; plans/MAINSPACE_MASTER_EXECUTION_PLAN.md; PROJECT_STATUS.md; docs/README.md; records/README.md; docs/LOCAL_ACCOUNT_AUTHENTICATION_AND_PROVIDER_CREDENTIAL_ARCHITECTURE.md.
- No runtime, HTTP server, UI, tests or package changes during D6.5.0.

Future slices require a separate exact allowlist:
- D6.5.1 account recovery owner/routes: runtime/local_identity.py, ui/server.py, ui/index.html, focused identity/server tests and its records only.
- D6.5.2 legacy workspace import: runtime/demo_workspace.py only if source review proves necessary; otherwise a new isolated import owner, ui/server.py, ui/index.html, focused import/server tests and records. No mutation/deletion of legacy source paths.
- D6.5.3 browser E2E: test harness and approved browser automation dependencies only after a supported driver path and installation plan are approved. No system package or browser-driver installation is authorized by this record.

Forbidden across D6.5:
- OS keyring/SecretStore live mutation or bypass, real provider API calls, cloud/LAN/SSO, account deletion, destructive legacy migration, importing legacy checkpoints as active, system/Python package installation, hardware/kernel/driver/VM, commit/push.
- No D6.5 slice may waive D6.3 live OS-vault acceptance as a Demo release blocker.

Acceptance for D6.5.0: recovery and migration contracts state owner, schema/version, atomicity, failure/retry/cancel, resource limits, session invalidation, privacy/non-claims and exact tests required by future slices. Runtime changes are prohibited until this contract is reviewed and accepted.
