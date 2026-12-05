# B2 — Object / Handle / Gate Regression Matrix


> **計畫治理：** 本文件是專項技術計畫；全專案排序、依賴裁決與唯一 NEXT 以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。本文件不得自行改變跨子系統執行順序。

**Status:** Required test plan; cases are not yet implemented unless marked existing.  
**Rule:** Pure in-memory and temporary-directory tests only. No real device, kernel, VM or hardware access.

| ID | Area | Scenario | Expected invariant | Priority |
|---|---|---|---|---|
| B2-H01 | Handle | check_rights on FREED handle | false | P0 |
| B2-H02 | Handle | check_rights on CLOSING handle | false for new operation | P0 |
| B2-H03 | Handle | check_rights on REVOKING handle | false | P0 |
| B2-H04 | Handle | stale generation after slot reuse | old handle never resolves new object | P0 |
| B2-H05 | Handle | close twice | second close returns stable stale error; no duplicate free-list entry | P0 |
| B2-H06 | Handle | acquire then close | existing lease remains valid; new acquire denied | P0 |
| B2-H07 | Handle | release final lease after close | transition to FREED exactly once | P0 |
| B2-H08 | Handle | double release | detected/rejected; refcount never underflows | P0 |
| B2-H09 | Handle | rights insufficient during acquire | no lease granted | P0 |
| B2-O01 | Ownership | two PER_JOB objects same name, different jobs | independent index entries and lookups | P0 |
| B2-O02 | Ownership | same name, same job, same namespace | explicit duplicate error; no silent overwrite | P0 |
| B2-O03 | Ownership | PER_JOB lookup from another job | not found / access denied | P0 |
| B2-O04 | Ownership | PER_TENANT lookup within same tenant | allowed | P1 |
| B2-O05 | Ownership | PER_TENANT lookup across tenants | denied | P0 |
| B2-O06 | Ownership | PER_TENANT creation without tenant ID | fail closed | P0 |
| B2-O07 | Ownership | PERSONA_PRIVATE across personas | denied | P0 |
| B2-O08 | Ownership | PERSONA_PRIVATE creation without persona | fail closed | P0 |
| B2-O09 | Ownership | GLOBAL_RO grant with WRITE/ADMIN | denied | P0 |
| B2-O10 | Ownership | GLOBAL_RO read grant | allowed only for declared read rights | P1 |
| B2-R01 | References | same object has handles in two jobs; close first | object and second handle remain valid | P0 |
| B2-R02 | References | close final handle | object finalizes and index entry removed | P0 |
| B2-R03 | References | revoke one handle while another remains | only revoked reference detached | P0 |
| B2-R04 | References | destroy one job with shared object | other job retains valid handle/object | P0 |
| B2-R05 | References | finalizer invoked more than once | exactly one effective finalization | P0 |
| B2-R06 | References | finalizer throws | object enters explicit failure state; no false successful deletion | P1 |
| B2-G01 | Gate | operation references handle in args[0] | lease acquired before handler reads object | P0 |
| B2-G02 | Gate | handler raises exception | lease released in finally | P0 |
| B2-G03 | Gate | handler attempts close on active handle | new calls denied; current lease drains | P0 |
| B2-G04 | Gate | OPEN/ALLOC method has no input handle | metadata prevents accidental args[0] acquisition | P0 |
| B2-G05 | Gate | unknown job | MS_E_JOB_GONE; handler not invoked | P0 |
| B2-G06 | Gate | job DRAINING | new calls/grants rejected | P0 |
| B2-G07 | Gate | unknown Gate method/handler | MS_E_NOTSUP; no side effect | P1 |
| B2-P01 | Policy | explicit ALLOW | operation proceeds | P0 |
| B2-P02 | Policy | explicit DENY | MS_E_POLICY; handler not invoked | P0 |
| B2-P03 | Policy | DEFER without broker | fail closed; handler not invoked | P0 |
| B2-P04 | Policy | ALLOW_ONCE | one exact operation only | P1 |
| B2-P05 | Policy | policy raises exception | fail closed; handler not invoked | P0 |
| B2-P06 | Policy | unknown policy decision string | fail closed | P0 |
| B2-P07 | Policy | unknown policy point | cannot use generic default ALLOW | P0 |
| B2-P08 | Policy | forged GateCall.persona_tag | ignored; trusted server context used | P0 |
| B2-J01 | Job | destroy job with no in-flight calls | handles revoked, refs detached, job removed | P0 |
| B2-J02 | Job | destroy job while operation active | DRAINING; no early object finalization | P0 |
| B2-J03 | Job | drain timeout | BUSY/DEFERRED tombstone; retry can finish | P0 |
| B2-J04 | Job | repeated destroy | idempotent | P1 |
| B2-M01 | Mem | WRITE without RIGHT_WRITE | MS_E_RIGHTS; bytes unchanged | P0 |
| B2-M02 | Mem | READ without RIGHT_READ | MS_E_RIGHTS; no payload | P0 |
| B2-M03 | Mem | MAP without RIGHT_MAP | MS_E_RIGHTS | P0 |
| B2-M04 | Mem | FREE while another handle exists | slot remains until object finalization policy permits release | P0 |
| B2-M05 | Mem | final object release | slot removed and local used counter decremented exactly once | P0 |
| B2-M06 | Mem | allocation failure after object creation/grant failure | slot and used counter rolled back | P0 |
| B2-C01 | Concurrency | concurrent acquire and close | atomic outcome; no use-after-free | P0 |
| B2-C02 | Concurrency | concurrent grants and duplicate name | one deterministic result; index consistent | P1 |
| B2-C03 | Concurrency | concurrent destroy and Gate call | either admitted before DRAINING or rejected after; no middle state | P0 |
| B2-C04 | Concurrency | final two handles close concurrently | finalizer exactly once | P0 |
| B2-C05 | Concurrency | policy callback re-enters Mainspace | no global-lock deadlock | P1 |
| B2-K01 | Compatibility | Gate ABI pack/unpack | byte layout unchanged | P0 |
| B2-K02 | Compatibility | Gate IDs / Method IDs | unchanged | P0 |
| B2-K03 | Compatibility | rights bit values | unchanged | P0 |
| B2-K04 | Compatibility | existing MsError numeric values | unchanged | P0 |
| B2-K05 | Compatibility | legacy Mainspace API callers | compatibility adapter passes existing tests or fails closed on ambiguity | P0 |

## Existing observations / tests

- Existing mainspace and contract suite: 25 passed before B2 changes.
- Reproduced but not yet protected by dedicated tests: B2-H01, B2-O01, B2-R01.
- Existing tests cover basic Object OPEN/CLOSE/LOOKUP, Mem ALLOC/READ/WRITE/FREE and selected rights denials.
- The above passing count does not imply the missing cross-job, revocation, policy or concurrency contracts are implemented.

## Release gates

- B2.1 may merge only after H01-H09 pass.
- B2.2 may merge only after O01-O10 pass.
- B2.3/B2.4 may merge only after R01-R06 and G01-G04 pass.
- B2.5 may merge only after G05-G06 and J01-J04 pass.
- B2.6 may merge only after P01-P08 pass.
- B2.7 may merge only after M01-M06 pass.
- B2.8 requires all P0 tests, compatibility tests K01-K05 and concurrency tests C01-C04.
- No package extraction until all P0 cases pass and the full focused Mainspace/contract suite remains green.


## Current implementation coverage (2026-12-05)

- B2.1 implemented: H01-H04, H06-H07 have direct coverage; H05/H08/H09 remain open. Existing tests also cover basic stale-vs-bad and generation reuse.
- B2.2 implemented: O01-O03, O05-O10 have direct coverage; O04 same-tenant access is covered by the same-tenant test. O06/O08 fail-closed creation tests are included.
- B2.3 implemented: R01-R04 and R05 (effective finalization once) have direct coverage for ordinary close/destroy paths. R06 finalizer fault injection remains open.
- B2.4 implemented: H08-H09 and G01-G04 have direct coverage. Exception-safe release and automatic draining-job reap are tested.
- B2.5 implemented: G05-G06 and J01-J04 have direct coverage for job existence, DRAINING rejection, timeout tombstone, wait completion and idempotent destroy.
- B2.6 implemented: P01-P08 have direct coverage for ALLOW, DENY, ALLOW_ONCE, DEFER, unknown decision/point, policy exception and trusted persona.
- B2.7 implemented: R06 and M01-M06 have direct coverage for finalizer failure/retry, read/write/map rights, shared slot lifetime, final release and allocation rollback.
- B2.8 first pass implemented: C01-C05 and concurrent ResMgr/MemService ledger cases have direct coverage. Mainspace/HandleTable/Policy/Sticky/Metrics/MemService locks and conservative FS service-wide lock are in place. Full ResMgr child-manager lock-order audit, FS finalizer/path-level lock and compatibility K01-K05 golden ABI release gate remain open. Reviewed non-L5 focused suite: 302 passed in 3.32s; no tests/l5 paths included.
