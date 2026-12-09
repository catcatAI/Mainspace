# Local Runnable Demo Scope and Execution Rebaseline

**Date:** 2026-12-09  
**Status:** ACCEPTED — project-priority decision, implementation scope and W7.10-D0–D5 Local Demo final acceptance  
**Authority:** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md  
**Supersedes for first-Demo scheduling:** the cloud/disposable-E0-first sequence in A3.12.43–A3.12.45 proposals. Those documents remain valid for later isolated measurement, but do not gate the local Demo.

## 1. Decision

The project priority is now **finish the first usable Mainspace Demo before provisioning any cloud or disposable E0 target**.

The first Demo must run locally on the existing development machine as ordinary user-space software. It must not require:
- an AWS/GCP/Azure account, cloud VM, paid service or remote build runner;
- Internet access for the core runtime or bundled Demo applications;
- a guest OS, KVM, kernel/driver/firmware change, physical device backend or hardware boot;
- an arbitrary third-party binary loader or execution of untrusted code.

The cloud EC2/CodeBuild/GitHub runner comparison remains a later, optional validation-infrastructure proposal. It is not a Demo dependency and no provider provisioning should be scheduled ahead of W7.10.

## 2. What "Demo" means in this first delivery

The first deliverable is a **Local Runnable Software Demo**, not an installable replacement OS, not Alpha, and not a claim of broad Linux/Windows binary compatibility.

It should let a user launch Mainspace locally, see an interactive Mainspace workspace, open and use a small set of ordinary application classes, work with files inside a clearly bounded Mainspace workspace, save/reopen data, and stop/restart the runtime without losing already acknowledged user data.

### 2.1 Selected initial execution path

- Execution label: **NATIVE / Mainspace-bundled trusted software applications**.
- Host architecture: the development host's existing Linux x86_64 user-space Python runtime for the initial pilot; record the actual interpreter/OS identity at acceptance rather than promising cross-platform portability.
- Bootstrap/presentation path: reuse the existing standard-library localhost web UI as a temporary software presentation adapter. Bind only to loopback by default. It is a Demo host adapter, not the final native compositor or physical display backend.
- Application execution: existing Graph/CAS/Registry/GraphApplicationSupervisor foundations, extended only through a narrow, explicit first-party application adapter contract. Bundled app factories are trusted code reviewed and shipped with Mainspace. No arbitrary package code or uploaded script is executed.
- Application data: a dedicated Mainspace Demo workspace/data root, separate from repository source and the user's ordinary files. The first Demo must not scan, modify or index the user's home directory.
- Offline: the core Demo and bundled app flows work without Internet. Optional external AI/API features are absent or visibly disabled in offline mode.

### 2.2 Minimum pilot application classes

The pilot should contain at least three distinct, useful application classes:

1. **Engineering / general calculator** — extend the existing Graph-native Engineering Calculator from a command-line example into a usable application surface.
2. **Text / document editor** — create, edit, save, reopen and recover a document inside the Demo workspace.
3. **File / resource manager** — browse only the Demo workspace, create/rename/move/copy/delete within that boundary, inspect registered resources and package metadata. Archive operations may be a later increment if they expand risk or scope.

A drawing application is a follow-on candidate, not a blocker for the first runnable slice. Its ratio-native canvas and native resource package requirements remain in W4.19; do not replace those requirements with a generic pixel canvas merely to pad the Demo corpus.

These are Mainspace-bundled NATIVE applications, not proof that arbitrary third-party Linux/Windows programs can run.

## 3. Explicit claim boundaries

| Capability | First Demo claim |
|---|---|
| Local runtime start/stop/status/health | Required |
| Interactive workspace and app launch/switch/close | Required through the temporary localhost presentation adapter |
| Three bundled app classes | Required |
| Graph identity/Registry/version/lifecycle integration | Required within accepted in-process limits |
| App data save/reopen and explicit recovery behavior | Required |
| Periodic autosave | Required user-visible policy: default 30 minutes, adjustable 10–60 minutes; save immediately on important user commits; report last successful checkpoint and errors |
| Cross-process/durable crash/power-loss recovery | Not claimed until W1.11-G2/W2.16 evidence supports it |
| Arbitrary third-party package/binary loading | Not claimed |
| Untrusted application sandbox / per-app OS resource enforcement | Not claimed; only bundled trusted code is admitted |
| Linux/Windows compatibility / Wine / DBT / VM-GUEST | Not claimed |
| GPU/DRM/display/audio/input hardware backend | Not claimed; software/browser adapter only |
| Cloud service | Optional, never core-required |
| Hardware boot / Early OS | Not part of Demo |

Autosave and checkpoint UI must not overstate durability. It must distinguish "checkpoint serialized and locally published" from "power-loss durable and cross-process recoverable". The former can be implemented for Demo; the latter remains a W1.11-G2/W2.16 gate.

## 4. Dependency rebase

The previous W7.10 proposal grouped native, adapted, translated and VM guest compatibility too broadly and made the first Demo depend on infrastructure that is unnecessary for a trusted bundled NATIVE slice. Split first Demo delivery from the broad compatibility campaign.

### Required before first Demo
- W3.1–W3.4: Graph/CAS/Registry/in-process Supervisor foundations, with only bounded accepted claims.
- A narrow W3.5 trust-binding slice for bundled first-party app identity, immutable artifact hash, declared entry and capability allowlist. It must not claim a complete third-party trust ecosystem.
- A narrow W3.6 bundled-app resolver/adapter, not an arbitrary executable loader. No dynamic loading of untrusted bytes.
- A bounded Demo workspace data API and path confinement; do not wait for general legacy filesystem projection if the Demo can use an owner-controlled virtual workspace.
- Selected W4 software presentation/input/accessibility pieces integrated through explicit adapters. Existing CPU compositor remains single-window reference; the browser presentation adapter is the initial visible surface.
- W7.3 synthetic/in-memory integration for the selected path, plus focused app lifecycle, save/reopen, failure and recovery tests.
- A local run/stop/reset guide, data location disclosure, offline behavior and clear limitations.

### Not required before first Demo
- AWS/CodeBuild/GitHub-hosted runner or cloud account.
- Disposable E0 target availability or E0 stress/benchmark workload.
- W3.7 hostile/untrusted app process isolation, as no third-party code is admitted.
- Full W3.8 legacy path projection, if the dedicated Demo workspace API meets the declared app requirements.
- W2.16 multi-device durability/replication or W1.11-G2 cross-process durable authority; local checkpoint semantics must clearly disclose their narrower guarantee.
- W5 Unified AI, unless AI features are explicitly added to the first Demo. Preserve PersonalAI identity/context continuity for later work; do not create a superficial cloud-AI dependency.
- W6 translated/DBT/VM-GUEST paths.
- W4.16 real audio/input backend, W6.14 hardware bring-up or W6.15 Early OS.

## 5. Work packages and acceptance sequence

The Master Plan remains the only global ordering authority. The first Demo lane is:

| Stage | Scope | Exit condition |
|---|---|---|
| D0 — Demo-first source/readiness rebaseline | Confirm exact existing APIs, missing seams, narrow allowlist and no hidden cloud/host-operation dependency | One approved local architecture and implementation sequence; source facts and risks recorded |
| D1 — Local Demo application/workspace contract | App identity, bundled trusted factory, app catalog, workspace file API, capability and lifecycle mapping | Typed contracts and focused contract tests; no untrusted execution |
| D2 — Local Demo assembly and presentation adapter | One local composition root, localhost UI adapter, app list/launch/switch/close, runtime health | One integrated shell can start and launch a fixture app |
| D3 — Three bundled application surfaces | Calculator, text/document editor, workspace file/resource manager | Each has declared core workflows and bounded data access |
| D4 — Save/checkpoint/recovery and update rollback | Local user data, 30-minute default autosave, adjustable 10–60 minute interval, manual save, checkpoint status/error, version rollback | Save/reopen and accepted recovery matrix passes; durability claims accurately scoped |
| D5 — Integrated local Demo acceptance | Fresh local state, loopback-only core flow/no external endpoint, app workflows, data boundary, checkpoint, restart and release limitations | Real software Runtime/Host and three apps pass; Workspace/checkpoint restart passes; no host-wide network namespace isolation claim |

Implementation stages may be split into smaller source-review/implementation/acceptance slices. The master plan must keep exactly one NEXT candidate.

**Final result (2026-12-09): D0–D5 ACCEPTED.** Offline evidence means the exercised core path used only loopback and had no external dependency configured; no host-wide network namespace/firewall isolation test was performed. Real software Runtime/Host launched on Linux x86_64/Python 3.12.3; three bundled Graph apps completed their local workflows; checkpoint and Workspace data survived restart; changed Workspace content is reported without rollback. Final selected suite: 119 passed. See ../records/W7_10_D5_LOCAL_DEMO_INTEGRATION_ACCEPTANCE_2026-12-09.md and ../ui/README.md for exact run instructions and bundle hashes.

## 6. First Demo security and host boundary

- The web adapter binds to 127.0.0.1 by default; no 0.0.0.0, LAN exposure, public listener or remote control by default.
- No arbitrary shell/terminal endpoint is exposed to browser requests.
- No arbitrary Python/ELF/PE upload-and-run path.
- Application selection resolves only an allowlisted bundled app ID/version/hash.
- Every app receives an explicit workspace-scoped capability set; no direct arbitrary host path.
- File operations reject traversal, symlinks escaping the workspace, special files and unbounded reads/writes.
- Demo state is isolated beneath a dedicated configured data root; destructive reset is explicit and never targets the repository or home directory.
- No credentials/secrets are stored in Demo state or passed to apps.
- No cloud calls or telemetry are required for core operation.
- Existing host-safe development policy remains in force. No tests/l5, VM/Guest, kernel isolation, KVM, physical storage, devices, drivers or hardware operations are authorized by this rebaseline.

## 7. Integration with existing architecture

Do not create duplicate authorities to make the Demo appear integrated:
- Graph/CAS/Registry remain the source of app identity, immutable version and dependency plan.
- GraphApplicationSupervisor remains the in-process app lifecycle owner; it must not be represented as an OS process manager.
- Existing Mainspace Runtime Supervisor remains the system runtime lifecycle owner.
- Demo workspace data must have one canonical owner and explicit checkpoint participant; do not add a second storage or memory authority.
- W4 presentation owners remain authoritative for their bounded domains. The localhost UI is an adapter, not a replacement owner for Shell/Window/Focus/Input/Accessibility.
- If an app needs a capability or data operation not represented by an existing owner, define the narrow contract and authority before implementing it.
- Do not hold Gate/owner locks while invoking app code, doing filesystem I/O, rendering or waiting.

## 8. Reference consultation

Consulted for this rebaseline:
- docs/GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md and catalog entry R-APP-001: retain graph identity/version/ExecutionPlan/CAS/Registry/lease/Supervisor; do not treat the current in-process factories as arbitrary executable loading or isolation.
- docs/MAINSPACE_REFERENCE_CATALOG.md R-UX-002/R-UX-005/R-UX-006 and accepted W4.11–W4.14 records: keep visual order, focus/input, accessibility and resource continuity semantics; browser adapter must not become a competing authority.
- docs/PRE_DEMO_STANDING_AUTHORIZATION_POLICY.md: ordinary software/mock implementation remains authorized; real Guest, kernel/VM, device/hardware and external paid/cloud operations remain excluded.
- docs/SYSTEM_AUTOSAVE_AND_CHECKPOINT_POLICY.md and docs/PERSISTENT_SYSTEM_INSTANCE_AND_VIRTUALIZED_RESIDENCY.md: preserve default 30-minute autosave, ordinary 10–60 minute range and explicit checkpoint semantics; do not claim power-loss durability without backend evidence.

R-AI-002–004 and the Unified-AI-Project implementation reference are not a first-Demo dependency because the first pilot is conventional bundled software without AI/agent workflows. They must be consulted when IDE/Office/creative/AI app integration is scheduled; do not force them into this first slice.

## 9. Deferred branches

- W4.15 A3.12 compositor authority and optional native probe work continue only if they are direct blockers for the chosen Demo surface. Do not spend the Demo critical path implementing a measurement probe or full multi-surface compositor before a visible local application flow exists.
- A3.12.44 EC2 Taipei proposal remains an optional later measurement-target candidate. A3.12.45 account/quota/cost preflight is removed from the Demo critical path and is not the next action.
- E0 in W7.3 continues to mean mock/synthetic/in-memory software integration; it is not synonymous with the external disposable E0 VM proposal. Keep the terms distinct.
- Broad W7.9 compatibility corpus, translated/VM-GUEST application tests and E1 remain after the first local Demo and retain their existing gates.

## 10. Acceptance honesty

D5 passed on 2026-12-09. W7.10-D0–D5 is ACCEPTED as a Local Runnable Software Demo. The exact host/runtime version, app IDs/versions/artifact/catalog/plan hashes, execution path, data root, checkpoint guarantee, focused tests, known limitations and run instructions are recorded in ../records/W7_10_D5_LOCAL_DEMO_INTEGRATION_ACCEPTANCE_2026-12-09.md and ../ui/README.md. This is not a full OS, general Linux/Windows compatibility layer, hostile-code sandbox, hardware-backed desktop or Alpha.
