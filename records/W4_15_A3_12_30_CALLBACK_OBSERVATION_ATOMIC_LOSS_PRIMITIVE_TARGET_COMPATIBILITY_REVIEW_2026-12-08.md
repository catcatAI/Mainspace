# W4.15-A3.12.30 — Callback Observation Atomic-Loss-Primitive / Target Compatibility Source Review

**Date:** 2026-12-08
**Status:** ACCEPTED — source/target compatibility review only; no implementation

## Objective

Review viable bounded loss-accounting primitives for the A3.12.29 callback observation ring, including native provider, Python/GIL assumptions and pre-registered producer-slot alternatives.

## Sources and evidence

- pyproject.toml: Python >=3.11; no explicit build-system, extension declaration or native dependency.
- Repository source search: no existing AtomicCounter/fetch_add/compare_exchange/libatomic abstraction or reusable native extension. Only shallow C source found: examples/c_guest.c.
- Inspected host metadata: Ubuntu 24.04 family, Linux x86_64, glibc 2.39, GCC 13.3.0, CPython 3.12.3 GIL-enabled build, SOABI cpython-312-x86_64-linux-gnu.
- Compile-time-only GCC/C11 probe: sizeof(uint64_t)==8, __atomic_always_lock_free(8,0) and a C11 _Atomic uint64_t compare-exchange expression passed gcc -std=c11 -Wall -Wextra -Werror -fsyntax-only.
- No executable was linked or run; no runtime lock-free result, contention, timing or extension ABI was tested. The daily development host is not an approved stress target.

## Findings

1. Pure Python integer increments, itertools.count() and an assumed GIL contract do not provide the portable saturating/non-blocking API required by the observation contract.
2. A second Python lock cannot safely count a drop caused by contention on the first lock; it can block or itself fail to record loss.
3. ctypes access to compiler-runtime atomic symbols is not selected because library/symbol ABI and platform availability vary; CDLL/PyDLL behavior does not solve the packaging/portability problem.
4. Pre-registered per-thread counters are not a smaller cut while Graph callbacks may be called on arbitrary synchronous caller threads and no fixed worker-registration contract exists.
5. Preferred first-target candidate: optional CPython C extension using C11 atomics, with runtime atomic_is_lock_free() validation and fail-closed absence behavior. It must not become a mandatory runtime dependency.
6. To bound producer work, use one compare/exchange attempt for the loss count; on contention or saturation set a sticky atomic incomplete flag instead of retry. The counter then becomes a lower bound and the run is evidence-incomplete. Exact implementation/memory-order review remains pending.
7. Build backend, CPython ABI packaging, reproducible wheel/source build, supported target matrix and clean extension-absent behavior are not yet specified.

## Decision

A3.12.30 is ACCEPTED as a source/target compatibility review. A viable first-target direction exists, but no implementation allowlist is issued. Current compile-time evidence is not a runtime lock-free or performance claim.

No Runtime/test/build files changed; no extension compiled/linked; no tests/py_compile/stress/benchmark/callback-hang experiment; no target provisioning, numeric capacity selection, Graph/Gate integration, VM/kernel/device/driver/firmware/hardware operation, commit or push.

**Next candidate:** W4.15-A3.12.31 — Optional Native Probe Extension Build/ABI Boundary Design (PROPOSED; documentation-only). Freeze optional extension packaging/import/absence semantics, exact minimal C API, first supported CPython/Linux target metadata and reproducible build requirements before adding native code.
