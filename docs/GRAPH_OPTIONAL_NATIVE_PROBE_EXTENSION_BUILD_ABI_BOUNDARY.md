# Graph Optional Native Probe Extension — Build / ABI Boundary

**Work item:** W4.15-A3.12.31  
**Status:** ACCEPTED — packaging and API design only; implementation NOT READY  
**Date:** 2026-12-08

## 1. Purpose and non-goals

Define an optional native provider for the diagnostic loss counter required by the Graph callback-observation buffer. The provider is not part of Graph lifecycle authority, normal Mainspace startup, application execution, or production runtime correctness.

This design does not implement C code, change project build metadata, select numeric buffer capacities, establish a stress target, or authorize Graph/Gate integration. It does not claim cross-platform support.

## 2. Packaging boundary

Keep the native probe provider as a separately built optional distribution, rather than adding a mandatory extension to the existing mainspace-runtime distribution.

- Base mainspace-runtime remains installable and operational as a pure-Python package on its declared Python >=3.11 range.
- A separately versioned/coupled mainspace-probe-native distribution owns the extension module mainspace_probe_native._atomic.
- The base runtime must not import the native module at module import time. Only explicit probe enablement may attempt the optional import.
- Missing distribution/module, incompatible ABI, failed native initialization, or failed lock-free validation yields OBSERVATION_UNAVAILABLE / evidence-incomplete. No fallback to Python counters, GIL assumptions, a Python lock, ctypes, or runtime compilation.
- Normal runtime startup, application launch, shutdown and recovery must not depend on this distribution.
- Do not use an import-time warning or exception that changes normal runtime behavior when the optional package is absent. Probe enablement must return a typed unavailable result with a bounded reason code.

Separate distribution avoids forcing compilers and native build dependencies on ordinary runtime users. It also prevents a pure-Python wheel from silently becoming platform-dependent.

## 3. Build backend and source layout decision

Preferred backend: PEP 517 setuptools.build_meta for the separate native distribution, with a declarative extension definition and explicit C11 compiler flags. Do not add Cython, pybind11, CFFI, Rust/PyO3, or a second build framework for this one small C API.

The native distribution should have its own isolated build metadata and source subtree. Its build requirements must be declared in its own pyproject.toml; build isolation must not depend on packages already installed in the developer environment. The exact setuptools minimum/version and wheel tooling versions must be pinned only after the CI build image and reproducibility policy are selected. No unbounded network resolution is allowed in a release build.

The extension must:
- use only documented CPython C API and standard C11 atomics;
- compile as C11 with warnings enabled and warnings-as-errors in the supported CI build;
- avoid private CPython headers/symbols, runtime compiler invocation, ctypes, and guessed libatomic entry points;
- avoid linking libatomic unless a separately reviewed target explicitly requires it; the first target requires compile-time lock-free support and runtime lock-free validation, otherwise build/initialization fails closed;
- keep all build outputs outside tracked source directories and record compiler, flags, Python version/SOABI, architecture, OS/libc and artifact digest.

The base project's existing pyproject.toml must remain unchanged by this design step.

## 4. First supported target (narrow and provisional)

The only proposed first target is:

- OS family: Linux;
- architecture: x86_64;
- interpreter: GIL-enabled CPython 3.12;
- compiler: GCC with C11 atomics;
- native ABI: CPython 3.12-specific extension ABI (not abi3);
- initial build environment reference: Ubuntu 24.04 family, glibc 2.39, GCC 13.3, CPython 3.12.3, SOABI cpython-312-x86_64-linux-gnu.

This is a build-design target, not a supported deployment claim. The inspected developer host is not an approved stress/measurement target. A wheel compatibility tag (including any manylinux policy) is NOT selected: glibc 2.39 alone does not establish a portable manylinux baseline. First release may be a locally built, explicitly environment-bound wheel or source distribution until an isolated CI image and auditwheel policy are approved.

Explicitly unsupported until separate review and CI evidence: CPython 3.11/3.13+, free-threaded CPython, PyPy/other interpreters, Windows, macOS, ARM64 and other architectures.

Do not claim the stable abi3 interface. The first implementation targets one CPython minor ABI and must rebuild for every newly approved minor version.

## 5. Minimal Python-visible API

The extension module exposes only a small opaque counter object and these operations:

| API | Contract |
|---|---|
| create_counter() | Allocate and initialize the counter outside callback execution; verify atomic_is_lock_free() for the uint64 count and boolean incomplete flag; raise a typed initialization error if unsupported. |
| try_record_drop(counter) | Perform exactly one strong compare/exchange attempt to increment the saturating count. On observed saturation or CAS failure, set sticky incomplete with one lock-free atomic store. No retry, allocation, I/O, Python callback, or lock. Return a small enum/status. |
| snapshot(counter) | Return (count, incomplete) from atomic loads. It is diagnostic and only authoritative after producer quiescence. |
| close_counter(counter) | Idempotently mark the Python wrapper closed for future calls; no wait for producers and no lifecycle side effect. |

The native object owns exactly two atomic fields: uint64_t loss_count and bool loss_accounting_incomplete. The counter never wraps. The sticky flag never clears during a run. If CAS fails, the count is a lower bound and the run is evidence-incomplete even if a later snapshot reads a plausible value.

Memory ordering is deliberately limited to independent diagnostic scalars. The implementation review must justify each chosen C11 order; these atomics must never be used to publish ring-slot contents or replace the ring's separate slot-publication protocol.

The Python wrapper must reject wrong object types and closed objects deterministically. It must not expose raw pointers, addresses, mutable internal fields, or a generic arbitrary-atomic API. No Python-visible operation may be called from a Graph callback except the already-approved bounded try_record_drop path.

## 6. GIL and callback boundary

The first target is GIL-enabled CPython 3.12 only. The extension does not release the GIL in these short methods. This is a compatibility choice, not the correctness argument: counter correctness comes from C11 atomics and the verified lock-free property, never from the GIL.

No callback-path method may allocate a Python object on the failure/drop fast path beyond unavoidable call/return mechanics. The implementation must return a pre-existing small status object or integer singleton where practical; exact allocation behavior requires source review and a focused test before acceptance.

Free-threaded CPython is excluded. Supporting it requires a separate review of object lifetime, concurrent close/snapshot, module state and call concurrency; it must not be inferred from the C11 atomic fields alone.

## 7. Build, wheel and reproducibility evidence

Before any release artifact is accepted, isolated CI must produce and retain:

1. source distribution and wheel from a clean checkout;
2. build image identity, OS/libc, compiler version, compiler/link flags and build backend versions;
3. Python implementation/version/SOABI, architecture and wheel tags;
4. extension binary digest and source revision;
5. compile-time lock-free assertion result;
6. runtime atomic_is_lock_free() initialization result on the actual target;
7. import test with the optional distribution installed;
8. base-runtime import/startup test with the optional distribution absent;
9. explicit probe-enable test that reports unavailable when the extension is absent or incompatible;
10. reproducibility comparison policy and recorded outcome (byte-identical output where the toolchain permits; otherwise documented nondeterministic fields and independent source/build provenance).

Do not claim reproducible builds merely because the same command succeeds twice. Build dependencies must be pinned, network access controlled, timestamps/build paths normalized where supported, and artifact metadata compared.

No wheel should be labelled manylinux or distributed beyond the exact approved target until the corresponding policy audit and CI matrix pass.

## 8. Failure and availability semantics

| Condition | Required result |
|---|---|
| Optional package absent | Base runtime unaffected; probe unavailable |
| Wrong Python implementation/version/SOABI | Probe unavailable |
| Native module import/initialization failure | Probe unavailable; preserve bounded reason code |
| Either atomic is not lock-free | Refuse counter creation |
| One CAS attempt fails or count saturates | Sticky incomplete; no retry |
| Snapshot before producer quiescence | Provisional only |
| Final snapshot after quiescence, sticky flag false and count zero | Loss counter reports no accounted drops; ring sequence/pair checks still required |
| Sticky flag true or count non-zero | Evidence incomplete |

There is no fallback that claims complete observation. An unavailable probe must never block normal Graph operations.

## 9. Readiness gates and next dependency cut

Before implementation:
- independently review this API against actual Python callback call sites and object lifetime;
- select an isolated CI build image and decide source/wheel release policy;
- confirm the native package can be built/tested without altering the base runtime installation;
- define exact source/test allowlist for the extension and absence behavior;
- keep disposable E0 stress-target approval separate;
- keep Gate Protocol v2 and Graph lifecycle receipt/token implementation as independent blockers.

No numeric capacities are selected here. No implementation, tests, build configuration changes, native compilation, stress/benchmark, callback-hang experiment, Graph/Gate integration, hardware/device/kernel/VM operation, commit or push is authorized.

## 10. Disposition

A3.12.31 freezes the proposed packaging boundary, first ABI target, minimal API and build evidence requirements. It does not establish a working extension or deployment support. Implementation remains NOT READY pending source/API readiness review and isolated CI target approval.

**Next candidate:** W4.15-A3.12.32 — Optional Native Probe Extension API / Build-Surface Source-Readiness Review (documentation-only). Review the proposed module/API against actual repository packaging conventions, callback boundary and available CI/build infrastructure. Do not add native source or alter build configuration.
