# Mainspace Module Boundary Split Plan


> **計畫治理：** 本文件是專項技術計畫；全專案排序、依賴裁決與唯一 NEXT 以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。本文件不得自行改變跨子系統執行順序。

**Status:** W1.13-B1 Graph package extraction ACCEPTED; W1.13-B2-A0–A3 ACCEPTED; B2-A4 API encapsulation/compatibility ACCEPTED and CLOSED (100 selected pure/in-memory final tests). B3.0 ResMgr decomposition source audit is ACCEPTED; B3.1 accounting domain contracts and ownership freeze is NEXT. See `research/RESMGR_DECOMPOSITION_SOURCE_AUDIT_2026-12-06.md` and `plans/MAINSPACE_B3_RESMGR_DECOMPOSITION.md`. B2-A4 closure does not itself authorize broad module movement; each extraction batch still requires source-grounded importer/ownership audit and compatibility gates. No commit/push.


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-GOV-001；R-APP-001（Graph package）；R-AI-001（B7 Unified AI）**。
- **階段對應：** G0-B、B0–B7：按實際拆分領域參考；先做 source/import/lock/identity review，再允許最小 extraction。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 1. Target package boundaries

```text
runtime/
  core/
    state.py
    lifecycle.py
    storage_contracts.py
    journal_contracts.py
  os_runtime/
    supervisor.py
    session/
    policy/
    resource/
    persistence/
  mainspace/
    manager.py
    objects.py
    services/
      fs.py
      mem.py
      objects.py
  graph/
    __init__.py
    model.py
    application_graph.py
    resolver.py
    plan.py
    runtime.py
    catalog.py
    registry.py
    application_supervisor.py
  presentation/
    contracts.py
    scene.py
    audio.py
    assets/
    window/
    input/
    accessibility/
  isolation/
    l5/
      supervisor.py
      translator.py
      namespace.py
      landlock.py
      policy.py
  adapters/
    cli/
    web_ui/
    wire/
applications/
  unified_ai/
examples/
research/
plans/
records/
```

This is a target map, not an immediate directory move. Existing public import paths remain valid through compatibility facades until all consumers have migrated.

## 2. Extraction batches

| Batch | Scope | Required upstream audit | Compatibility rule | Exit gate |
|---|---|---|---|---|
| B0 | Preserve public entrypoints | CLI, UI, tests, __main__, import map | runtime.supervisor.Supervisor remains stable | Import tests + wire reconnect + lock ownership tests |
| B1 | Graph-native modules | Graph/CAS/Registry/GraphSupervisor imports, CAS data formats, lease/GC lifecycle | GraphSupervisor has distinct module/package; no OS Supervisor replacement | Graph/CAS/Registry/Supervisor tests; static audit recorded, B1 exit still OPEN |
| B2 | Mainspace core vs Gate services | Handle/Object/Job/Policy/Sticky ownership, handler closures, revocation | Existing Gate IDs, method IDs, rights bits and error codes stay compatible | Scoped object ownership, cross-job refs, handle acquire/release drain, policy enforcement, MemService accounting, concurrency and negative-permission tests |
| B3 | Resource Manager decomposition | ResMgr callbacks, accounting ownership, events, file persistence | ResMgr facade preserves existing public methods and result schemas | AccountingPort: reservation IDs/leases, idempotent release, P→U commit/revert, callback failure propagation, concurrency and recovery tests |
| B4 | Presentation | DisplayBroker/InputRouter/WineDisplay boundaries, new Presentation contracts | Pure contracts/scene/audio cannot import device backends | CPU/mock tests only |
| B5 | L5 isolation | syscall ABI, Translator, namespace, Landlock, seccomp, pinned-FD ownership | No changes mixed with ordinary runtime refactors | Static review + mock boundary tests; VM requires separate approval |
| B6 | CLI and Web UI adapters | Every command/endpoint and lifecycle behavior | CLI/UI become thin adapters; no duplicated lifecycle owner | CLI/API contract tests + state restore/lock ownership + endpoint side-effect audit |
| B7 | Unified AI app | U0–U8 migration ledger, Graph Registry/Supervisor, Presentation contracts | No original-repo runtime dependency | Per-work-package acceptance |

## 3. Rules for each extraction

1. Before moving a module, list all importers, dynamic import sites, public symbols, CLI commands, HTTP endpoints, tests and external scripts.
2. Freeze input/output schemas, Gate IDs, method IDs, serialized fields and error semantics.
3. Identify object owner and lifecycle owner. Never split a closure away from the object it mutates without an explicit service interface.
4. Map file roots, file formats, lock files, atomicity, fsync assumptions and migration policy.
5. Map resource budgets and callbacks, including who reserves, commits and releases capacity.
6. Map capability and trust flow. A new adapter must not widen rights.
7. Add compatibility tests before changing import paths.
8. Move one bounded batch, run its tests, inspect the diff, then update this plan and dependency map.
9. Keep old import facades until no supported consumer uses them; removal requires an explicit deprecation cycle.
10. No commit/push unless explicitly requested.

## 4. Current G0 findings

- Direct local Python import graph: no strongly connected components were found by the AST scan. This does not rule out runtime cycles through dynamic imports/callbacks.
- Legacy runtime.supervisor.Supervisor was displaced by GraphApplicationSupervisor and caused runtime.cli import failure. It has been restored; GraphApplicationSupervisor now lives in runtime.graph_supervisor.
- Legacy Supervisor is a composition root for Mainspace, ResMgr, WireHost, sessions, policy and persistence. G0-C found that status restore is partial (not crash recovery), journal replay has no session/job producers, and stop could unlink a lock it did not own; lock release now checks FD + inode ownership. Stale lock recovery, boot exception cleanup, shutdown drain and persistence durability remain open.
- ResMgr has callback edges into its own accounting state; moving its children without explicit callback contracts risks capacity ledger corruption. G0-B reproduced and fixed two update-accounting defects (committed U rollback leak; failed update duplicate P release) and aggregate over-release masking. Snapshot/GC callback failure handling, reservation TTL/IDs and concurrency remain open.
- Mainspace Gate services close over the Mainspace instance and mutate object/handle state. G0-D reproduced cross-job object deletion, PER_JOB name-index collision, and check_rights returning true for a FREED handle. B2.1 fixed HandleView/state-aware rights and removed Mainspace private _entries reads. B2.2 added scoped namespace keys, trusted job tenant/persona metadata, immutable owner_id and scoped grant checks. B2.3 adds an object reference ledger, per-handle detach and shared-object-safe finalization; job destruction leaves a draining tombstone if references remain. B2.4 now adds unique operation lease tokens, method-level handle contracts, Gate finally-release and automatic draining-job reap. B2.5 adds ACTIVE/DRAINING/DESTROYED, bounded drain wait, timeout tombstones and automatic completion on final lease release. B2.6 wires explicit method policy points through Gate and direct create/grant/close/destroy paths; DENY/DEFER/unknown/exception fail closed and identity comes from trusted job metadata. B2.7 adds ObjectType finalizers with retryable failure state and connects MemService bytearray slots to ResMgr X accounting. B2.8 adds Mainspace/HandleTable/Policy/Sticky/Metrics/MemService synchronization, per-object execution locks and a conservative FS service lock. Child-manager lock-order audit, FS finalizer/path-level locking, cross-process coordination and ABI golden tests remain open. No extraction yet.
- FS service path-string model is not the same security model as L5 pinned-FD path mediation.
- UI server constructs a Supervisor per HTTP request; repeated ResMgr initialization performs read-only host capacity observation.
- L5 modules load libc with ctypes at module import, but kernel operations occur only when specific methods are invoked. Keep imports and execution side effects distinct in the audit.

## 5. Next batch

W1.13-B1 Graph package extraction and B2-A0 ownership audit are ACCEPTED. B2-A1 Supervisor/Mainspace drain/restart, B2-A2 trusted namespace/MemService bounds, B2-A3 Wire ingress and B2-A4 API encapsulation/compatibility are ACCEPTED within their scoped evidence. The unique master plan declares B3 ResMgr decomposition audit as NEXT. B2-A4 closure is not a blanket authorization for arbitrary module movement; B3 starts with a source-grounded ownership/callback/lock audit. See `records/B2_A0_MAINSPACE_GATE_OWNERSHIP_AUDIT_2026-12-06.md`, `records/B2_A1_SUPERVISOR_MAINSPACE_DRAIN_RESTART_2026-12-06.md`, `records/B2_A2_TRUSTED_SCOPE_MEMORY_BOUNDS_2026-12-06.md` and `plans/MAINSPACE_B2_A3_WIRE_INGRESS.md`. No filesystem/L5 tests ran in the final A1/A2 acceptance batches.

1. The six approved real CAS bounded-reader filesystem tests in tests/test_cas_bounded_read.py passed in a disposable isolated VM; the separately approved four-case F3-C6 raw/chunk blob symlink/FIFO follow-up also passed (4 passed in 0.07s). Each VM batch had its own approval. B0 VM approval was not reused.
2. F2 catalog publication → Registry lease handoff is ACCEPTED within the scoped Linux CAS flock/GC/process-lifetime behavior: seven pure lease tests plus four golden fixtures passed, and ten selected real-CAS/GC/process/Registry tests passed in the separately approved disposable guest. Full evidence is in records/W1_13_B1_F2_DISPOSABLE_VM_EXECUTION_2026-12-06.md. W1.11-G2 durable authority remains W2.16.
3. F3-C6 is now scoped ACCEPTED: the four exact raw/chunk symlink and FIFO tests passed in a separately authorized RAM-only disposable QEMU/KVM guest (4 passed in 0.07s). Full execution evidence is records/W1_13_B1_F3_C6_DISPOSABLE_VM_EXECUTION_2026-12-06.md. This does not authorize broader filesystem suites.
4. F6 persisted catalog `/1` fixtures are scoped ACCEPTED: one valid golden root/two shards, five malformed-root cases and four malformed-shard cases passed (10/10) in a separately authorized RAM-only disposable QEMU/KVM guest. This does not prove general filesystem safety or durability.
5. F4 legacy raw-read safety and F5 chunk-manifest/GC reachability remain explicit dispositions; F7 remains software-only; F8 remains opt-in; F9 package split waits for compatibility gates.
6. EXTRACT-01A is ACCEPTED: `runtime/graph.py` moved byte-identically to `runtime/graph/_legacy_impl.py`; `runtime/graph/__init__.py` is the compatibility facade and 23 pure compatibility/golden tests passed. EXTRACT-01B is ACCEPTED: pure Graph identity/value/protocol declarations moved into `runtime/graph/model.py`; 23 pure compatibility/golden tests passed, including pickle/type-hint and importer checks. EXTRACT-01C is ACCEPTED: immutable `ExecutionPlan` and deferred expansion moved to `runtime/graph/plan.py`; 44 selected pure/in-memory tests passed, including deferred expansion and golden plan hashes. EXTRACT-01D is ACCEPTED: `NodeHandle` and `GraphRuntime` moved to `runtime/graph/runtime.py`; 44 selected pure/in-memory tests passed, including lazy bounded-reader type hints and deferred expansion. EXTRACT-01E is ACCEPTED: `ApplicationGraph` moved to `runtime/graph/application_graph.py`; 44 pure/in-memory tests passed and `_resolve_snapshot()` remains unchanged. EXTRACT-01F is ACCEPTED: the resolver algorithm moved into `runtime/graph/resolver.py`; `ApplicationGraph._resolve_snapshot()` remains a thin compatibility wrapper and 44 selected pure/in-memory tests passed. EXTRACT-01G is ACCEPTED: `_legacy_impl.py` was removed and `runtime/graph/__init__.py` now assembles the stable 18-item export facade directly from model/plan/runtime/application_graph, with resolver/private attribute fallback; 44 selected pure/in-memory tests passed. EXTRACT-02 is ACCEPTED: `runtime/graph/catalog.py` is byte-identical to the prior catalog implementation; `runtime.graph_store` remains a public/private compatibility facade and 44 selected pure/in-memory tests passed. EXTRACT-03 is ACCEPTED: `runtime/graph/registry.py` owns ApplicationRegistry; `runtime.application_registry` retains both public exports, `_serialize_snapshot` and old class module paths; 44 pure/in-memory tests passed. EXTRACT-04 is ACCEPTED: `runtime/graph/application_supervisor.py` owns GraphApplicationSupervisor and the old `runtime.graph_supervisor` facade preserves its exports/module paths; final selected Graph/Registry/Supervisor suite passed 61 tests. B1 is ACCEPTED within its scoped evidence. NEXT is B2-A0 ownership/importer audit; no Mainspace/Gate file move until that audit and its compatibility gate pass.

### G0-B follow-up — ResMgr lock-order audit (2026-12-05)

- Static audit completed in `research/RESMGR_LOCK_ORDER_AUDIT_2026-12-05.md`.
- Current child managers have no internal Lock/RLock in inspected source, so no existing child-lock inversion is demonstrated.
- User-supplied migration copier and update verifier execute while ResMgr's global RLock is held; callbacks that synchronously wait for another thread which calls ResMgr can deadlock. Long child ticks also stall unrelated ledger operations.
- Public child-manager attributes can bypass ResMgr's serialization contract.
- Before B3 extraction: define two-phase callback execution outside the global lock, explicit state/version validation on commit, and read-only child snapshots. Do not add child locks until a single lock order and callback rule are specified.


### B2.11/B2.12 implementation update (2026-12-05)

- ResMgr Update verifier callbacks now use snapshot → callback outside lock → version/state revalidation under lock. ResMgr facade rejects custom migration copier until a two-phase copy protocol exists. Direct public child-manager attributes remain an encapsulation gap.
- FS now uses bounded streaming READ/WRITE, per-file write cap, directory listing cap and path length/component caps. Aggregate sandbox quota and path-string TOCTOU remain open; this is not equivalent to L5 pinned-dirfd mediation.
- Focused validation: 100 passed across ResMgr/update/migration and Mainspace FS suites.


### FS capability boundary next phase

The next FS sequence is specified in plans/MAINSPACE_FS_CAPABILITY_BOUNDARY_PLAN.md: RootCapability + FileDescription + injected backend; MockFsBackend first; compatibility path backend isolated; quota reservation ledger; Linux openat2 implementation reserved for a separately approved disposable VM. B2.12 remains bounded path-based I/O and is not a security boundary.


### W1.13-B0 preflight update (2026-12-05)

Static preflight is recorded in
research/MAINSPACE_ENTRYPOINT_COMPATIBILITY_AUDIT_2026-12-05.md:

- 100 modules / 160 direct local import edges / 0 SCC / 0 parse errors across
  runtime, applications and ui.
- Installed console script, python -m runtime, legacy OS Supervisor,
  GraphApplicationSupervisor, WireHost and all 32 CLI command handlers mapped.
- Seven GET and four POST UI routes mapped. Query endpoints instantiate a new
  Supervisor; constructor creates the runtime root, and restoring READY or
  DEGRADED may create fs-sandbox and re-register Gate services. No auth layer
  was found in the UI Handler; non-loopback exposure is not acceptable without
  explicit authentication and CSRF/origin controls.
- Pure-memory framing tests now verify exact total/payload lengths and reject
  malformed frames; an in-memory socket double verifies WireHost dispatch,
  bound job identity and close-on-malformed-frame behavior. Valid encoding is
  unchanged.

Selected import/framing/dispatch/socket-path ownership/B2 regression passed
90 tests. WireHost start now refuses an existing path; after bind it records
socket device/inode identity and stop only unlinks a matching path. Mocked tests
cover the guard, but lstat/unlink is not atomic and still has a narrow TOCTOU
race. B0 ACCEPTED (2026-12-05): all 15 real socket/reconnect/lock/entrypoint tests
passed in one disposable QEMU/KVM VM. Normative criteria and execution
artifacts are recorded in
`records/W1_13_B0_DISPOSABLE_VM_ACCEPTANCE_STANDARD_2026-12-05.md`,
`records/W1_13_B0_DISPOSABLE_VM_EXECUTION_2026-12-05.md` and
`records/evidence/`. The lstat/stat-to-unlink check remains non-atomic and
does not prove TOCTOU freedom; stale-lock recovery and W1.11-G2 remain open.
NEXT: B1 Graph-native boundary audit. Preserve the legacy OS Supervisor and
separate GraphApplicationSupervisor entrypoints.
