# Graph Optional Native Probe API / Build-Surface Source-Readiness Review

**Work item:** W4.15-A3.12.32  
**Status:** ACCEPTED — source-readiness review; native implementation NOT READY  
**Date:** 2026-12-08

## 1. Scope

Review A3.12.31's proposed optional native extension against the actual repository package layout, Graph callback call sites, Python import behavior, and currently available build/CI infrastructure. This is a static source/environment review only.

No native source, package metadata, build configuration, tests, or Graph observer integration is implemented or authorized by this review.

## 2. Actual package and build surface

Observed repository facts:

- Root pyproject.toml declares project name mainspace-runtime, version 0.1.0, Python >=3.11, and pytest configuration.
- It has no [build-system], no build backend, no extension declaration, no optional dependency group, and no package-discovery configuration.
- The root package is runtime; runtime/__init__.py is a lightweight pure-Python package initializer.
- runtime/graph/__init__.py is a stable public facade that eagerly imports Graph implementation modules. The native probe must not be imported from this facade or any unconditional runtime import path.
- .gitignore already excludes build/, dist/, *.egg-info/, .venv/, venv/, and Python caches.
- A repository inventory found no root setup.py, setup.cfg, tox.ini, Makefile, noxfile, visible CI workflow, or build matrix.
- The inspected Python 3.12 environment can run Python but cannot import setuptools, wheel, or build. This is an environment observation, not a reason to install them on the daily development host.

Implication: the proposed separate distribution is structurally feasible as a nested, independently built project, but no existing build/CI convention or installed toolchain proves that it can currently be built or released. Do not retrofit the root project build backend merely to enable this optional probe.

## 3. Proposed package placement review

The least-coupled candidate is a separately built project under a dedicated subtree (for example, native/graph_probe/) with its own pyproject.toml, source-layout package and build instructions. The exact path is not frozen until an implementation allowlist is reviewed.

Requirements:

- Build from that subtree as the project root; do not let the root project package-discovery accidentally absorb the native package.
- Keep the import package mainspace_probe_native distinct from runtime.
- Keep the native project metadata and wheel artifacts independent of root mainspace-runtime.
- The base runtime must not declare the native distribution as a mandatory dependency or import it at module import time.
- Do not claim a usable wheel or source distribution until isolated build tooling, target tags, provenance and CI are approved.
- No package installation, build-tool installation, network resolution or root build metadata changes are part of this review.

## 4. Actual Graph callback call sites

Reviewed runtime/graph/application_supervisor.py:

- start() invokes the supplied factory outside the Graph Condition; after factory completion it reads application.runtime and application.plan and later finalizes lifecycle state under the Condition.
- invoke() captures application/dispatcher and increments inflight under the Condition, invokes dispatcher outside the Condition, then settles inflight under the Condition.
- Factory cancellation path calls application.close() outside the Condition.
- Both dispatcher success/failure cleanup paths may call application.close() outside the Condition.
- stop() calls the claimed application.close() outside the Condition.
- There is no observer parameter, no observer protocol, no callback wrapper abstraction, and no common close-call helper in this source.
- The module currently imports only standard-library dependencies plus AppInstanceRef; it does not import optional probe modules.

The exact native fast path cannot be wired directly into these call sites yet. The observer must first have a bounded Python-facing adapter contract and a safe failure/absence model. Arbitrary user-provided observer callbacks are not acceptable because they can block, re-enter Graph, or raise.

The A3.12.31 statement that no Python-visible operation other than try_record_drop may be called on a Graph callback path remains a design constraint, not a current repository integration.

## 5. API and lifecycle compatibility findings

A3.12.31's four native API names are a reasonable minimal surface, but the current proposal leaves several implementation-critical details open:

1. close_counter() cannot safely promise concurrent close/use semantics for free-threaded or external native callers; first-target GIL-enabled CPython narrows this, but object lifetime and closed-state checks still need explicit C-level review.
2. A Python extension method call necessarily crosses the Python C API boundary. The phrase "no allocation" must be scoped to native counter update internals; returning a Python status object may involve reference handling or allocation. The implementation must use a pre-existing singleton/status representation and prove its behavior, or revise the callback API to avoid a return object.
3. The one-shot CAS design must specify how the sticky incomplete flag is set when CAS contention occurs, and validate that this store is lock-free too. A failed CAS means the observed expected value may be stale; do not claim the counter value is exact.
4. The counter's close_counter() must not free native storage while any producer can still hold/use the object. The first target may rely on CPython object references and GIL serialization only if the implementation explicitly demonstrates that lifetime model. No raw pointer or detached producer handle is allowed.
5. snapshot() is only final after all producers have quiesced. The extension must not itself infer quiescence.
6. The Python-facing unavailable status, bounded reason code, enable/disable lifecycle and evidence-incomplete propagation are not defined by the C API alone. They belong to a separate pure-Python adapter contract and must not leak optional import errors into normal runtime behavior.

These are design/readiness gaps, not proof that the C API is impossible.

## 6. Build and CI readiness

| Requirement | Observed state | Disposition |
|---|---|---|
| Root Python package metadata | Present, no build backend | Do not alter for probe |
| Separate native project metadata | Absent | Needs dedicated project |
| setuptools / wheel / build | Not installed in inspected environment | No local build claim |
| CI workflow / build matrix | None found in inspected repository tree | Isolated CI must be established/approved |
| CPython ABI build matrix | None | CPython 3.12 target remains provisional |
| wheel/manylinux policy | Not selected | No distributable wheel claim |
| artifact provenance/reproducibility | No current pipeline | Must be designed in CI |
| optional-package absence test | No adapter/tests | Required before integration |
| E0 disposable measurement target | Not approved | No stress/benchmark/hang tests |

A source distribution can eventually be built in an isolated environment, but this review does not install build tools or create that environment.

## 7. Readiness decision

**A3.12.32 review: ACCEPTED. Native implementation: NOT READY.**

The smallest remaining dependency cut before native source is:

1. Define the pure-Python optional-provider adapter contract: import isolation, explicit enablement, typed unavailable reasons, evidence-incomplete propagation and shutdown/quiescence ownership.
2. Resolve the native object's C/Python lifetime and close/use races, including lock-free validation of every atomic field.
3. Establish an approved isolated CI build environment and exact target artifact policy.
4. Only then define a narrow native source/build/test allowlist and focused non-stress tests.

Graph observer injection, Graph lifecycle receipts/tokens, Gate Protocol v2, and E0 stress-target approval remain separate work items. A3.12.32 does not authorize any of them.

## 8. Prohibitions and validation

No Runtime/test/native/build files changed. No package was installed. No native compilation/link, Python test, py_compile, stress/benchmark/hung-callback experiment, target provisioning, numeric capacity selection, Graph/Gate integration, hardware/device/kernel/VM operation, commit or push.

Documentation checks: git diff --check; relative-link audit; exact single-NEXT check in Master Plan and PROJECT_STATUS.

**Next candidate:** W4.15-A3.12.33 — Pure-Python Optional Native Probe Provider Adapter / Availability / Quiescence Contract Design (documentation-only). Freeze how the base runtime explicitly enables or reports absence of the optional provider, how evidence-incomplete propagates, and who owns producer quiescence before native snapshot/close. No Runtime/native/build implementation.
