# Mainspace Demo Release Definition

Date: 2026-12-09
Status: BASELINE DEFINED — Demo A ACCEPTED bounded 2026-12-09 (Linux, automated browser E2E + clean-restart evidence; killed-process runtime.lock limitation disclosed); Demo B/C NOT ACCEPTED
Authority: plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
Purpose: Separate the runnable local software demo from AI-integrated and public-release claims. This document defines release scope and gates; it does not mark implementation complete.

## 1. Release tracks

### Demo A — Local Runnable System

Purpose: prove that Mainspace can be started from an existing host OS and can provide a coherent, useful, persistent local application environment without requiring cloud services or external AI.

Required:
- Local launch from the supported development/demo host; clear startup failure and shutdown behavior.
- First-run account initialization, local registration/login/logout/lock, one stable UserProfile ↔ PersonalAI pair, and profile/generation-bound private workspace.
- Mainspace-owned application registration and lifecycle for the currently bundled trusted applications: Engineering Calculator, Text Editor, File Manager.
- Core application functions work; failures are visible and do not silently corrupt unrelated application/workspace state.
- Workspace/file operations obey documented bounds and ownership; no cross-profile data access.
- Save/checkpoint/autosave behavior and restart recovery are demonstrated with explicit durability limits.
- Settings clearly distinguish implemented controls from placeholders; no inert control may imply an effective security/privacy setting.
- A fixed end-to-end acceptance script can be run from a clean demo state without developer-only manual repair.
- Installation/launch prerequisites, supported host environment, known limitations and recovery instructions are documented.

Demo A exclusions:
- No cloud account, cloud synchronization, multi-user isolation against hostile same-UID processes, or mandatory external AI.
- No claim of general Windows/Linux application compatibility, app sandboxing, native OS boot, kernel/driver/GPU/display/audio device integration, or power-loss durability beyond tested guarantees.
- Account recovery became claimable only when D6.5.1 passed its HTTP route/failure-injection gate; that gate passed 2026-12-09 within bounded Linux scope (see `records/W7_10_D6_5_1_RECOVERY_HTTP_AND_INSTANCE_LOCK_ACCEPTANCE_2026-12-09.md`). Windows/macOS instance-lock execution remains pending and must not be claimed; real-browser E2E was executed 2026-12-09 (D6.5.3 bounded acceptance, headless Chromium) and Demo A was accepted bounded on that evidence — neither is a human manual run or a Demo C claim. If recovery is excluded from a release candidate, both its UI entry and public route must be demonstrably disabled/fail-closed in that candidate; merely hiding a button is insufficient.
- Provider key management may appear as an unavailable/disabled capability, but must not accept or persist a credential through an unaccepted SecretStore path.

Demo A acceptance gates:
A1. Supported-host launch/shutdown and clean first-run path.
A2. Register → login → use apps → save/checkpoint → logout/lock → restart → login → verify data continuity.
A3. Profile/generation isolation and private-route authorization.
A4. App lifecycle and core functions for each bundled app, including error paths.
A5. Workspace/file bounds, persistence and checkpoint behavior; explicit crash/restart cases.
A6. Settings and UI truthfulness: no fake toggles, no hidden security assumptions.
A7. Exact acceptance script, focused regression suite, syntax/compile checks and clean diff validation; evidence records distinguish unit, HTTP integration, browser E2E and host integration maturity.
A8. Release notes, prerequisites, known limitations, diagnostic/support instructions.

### Demo B — AI-integrated System

Purpose: demonstrate a useful AI-native workflow, not merely a chat box or API-key form.

All Demo A gates remain required. Additional requirements:
- D6.3 OS SecretStore real write/read/delete round-trip accepted for the declared supported platform; no plaintext, environment, YAML, null or in-memory fallback presented as secure persistence.
- Provider connection metadata and secret references remain separated; credential inputs remain write-only.
- Explicit per-purpose/recipient data disclosure consent is distinct from possession of an API key.
- External provider invocation occurs only after explicit user authorization; cancellation/revocation and failure are observable.
- AI context access is profile/workspace scoped and bounded; reads/writes are attributable and reviewable.
- Proposed edits or destructive actions are previewed/confirmed according to capability policy; execution results and provenance are retained.
- At least one complete, reproducible workflow demonstrates AI collaboration with a bundled application and persisted workspace data.
- Provider outage, timeout, invalid credential, revoked permission, partial output and cancellation paths are tested.

Demo B comparative proof:
- Compare the same task and workload against (1) an AI feature inside a conventional IDE/product, (2) external AI operating through a VM/remote desktop, and (3) Mainspace native application/context integration.
- Record task completion, user steps, latency, recovery behavior, context continuity, authorization clarity and data movement. Do not claim superiority without measured evidence.

### Demo C — Public Demonstration Candidate

All Demo A and B gates remain required, plus:
- Browser E2E for first-run, login/logout, settings, app workflow and recovery flows.
- Installation/update/rollback/uninstall lifecycle and supported-host matrix.
- Accessibility/localization checks on the actual UI, not only contract-level tests.
- Diagnostics privacy/retention/export policy and release audit for licenses, third-party assets, secrets, dependencies and repository history.
- Repeatable clean-environment demonstration and known-issues disclosure.

Demo C is a public demonstration candidate, not an Alpha or complete OS claim.

## 2. Cross-cutting scope classification

Every discovered item must be classified as one of:
- RELEASE_BLOCKER: failure would make the claimed release unsafe, unusable or misleading.
- REQUIRED_FOR_A / REQUIRED_FOR_B / REQUIRED_FOR_C: release-specific acceptance requirement.
- DEFERRED_POST_DEMO: useful but not required for the bounded release; explicitly disclose.
- ACCEPTED_LIMITATION: known and bounded limitation, with evidence and user-facing disclosure.
- OPEN_QUESTION: evidence or product decision is insufficient; do not silently classify as complete.

Do not equate implementation with acceptance. Use separate states: NOT IMPLEMENTED, IMPLEMENTED, UNIT-TESTED, HTTP-INTEGRATION-TESTED, BROWSER-E2E-TESTED, HOST-INTEGRATION-TESTED, ACCEPTED (bounded scope).

## 3. Cross-cutting domains that must be inventoried

- First-run/onboarding and account lifecycle.
- Identity, PersonalAI pairing, profile generation, session, lock/logout and recovery.
- Provider settings, SecretStore, consent, invocation and revocation.
- Workspace ownership, file operations, quotas, persistence, checkpoint, backup/export and restore.
- Application registration, launch/stop/failure, app compatibility and update.
- UI shell, input, accessibility, localization, settings truthfulness and diagnostics.
- Resource limits, disk-space pressure, bandwidth fairness and responsiveness.
- Installer/launcher, update/rollback/uninstall and supported host matrix.
- Security boundaries, same-UID limitations, local HTTP origin/CSRF/cookie policy and secret handling.
- Test evidence, reproducibility, release audit and known limitations.

Each row in the release gap matrix must identify: gap ID, user-visible consequence, release track, canonical owner/source, evidence, classification, dependency, acceptance test, status and next owner/work package. Avoid duplicate findings; one canonical gap may be referenced by several tracks.

## 4. Current known release gates (2026-12-09)

| ID | Current finding | Classification / track | Release handling |
|---|---|---|---|
| RG-AUTH-01 | D6.1/D6.2 local identity, session and HTTP profile binding are implemented and accepted in bounded scope; D6.5.1 recovery HTTP/failure-injection gate completed and ACCEPTED bounded (Linux) 2026-12-09, including the installation instance lock | REQUIRED_FOR_A; recovery separately gated | Recovery may be exposed only within the accepted bounded scope; Windows/macOS lock execution and browser E2E (D6.5.3) remain open and must not be claimed. For any candidate excluding recovery, explicitly fail-close both UI and public routes. |
| RG-VAULT-01 | D6.3 live OS Vault round-trip ACCEPTED 2026-12-09 on Linux freedesktop Secret Service (explicit approval; temporary secret put/read/delete/absence verified); other platforms unverified | RELEASE_BLOCKER for B partially discharged; credential-save UI enablement + consent/provider slices remain | Credential save enabled only on the verified Linux Secret Service backend (D6.6); other platforms stay disabled/fail-closed. No fallback. |
| RG-UI-01 | D6.4 settings UI accepted in bounded scope; some categories are placeholders | REQUIRED_FOR_A | Verify every visible control is clearly functional or clearly unavailable; placeholders must not imply active controls. |
| RG-BROWSER-01 | Automated browser E2E executed 2026-12-09 (Playwright/Chromium headless, 20 steps E2E_ALL_OK incl. first-run/login/settings/apps/recovery/legacy/restart); no human manual run, Firefox/WebKit pass, or screen-reader verification | REQUIRED_FOR_C | D6.5.3 bounded acceptance recorded; Demo C still requires accessibility/localization checks on the actual UI and supported-host matrix. Driver was installed only to a /tmp pip --target directory; no system modification. |
| RG-PACK-01 | Installer/launcher/update/uninstall not established | REQUIRED_FOR_C; A may use documented local launch procedure | Do not imply general installation support. |
| RG-DATA-01 | Checkpoint is not a complete backup/restore or power-loss durability guarantee | ACCEPTED_LIMITATION only if disclosed | State exact demonstrated restart/crash boundaries; do not call checkpoint a backup. |
| RG-APP-01 | Only fixed trusted bundled apps are supported in current pilot | REQUIRED_FOR_A within bounded app set | Do not claim arbitrary app installation, hostile-app sandboxing or broad compatibility. |
| RG-RESOURCE-01 | System-wide CPU/memory/disk-bandwidth governance is not integrated into Demo apps | DEFERRED_POST_DEMO unless tests show user-visible starvation | Measure and disclose current bounds; do not claim OS-wide fairness. |
| RG-ISOLATION-01 | Same-UID hostile process isolation is not provided | ACCEPTED_LIMITATION for bounded local single-user demo | Explicitly disclose; local account/profile separation is not OS multi-user security. |
| RG-HW-01 | Hardware boot, kernel, drivers, GPU/display/audio device backends are not integrated | DEFERRED_POST_DEMO / W8 | Existing host OS remains the launcher and hardware owner. |

## 5. Release decision rules

1. No release track inherits a pass from a lower-maturity test type. Unit tests do not prove HTTP behavior; HTTP tests do not prove browser E2E; mocks do not prove host/device integration.
2. A release blocker cannot be waived by renaming the release. It must be fixed, excluded with a verified fail-closed boundary where exclusion is safe, or the release is not accepted.
3. A and B are offline/local-first at their core. B may optionally use a remote provider only after explicit authorization and safe credential storage.
4. AWS E0, disposable VM, hardware boot, kernel/driver and real device work are not Demo A/B prerequisites.
5. The master execution plan remains the sole ordering authority and contains exactly one global NEXT CANDIDATE. This definition document does not create a second NEXT.
6. Every phase closes with a deduplicated issue register: confirmed defects, hypotheses, test-coverage gaps and accepted limitations, ordered by dependency, risk and owner.
7. Never report a release as accepted until the exact acceptance script and evidence are recorded.

## 6. Required release artifacts

- This definition.
- A/B/C cross-cutting gap matrix with source/evidence references: `records/W7_10_DEMO_CROSS_CUTTING_RELEASE_GAP_MATRIX_2026-12-09.md`.
- Per-track acceptance script and expected outcomes.
- Known limitations and supported-host matrix.
- Test evidence index by maturity (unit / HTTP / browser / host).
- Release decision record with unresolved risks and explicit exclusions.
