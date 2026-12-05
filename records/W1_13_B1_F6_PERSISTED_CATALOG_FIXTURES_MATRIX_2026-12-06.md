# W1.13-B1-F6 — Persisted Graph-Catalog `/1` Fixture Matrix

**Date:** 2026-12-06  
**Status:** ACCEPTED — 10 / 10 EXACT NODES PASSED IN SEPARATELY AUTHORIZED RAM-ONLY DISPOSABLE QEMU/KVM GUEST  
**Normative contract:** `runtime/graph_store.py` `_validate_catalog_root()`, `_validate_shard()`, `CASGraphCatalog.open()` and lazy `_load_shard()`  
**Golden compatibility:** `records/W1_13_B1_GOLDEN_COMPATIBILITY_ACCEPTANCE_STANDARD_2026-12-05.md`

## 1. Objective and boundary

Close the remaining B1-F6 persistence gap by proving that canonical graph-catalog `/1` root/shard bytes survive CAS persistence and a fresh `CASStore` reopen, while malformed persisted root and shard records fail closed through the public catalog-open/lazy-load path.

This is a filesystem-backed integration batch. The fixtures and test module were authored and syntax-checked on the daily host; all ten filesystem tests ran only in the separately authorized fresh RAM-only disposable QEMU/KVM guest. F3-C6 approval was not reused.

No validator implementation change is presumed. If a test exposes a contract gap, stop and record it before changing code or broadening the matrix.

## 2. Persisted fixture inventory

Directory: `tests/fixtures/graph_catalog_v1/`

### Valid canonical golden fixture

| File | SHA-256 | Expected role |
|---|---|---|
| `valid/root.json` | `a14e3d1b58a1c00dee68841a4815fe805a39cea290d3ef0e99990548dcf35b0e` | Catalog `/1` root, revision 3 |
| `valid/shard-5a.json` | `e952f5fc295d4084a1353902229329bfa8614d8695dcd582a2ea7341f6fbc9e5` | `golden.lib` descriptor |
| `valid/shard-c8.json` | `271d13449909c74a44a5ae9ed3401c94a25ed75639ff8451d8bbfa7937b04bc2` | `golden.app` descriptor and REQUIRES edge |

The valid fixture must retain the exact root/shard digests and `ExecutionPlan.plan_hash` frozen by `tests/test_graph_public_api_golden.py`; no golden bytes may be rewritten to make the test pass.

### Malformed root fixtures

- `invalid-json`: JSON parser rejection.
- `unsupported-format`: reject non-`mainspace.graph-catalog/1` format.
- `boolean-revision`: reject `True` as an integer revision.
- `uppercase-graph-hash`: reject non-lowercase SHA-256 syntax.
- `invalid-shard-key`: reject malformed shard-index key.

### Malformed shard fixtures

- `wrong-shard-owner`: descriptor's node ID hashes to a different shard key.
- `unowned-outgoing-source`: outgoing source is syntactically valid and belongs to this shard key but is absent from its node descriptors.
- `duplicate-node`: duplicate node descriptor in one shard.
- `invalid-edge-relation`: unknown relation value.

`SHA256SUMS` covers all fixture files and README except itself. Verify it before guest packaging. Manifest SHA-256: `833cdd9ce4ff117c663c56905ee6b9323e5595c8a6ab75e1bf8a6f519e88eb2a`.

## 3. Exact test nodes (10 total)

1. `tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_valid_catalog_v1_golden_fixture_reopens_and_resolves`
2. `tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_root_fixtures_fail_closed[invalid-json]`
3. `tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_root_fixtures_fail_closed[unsupported-format]`
4. `tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_root_fixtures_fail_closed[boolean-revision]`
5. `tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_root_fixtures_fail_closed[uppercase-graph-hash]`
6. `tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_root_fixtures_fail_closed[invalid-shard-key]`
7. `tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_shard_fixtures_fail_closed[wrong-shard-owner]`
8. `tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_shard_fixtures_fail_closed[unowned-outgoing-source]`
9. `tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_shard_fixtures_fail_closed[duplicate-node]`
10. `tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_shard_fixtures_fail_closed[invalid-edge-relation]`

## 4. Required behavior

| Case | Persistence path | Required result |
|---|---|---|
| Valid catalog | Store literal golden shard/root bytes, create a new `CASStore` instance on the same CAS root, open and resolve | Root/shard digests, graph hash, revision, node/edge values and plan hash remain exactly golden |
| Malformed root | Persist fixture bytes as a CAS blob, reopen store, call `CASGraphCatalog.open()` | `GraphError`; no partially accepted catalog handle |
| Malformed shard | Persist malformed shard and a valid root pointing to it, reopen store, open root, then request node | `GraphError` at lazy shard validation; no malformed shard cached or returned |

The valid fixture must demonstrate actual persisted read-after-reopen, not merely call `_validate_catalog_root()` / `_validate_shard()` in memory. Malformed tests must enter through the persisted CAS path, not call private validators directly.

## 5. Exact proposed disposable-guest command

```bash
python3 -m pytest -q -p no:cacheprovider --disable-warnings \
  tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_valid_catalog_v1_golden_fixture_reopens_and_resolves \
  'tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_root_fixtures_fail_closed[invalid-json]' \
  'tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_root_fixtures_fail_closed[unsupported-format]' \
  'tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_root_fixtures_fail_closed[boolean-revision]' \
  'tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_root_fixtures_fail_closed[uppercase-graph-hash]' \
  'tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_root_fixtures_fail_closed[invalid-shard-key]' \
  'tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_shard_fixtures_fail_closed[wrong-shard-owner]' \
  'tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_shard_fixtures_fail_closed[unowned-outgoing-source]' \
  'tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_shard_fixtures_fail_closed[duplicate-node]' \
  'tests/integration/test_f6_persisted_catalog_fixtures.py::test_f6_persisted_malformed_shard_fixtures_fail_closed[invalid-edge-relation]'
```

This exact command was executed in the separately authorized disposable guest and returned 10 passed in 0.03s. No broader suite, `tests/test_graph_store.py`, `tests/test_application_registry.py`, `tests/l5/`, or full pytest discovery was run.

## 6. Daily-host allowed checks

- `sha256sum -c tests/fixtures/graph_catalog_v1/SHA256SUMS`
- `python3 -m py_compile tests/integration/test_f6_persisted_catalog_fixtures.py runtime/graph_store.py`
- Static source/fixture review and `git diff --check`.

Do not run any node in this module on the daily host. The tests create and reopen real CAS filesystem paths.

## 7. Acceptance boundary

A pass accepts only the persisted valid golden catalog reopen/resolve case plus nine malformed records (five root fixtures and four shard fixtures), ten total nodes. It does not prove hostile directory traversal safety, concurrent CAS/GC behavior, crash durability, WAL/fsync, peak RSS bounds, L5 isolation or hardware safety. F2 durability exclusions remain unchanged. B1 extraction still requires the importer/public compatibility gates after F6.

## 8. Authorization status

**ACCEPTED — 10 / 10 PASSED IN THE EXACT APPROVED SCOPE.** Guest exit 0; QEMU exit 0; no residual QEMU process. F3-C6 approval was not reused. Full execution and preparation-attempt evidence is in `records/W1_13_B1_F6_DISPOSABLE_VM_EXECUTION_2026-12-06.md`.

## 9. Execution result and evidence

**Result: 10 passed in 0.03s.** The valid persisted catalog reopened from a fresh `CASStore` instance and resolved the expected graph/plan golden values. All five malformed roots were rejected at `CASGraphCatalog.open()`; all four malformed shards were rejected during lazy node access. Guest marker `MAINSPACE_B1_F6_GUEST_EXIT=0`; QEMU exit 0; guest powered off; no QEMU process remained.

- Execution record: `records/W1_13_B1_F6_DISPOSABLE_VM_EXECUTION_2026-12-06.md`
- VM profile: `records/evidence/W1_13_B1_F6_VM_PROFILE_2026-12-06.txt`
- Source hashes: `records/evidence/W1_13_B1_F6_SOURCE_HASHES_2026-12-06.txt`
- Successful console: `records/evidence/W1_13_B1_F6_VM_CONSOLE_2026-12-06.txt`
- Preparation-only consoles (all zero tests): `records/evidence/W1_13_B1_F6_VM_CONSOLE_PREP1_2026-12-06.txt`, `...PREP2...`, `...PREP3...`
- Evidence hash ledger: `records/evidence/W1_13_B1_F6_EVIDENCE_HASHES_2026-12-06.txt`

Acceptance remains limited to the ten persisted fixture cases; no broad filesystem safety, durability, L5, or hardware claim is implied.
