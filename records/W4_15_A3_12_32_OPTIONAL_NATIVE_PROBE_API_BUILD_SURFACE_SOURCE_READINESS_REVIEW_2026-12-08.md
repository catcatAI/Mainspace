# W4.15-A3.12.32 — Optional Native Probe API / Build-Surface Source-Readiness Review

**Date:** 2026-12-08  
**Status:** ACCEPTED — static source/environment review; native implementation NOT READY

## Sources inspected

- pyproject.toml, .gitignore
- runtime/__init__.py
- runtime/graph/__init__.py
- runtime/graph/application_supervisor.py
- runtime/cli.py
- Repository shallow build/CI inventory
- A3.12.31 docs/GRAPH_OPTIONAL_NATIVE_PROBE_EXTENSION_BUILD_ABI_BOUNDARY.md
- A3.12.30 atomic primitive/target compatibility review

## Confirmed findings

1. Root project declares mainspace-runtime, Python >=3.11 and pytest config, but no build backend, extension, optional dependency or package discovery configuration.
2. No root setup.py/setup.cfg/tox.ini/Makefile/noxfile or visible CI workflow/build matrix was found in the inspected tree.
3. setuptools, wheel and build are not importable in the inspected Python 3.12 environment. No packages were installed.
4. runtime is the root pure-Python package; runtime.graph has an eager stable facade. Optional native import must not occur in either unconditional import path.
5. A separate nested native project is structurally feasible, but exact path/build isolation has not been implemented or verified.
6. Graph factory and dispatcher calls, plus all four application.close() call paths, execute outside Graph Condition. There is no common observer injection/wrapper seam or observer protocol.
7. The four-method C API remains underspecified around C/Python object lifetime, close/use races, Python return-object allocation, sticky flag atomic validation, typed unavailable status, and producer quiescence.
8. Existing .gitignore already excludes common Python build artifacts; that does not establish a functioning build pipeline.

## Readiness disposition

A3.12.32 static review is ACCEPTED. Native implementation remains NOT READY. The next smallest dependency is a documentation-only pure-Python optional-provider adapter/availability/quiescence contract, followed by isolated CI target approval and a narrow implementation allowlist.

No Runtime/test/native/build changes; no package installation; no compilation/linking; no tests/py_compile/stress/benchmark/hung callback; no E0 provisioning; no numeric caps; no Graph/Gate integration; no hardware/device/kernel/VM action; no commit/push.

**Next candidate:** W4.15-A3.12.33 — Pure-Python Optional Native Probe Provider Adapter / Availability / Quiescence Contract Design (documentation-only).
