# Graph Callback Observation — Atomic Loss Primitive & Target Compatibility Review

**Work item:** W4.15-A3.12.30
**Status:** ACCEPTED — target/source compatibility review only; no implementation
**Date:** 2026-12-08

## 1. Scope and decision

Review candidate primitives for the independent loss-accounting path required by the A3.12.29 fixed-capacity callback observation ring. This is not a benchmark, native extension implementation, target provisioning or production platform support decision.

**Decision:** the preferred implementation candidate is a small optional CPython C extension using a target-validated C11/GCC 64-bit atomic counter. It must be absent-safe: if the extension is not built, the atomic type is not lock-free, or runtime validation fails, callback observation is disabled and the run is evidence-incomplete. Do not silently fall back to Python integer increments, GIL assumptions, a blocking mutex, or an unverified libatomic symbol.

This recommendation is target-specific. The only inspected build target is the current Linux x86_64 / CPython 3.12.3 GIL-enabled development environment; it is not an approved stress/measurement target and does not establish portability to other operating systems, architectures, Python implementations or free-threaded CPython.

## 2. Repository and host facts

### 2.1 Project build surface

- pyproject.toml declares requires-python >=3.11.
- It has no explicit build-system, setuptools extension declaration, native build backend, CFFI dependency, pybind11 dependency or project-owned atomic abstraction.
- The only shallow C source found in the repository is examples/c_guest.c; no reusable native extension or atomic counter module was found.
- The project currently presents itself as a Python runtime package. Adding a compiled extension would create a new build/ABI/distribution surface and must be isolated to the optional measurement-probe feature.

### 2.2 Inspected development environment (not a test target)

- OS: Ubuntu 24.04 family, Linux x86_64; reported kernel 7.0.0-44-generic.
- libc: glibc 2.39.
- Compiler: GCC 13.3.0.
- Python: CPython 3.12.3, cpython-312-x86_64-linux-gnu SOABI.
- Py_GIL_DISABLED is not set for this interpreter build.
- cc and gcc are available.
- libatomic.so.1 is installed, but its presence is not a portable project dependency guarantee.

### 2.3 Compile-time-only capability probe

A temporary stdin-fed C11 translation unit was checked with gcc -std=c11 -Wall -Wextra -Werror -fsyntax-only. It asserted:
- sizeof(uint64_t) == 8;
- GCC __atomic_always_lock_free(sizeof(uint64_t), 0) is true for this target;
- a C11 _Atomic uint64_t and atomic_compare_exchange_strong_explicit expression compile.

Result: **PASS for compile-time target capability only**. No executable was linked or run; no runtime atomic_is_lock_free() result, contention behavior, latency, extension ABI or callback overhead was measured.

## 3. Candidate comparison

| Candidate | Advantages | Blocking limitations | Decision |
|---|---|---|---|
| Python integer / += | No native dependency | Multi-bytecode read/modify/write; not a portable atomic contract; free-threaded and alternate interpreters differ | Reject |
| threading.Lock for drop counter | Pure Python and familiar | If ring lock is already contended, a second lock can also be contended; blocking violates producer contract, non-blocking failure loses the loss count | Reject as independent loss primitive |
| itertools.count() / GIL assumption | Small API | Does not establish a portable saturating counter, bounded failure semantics or free-threaded behavior | Reject |
| ctypes.CDLL + libatomic | May call compiler runtime atomic entry points | Library and symbol availability/ABI vary; CDLL calls generally release the GIL; symbol-level implementation details are not a stable project API; runtime may use hidden locks on unsupported widths | Do not select as primary |
| ctypes.PyDLL + libatomic | Retains CPython GIL while calling native symbol | Still depends on non-portable runtime symbol names/ABI, manual pointer lifetime and platform library discovery; GIL does not establish cross-implementation support | Reject as primary |
| Pre-registered per-thread counters | Avoids a shared increment when producer identity and single-writer ownership are fixed | Graph callbacks may arrive on arbitrary caller threads; bounded registration, thread exit/reuse, live drain and snapshot synchronization are unresolved; per-thread slots do not solve registration or reader/writer data races by themselves | Keep as alternative only if a future fixed worker topology is explicitly adopted |
| Optional CPython C extension using C11 atomics | Explicit native memory model; target can verify lock-free width; can provide bounded one-shot update and snapshot; isolated from normal runtime | Requires compiler/build backend, CPython ABI packaging, supported-target matrix and extension validation | Preferred candidate, pending implementation readiness |

## 4. Required counter algorithm (contract candidate)

A simple fetch_add with a wrap check is not sufficient: the counter could wrap before the overflow condition is made sticky. An unbounded compare/exchange retry loop is also not acceptable for the callback path.

Use a bounded, one-attempt saturating update with an independent sticky incomplete state:

- Native state: _Atomic uint64_t loss_count plus _Atomic bool loss_accounting_incomplete.
- Initialization occurs outside callback execution. Validate atomic_is_lock_free() for both objects; if either is false, refuse to enable observation.
- For one dropped event, load the current count and attempt exactly one atomic_compare_exchange_strong_explicit from n to n + 1, with relaxed ordering.
- If the observed count is already UINT64_MAX, leave it saturated and set the sticky incomplete flag.
- If the one compare/exchange fails because another producer changed the value, do not retry; set the sticky incomplete flag. The count is then a lower bound, not an exact total.
- Setting the sticky flag is one lock-free atomic store of true; it never returns to false during the run.
- The drainer reads count and sticky state with atomic loads. The final authoritative observation summary is captured only after producer quiescence.
- Any sticky incomplete state, saturation or unsupported atomic object makes the run evidence-incomplete. Never report the count as exact in that case.

This intentionally prefers bounded work and honest incompleteness over a retry loop that may prolong callback execution. The exact C memory-order and compiler mapping must be reviewed in the eventual extension implementation. Relaxed ordering is sufficient only for this independent diagnostic scalar; it must not publish or synchronize ring slot contents.

## 5. Why pre-registered producer slots are not yet a smaller cut

A per-thread loss counter can avoid shared updates only if each producer has a unique pre-established slot and no second producer writes that slot. Current Graph start(), invoke() and stop() are synchronous caller APIs; the reviewed source does not impose a fixed callback worker pool or require thread registration before the first callback.

Introducing a producer registry would therefore require:
- a bounded maximum producer count and admission policy;
- an owner-thread registration point outside the callback hot path;
- safe behavior for unknown/new threads, thread ID reuse and thread exit;
- a reader protocol for snapshots while a producer may still update its slot;
- an explicit final producer-quiescence barrier.

No such execution topology or resource profile currently exists. Do not invent a worker pool or cap merely to avoid the atomic dependency. Revisit this alternative only if a later Graph execution contract adopts fixed, pre-registered callback workers.

## 6. Packaging and compatibility boundary

If implementation is later approved:
- the extension is an optional probe dependency, not a mandatory Mainspace runtime import;
- the pure-Python runtime must import and operate normally when the extension is absent;
- only an explicit probe enablement request may attempt to load it;
- unsupported interpreter/ABI/architecture or failed lock-free validation means observation unavailable, not a Python fallback;
- source builds and binary wheels must record compiler, flags, Python SOABI, architecture, OS/libc and extension digest;
- no automatic compilation at runtime;
- no ctypes symbol guessing or private CPython ABI access;
- free-threaded CPython, PyPy, Windows, macOS, ARM64 and other targets remain unsupported until separately built and reviewed.

The project needs an explicit build-system decision before any extension source is added. That decision must include isolated build dependencies, reproducible wheel/source distribution, CI build matrix and clean absence behavior. This review does not authorize editing pyproject.toml or adding a compiler dependency.

## 7. Readiness matrix

| Requirement | Review result |
|---|---|
| Existing reusable atomic primitive in repository | Not found |
| Pure Python portable non-blocking loss counter | Not established |
| Current x86_64 target compile-time 64-bit lock-free support | PASS, compile-time only |
| Current target runtime lock-free validation | Not run |
| C extension build/package contract | Missing |
| Supported platform/ABI matrix | Missing |
| Pre-registered worker topology | Not present |
| Atomic loss primitive implementation | Not authorized |
| Callback buffer implementation | NOT READY |
| Stress/measurement target | Not approved |

## 8. Next dependency cut

1. Freeze the optional native-probe build and import boundary, including absence behavior and supported CPython ABI policy.
2. Define the minimal C extension API and bounded one-shot counter semantics, including lock-free initialization, sticky incomplete state and final snapshot.
3. Review compiler/link flags and build reproducibility for the first explicitly supported target only.
4. Issue an exact source/test allowlist only after the native build seam and failure behavior are accepted.
5. Separately approve a disposable E0/CI target before any stress or contention test.
6. Keep Gate Protocol v2 and Graph lifecycle integration independent; this atomic helper does not resolve Graph receipts, cancellation or Gate API gaps.

## 9. Disposition and exclusions

A3.12.30 is accepted as a target/source compatibility review. It identifies a viable first-target native atomic route but does not establish a general cross-platform solution.

No Runtime/test/build files were changed. No extension was compiled or linked; the only compiler operation was a syntax/compile-time capability probe. No tests, py_compile, benchmarks, stress, memory-pressure or callback-hang experiments were run. No numeric ring capacity, target provisioning, Graph/Gate integration, VM/kernel/device/driver/firmware/hardware operation, commit or push occurred.

**Next candidate:** W4.15-A3.12.31 — Optional Native Probe Extension Build/ABI Boundary Design (PROPOSED; documentation-only). Freeze the optional extension packaging/import/absence contract, exact C API, first supported CPython/Linux target metadata and build reproducibility requirements. Do not add native code or change project build configuration before that design review.
