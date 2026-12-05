# B2.8 — Mainspace / ResMgr Synchronization

**Status:** First synchronization layer and deterministic race tests complete in working tree; not committed.

## Locks introduced / confirmed

- Mainspace metadata: one reentrant _lock protects job/object/name/ref/finalizer/service metadata.
- HandleTable: per-table reentrant lock protects slot generation, rights, state, refcount, freelist and active lease tokens.
- Per-object lock: serializes Gate operations that operate on the same object.
- MemService: one reentrant lock protects slot allocation, byte count, accounting-object set and finalizer release.
- ResMgr: one reentrant lock serializes its resource ledger, capacity calculations, reservations, reclaim, and child-manager entry points. All ResMgr instance methods except constructor are guarded.

## Lock-order and callback rules

- Mainspace may acquire a HandleTable lock while holding Mainspace metadata lock.
- Gate acquires a Handle lease under metadata/HandleTable locks, then releases metadata lock before policy evaluation and handler execution.
- Per-object lock is acquired only after metadata lock is released.
- Service handlers may acquire their service lock and call back into Mainspace. Mainspace does not wait for a service finalizer while holding its metadata lock.
- Finalizers execute outside Mainspace metadata lock; SHM finalizer acquires MemService lock and then ResMgr lock.
- ResMgr uses an RLock because child-manager callbacks can re-enter ResMgr accounting methods on the same thread.
- No callback may wait for another service while retaining a Mainspace metadata lock.

## Concurrency tests

- 128 concurrent Handle grants produce unique handles and 128 reference-ledger entries.
- 128 concurrent closes detach every reference and invoke finalizer exactly once.
- Job destroy racing an admitted Gate operation enters DRAINING, rejects new work, and completes after the admitted lease exits.
- 200 concurrent durable placements never overcommit A; exactly 97 × 100 bytes are admitted from a 10,000-byte test capacity.
- 200 concurrent reservations preserve P accounting; concurrent releases return P to zero.
- 64 concurrent reclaim attempts of one object reclaim it exactly once.
- 64 concurrent MemService allocations and closes preserve both local and ResMgr X ledgers.

## Validation

- Mainspace / MemService / ResMgr concurrency-focused tests: **20 passed** (including adjacent lifecycle/accounting tests).
- Full repository test command was attempted once, but it included tests/l5/test_namespace.py, which performs real Linux fork + unshare(CLONE_NEWUSER | CLONE_NEWNS) probes. This crossed the project's A-level "no real namespace integration on the daily host" boundary and must not be repeated.
- The namespace test's subprocess successfully executed unshare(CLONE_NEWUSER | CLONE_NEWNS), then returned "uid/gid map setup failed" before mount propagation or /proc mount. The child process exited; the namespace existed only in that child. The test invocation itself was outside the permitted test boundary and is recorded separately.
- The full run reported 770 passed, 1 failed (that namespace environment-dependent test), but this is **not** an approved validation result for the A-level host-safe workflow.
- Subsequent validation must exclude all tests/l5/ tests and any test that invokes namespace, mount, Landlock, seccomp, KVM, or real guest setup. Use static inspection, mocks, pure policy tests and non-kernel unit tests only.

## Remaining risks / open work

- Reentrant locking serializes in-process access but does not establish cross-process ResMgr consistency.
- Child-manager internal locks and callbacks need a dedicated lock-order audit; an inversion could still deadlock if a child manager calls back while another thread holds the ResMgr lock and waits for that child.
- get_object() returns the mutable MsObject object; callers must not mutate its fields outside the documented object lock.
- FS service still needs explicit resource finalization and service-level synchronization.
- No crash-persistent finalization state or multi-process Mainspace protocol.


## B2.8 follow-up — additional Mainspace/service synchronization

After the initial B2.8 record, the following first-pass protections were added:

- Mainspace metadata RLock now guards job/object/name/ref/service/finalizer transitions.
- Gate acquires the Handle lease under metadata lock, then releases metadata lock before policy callback, per-object lock and handler execution.
- Per-object RLocks serialize operations on the same object while allowing different objects to execute concurrently.
- Finalizers are claimed under metadata lock but invoked outside it; completion/failure is committed under lock.
- HandleTable methods use a per-table RLock for generation, state, refcount, freelist and lease-token transitions.
- StickyCache, MetricsCollector and PolicyModule now guard mutable state with RLocks.
- MemService serializes slot/accounting state with its service lock.
- FsService serializes filesystem service calls with a conservative service-wide RLock. This protects distinct handles that refer to the same pathname, but limits filesystem parallelism until path-level locking is implemented.
- Mainspace no longer reads HandleTable private _entries; service code uses immutable inspect() views.
- Reentrant Policy and finalizer callbacks are tested not to execute while Mainspace metadata lock is held.

### Follow-up validation

Reviewed non-L5 focused command (no tests/l5 paths):
- Mainspace / Handle / Gate / Policy / Mem / FS transaction / Mem concurrency
- ResMgr / ResMgr concurrency / Update / Snapshot / GC / Migration / KeyRotation / Quarantine / Scrub / Events / Placement / Diagnostics
- Supervisor lock compatibility / Wire / Journal / Metrics / benchmark

Result: **296 passed in 3.28s**.  
Python compile, git diff --check, imports and 38 Markdown relative links (0 broken) passed.

This result excludes tests/l5 and is separate from the earlier unapproved command that accidentally included a real C Guest test.

### Still open

- ResMgr child-manager callback lock-order audit is incomplete; an inversion involving child locks and ResMgr RLock could still deadlock.
- FsService's service-wide lock is conservative; path-level lock ownership and FS finalizer remain future work.
- Mainspace.get_object returns a mutable MsObject reference. Callers must only mutate object data under the per-object lock held by Gate dispatch.
- No cross-process Mainspace synchronization, persistent revocation/finalization journal or crash recovery.
- Compatibility matrix K01-K05 needs explicit ABI snapshots/golden tests before package extraction.


## Final reviewed non-L5 regression after FS duplicate-open fix

- Added regression for two independent OPEN descriptions targeting the same sandbox path.
- Safe focused regression command covered Mainspace, Handle, Policy, MemService, FS transaction, ResMgr concurrency, lifecycle, Wire, Journal, metrics and benchmark tests.
- Result: **302 passed in 3.37s**.
- No tests/l5 paths were included.
- Python compile, git diff --check and 40 Markdown relative links (0 broken) passed.
