# W7.10-D0 — Local Demo-First Execution Rebaseline

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — scope/order decision and source-backed planning; no Runtime/test implementation  
**Primary document:** docs/LOCAL_RUNNABLE_DEMO_SCOPE_AND_EXECUTION_REBASELINE.md

## 1. Decision

Prioritize a local runnable software Demo before cloud/disposable E0 provisioning. Cloud services, paid resources, E0 target availability, VM/Guest, kernel, drivers and hardware are not Demo prerequisites.

The first Demo is a bounded NATIVE path using bundled trusted Mainspace applications on the existing Linux x86_64 user-space Python runtime. The current localhost web UI is the temporary presentation adapter, not the final compositor. No arbitrary third-party binary/script execution or untrusted code is included.

## 2. Source facts reviewed

- README.md: project is currently Design Preview 0.1.0, not a usable OS.
- runtime/cli.py, runtime/__main__.py, pyproject.toml: software runtime CLI exists; current demo command is a minimal gate/filesystem demonstration, not the common-app Demo.
- ui/server.py, ui/index.html, ui/README.md: standard-library localhost web UI exists with runtime status/doctor/metrics/events/start/stop/restart and a filesystem round-trip button. It has no app catalog/launcher, multi-app workspace, editor or file manager. Default bind is 127.0.0.1.
- examples/engineering_calculator/app.py: Graph-native calculator uses CAS-backed lazy factories and in-process GraphRuntime; it is a reference app, not an arbitrary loader or OS-isolated process.
- runtime/graph/application_supervisor.py via runtime/graph_supervisor.py: Graph supervisor is in-process only; does not spawn processes or enforce per-app CPU/RAM/PID quotas.
- runtime/trust.py: existing TrustManifest/TrustTier/check_exec is a small manifest/path allowlist check, not a complete Graph/CAS/Registry/Handle capability chain or signature verification.
- docs/GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md: explicitly states the first implementation stops before process launch/dynamic loading; factories are trusted adapters; Graph identity does not replace L5 isolation.
- Master Plan: W3.5 PARTIAL; W3.6 NOT STARTED; W3.7 NOT STARTED/GATED; W3.8 NOT STARTED; W3.10 integrated PARTIAL; W2.16 NOT STARTED/G2; W2.21 PROPOSAL; W7.3 NOT STARTED; W7.10 PROPOSAL.
- docs/PRE_DEMO_STANDING_AUTHORIZATION_POLICY.md: ordinary software/in-process/mock work is covered; real Guest/Mainspace process on daily host, VM/kernel/driver/device/hardware, paid cloud and external side effects are excluded.
- Reference Catalog R-APP-001 and R-UX-002/005/006 consulted. R-AI-002–004 and Unified-AI-Project not triggered for first non-AI pilot.

## 3. Initial pilot

Three bundled trusted application classes:
1. Engineering/general calculator (extend existing Graph-native calculator to a usable surface).
2. Text/document editor.
3. File/resource manager scoped to a dedicated Demo workspace.

The drawing app remains a follow-on because W4.19 has specific ratio-native canvas/resource package requirements.

## 4. Important rebase

The prior W7.10 proposal bundled NATIVE, ADAPTED, TRANSLATED and VM-GUEST compatibility and depended on external E0/VM and durable multi-device storage. That is too broad for the first local Demo.

Narrow first-Demo path:
- W3.5 narrow bundled-app trust binding;
- W3.6 allowlisted bundled app resolver/adapter, not arbitrary loader;
- dedicated workspace API instead of full legacy path projection;
- selected W4 presentation/input/accessibility integration via localhost adapter;
- W7.3 synthetic/in-memory integration;
- local save/reopen/checkpoint and 30-minute default autosave with 10–60 minute ordinary adjustment, explicitly not claiming power-loss durability until W1.11-G2/W2.16.
- no W3.7 hostile app isolation because only reviewed bundled trusted factories are admitted.

## 5. Work sequence

D0 rebaseline → D1 app/workspace contract → D2 local assembly/presentation adapter → D3 three app surfaces → D4 save/checkpoint/recovery/update rollback → D5 integrated acceptance.

A3.12.45 provider preflight is removed from the Demo critical path. A3.12.44 remains an optional later measurement-target proposal. W7.3 synthetic E0 and external disposable E0 VM are explicitly different.

## 6. Validation and scope

Documentation-only. git diff --check and relative-link audit passed; Master Plan and PROJECT_STATUS each have exactly one NEXT. No Runtime/tests changed or executed. No host configuration, VM, cloud, account, paid service, network exposure, Guest, kernel, driver, device or hardware operation occurred. No commit/push.

## 7. Next

**W7.10-D1 — Local Demo Application and Workspace Contract / Exact Source Readiness Review (PROPOSED; narrow source review and contract design).** Review current Graph app identity/registry/supervisor, capability, CAS, filesystem service, journal/checkpoint and W4 adapter contracts. Freeze the minimal app lifecycle, bundled-app allowlist, workspace confinement, local data and checkpoint API before source implementation. No arbitrary code loading, process isolation, cloud or E0 target work.
