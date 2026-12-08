# Mainspace Runnable Demo Readiness & Whole-Plan Audit

**Status:** DESIGN / EXECUTION-PLAN AUDIT — PROPOSAL; no new Runtime/test authorization  
**Date:** 2026-12-08  
**Authority:** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md is the sole global work-order authority.

## 1. Verdict

**The architecture direction is clear; the end-to-end path to a usable common-application Demo is not yet sufficiently closed or explicit.**

Mainspace has meaningful foundations: typed Graph execution, CAS/catalog, Application Registry/version rollback, in-process GraphApplicationSupervisor, Engineering Calculator fixtures and substantial Presentation/Input/Audio/Window/Theme reference models. But evidence does not establish that Mainspace can install, launch, isolate, display, interact with, persist and recover ordinary conventional applications as one integrated system.

The missing planning element is a bounded **Runnable Common-Application Demo Gate** with declared execution path, representative app corpus, approved test environment and end-to-end acceptance criteria. W7.8 Design Preview and W7.9 broad compatibility corpus do not define this first usable Demo by themselves.

## 2. Maturity labels

| Milestone | Proves | Does not prove |
|---|---|---|
| Graph Runtime Demo | Graph/CAS/Registry/ExecutionPlan/NodeHandle and in-process Engineering Calculator | Conventional third-party binary launch, OS process isolation or full desktop |
| Design Preview | Selected UI/scene/theme/accessibility/software-rendering contracts | Complete interactive desktop or physical display backend |
| Runnable Common-Application Demo | Small declared set of conventional apps installed/registered, launched, used, stopped, updated/reverted and data recovered on one supported path | Broad Linux/Windows compatibility, production security, arbitrary binaries or hardware independence |
| Alpha | Repeatable product slice with stable interfaces, compatibility matrix, upgrade/recovery/security gates and documented limits | Full app ecosystem or Early OS |
| Early OS | Approved dedicated hardware boots and completes minimum OS/device/application lifecycle | Not implied by software-only Demo or Alpha |

A Demo is the right name for the first runnable app slice; do not call it Alpha merely because several apps launch.

## 3. Existing strengths and gaps

| Area | Current evidence | Remaining Demo gap |
|---|---|---|
| Graph | W3.1 typed Graph, immutable ExecutionPlan, lazy expansion, NodeHandle prototype | Trust/rights binding and production artifact execution |
| CAS/catalog | W3.2 software path, content identity, pin/lease/GC foundations | Durable multi-process crash recovery/backend integration |
| Registry | W3.3 immutable versions, active pointer and rollback software path | Atomic integration with trust, loader, storage and lifecycle |
| App lifecycle | W3.4 in-process GraphApplicationSupervisor | Not OS process manager; isolation/resource enforcement absent |
| Engineering Calculator | Graph-native software app fixture | Not conventional installed desktop app |
| Memory | W2.17 pure software model, six pools/reserve/commit/reclaim/zram/swap projection | No kernel/cgroup reclaim, real swap or system-wide durable checkpoint integration |
| Presentation | CPU/in-memory scene/theme/asset/input/audio slices | Compositor remains single-window software reference; system surfaces/text/assets/glyphs and physical backend incomplete |
| Input/Audio | W4.13 synthetic in-process pipeline; W4.14 fake/in-memory audio | No real device backend; full desktop UX not accepted |
| Storage | CAS/Registry metadata/journal/checkpoint foundations | W1.11-G2/W2.16 durable authority, WAL, flush/barrier, fencing, torn-write and uncertain-commit recovery gated |
| Personal AI | W5.0 identity/context continuity contract | Full AI runtime is not needed for first conventional-app Demo; separate optional milestone |

## 4. Concrete blockers

### B01 — Trust, loader, isolation and filesystem

W3.5 trust binding is PARTIAL; W3.6 general language/binary loader and artifact verification NOT STARTED; W3.7 process isolation/resource enforcement NOT STARTED/GATED; W3.8 conventional filesystem/path projection NOT STARTED. Without these, general third-party app installation/execution cannot be safely claimed. In-process NodeHandle is not a substitute.

### B02 — Compatibility route not selected

Linux API/HLE, Win32 HLE, syscall translation, cross-ISA DBT and VM guest execution are distinct paths. First Demo must select one target architecture, one execution route and an explicit API/ABI subset based on a curated app sample. Do not require all paths at once; do not label a Graph-native Python fixture conventional-app compatibility.

### B03 — Interactive desktop not closed end-to-end

A common GUI app needs app/window identity and lifecycle; Shell visual order and trusted recovery surfaces; frame publication/compositor; text shaping/glyph/image assets; keyboard/pointer/touch, focus/accessibility; corpus-required audio; resource priority and failure recovery. W4 has accepted bounded slices, not one complete interactive desktop. W4.15-A3.12.4 remains NOT READY for short-Gate migration; A2.6 retains only its original limited scope.

### B04 — Durable persistence and periodic save

W1.11-G2 durable authority is not implemented. W2.16 storage durability/flush/barrier/snapshot/recovery remains gated. runtime/journal.py uses JSONL plus temporary-file replacement; that does not prove durable atomic storage, multi-owner transactions or power-loss recovery. runtime/resmgr_recovery.py is an in-memory model. W2.21 now specifies autosave: default 30 minutes, ordinary range 10–60, expert custom only within validated profile. This cannot be claimed durable until W1.11-G2/W2.16 close. Important user-data commits must not wait for the timer.

### B05 — Integration and execution environment

W7.3 E0 full integration is NOT STARTED. A real app-launch Demo needs an approved execution environment. Daily-host safety rules prohibit Mainspace/translated Guest, kernel integration and hardware paths on the development host. W7.4/W7.5 VM work requires separate approval; W8 requires dedicated equipment and separate approval. Synthetic E0 is useful evidence but not a real conventional-app launch demo.

### B06 — Compatibility corpus

W7.9 is blocked by W3.5–W3.7 and relevant W4/W6 gates. Pilot corpus precedes broad campaign; each result records execution path, app version/hash/license/architecture, API/ABI/ISA subset, functional tests, resource profile, failure/update/rollback and data retention.

## 5. Proposed first Demo

Keep the first Demo narrow and measurable:

1. Select one target architecture and one execution path (NATIVE or one declared ADAPTED/TRANSLATED/VM-GUEST route).
2. Pilot at least three ordinary app classes: CLI utility/terminal tool; text editor or document/PDF viewer; file/archive utility or image viewer.
3. Defer full browser/office suite unless API/ABI and resource evidence justifies it.
4. For each app: install/register, verify artifact, resolve dependencies, least-privilege launch, core function, file/data access, UI/input if applicable, stop/restart, update/rollback, uninstall and data retention.
5. Demonstrate app crash/resource pressure does not corrupt OS control plane or unrelated app state.
6. Demonstrate recovery for Mainspace-owned state and app-declared resumable state; identify apps that do not support process-state resume.
7. Use separately approved VM or dedicated target for actual execution where required. Do not run guest/translated apps on daily development host.

This is a proposed acceptance shape, not a claim that apps or environment are already available.

## 6. Dependency-ordered route

| Order | Workstream | Required closure |
|---|---|---|
| 1 | W4.15 compositor branch | A3.12.4 review; trusted Shell critical-surface authority and aggregate profile before short-Gate implementation |
| 2 | W1.11-G2 + W2.12/W2.16 | Durable authority, fencing, WAL, atomic root/checkpoint publication, backend durability, torn-write/uncertain-commit recovery |
| 3 | W3.5 | Exact Graph/CAS/Registry/Handle/Capability trust and rights |
| 4 | W3.6 | Verified loader for selected executable format |
| 5 | W3.7 | Process isolation/resource enforcement in approved environment |
| 6 | W3.8/W3.9/W3.10 | Filesystem projection, multi-process recovery, lifecycle/rollback |
| 7 | Selected W4 | Usable Shell/window/compositor, assets/text, input/focus/accessibility and corpus-required audio |
| 8 | Selected W6 route | Only API/ABI/ISA/backend subset required by pilot |
| 9 | W2.21 | Owner checkpoint participation, interval policy, recovery/status UI, durable backend |
| 10 | W7.3 E0 then approved E1/dedicated target | Cross-subsystem fault/recovery, then real app execution in approved environment |
| 11 | Proposed W7.10 | Pilot corpus + per-app/system recovery matrix |

W5 Unified AI is not a hard dependency for this first conventional-app Demo unless AI features are explicitly included. Preserve Personal AI pairing/context continuity for later AI integration without creating an unnecessary W3/W5 dependency cycle.

## 7. Proposed W7.10 gate

W7.10 — Runnable Common-Application Demo Gate (PROPOSAL / UNSCHEDULED): depends on W3.5–W3.10, selected W4, one selected W6 route, W2.16/W2.21 persistence gates and W7.3 E0; actual app execution requires separately approved environment; pilot corpus is small and representative; no broad compatibility or Alpha claim from a few successful apps. Does not change global NEXT.

## 8. Whole-plan clarity assessment

| Question | Assessment |
|---|---|
| Architecture principles/subsystem boundaries | Mostly clear and increasingly well governed |
| Individual software reference slices | Many well specified/tested within narrow scopes |
| Cross-subsystem dependencies/maturity | Present, but status snapshot drift shows synchronization needs attention |
| Periodic persistence policy | Newly specified; backend/end-to-end integration still blocked |
| Minimum common-app Demo definition | Previously missing as a dedicated gate; proposed here |
| Exact compatibility route/pilot corpus | Still a decision/evidence gap |
| End-to-end Demo schedule/environment approval | Not ready; derive from dependencies, do not guess |

**Overall: sufficiently clear to continue engineering, not yet sufficiently closed to promise a usable common-app Demo.** Blockers are finite and identifiable; they do not mean the architecture must restart. Close missing contracts/integration gates in dependency order, then demonstrate a small real app corpus.

## 9. Safety and maturity

Documentation/planning only. No Runtime/test changes, host observation, physical storage writes, swap changes, VM execution, kernel/driver/device work or hardware operations authorized. Existing restricted test boundaries remain unchanged. Master Plan alone controls execution order.

