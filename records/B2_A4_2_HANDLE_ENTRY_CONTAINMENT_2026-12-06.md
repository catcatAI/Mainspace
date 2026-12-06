# W1.13-B2-A4.2 — HandleTable Mutable-Entry Containment

**Date:** 2026-12-06  
**Status:** ACCEPTED — scoped pure/in-memory HandleTable compatibility and lifecycle regression  
**Parent:** W1.13-B2-A4  
**Predecessors:** A4.0 audit and A4.1 object-view ownership ACCEPTED  
**Safety:** pure/in-memory tests only; no filesystem, L5/kernel, namespace/mount/Landlock/seccomp, VM/Guest, device or hardware tests.

## 1. Change

`HandleTable` now separates owner-held entry lookup from the public compatibility surface:

- New private `_lookup_entry(handle)` returns the owner-held `HandleEntry`; it is used only by HandleTable's own locked state-transition/inspection methods.
- Public `lookup(handle)` preserves the historical method name, call shape, `HandleEntry | None` result type and readable/mutable dataclass fields, but returns a detached `HandleEntry` copy.
- Mutating the returned legacy object no longer mutates HandleTable-owned rights, object reference, generation, refcount or lifecycle state.
- `inspect()` and `snapshot()` continue to return frozen `HandleView` values.
- Internal `grant/close/revoke/acquire/release/check_rights/inspect` behavior now relies on `_lookup_entry`, not the detached public compatibility copy.

No handle encoding, generation progression, freelist, rights bits, refcount/lease protocol, stale-handle error or Gate ABI changed.

## 2. Compatibility decision

This is a staged compatibility adapter: legacy callers may continue calling `lookup()` and reading the same fields, but mutation is no longer an implicit state-transition API. Any caller that intentionally mutated a returned entry was relying on an unsupported ownership escape; explicit HandleTable transition methods are the supported mutation path.

`HandleEntry` remains a public mutable type for constructor/import compatibility. `HandleTable._entries` remains a Python-private owner map, not a security boundary against reflection.

## 3. Tests

Added to `tests/contract/test_handle.py`:
- `test_legacy_lookup_returns_mutable_detached_entry_copy`: mutates all representative public fields on the lookup result and proves authoritative `inspect()` state is unchanged; verifies a subsequent lookup is a fresh copy.
- `test_internal_handle_transitions_do_not_depend_on_legacy_lookup_copy`: proves external mutation of a legacy copy cannot interfere with acquire/close/release state transitions.

Exact selected suite:

```text
pytest -q \
  tests/contract/test_handle.py \
  tests/contract/test_abi_golden.py \
  tests/mainspace/test_mainspace.py \
  tests/mainspace/test_concurrency.py \
  tests/mainspace/test_object_snapshot_contract.py
```

Result: **52 passed in 0.11s**. Selected `py_compile` and `git diff --check` passed.

No broad pytest discovery was used. The selected tests are in-memory; no `tmp_path` or filesystem-backed test was included.

## 4. Remaining boundaries

- Mainspace/service consumers already use `inspect()` and `all_entries()`; direct `lookup()` use in the in-repository tree is concentrated in `tests/contract/test_handle.py` legacy fixtures.
- Mainspace still exposes its `handle_tables` map and HandleTable instances directly. A4.3 must route built-in services through scoped service context and observation facade.
- `HandleEntry` remains mutable when independently constructed by callers; only the object returned by `HandleTable.lookup()` is detached.
- This does not isolate arbitrary Python code or prevent deliberate reflection into private attributes.

## 5. Acceptance

- [x] Internal owner-entry lookup separated from public legacy lookup.
- [x] Public lookup returns detached mutable-shaped compatibility copy.
- [x] Internal transitions no longer depend on public lookup.
- [x] Mutation-isolation tests passed.
- [x] Handle lease/close/revoke/concurrency regression selected and passed.
- [x] ABI golden compatibility passed.
- [x] Exact selected pure/in-memory suite 52 passed.
- [x] py_compile and `git diff --check` passed.
- [x] No filesystem/L5/kernel/VM/hardware tests.

**A4.2 ACCEPTED (scoped HandleTable API containment).**

## 6. Next

**NEXT: B2-A4.3 — Scoped service context and Mainspace observation facade.** Migrate built-in Fs/Mem/Object services away from the full Mainspace closure and direct mutable maps; provide explicit immutable diagnostic snapshots and trusted service operations. Replace `policy_checked=True` with a checked-operation capability as part of this service-port work. No module movement or Gate ABI change.
