# W7.10-D6 Cross-Cutting Demo Readiness Gap Audit

- Date: 2026-12-09
- Status: source-backed gap register; owners assigned, no scope expansion into D6.1.
- Authority: plans/MAINSPACE_MASTER_EXECUTION_PLAN.md.

| ID | Gap / failure mode | Evidence / current state | Owner | Classification |
|---|---|---|---|---|
| XG-01 | No human account authentication | D5.1 audit; D6.1 owner layer now exists but is not wired | D6.2 | Confirmed |
| XG-02 | Private HTTP routes leak workspace/app/runtime data before login | ui/server.py GET routes and POST CSRF-only gate | D6.2 | Confirmed |
| XG-03 | Workspace/App/Checkpoint not profile-generation bound | MainspaceDemoHost fixed namespace/owner generation | D6.2 | Confirmed |
| XG-04 | Legacy pre-account workspace migration could mis-assign data | Existing Demo data uses installation-wide user namespace; no migration protocol | D6.2 | Confirmed risk |
| XG-05 | Provider API key management absent | No ProviderConnectionOwner/SecretStore or UI | D6.3/D6.4 | Confirmed |
| XG-06 | API key presence could be mistaken for data-disclosure consent | Architecture requires separate consent/purpose/recipient policy; runtime path absent | D6.3/D6.4 | Confirmed gap |
| XG-07 | Settings/login/register surfaces absent | Current UI has app/workspace/checkpoint only | D6.4 | Confirmed |
| XG-08 | Password recovery/reset and vault recovery semantics absent | D6.1 deliberately excludes recovery UX; architecture now assigns D6.5 | D6.5 | Confirmed |
| XG-09 | Cookie, HttpOnly, SameSite, CSRF/session binding and browser lifecycle untested | No authenticated HTTP integration yet | D6.2/D6.5 | Confirmed |
| XG-10 | Lock/logout must clear transient editor/model/provider context | No account lifecycle UI or context-clear hook | D6.4/D6.5 | Confirmed |
| XG-11 | Account deletion/export and password change absent | No account lifecycle commands | Post-Demo hardening | Confirmed |
| XG-12 | Workspace backup/restore and schema migration absent | Checkpoint is local app-state publication, not complete backup/restore | Post-Demo hardening | Confirmed |
| XG-13 | Checkpoint power-loss and cross-process durability not proven | Existing accepted checkpoint limitation | Post-Demo hardening / W1.11-G2/W2.16 | Accepted limitation |
| XG-14 | Installer/launcher/update/uninstall lifecycle absent | Demo currently launched by local Python entry point | Post-Demo packaging | Confirmed |
| XG-15 | General app install/update/uninstall and hostile-app sandbox absent | Only fixed trusted bundled apps execute in-process | Post-Demo app platform | Accepted limitation |
| XG-16 | Undo/trash for destructive file operations not established | File Manager has bounded delete; no recovery bin contract | Post-Demo UX/data safety | Coverage gap |
| XG-17 | End-to-end accessibility/localization acceptance incomplete | Accessibility contracts exist; full browser/screen-reader path not tested | D6.4/D6.5 then post-Demo | Coverage gap |
| XG-18 | Resource quotas/bandwidth governance not integrated into Demo apps | Current Demo bounds request/workspace payloads, not system-wide disk bandwidth | Post-Demo resource integration | Confirmed gap |
| XG-19 | Diagnostics privacy/retention policy not fully bound to account | Doctor/metrics/events/why are currently private-route leaks to close in D6.2 | D6.2/D6.4 | Confirmed |
| XG-20 | Multi-user same-UID isolation is not provided | Loopback and file permissions do not isolate hostile same-UID processes | Explicitly out of Demo scope | Accepted limitation |

## Ordering rule

D6.2 → D6.3 → D6.4 → D6.5 remains the only end-user Demo completion chain. Post-Demo items remain visible but do not block the bounded one-account offline Demo unless a D6 acceptance test exposes data loss, unauthorized disclosure or an unsafe recovery claim. Any such finding is escalated and re-scoped before continuing.


## 2026-12-09 — Release-baseline reconciliation

This earlier cross-cutting audit is a historical source-gap snapshot, not the current implementation status. D6.1/D6.2/D6.4 and parts of D6.3/D6.5 have since advanced; use their individual acceptance/progress records and `PROJECT_STATUS.md` for current evidence. The current release-track classification and explicit open gates are centralized in `docs/MAINSPACE_DEMO_RELEASE_DEFINITION.md`.

Reconciliation rules:
- D6.1/D6.2 identity, profile binding and authenticated HTTP route work are accepted in bounded scope; this does not imply recovery route acceptance.
- D6.3 provider metadata/SecretStore implementation and fake-backend tests exist, but real OS Vault round-trip is not accepted; it blocks Demo B, not offline Demo A.
- D6.4 Settings UI bounded slice is accepted; placeholder categories remain nonfunctional and must be presented as unavailable.
- D6.5.1 recovery owner/UI exists but HTTP route/failure-injection tests are missing; recovery must not be claimed. D6.5.2 legacy import remains gated. D6.5.3 browser E2E is separate.
- Installer/update/rollback, full backup/restore, same-UID hostile-process isolation, system-wide resource/bandwidth governance and hardware/kernel/driver integration remain separate release-track requirements or disclosed limitations as classified in the release definition.

No runtime/test changes are implied by this reconciliation.
