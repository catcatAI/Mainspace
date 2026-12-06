# W1.13-B2-A4.1 — Immutable Object Views and Input Ownership

**Date:** 2026-12-06  
**Status:** ACCEPTED — scoped pure/in-memory object ownership and selected built-in service regression  
**Parent:** W1.13-B2-A4  
**Predecessor:** A4.0 source/static consumer audit ACCEPTED  
**Safety:** no filesystem-backed test, tmp_path, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware test was run.

## 1. Implemented

### Immutable observation types

`runtime/mainspace/objects.py` now defines:
- `ObjectTraitsView`: frozen snapshot of regenerable/intent/durability.
- `ObjectView`: frozen object identity/type/namespace/name/traits/data/owner snapshot.
- recursive data freezing: dictionaries become read-only mapping proxies; lists/tuples become tuples; sets become frozensets; bytearray becomes bytes.

`Mainspace.create_object()`, `get_object()` and `find_object()` now return `ObjectView`, never the live stored `MsObject`. `runtime.mainspace` exports `ObjectView` and `ObjectTraitsView` while retaining the prior exports.

### Publication ownership

`MsObject.create()` now copies `ObjectTraits` and recursively copies supported object data before publication. It rejects non-dict data, non-ObjectTraits traits and opaque/mutable payload values that cannot be detached under the declared object-data value contract. Supported values are immutable scalars/enums/paths plus recursively copied dict/list/tuple/set containers and bytearrays converted to bytes.

This prevents a caller retaining the original `data` dictionary, nested containers, or traits instance from mutating the published object.

### Explicit service-owned data operations

`Mainspace.read_object_data(obj_id)` returns a recursively immutable detached snapshot.

`Mainspace.update_object_data(obj_id, updates)` validates/copies update values and applies them under the Mainspace metadata lock. It returns `False` if the object no longer exists.

Built-in FS and Mem services now read object metadata through `read_object_data()`. FS cursor changes (`pos`) use `update_object_data()` rather than mutating the object dictionary returned by `get_object()`.

Finalizers continue to receive the owner-held mutable `MsObject` internally. This is intentional: finalizer callbacks are trusted in-process owner callbacks and are not part of the public observation API. Object IDs, namespace ownership, reference ledger, handle grants, object lock acquisition and finalizer sequencing are unchanged.

## 2. Tests

New `tests/mainspace/test_object_snapshot_contract.py` adds six tests:
1. caller data/nested-container/traits alias mutation cannot alter published state;
2. object and nested data snapshots are immutable and detached;
3. read/update data API returns immutable snapshots and copies caller updates;
4. `find_object()` returns immutable snapshot;
5. opaque mutable payload values fail closed before publication;
6. FS service READ/SEEK/WRITE cursor operations use explicit data APIs, tested against a fake in-memory path/stream (no host filesystem).

Selected explicit pure/in-memory suite:

```text
pytest -q \
  tests/mainspace/test_object_snapshot_contract.py \
  tests/mainspace/test_mainspace.py \
  tests/mainspace/test_concurrency.py \
  tests/mainspace/test_mem.py \
  tests/contract/test_abi_golden.py
```

Result: **44 passed in 0.13s**.

Selected `py_compile` passed for changed Python modules/tests. `git diff --check` passed.

An earlier run of the new fake-FS cursor test had an incorrect expected byte offset (the test sought to offset 1 before writing); the implementation behaved correctly. The expectation was corrected and the exact selected suite rerun green. The initial run is not counted as acceptance.

## 3. Compatibility and remaining boundaries

- Gate ABI 2.1, GateCall/GateResult bytes, IDs, Rights bits and MsError codes were not changed; ABI golden tests passed.
- `create_object` keeps its positional/keyword call shape and stable `obj_id`/metadata fields, but its return type is now `ObjectView` rather than live `MsObject`. This is a deliberate compatibility-semantic change required to stop live mutable escape; the public import of `MsObject` remains available.
- Existing code that relied on `get_object(...) is original_object` must compare stable object IDs or inspect snapshots. The in-repository finalizer re-entry test was migrated accordingly.
- `Mainspace.objects` remains a publicly reachable mutable map and still contains live owner objects. A4.3 observation facade/owner-only map containment remains necessary; this slice closes only the method-based object API and input-alias paths.
- Trusted finalizer callbacks still receive mutable `MsObject`; this is an internal lifecycle contract, not a general observation API.
- `update_object_data()` is a trusted in-process service API, not a security boundary. A4.3 will constrain access through service ports.
- The selected suite did not exercise the filesystem-backed `FsService` constructor or real host path behavior. FS cursor integration was validated only through a fake in-memory Path/stream. No path/TOCTOU/kernel claim is made.
- MemService pure in-memory Gate tests passed; filesystem-backed Mem accounting tests were not selected.

## 4. Acceptance

- [x] immutable object and trait views;
- [x] defensive copy of caller data and traits before publication;
- [x] recursive immutable data snapshots;
- [x] explicit service-owned object-data read/update operations;
- [x] FS cursor service migration to explicit data API;
- [x] MemService metadata read migration;
- [x] object identity/finalizer/refcount selected regression;
- [x] Gate ABI golden compatibility;
- [x] exact selected pure/in-memory suite 44 passed;
- [x] py_compile and `git diff --check`;
- [x] no forbidden filesystem/kernel/VM/hardware tests.

**A4.1 ACCEPTED (scoped software API/ownership slice).**

## 5. Next

**NEXT: B2-A4.2 — HandleTable mutable-entry containment.** Move internal state transitions away from externally exposed mutable lookup results, retain the documented legacy lookup adapter and exact old caller shape, then add mutation-isolation and lifecycle/race contract tests. No Gate ABI or handle encoding changes.
