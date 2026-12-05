# W1.13-B2-A0 — Mainspace / Gate Ownership Audit

**Date:** 2026-12-06  
**Status:** ACCEPTED — static ownership/call/resource/security audit complete; no B2 module movement  
**Next:** W1.13-B2-A1-SUPERVISOR-MAINSPACE-DRAIN-RESTART

## 1. Scope and safety boundary

Re-audited the current post-B1 source layout before any Mainspace/Gate extraction. Scope covered importer and direct field consumers; Gate ABI and service contracts; Mainspace, HandleTable, object/job/reference ownership; policy and sticky state; MemService and ResMgr accounting; WireHost framing/concurrency; Supervisor boot/stop/restart; FsService path/resource limits; UI control-plane exposure.

Method: static Python source/AST/import review, source-level call/lock tracing, and pure in-memory probes. No filesystem-backed integration tests, real Unix listener, runtime Supervisor, VM/Guest, namespace/mount/Landlock/seccomp, `tests/l5/`, device, firmware, driver, DMA, VFIO/PCIe, GPU or physical hardware operation was run.

## 2. Regression evidence

Selected non-filesystem contract/Mainspace/Wire-memory tests: **100 passed in 0.16s**. The selection was generated from exact test node IDs in the following areas, excluding every test with a `tmp_path` parameter:

- Gate ABI golden, GateCall/GateResult and error contracts;
- HandleTable generation/state/refcount/lease contracts;
- Mainspace ownership, reference ledger, job drain, finalizer and concurrency contracts;
- Policy/Gate enforcement and object-service least privilege;
- MemService in-memory allocation/accounting behavior;
- Sticky cache and in-memory filesystem backend contracts;
- in-memory Wire framing/host socketpair contracts;
- metrics and selected policy behavior.

`git diff --check` passed. This selected suite does not prove host filesystem confinement, real Unix socket permission, process-level admission, kernel isolation or hardware safety.

Four additional pure in-memory probes reproduced the specific findings below:

1. `MemService.WRITE` at offset `-1` returned success and grew an 8-byte slot to 9 bytes while `MemService.used` remained 8.
2. A job with no trusted tenant context could create a `PER_TENANT` object by supplying `tenant_id="caller-selected-tenant"`; granting that object to the creating job returned handle `0`, but the object remained in `Mainspace.objects` with no reference.
3. `PolicyModule.query("NOT_A_PO_POINT", ...)` returned `ALLOW`, while `PolicyModule.query("PO_NOT_DECLARED", ...)` returned `DEFER`.
4. Registering a second `MemService` finalizer on the same `Mainspace` raised `ValueError: finalizer already registered for shm`.

## 3. Importer and call graph

### 3.1 Direct importers / consumers

The Mainspace/Gate implementation is not a leaf package. Its direct consumers include:

| Boundary | Important direct consumers |
|---|---|
| `runtime.mainspace` | `runtime/cli.py`, `runtime/bench.py`, `runtime/l5/translator.py`, `runtime/supervisor.py`, `runtime/services/*`, `ui/server.py`, tests |
| `runtime.mainspace.manager` | `runtime/mainspace/__init__.py`, `runtime/services/objects.py`, metrics/Wire tests |
| `runtime.mainspace.objects` | Mainspace manager, Objects/Fs/Mem services, package exports |
| `runtime.contract.handle` | Mainspace manager, Fs/Mem/Objects services, runtime catalog/bindings, benchmark and L5 translator |
| `runtime.contract.gate` | Mainspace manager, all three built-in services, Wire framing/host, Supervisor, CLI, UI, catalog/bindings, tests |
| `runtime.contract.sticky` | Mainspace manager, contract package exports, metrics and sticky tests |
| `runtime.policy` | Mainspace manager, Supervisor, policy tests |
| `runtime.services.objects/fs/mem` | Supervisor bootstrap, CLI, UI demo, runtime catalog/bindings and service tests |
| `runtime.wire.host` | Supervisor, Wire package exports and Wire tests |
| `runtime.supervisor` | CLI, UI server, entrypoint and lifecycle tests |
| `runtime.catalog` | CLI, UI, generated bindings and Gate contract tests |

Additional direct state consumers include `runtime/bench.py`, `runtime/cli.py`, `runtime/l5/translator.py`, `runtime/supervisor.py` and `ui/server.py`. They read `Mainspace.objects`, `handle_tables`, `services`, `jobs`, `sticky`, and metrics directly. The L5 references are static inventory only; no L5 code or tests were executed.

### 3.2 Runtime call path

1. `Supervisor.start()` constructs/registers Objects, Fs and Mem services, creates the fixed `boot` job, then optionally starts `WireHost`.
2. `WireHost._serve()` accepts a Unix-domain connection and starts a daemon thread for each connection.
3. Each connection thread calls `recv_frame()`, `unframe_gate_call()`, then `Mainspace.gate(call, job_id=self.job_id)`.
4. `Mainspace.gate()` verifies job/admission, registered gate/method, obtains a HandleLease from the contract's `arg_index`/rights tuple, snapshots the policy point, queries policy outside the Mainspace metadata lock, acquires the per-object lock, invokes the service handler, releases the object lock and HandleLease, then updates metrics/sticky metadata.
5. Built-in service handlers use Mainspace object/handle APIs and their own service locks. MemService owns bytearray slots and optionally charges/releases the ResMgr through `ResMgrMemoryAccountingPort`; FsService owns path-based FileDescription state and serializes service operations with one service lock.

### 3.3 Gate ABI compatibility

Gate ABI 2.1 remains frozen by the K01–K05 golden contract: 72-byte little-endian GateCall, 40-byte GateResult, Gate/Method IDs, rights bits and numeric MsError codes. The object/method map is unchanged. `GateCall.persona_tag` remains RESERVED and is not trusted; Mainspace uses the job context's persona. `MAX_DESC` and `MAX_IOVEC` are declared and exported, but `validate_desc_count()` / `validate_iovec_count()` have no runtime call sites and the current wire path does not parse an `arg_block` descriptor array. Descriptor/IOVEC execution remains a software-contract gap, not an implemented memory ABI.

## 4. Ownership and lifecycle findings

### 4.1 What is now correct within the in-process contract

- Mainspace owns the global object map, namespace/name index, per-job HandleTables, `object_refs`, object locks, finalizer registry, service registry, job contexts/states, Policy reference and StickyCache.
- Namespace index keys are `(namespace.value, owner_id, name)`, eliminating the earlier cross-job `(namespace,name)` collision.
- Object reference ledger tracks `(job_id, encoded_handle)`; closing one job's handle does not finalize an object still referenced by another job.
- HandleTable owns generation/index, rights, scope, refcount, state and active lease IDs. `inspect()` returns an immutable `HandleView`; `check_rights()` requires `VALID`; `lookup()` remains a legacy mutable `HandleEntry` API.
- `Mainspace.gate()` acquires a HandleLease before handler invocation and releases it in `finally`; close/revoke blocks new acquisition while existing operations drain.
- `destroy_job()` marks the job DRAINING, revokes handles, detaches freed references, waits up to its own bounded timeout and only reaps after every handle is FREED.
- Object finalizers run outside the Mainspace metadata lock. Finalization errors preserve the object for explicit retry; new grants are blocked while finalizing or after failure.
- `_policy_allows()` snapshots trusted job identity under the Mainspace lock, queries Policy outside that lock, and fails closed on exceptions or non-ALLOW/non-ALLOW_ONCE replies.
- Mainspace metadata lock precedes HandleTable/Sticky locks; Gate releases the metadata lock before policy and per-object handler execution. Built-in Mem/Fs service locks are acquired inside object locks for handle-bound operations. Finalizers run outside the Mainspace lock. B2.11 callback-lock work remains a separate ResMgr boundary.

### 4.2 Confirmed ownership/API gaps

**A0-O1 — Tenant/persona ownership can be selected without trusted job identity (P1).** `_ownership_key()` uses `trusted_owner or tenant_id/persona_id`. A job with no trusted tenant/persona can create an object in another owner namespace by supplying the optional argument. The creating job then cannot receive a handle, but the object remains registered and unreferenced. Policy input does not include the requested tenant/persona owner, and there is no explicit delegation capability. If administrative delegation is intended, its authority contract is missing; otherwise caller-supplied owner fallback must fail closed. Source: `runtime/mainspace/manager.py:269-294,313-334,354-376`.

**A0-O2 — Mutable object and manager internals remain exposed (P2 / trusted-code boundary).** `get_object()` returns the live mutable `MsObject`; `MsObject.data`, `traits` and `_owner_id` are mutable, and `MsObject.create()` retains caller-provided non-empty dict/traits references. `Gate` context passes the entire Mainspace instance to handlers. Mainspace maps (`objects`, `handle_tables`, `object_refs`, service registries, job context) are public. `HandleTable.lookup()` returns a live mutable entry even though `inspect()` is immutable. This is acceptable only while all service handlers are trusted in-process code; it is not a process/plugin security boundary. Sources: `runtime/mainspace/manager.py:41-60,336-351,439-444`; `runtime/mainspace/objects.py:37-71`; `runtime/contract/handle.py:128-150`.

**A0-O3 — Public `policy_checked=True` bypass (P2 / trusted-code boundary).** `close_handle()` permits callers to skip the `PO_HANDLE_CLOSE` check through a public boolean. Built-in services use it only after Gate has checked their method policy point, but arbitrary in-process callers can bypass the check. Replace with a private checked path/token or make it inaccessible to untrusted service registrations. Source: `runtime/mainspace/manager.py:545-585`.

## 5. Lifecycle and service findings

**A0-L1 — Supervisor shutdown is simulated, not connected to Mainspace drain (P0).** `Supervisor.stop()` records `timeout_ms` but never uses it, sets `drained_ok=True` for both `soft` and `drain`, does not call `Mainspace.destroy_job("boot", ...)`, writes the final checkpoint/journal and transitions to STOPPED before it calls `WireHost.stop()`. New Gate calls can still be accepted while the Supervisor reports DRAINING/STOPPED because the Mainspace boot job remains ACTIVE until a separate caller drains it. No Mainspace handles, active leases or service finalizers are included in the claimed clean shutdown. Sources: `runtime/supervisor.py:185-239`; `runtime/mainspace/manager.py:102-157,425-498`.

**A0-L2 — Supervisor restart reuses the old Mainspace/finalizer registry (P0).** `restart()` calls `stop()`, resets only state and SessionManager, then calls `start()` on the same Mainspace. `start()` creates a new MemService and calls `make_handler()`, which registers a new bound `_finalize_shm` callback. Mainspace permits only one distinct finalizer per ObjectType. Pure in-memory reproduction confirms a second MemService registration on the same Mainspace raises `ValueError: finalizer already registered for shm`. The old boot job and in-memory object state are also not rebuilt. Sources: `runtime/supervisor.py:135-151,241-247`; `runtime/services/mem.py:66-95`; `runtime/mainspace/manager.py:203-216`.

**A0-L3 — Mainspace job tombstones are unbounded (P2).** `reap_job()` removes active job/context/handle table but permanently retains `job_states[job_id] = DESTROYED` and `_job_drain_events[job_id]`. This may support idempotent queries, but no retention cap/compaction exists. Sources: `runtime/mainspace/manager.py:159-185`.

**A0-L4 — Service finalizer ownership is singleton-per-ObjectType (P2).** This is internally consistent for one MemService per Mainspace, but makes service replacement/restart require a fresh Mainspace or explicit finalizer ownership transfer. The current Supervisor does neither.

## 6. Resource and wire ingress findings

**A0-R1 — Wire frame length is unbounded (P0).** `recv_frame()` trusts a 32-bit length prefix and calls `_recv_exact(sock, total)` without a maximum. A peer can announce a huge body or send it slowly; the receiver accumulates data and blocks a dedicated connection thread. Source: `runtime/wire/framing.py:106-109`.

**A0-R2 — WireHost connection concurrency is unbounded (P0/P1).** `_serve()` starts a new daemon thread for every accepted connection; `listen(8)` is only the pending accept backlog, not an active-connection cap. There is no per-connection idle/read timeout, no worker limit and no worker-thread registry/join. `stop()` closes sockets and joins only the accept thread; its own comment states connection threads are outside the wait boundary. Sources: `runtime/wire/host.py:20-26,80-112`.

**A0-R3 — Wire clients share one boot job (P1).** Supervisor constructs `WireHost(..., job_id="boot")`; WireHost passes that same job ID for every connection. There is no per-connection principal/job binding or authentication. Per-job object ownership therefore does not isolate clients connected to the same WireHost. `GateCall.persona_tag` is reserved and cannot supply identity. Sources: `runtime/supervisor.py:135-149`; `runtime/wire/host.py:14-18,114-127`; `runtime/contract/gate.py:46-56`.

**A0-R4 — Socket/root permissions are not explicitly hardened (P1).** `root_dir()` uses ordinary `mkdir()` without a restrictive mode/ownership check; WireHost binds the socket without an explicit chmod or peer-credential check. Effective access depends on parent directory permissions and process umask; the current source does not prove a private socket boundary. Sources: `runtime/storage.py:11-27`; `runtime/wire/host.py:28-56`.

**A0-R5 — UI control-plane ingress has no auth/CSRF/body cap (P1 if non-loopback).** UI defaults to `127.0.0.1` but permits a caller-selected host. `ThreadingHTTPServer` serves `/api/start`, `/api/stop` and `/api/restart` without authentication or CSRF/origin policy; POST reads the caller-supplied Content-Length without a maximum. This must remain loopback-only until authenticated control-plane policy exists. Sources: `ui/server.py:31-33,93-118,144-152`.

## 7. Data, policy and sticky findings

**A0-D1 — MemService accepts negative in-process offsets (P1).** WRITE checks only `offset + len(data) > len(buf)`; it does not reject negative offsets. A pure in-memory GateCall with offset `-1` wrote successfully and expanded an 8-byte bytearray to 9 bytes while `used` stayed 8. READ similarly lacks explicit offset/max_len validation. The wire ABI encodes args as unsigned u64, so this reproduction applies to direct in-process GateCall/API callers, not a valid packed wire negative value; the service API should still reject invalid ranges. Sources: `runtime/services/mem.py:158-201`; `runtime/contract/gate.py:96-101`.

**A0-D2 — MemService quota is global to the service, not per job (P2).** One `max_total`/`used` counter and one slot map cover all jobs. ResMgr accounting is global object placement/reclaim, not a per-job fairness budget. One job can consume the service's entire configured 64 MiB. Source: `runtime/services/mem.py:66-76,99-128`.

**A0-P1 — Policy point namespace is not validated (P1 configuration hazard).** Unknown `PO_*` points correctly return DEFER and the Mainspace tests cover that case. However, `PolicyModule.query()` returns ALLOW for any unknown point not beginning with `PO_`; `Mainspace.register_service()` copies policy point strings without validating their namespace/registry. A misspelled or malformed unprefixed point can therefore bypass the intended unknown-point fail-closed branch. Sources: `runtime/policy.py:136-144`; `runtime/mainspace/manager.py:397-410`.

**A0-P2 — Policy decision logging is not authoritative (P2).** `_record()` catches and discards every logging exception; query is performed under the PolicyModule lock, so optional file I/O can also serialize policy decisions. Policy enforcement itself fails closed on query exceptions, but the decision log is best-effort only. Source: `runtime/policy.py:143-163`.

**A0-S1 — Sticky cache key is not job-scoped (P2 telemetry/dispatch correctness only).** Keys are `(cookie, handle_generation)` without job/table identity. Mainspace computes generation from `call.args[0]` even though method contracts store an arbitrary `arg_index`; current built-in handle methods use index 0. The lookup result is not used to bypass policy or dispatch, so this is not currently an authorization bypass; it can cause cross-job cache collisions and misleading hit/invalidation behavior. Sources: `runtime/contract/sticky.py:28-74`; `runtime/mainspace/manager.py:412-423,425-438,507-510`.

## 8. Filesystem and descriptor boundaries

- B2.12 bounded FsService I/O remains valid: 1 MiB read/write chunks, 64 MiB individual file write cap, 4096 directory entries and bounded path length/components.
- The service explicitly documents that `Path.resolve()` + path-string operations are not TOCTOU-safe. External path replacement between resolve and open/stat/write remains possible; this is not equivalent to the L5 pinned-dirfd/openat2 translator and remains a W2.3 MockFsBackend / future backend boundary.
- Gate `arg_block`, MsDesc and MsIovec are declarations; the current wire parser carries a fixed header plus opaque payload and does not resolve descriptor arrays or enforce descriptor/iovec count helpers. Do not claim the descriptor ABI is implemented.
- ObjectService's least-privilege rights ceiling is present; DEVICE/GPU_CONTEXT are software object types only. No hardware access or mapping is implemented.

## 9. Prior G0 defects rechecked

The following original G0 defects are now resolved within the tested in-process contract:

- cross-job object reference ledger prevents one job's close from finalizing another job's object;
- namespace index key includes namespace, owner and name;
- HandleTable rights checks require VALID state;
- Mainspace uses immutable `inspect()` views rather than reaching into `_entries`;
- Gate operation leases are connected to close/revoke and job drain;
- Policy queries are integrated and fail closed on exceptions/DEFER;
- built-in ObjectService no longer grants blanket rights;
- MemService accounting can be charged/released through the ResMgr port;
- Mainspace and built-in services have explicit locks and selected concurrency/fault tests.

These are software/in-process guarantees only; they do not establish kernel isolation or cross-process durable authority. W1.11-G2/W2.16 durable fencing/WAL/fsync/recovery remains separate.

## 10. Decision and next sequence (A0 snapshot)

**No Mainspace/Gate module movement in B2-A0.** B1 Graph extraction is accepted; B2 must now address the lifecycle/resource/ownership findings before moving Mainspace modules.

The original next sequence has since advanced:

1. **B2-A1 Supervisor/Mainspace drain and restart lifecycle — ACCEPTED**; see `records/B2_A1_SUPERVISOR_MAINSPACE_DRAIN_RESTART_2026-12-06.md`.
2. **B2-A2 trusted tenant/persona owner binding and MemService range validation — ACCEPTED**; see `records/B2_A2_TRUSTED_SCOPE_MEMORY_BOUNDS_2026-12-06.md`.
3. **B2-A3 bounded Wire ingress, connection admission, worker budgets, per-connection identity and socket permissions — CURRENT NEXT**; see `plans/MAINSPACE_B2_A3_WIRE_INGRESS.md`.
4. B2-A4 Mainspace/HandleTable object-view encapsulation and job-scoped sticky metadata.
5. W2.3 FsService backend injection and eventual descriptor/dirfd boundary; do not fold durable W2.16 or L5/kernel isolation into B2.

The unique current NEXT is defined by `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` section 4. No commit/push.


## 11. Follow-up acceptance sequence — 2026-12-06

- **B2-A1 Supervisor/Mainspace drain-restart ACCEPTED:** 66 pure/fake cases passed. See `records/B2_A1_SUPERVISOR_MAINSPACE_DRAIN_RESTART_2026-12-06.md`.
- **B2-A2 trusted namespace/MemService bounds ACCEPTED:** four exact pure tests passed. See `records/B2_A2_TRUSTED_SCOPE_MEMORY_BOUNDS_2026-12-06.md`. The fixes were applied to `_ownership_key()` and MemService READ/WRITE range validation; Gate ABI remains unchanged.
- **Current NEXT: B2-A3 Wire ingress bounds and identity.** See `plans/MAINSPACE_B2_A3_WIRE_INGRESS.md`.
- An early B2-A1 aggregate test command unintentionally included five `tmp_path` ResMgr tests; it is disclosed and excluded from acceptance in `records/TEST_BOUNDARY_DEVIATION_2026-12-06_B2_A1.md`. The final A1/A2 acceptance runs explicitly excluded filesystem-backed tests.


## 11. Follow-up dispositions after A0 — 2026-12-06

The findings above describe the A0 source snapshot. Subsequent accepted slices closed several of them; they are not current open defects:

| A0 finding | Current disposition | Evidence |
|---|---|---|
| A0-L1 Supervisor stop/drain ordering | **CLOSED by B2-A1**: begin Gate drain, stop WireHost, call bounded `destroy_job`, require truthful clean result and persistence | `records/B2_A1_SUPERVISOR_MAINSPACE_DRAIN_RESTART_2026-12-06.md` |
| A0-L2 restart generation/finalizer owner | **CLOSED by B2-A1**: clean restart resets Mainspace/Policy/Metrics/Session generation; unclean restart is refused | same A1 record |
| A0-R2 worker shutdown | **CLOSED for shutdown tracking/join by B2-A1**; active connection cap, frame cap and idle deadline remain B2-A3 | same A1 record; `plans/MAINSPACE_B2_A3_WIRE_INGRESS.md` |
| A0-O1 trusted tenant/persona owner fallback | **CLOSED by B2-A2**: require trusted job identity; caller-supplied owner can only assert an exact match | `records/B2_A2_TRUSTED_SCOPE_MEMORY_BOUNDS_2026-12-06.md` |
| A0-D1 negative MemService ranges | **CLOSED by B2-A2**: reject negative/bool/non-integer offset/max_len and use overflow-safe bounds | same A2 record |
| A0-L4 singleton finalizer per ObjectType | **Retained invariant**: service replacement within one Mainspace requires an explicit new generation/ownership transfer; Supervisor restart now creates a new Mainspace |

A1 supplemental hardening further added per-job in-flight Gate-call counts, finalizer-completion gating, per-job orphan cleanup and atomic WireHost connection/worker registration. Its supplemental 112-case pure/fake regression is recorded in the A1 acceptance record.

**Current master NEXT is B2-A3 Wire ingress bounds and identity**, not B2-A1/A2. Remaining A0 risks include unbounded frame size, unbounded active worker admission, missing per-connection identity, socket mode/peer credential policy, UI control-plane auth/body caps, policy-point name validation, mutable Mainspace object/handle views, sticky key scoping, job tombstone retention and FsService path TOCTOU. No filesystem/L5/kernel/hardware validation was implied by A0/A1/A2.
