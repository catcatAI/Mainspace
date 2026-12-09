# W7.10-D6.5.2 Legacy Workspace Import — Implementation Allowlist

Status: FROZEN BEFORE RUNTIME CHANGES — 2026-12-09
Source review: records/W7_10_D6_5_2_LEGACY_IMPORT_SOURCE_READINESS_2026-12-09.md
Normative contract: docs/LOCAL_ACCOUNT_RECOVERY_AND_LEGACY_IMPORT_CONTRACT.md sections 3-5

Allowed:
- NEW `runtime/legacy_workspace_import.py` — isolated `LegacyWorkspaceImportOwner`: bounded no-follow source preview/copy, canonical manifest + source identity, staged publication through the profile `DemoWorkspace` API, idempotent/uncertain-commit reconciliation, preview registry and receipt.
- `ui/server.py` — private preview/import/cancel routes behind existing session+CSRF gates, per-profile owner wiring/cache (cleared with session state), checkpoint after successful import, HTTP error mapping. No changes to account schema, recovery routes, instance lock or checkpoint formats.
- `ui/index.html` — Settings legacy-import card (availability, preview, explicit import, cancel) with preview state cleared on lock/settings-close; no automatic import and no browser persistence.
- NEW `tests/test_legacy_workspace_import.py` — owner-level limit/fault/idempotency tests on tmp_path fixtures.
- `tests/test_demo_server.py` — HTTP gate/success/cancel tests and UI contract markers.
- D6.5.2 acceptance record, `docs/LOCAL_ACCOUNT_AUTHENTICATION_AND_PROVIDER_CREDENTIAL_ARCHITECTURE.md` progress section, master plan, PROJECT_STATUS, `docs/README.md`, `records/README.md`.

Forbidden:
- Any modification, movement or deletion of the legacy source workspace or legacy checkpoints; any import of legacy checkpoint data.
- Merging into the profile workspace root, overwriting any existing destination path, or following symlinks anywhere in source/destination traversal.
- Browser automation/driver installation (D6.5.3 only, separate gate); SecretStore/keyring/provider operations or external calls; new third-party dependencies; account/workspace schema changes; hardware/kernel/VM work; commit/push.

Acceptance follows the matrix in the source-readiness record. Any file beyond this list requires a revised allowlist before editing.
