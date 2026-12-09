# W7.10-D6.5.1 Implementation Allowlist

Status: FROZEN BEFORE RUNTIME CHANGES — 2026-12-09
Source review: records/W7_10_D6_5_1_RECOVERY_OWNER_SOURCE_READINESS_2026-12-09.md
Normative contract: docs/LOCAL_ACCOUNT_RECOVERY_AND_LEGACY_IMPORT_CONTRACT.md

Allowed:
- runtime/local_identity.py — strict v1/v2 account schema, atomic update/CAS, recovery enrollment and prepared single-use password reset.
- ui/server.py — authenticated enrollment and public bootstrap-CSRF recovery reset routes; Host cleanup before commit; session/CSRF/provider-owner/cookie invalidation.
- ui/index.html — Settings recovery enrollment/one-time code display and public login recovery form.
- tests/test_local_identity.py and tests/test_demo_server.py — focused owner/HTTP/fault-injection tests.
- D6.5.1 records, D6 architecture/contract docs, master plan, status and README indexes.

Forbidden:
- Any legacy workspace/checkpoint import; D6.5.2 only.
- Browser automation dependency installation; D6.5.3 only and requires separate approval.
- SecretStore/keyring/DBus operations, provider API calls, external network, system/package changes, cloud/LAN/SSO, hardware/kernel/driver/VM, destructive migration, commit/push.

Acceptance follows section 4 of the source-readiness record. Any new runtime file or API beyond this list requires a revised allowlist before editing.


## Revision 1 — installation-wide instance lock prerequisite (2026-12-09)

The original frozen list remains in force, with this narrowly additive allowance:
- `ui/server.py`: implement the canonical-state-root exclusive instance lock and ordered lifecycle acquire/rollback/release.
- `tests/test_demo_server.py`: focused in-process and subprocess lock/lifecycle tests, including crash release, constructor rollback and cleanup-failure retention.
- `docs/D6_5_1_INSTALLATION_INSTANCE_LOCK_DECISION.md`, `records/W7_10_D6_5_1_INSTANCE_LOCK_SOURCE_REVIEW_2026-12-09.md`, source-readiness/progress records, master plan, PROJECT_STATUS and existing README indexes.

No new runtime module, third-party dependency, account schema/CAS redesign, database, external lock service, network filesystem support, or platform/system installation. POSIX `fcntl.flock` and Windows `msvcrt.locking` are the selected standard-library mechanisms. Current Linux tests can verify Linux only; Windows/macOS require their own execution evidence. This revision does not waive the still-missing recovery HTTP/failure-injection tests or any execution safety gate.
