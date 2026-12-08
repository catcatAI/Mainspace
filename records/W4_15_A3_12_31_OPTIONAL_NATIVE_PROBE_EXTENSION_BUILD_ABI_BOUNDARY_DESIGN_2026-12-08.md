# W4.15-A3.12.31 — Optional Native Probe Extension Build / ABI Boundary Design

**Date:** 2026-12-08  
**Status:** ACCEPTED — documentation design only; implementation NOT READY

## Objective

Freeze the optional native callback-observation loss-counter distribution boundary, first supported ABI target, minimal API, absence behavior and build evidence requirements.

## Source evidence consulted

- pyproject.toml: Python >=3.11; no explicit build-system, native extension declaration or build backend.
- A3.12.29 bounded observation buffer design and A3.12.30 atomic primitive/target review.
- Current repository shallow build-surface inventory: only root pyproject.toml; no root setup.py, setup.cfg, tox.ini, Makefile or visible CI workflow/build matrix.
- A3.12.30 environment evidence: Ubuntu 24.04 family, glibc 2.39, GCC 13.3.0, GIL-enabled CPython 3.12.3, x86_64, SOABI cpython-312-x86_64-linux-gnu. Only compile-time C11/GCC atomic capability was checked; no binary was linked or executed.

## Decisions

1. Keep mainspace-runtime pure Python and operational without any native probe package.
2. Place the native extension in a separate optional mainspace-probe-native distribution/module mainspace_probe_native._atomic; only explicit probe enablement may import it.
3. Prefer PEP 517 setuptools.build_meta for this isolated extension. Exact pinned build-tool versions await an approved isolated CI image; no build metadata was changed.
4. First proposed ABI target is Linux x86_64 + GIL-enabled CPython 3.12, using the CPython 3.12-specific ABI, not abi3. This is provisional build target scope, not a general deployment claim.
5. Exclude free-threaded CPython, other Python implementations/minors, Windows, macOS and ARM64 pending independent CI/source review.
6. Define only create_counter, try_record_drop, snapshot, and idempotent close_counter; expose no pointers or generic atomic API.
7. Counter initialization validates lock-free support for both atomics. Callback-path loss accounting makes one CAS attempt; contention/saturation sets sticky incomplete and never retries.
8. No Python/GIL/second-lock/ctypes/runtime-compile fallback. Missing or incompatible extension means probe unavailable and evidence-incomplete, never normal runtime failure.
9. Wheel tags/manylinux policy remain unselected until isolated CI and platform audit. Build artifacts must carry target/toolchain/SOABI/digest provenance and pass installed/absent tests.

## Validation and disposition

- git diff --check: PASS.
- New design document links to the A3.12.30 review and A3.12.29 buffer design; repository-relative link audit: PASS.
- Master plan has exactly one NEXT CANDIDATE; PROJECT_STATUS.md points to the same item.
- No Runtime/test/native/build files changed. No extension compiled/linked, no tests/py_compile, no benchmark/stress/hung-callback experiment, no target provisioning, no numeric capacity, no Graph/Gate integration, no hardware/device/kernel/VM operation, no commit or push.

**Next candidate:** W4.15-A3.12.32 — Optional Native Probe Extension API / Build-Surface Source-Readiness Review (documentation-only). Review the proposed module/API against actual packaging conventions, callback boundary and available CI/build infrastructure. No native source or build configuration changes.
