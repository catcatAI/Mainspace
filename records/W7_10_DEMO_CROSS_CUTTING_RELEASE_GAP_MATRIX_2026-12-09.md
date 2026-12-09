# W7.10 Demo Cross-Cutting Release Gap Matrix

Date: 2026-12-09
Status: INITIAL SOURCE-BACKED MATRIX — NOT RELEASE ACCEPTANCE
Authority: `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
Definition: `docs/MAINSPACE_DEMO_RELEASE_DEFINITION.md`

## Reading rules

- "Implemented/accepted" is bounded to the cited slice; it is not a claim of complete product behavior.
- Unit/focused tests, HTTP integration, browser E2E and host/device integration are distinct evidence levels.
- A row may affect more than one release track; the release-specific handling is stated explicitly.
- Unknown or untested behavior stays OPEN_QUESTION or COVERAGE_GAP; it is not silently passed.
- The sole global NEXT remains the master-plan candidate. This matrix does not create another NEXT.

## Matrix

| ID | User-visible consequence / gap | Track | Owner / source | Evidence and current maturity | Classification | Acceptance / closure condition | Status |
|---|---|---|---|---|---|---|---|
| RG-01 | First launch and local runtime startup may fail without clear recovery guidance | A | W7.10 D0–D5; `runtime/demo_host.py`; `ui/server.py`; `docs/MAINSPACE_DEMO_A_ACCEPTANCE_RUNBOOK.md` | D0–D5 local runtime pilot accepted; real loopback smoke and clean restart recorded; current manual runbook prepared but not executed | REQUIRED_FOR_A | Execute clean-state launch, first-run, startup failure, shutdown and restart script on supported host; record evidence | PARTIAL: pilot accepted; runbook prepared, execution/release evidence open |
| RG-02 | Registration/login/session/profile boundary could expose private workspace if broken | A | D6.1/D6.2; `runtime/local_identity.py`; `ui/server.py` | D6.1/D6.2 bounded owner + HTTP auth accepted; selected regression and loopback smoke | REQUIRED_FOR_A | Verify register/login/logout/lock, private route denial, profile/generation binding and stale session rejection in release script | ACCEPTED bounded slices; release-level script open |
| RG-03 | Recovery UI/routes may promise recovery without HTTP lifecycle evidence | A if recovery exposed | D6.5.1; `runtime/local_identity.py`; `ui/server.py`; `ui/index.html` | 50 selected owner/server tests pass; source review hardened startup/teardown cleanup, maps stale-reset CAS conflict to 409, and corrected UI messaging when reset succeeds but bootstrap refresh fails; new recovery routes still have no dedicated HTTP fault-injection suite | RELEASE_BLOCKER if exposed; otherwise exclude safely | Complete recovery HTTP matrix, including auth/CSRF, success, Host cleanup failure, commit failure/uncertainty, revocation and cleanup-failed private gate; or prove UI and public routes both fail-closed in A candidate | OPEN; D6.5.1 NOT ACCEPTED |
| RG-04 | Provider credentials cannot yet be safely persisted on the supported OS | B | D6.3; `runtime/secret_store.py`; `runtime/provider_connections.py` | Fake-backend and HTTP selected tests; declared backend loads, but actual vault round-trip was blocked and not executed | RELEASE_BLOCKER for B | Explicit supported-OS Vault write/read/delete of one temporary random secret, verify fail-closed when unavailable; no fallback | OPEN; Demo B blocked |
| RG-05 | API-key presence must not be mistaken for permission to disclose user data | B | D6.0 architecture; provider/consent owners not complete | Architecture requires separate purpose/recipient consent; no accepted end-to-end invocation/consent workflow | REQUIRED_FOR_B | Consent receipt binds user, purpose, recipient/provider, data scope, expiry/revocation; no provider call without explicit authorization | NOT IMPLEMENTED / OPEN |
| RG-06 | Settings placeholders could be mistaken for active privacy/permission/storage controls | A | D6.4; `ui/index.html` | Bounded Settings UI accepted; privacy/permissions/storage/accessibility categories are placeholders | REQUIRED_FOR_A | Every visible setting must be functional or explicitly disabled/unavailable with truthful explanation | PARTIAL; UI accepted, placeholder disclosure to verify |
| RG-07 | Workspace ownership and file operations may permit cross-profile or out-of-bounds access | A | D1.3/D6.2; `runtime/demo_workspace.py`; `runtime/demo_host.py` | Bounded workspace owner, dirfd/no-follow controls, profile-generation binding and selected tests accepted | REQUIRED_FOR_A | Release script verifies path bounds, quotas, profile isolation, restart persistence and rejected traversal/special entries | ACCEPTED bounded owners; integrated release script open |
| RG-08 | Checkpoint could be mistaken for backup or power-loss-safe storage | A | D4/D5; `runtime/demo_checkpoint.py` | Checkpoint/autosave and clean restart accepted; cross-process/power-loss durability explicitly not proven | ACCEPTED_LIMITATION for A | Document exact save cadence, last-known-good behavior and tested restart boundary; never label checkpoint a complete backup | ACCEPTED limitation; user-facing disclosure required |
| RG-09 | Bundled apps work, but arbitrary application installation/compatibility is not provided | A | D3.1/D3.2; app registry and bundled app modules | Three fixed trusted apps accepted in local pilot | ACCEPTED_LIMITATION for A | Demonstrate core functions of the three apps; classify other apps as unsupported/not yet supported | ACCEPTED bounded pilot |
| RG-10 | App crash or stop may affect unrelated apps or leave state ambiguous | A | D2/D3/D5; Demo Host and app lifecycle | Host/app lifecycle bounded tests and D0–D5 integration acceptance | REQUIRED_FOR_A | Inject app-specific failures; verify clear state, stop/restart and unaffected app/workspace behavior | PARTIAL; cross-app fault matrix open |
| RG-11 | No complete backup/export/restore or account deletion/password-change lifecycle | C / post-Demo unless A use case requires | Post-Demo hardening; account lifecycle owners | Cross-cutting audit identifies absence; no accepted implementation | DEFERRED_POST_DEMO | Define data portability/deletion and recovery contract before claiming it | NOT IMPLEMENTED |
| RG-12 | Browser E2E may reveal UI/session issues not covered by owner tests | C | D6.5.3; browser test environment | Firefox exists; supported browser driver/automation not installed; no browser E2E | REQUIRED_FOR_C | Supported automation setup separately approved; test first-run, login, settings, app workflow, recovery and logout | NOT STARTED |
| RG-13 | Installer/launcher/update/rollback/uninstall lifecycle is incomplete | C; A uses documented local launch | W7.10 packaging | Demo currently uses local Python entry point; no accepted installer/update lifecycle | REQUIRED_FOR_C | Clean install, upgrade, rollback, uninstall, user-data preservation and failed-update recovery | NOT IMPLEMENTED |
| RG-14 | Accessibility/localization may be incomplete in the actual UI despite software contracts | C; basic usability required for A | W4.10–W4.12 and W7.10 UI | Bounded accessibility/theme/input software owners accepted; no full browser/screen-reader/localization acceptance | REQUIRED_FOR_C | Test actual UI keyboard/focus/semantics, screen reader, contrast, reduced motion and supported language flows | COVERAGE_GAP |
| RG-15 | Diagnostics/events may expose private data or lack retention controls | A for safe diagnostics; C for full policy | D6.2 private route gates; D6.4 settings; observability owners | Private route auth was hardened; complete diagnostics redaction/retention/export policy not accepted | REQUIRED_FOR_A (privacy boundary); C full policy | Verify unauthenticated denial, sensitive-data redaction, bounded retention and truthful user-facing diagnostic controls | PARTIAL / OPEN |
| RG-16 | CPU/memory/disk-bandwidth starvation may degrade system responsiveness | A bounded responsiveness; broader fairness post-Demo | ResMgr/resource governance and Demo apps | Request/workspace bounds exist; no system-wide app CPU/memory/disk-bandwidth enforcement integrated | DEFERRED_POST_DEMO unless A tests expose starvation | Measure bounded workloads; disclose no OS-wide fairness guarantee; future owner must define admission/quotas | OPEN limitation |
| RG-17 | Local profile isolation is not protection from hostile same-UID processes | A single-user bounded demo | OS security boundary | Loopback and file permissions; no same-UID hostile process isolation | ACCEPTED_LIMITATION for A | Explicitly disclose threat model; never claim multi-user OS security | ACCEPTED limitation |
| RG-18 | Mainspace does not yet provide native AI collaboration or a complete persistent AI lifecycle | B | W5 Unified AI; W5.0–W5.9 | State Container initial contract only; lifecycle, neural core, provider adapters and end-to-end integration incomplete | REQUIRED_FOR_B | One complete authorized AI workflow with scoped context, reviewed writes, provenance, cancellation/revocation and persistent result | NOT IMPLEMENTED / OPEN |
| RG-19 | Mainspace's advantage over IDE AI or external AI+VM is not yet measured | B | W7.10 comparative validation; R-AI-002/003/004 | No accepted controlled comparative workload record | REQUIRED_FOR_B | Same-task comparison measuring user steps, latency, context continuity, authorization, data movement and recovery | NOT STARTED |
| RG-20 | Release may contain licensing, dependency, secret-history or asset provenance issues | C | W7.7 release audit | W7.7 remains blocked until release audit | REQUIRED_FOR_C | License/third-party/assets/secrets/dependencies/history/tests audit with closure evidence | NOT STARTED |
| RG-21 | Native boot, hardware display/input/audio/storage and kernel/driver support are absent | Post-Demo W8 | W8.1–W8.6; R-HW-001 | No hardware integration; existing host OS remains hardware owner | DEFERRED_POST_DEMO | Separate equipment, risk assessment and explicit approval; not a Demo A/B prerequisite | DEFERRED / NOT AUTHORIZED |
| RG-22 | Legacy pre-account workspace may be misassigned if imported automatically | A only if legacy data import is exposed | D6.5.0 contract; D6.5.2 implementation | Copy-only import contract accepted; implementation not started and gated by D6.5.1 | RELEASE_BLOCKER if import exposed | Explicit user-selected copy-only import, source untouched, limits enforced, staged publish and failure/retry tests | NOT IMPLEMENTED; D6.5.2 gated |

## Current priority interpretation

1. Keep D6.5.1 as the sole global NEXT until its HTTP acceptance gate is resolved. Do not start D6.5.2 before that gate.
2. In parallel only where the master plan permits, prepare a Demo A acceptance script and release documentation without changing runtime or bypassing D6.5.1.
3. Keep Demo A offline and exclude external AI credential use until D6.3 is accepted.
4. Demo B cannot be called complete until both the actual SecretStore gate and an end-to-end authorized AI workflow are accepted.
5. Demo C and W8 work must not be pulled into Demo A/B merely because they are desirable.

## Evidence references

- `records/W7_10_D5_LOCAL_DEMO_INTEGRATION_ACCEPTANCE_2026-12-09.md`
- `records/W7_10_D6_0_LOCAL_ACCOUNT_AUTHENTICATION_AND_SECRETSTORE_ARCHITECTURE_REVIEW_2026-12-09.md`
- `records/W7_10_D6_3_PROVIDER_SECRETSTORE_IMPLEMENTATION_PROGRESS_2026-12-09.md`
- `records/W7_10_D6_4_ONBOARDING_SETTINGS_UI_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md`
- `records/W7_10_D6_5_1_RECOVERY_OWNER_IMPLEMENTATION_PROGRESS_2026-12-09.md`
- `records/W7_10_D6_CROSS_CUTTING_DEMO_READINESS_GAP_AUDIT_2026-12-09.md`

No runtime/test changes are made by this matrix. It is a source-backed planning inventory and must be updated when new implementation evidence arrives.
