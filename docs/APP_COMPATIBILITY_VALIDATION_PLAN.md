# Mainspace Application Compatibility Validation Plan

**Status:** SPECIFIED / PLANNED — compatibility campaign not yet executed  
**Authority:** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md (global ordering)  
**Related:** docs/GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md, docs/TRANSLATION_ABI_BOUNDARY_CONTRACT.md, plans/MAINSPACE_TRANSLATION_AND_HARDWARE_BRINGUP_PLAN.md

## 1. Purpose and claim discipline

Mainspace application compatibility is a staged validation campaign, not a single "can it launch?" test. It must distinguish:

1. Mainspace-native application packages and contracts;
2. foreign-platform applications adapted through a Linux or Win32 API/HLE persona;
3. foreign ABI/syscall translation;
4. cross-ISA dynamic binary translation (DBT);
5. full guest operating systems inside a virtual machine;
6. device/backend and dedicated-hardware capability.

A program running through Wine, a Linux compatibility personality, DBT, or a VM is not thereby a Mainspace-native application. Each result must retain its actual execution path.

No compatibility claim may be broader than its tested application version, architecture, API/ABI subset, runtime/backend version, capability profile and environment.

## 2. Current state (2026-12-07)

### Implemented/tested foundations

- W3.1 Graph identity, typed dependencies, immutable ExecutionPlan and deferred expansion are implemented/tested.
- W3.2 CAS/catalog/pinning/runtime lease software path is implemented/tested within its documented boundaries.
- W3.3 Application Registry/version/active pointer/rollback is implemented/tested.
- W3.4 GraphApplicationSupervisor is an in-process application lifecycle prototype, not an OS process manager.
- examples/engineering_calculator/ is a Graph-native reference application. It resolves graph nodes and calls pre-bound Python implementations through NodeHandles; it is a software demonstration, not an arbitrary binary loader or isolated application.
- W4 has extensive CPU/in-memory Presentation and bounded owner references, but no production compositor, native display/audio/input device stack or hardware backend.

### Important blockers

- W3.5 trust binding is PARTIAL.
- W3.6 general language/binary loader and artifact verification is NOT STARTED.
- W3.7 real OS process isolation/resource enforcement is NOT STARTED / GATED.
- W3.8 legacy filesystem/path projection is NOT STARTED.
- W6.2 ABI boundary is SPECIFIED Draft 0.1; W6.3 pure-data descriptor/conformance implementation is NEXT in the W6 sub-plan, not the global project NEXT.
- W6.5–W6.13 HLE, syscall translation, DBT, device adapters and virtual device integration are NOT STARTED.
- Wine wrapper currently starts a host Wine subprocess; it is not a Mainspace-contained Windows runtime. The existing L5 translator is a limited Linux syscall mediation/path-policy prototype, not a complete Linux ABI implementation.
- No general third-party application installation campaign, arbitrary binary execution campaign, disposable guest VM campaign or real-hardware application compatibility campaign has been accepted.

Therefore the existing Graph-native calculator validates the graph execution model only. It does not establish ordinary desktop app installation, hostile-code isolation, native OS process semantics, or broad application compatibility.

## 3. Compatibility result vocabulary

Every app/version/architecture/test environment receives one explicit status per capability row:

| Status | Meaning |
|---|---|
| NATIVE | Built for Mainspace application contracts and verified against the declared Mainspace runtime/API version |
| ADAPTED | Foreign API/ABI is mapped through an explicit Mainspace HLE/persona adapter; no claim that the app is native |
| TRANSLATED | Foreign syscall/ABI and/or ISA execution is translated; record ABI and DBT separately |
| VM-GUEST | Runs inside a separately provisioned guest OS; guest compatibility is not host-native compatibility |
| DEFERRED | Not supported in the current milestone; a defined dependency or later phase is expected |
| UNSUPPORTED | Explicitly out of scope, prohibited, or technically incompatible with the declared target; include reason |
| UNKNOWN / UNVERIFIED | Evidence is insufficient. Never silently classify as supported or unsupported |

"Temporarily unsupported" should normally be recorded as DEFERRED, with the missing prerequisite and re-evaluation milestone. "Unsupported" is a deliberate compatibility decision, not a synonym for "not tested."

A result is a vector, not a single Boolean: install, launch, core function, UI, input, audio, graphics, files, network, permissions, update/rollback, uninstall, crash recovery and resource isolation may have different statuses.

## 4. Staged validation ladder

### Stage A — Graph-native application model (W3.1–W3.4; current software foundation)

Test synthetic/reference applications using Graph, CAS, Registry, immutable ExecutionPlan, NodeHandle and GraphApplicationSupervisor.

Test:
- registration, dependency resolution, version conflict and missing dependency;
- CAS identity/integrity, pinning, lazy dependency activation and rollback;
- lifecycle start/invoke/stop/failure and bounded resource admission;
- deterministic application fixtures such as the engineering calculator.

Allowed conclusion: Graph-native application model behaves as tested in-process.

Not allowed: installed OS application, arbitrary executable, process isolation, native desktop compatibility.

### Stage B — Native package trust, loading and lifecycle (W3.5–W3.8)

After trust binding, loader/artifact verification, process boundary and filesystem projection are implemented and accepted, test signed/verified Mainspace-native packages.

Representative classes:
- command-line tools and services;
- small GUI utilities and file/document tools;
- engineering/scientific tools;
- media/viewer applications;
- developer tools and package/update utilities.

Test the full lifecycle: discover/catalogue → install/stage → verify → resolve dependencies → grant minimum capabilities → launch → use → update/rollback → stop/crash recovery → uninstall/data retention policy.

This is the first stage where "install and run Mainspace-native applications" can be claimed. Until W3.5–W3.7 close, use in-process synthetic fixtures only.

### Stage C — Mainspace presentation/service integration (W4 + W7 E0)

Use native test applications to exercise windows/surfaces, focus, pointer/keyboard/touch, accessibility, audio, storage and system-priority behavior through Mainspace-owned contracts.

Test degraded modes and OS-critical continuity as well as successful paths. Fake/synthetic backend results must remain labelled software-only; they do not prove physical output or device driver support.

### Stage D — Foreign API/HLE adaptation (W6.5, W6.7)

Build separate versioned personas and service maps for Linux user-space APIs and Windows Win32 APIs. Do not merge Linux and Windows into a vague "desktop ABI."

Use API-level fixtures and fake Mainspace services first. Validate exports, calling conventions, data layouts, handles, errors, thread/time/synchronization semantics, filesystem behavior and capability denials.

Examples:
- Linux ELF applications targeting the explicitly supported libc/API subset;
- Windows PE applications targeting the explicitly supported Win32 API subset.

A Win32 HLE layer is not a complete Windows NT kernel. A Linux HLE/syscall layer is not a complete Linux kernel.

### Stage E — Syscall/ABI translation (W6.3–W6.7)

Add validated guest descriptors, syscall decode/encode and semantic mapping to Mainspace Gate services. Test synthetic syscall traces and deterministic replay before real guest binaries.

Keep Linux and Windows syscall/handle models separate. Unknown syscalls, flags, structures and synchronization semantics fail closed. No arbitrary host syscall passthrough.

### Stage F — Cross-ISA DBT (W6.8–W6.9)

DBT is an independent dimension from API compatibility. For each app record:
- guest ISA and host ISA;
- DBT engine/version/features;
- exception, atomic, memory-order, TLS/unwind and floating-point conformance;
- code-cache identity, W^X and invalidation behavior.

Same-ISA API adaptation may not need DBT; cross-ISA DBT does not supply missing Win32/Linux APIs. Test fixtures/conformance suites before application corpus expansion.

### Stage G — Device and virtual backend coverage (W6.10–W6.13)

Test GPU, audio, input and storage API/command adaptation with fake backends, then synthetic/virtual devices. Record feature negotiation, resource limits, synchronization, latency, device loss, reset, cancellation and recovery.

Only claim the specific features and virtual backends actually tested. No hardware passthrough or daily-host device-node/ioctl testing.

### Stage H — Application compatibility corpus (W7.1–W7.6)

This is the broad "find applications, install, run, analyze" campaign.

It begins only after the relevant Stage B–G prerequisites are accepted. It is not a blind mass-install operation. Curate a reproducible corpus by application class and source/version/license/architecture/dependency profile. Start with disposable, non-sensitive, low-risk applications; expand only when isolation, package verification, rollback and teardown are proven.

For each app, preserve:
- source URL, publisher, version, release/hash, license and architecture;
- package/install format and dependency closure;
- execution path (NATIVE / ADAPTED / TRANSLATED / VM-GUEST);
- required API/ABI/ISA and feature subset;
- install/launch/functional/UI/input/audio/graphics/storage/network/permission tests;
- CPU/RAM/IO/startup/latency measurements with environment and workload;
- crash, forced termination, update/rollback, uninstall and data-retention results;
- known failures, workarounds, unsupported features and evidence links.

Do not test only successful launch. A test passes only when its declared functional scenarios and safety/cleanup checks pass. Failed and partially supported apps remain in the matrix.

### Stage I — VM guest compatibility (W7.4–W7.5; separate approval)

Run selected Linux or Windows applications inside an explicitly approved disposable VM with bounded CPU/RAM/storage/time, verified image and teardown, and no device passthrough. The guest OS supplies its own kernel/API/driver stack; this validates the VM guest path, not Mainspace-native compatibility.

A VM test requires separate approval and must not be inferred from "continue with the plan."

### Stage J — Dedicated hardware and Early OS (W8)

Only after dedicated equipment, recovery plan and per-device approval. Validate device lifecycle and end-to-end application behavior on the specified physical platform. This is distinct from all fake, virtual and VM evidence.

## 5. Windows/Linux/Wine/DBT/VM comparison

| Route | What Mainspace must provide | Strength | Limit / truth label |
|---|---|---|---|
| Mainspace native | Graph package, trust, loader, process isolation, Mainspace APIs/services, W4 presentation and device services | Best integration with OS ownership, capability model and resource priority | Requires W3/W4 maturity; legacy binaries do not become native |
| Linux application adapted | Linux API/HLE plus syscall/handle/memory/time semantics mapped to Mainspace | Can reuse Linux application ecosystem where the required API subset is covered | Per-app/API subset; not a full Linux kernel; cross-ISA may additionally need DBT |
| Windows application adapted | Win32 API/HLE, PE loader, Windows handle/thread/sync/error semantics mapped to Mainspace | Can bring selected Windows applications without booting a full Windows guest | Win32 coverage is expensive and uneven; not full Windows/NT; cross-ISA may additionally need DBT |
| Wine-like route | A Windows compatibility runtime mapping Win32 to Mainspace services, not blindly running host Wine | Potentially broad reuse of mature compatibility work if architecture/security/licensing integration is viable | Wine itself is not a VM; compatibility varies by app/version/API; host Wine subprocess is not Mainspace-native |
| DBT | Guest ISA → host ISA instruction translation plus conformance and code-cache safety | Extends reach across CPU architectures | Does not provide OS APIs, syscalls, drivers or app services by itself |
| VM guest | Virtual CPU/devices plus guest OS | Highest guest OS compatibility when guest OS supports the virtual hardware | Large resource cost and separate guest; Mainspace controls less of guest internals; not native |
| Physical hardware path | Accepted device backend/driver and approved hardware bring-up | Real OS/device capability evidence | Highest risk; W8 only, dedicated equipment and separate approval |

Windows and Linux are not one compatibility target. For both, API/ABI compatibility and ISA compatibility must be tracked independently. A Windows x86-64 app on an ARM64 Mainspace host may need both Win32 adaptation and x86-64 DBT. A Linux ARM64 app on ARM64 may need Linux API/syscall adaptation but no ISA translation. A Windows/Linux VM instead runs its own guest OS.

## 6. Application corpus selection policy

The later corpus should cover multiple workload classes rather than a popularity-only list:

- CLI/system utilities and long-running services;
- document, office and PDF tools;
- web browsers and network clients;
- image, audio and video viewers/editors;
- developer tools, compilers, interpreters and IDEs;
- engineering/scientific applications;
- file/archive/backup tools;
- communication/collaboration applications;
- games/3D workloads;
- accessibility and assistive applications.

Select representative open-source, redistributable or explicitly licensed test versions first. Record proprietary installer/license constraints; do not mirror or redistribute application binaries without permission. Use a disposable app-data profile and snapshot/rollback. No automatic download/install/run on the daily development host.

## 7. Acceptance and reporting rules

- Every app has a versioned compatibility record and reproducible test recipe.
- Report install success separately from launch success and functional coverage.
- Report each subsystem feature separately; "window appeared" is not "application works."
- Keep failures, unsupported API calls, crashes and resource violations in the report.
- Separate fake backend, in-process, VM guest and physical hardware evidence.
- Never generalize one application's success to an entire platform/API family.
- No app-corpus campaign may bypass W3 trust/loader/isolation gates or W7 environment approval.


## 8. Runnable Common-Application Demo gate

The first usable application Demo is tracked by proposed W7.10 in the Master Plan. It is a small pilot corpus, not the full W7.9 campaign and not an Alpha claim.

- Select one execution path, one target architecture and one explicit API/ABI/ISA subset.
- Use a small corpus spanning at least three ordinary app classes; record exact version, source, hash, license, architecture and dependencies.
- Validate install/register, artifact verification, launch, core function, file/data access, UI/input where applicable, stop/restart, update/rollback, uninstall and data retention.
- Include system checkpoint/recovery and app-declared resumable state; do not claim process-memory restoration for apps that do not implement it.
- Actual Guest/translated app execution requires a separately approved disposable VM or dedicated target. Synthetic E0 is not a real app launch demo.
- W5 AI is optional for this first conventional-app Demo unless AI is explicitly in scope.

See docs/DEMO_READINESS_AND_PROJECT_PLAN_AUDIT_2026-12-08.md for current blockers and dependency ordering.
