# W1.13-B1 F2 — Pure Lease Handoff Contract Slice

**Status:** ACCEPTED FOR PURE FAKE-STORE CONTRACT SLICE ONLY  
**Date:** 2026-12-05  
**Scope:** Publication lease ownership/order and Registry temporary-lease ordering/release. No real CAS filesystem, flock, GC, process or pointer I/O.

## Changes

- `runtime/graph_store.py`: `CASGraphCatalog.publish()` acquires a root lease before leaving `CASStore.write_transaction()`. The returned catalog owns that publication lease and exposes `publication_lease_active`, idempotent `close()` and context-manager release. `close()` releases only the publication lease, not independent GraphRuntime leases.
- `runtime/application_registry.py`: `register_version()` acquires a separate root lease before catalog resolution and holds it through Registry snapshot persistent pin + pointer replacement. Missing/unleasable root fails closed. The lease is released on success, idempotent return and exception.
- Existing filesystem-backed tests were updated to explicitly close publication handles after Registry, Runtime or persistent-root ownership takes over. Tests that only need an unleased read-only view now use an explicit publish → open → close helper rather than relying on temporary-object finalization. They were syntax-compiled only and were not run on the daily host.

## Test command and result

```bash
python3 -m pytest -q -p no:cacheprovider --disable-warnings tests/test_graph_catalog_lease_contract.py
```

**7 passed in 0.03s**

The seven tests cover:

1. publication lease acquisition occurs while the write barrier is held;
2. explicit close is idempotent;
3. context-manager exit releases publication lease;
4. Registry temporary lease begins before resolve and spans Registry lock/publish;
5. pointer-publication exception releases only the Registry temporary lease, not an independent publisher lease;
6. missing root fails before resolution/publication and idempotent registration releases its temporary lease.

These tests use fake stores and fake lease objects. They prove Python-level ordering and ownership intent only; they do not prove `flock`, real GC exclusion, process-exit release, filesystem pointer compensation or crash behavior.

## Validation boundary

- `py_compile` passed for modified runtime and filesystem-backed test modules.
- `git diff --check` passed.
- Only the pure contract file above was executed.
- `tests/test_graph_store.py`, `tests/test_application_registry.py`, CAS filesystem tests, F2 GC/process tests, L5, namespace, mount, driver, firmware and hardware tests were not run.
- F2 remains OPEN until F2-C1..C12 and the disposable-target integration matrix pass.

No module extraction, commit or push was performed.
