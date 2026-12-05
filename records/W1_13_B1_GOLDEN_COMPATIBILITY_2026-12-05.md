# W1.13-B1 — Public API and Serialized Golden Compatibility

**Status:** ACCEPTED — PURE COMPATIBILITY FIXTURES ONLY  
**Date:** 2026-12-05  
**Normative standard:** `records/W1_13_B1_GOLDEN_COMPATIBILITY_ACCEPTANCE_STANDARD_2026-12-05.md`

## 1. Changes

- Added exact `runtime.graph.__all__` golden manifest.
- Locked the distinct OS Supervisor and GraphApplicationSupervisor import/class identities.
- Locked application and library GraphNode IDs.
- Locked a deterministic two-node ExecutionPlan hash.
- Locked both graph-catalog /1 shard digests and root bytes/digest.
- Extracted ApplicationRegistry's existing canonical JSON snapshot encoding into pure helper `_serialize_snapshot()`, backed by `runtime.graph_codec.canonical_json`. The encoded bytes are unchanged.
- Locked ApplicationRegistry current /2 and legacy /1 format identifiers, exact /2 snapshot bytes and SHA-256.

## 2. Exact command

~~~bash
python3 -m pytest -q tests/test_graph_public_api_golden.py
python3 -m py_compile runtime/application_registry.py tests/test_graph_public_api_golden.py
git diff --check
~~~

## 3. Result

- pytest: **4 passed in 0.05s**
- py_compile: PASS
- git diff --check: PASS
- No CASStore or filesystem object was created.
- No Registry v1 migration execution or filesystem publication test was run.
- No VM, Guest, L5, namespace, mount, Landlock, seccomp, device or hardware operation was performed.

## 4. Remaining B1 gaps

- F2 publication-to-registry root retention handoff.
- F3 real CAS bounded-reader filesystem verification.
- F4 legacy unbounded/symlink-following raw read quarantine or migration.
- F5 versioned chunk-manifest and reachability-aware GC design.
- F7 software trust/rights remains explicitly not a sandbox.
- F8 Registry/GraphApplicationSupervisor remain opt-in and not OS-boot wired.
- F9 physical Graph module split behind compatibility facades.
- Filesystem tests for CAS/Registry/leases/GC require a separately approved disposable isolated target.

No module extraction, commit or push was performed.
