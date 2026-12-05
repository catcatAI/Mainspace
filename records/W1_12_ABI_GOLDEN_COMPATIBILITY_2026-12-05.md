# W1.12 — B2 ABI Golden Compatibility K01–K05

**Status:** ACCEPTED — pure-memory software contract gate  
**Date:** 2026-12-05

## Scope

W1.12 freezes the existing Mainspace Gate ABI and legacy public caller surface
before any package extraction. Golden values are literal fixtures; expected
bytes and numeric IDs are not generated from the implementation under test.

## K01 — GateCall / GateResult binary layout

- GateCall remains little-endian, 72 bytes:
  u32 abi_minor, gate_id, method, flags; u64 args[4], arg_block, cookie, persona_tag.
- GateResult remains 40 bytes:
  i32 status, trap_class; u64 out_len, handle_out, policy_id, aux.
- Golden byte fixtures cover distinct values in every field, including signed
  status encoding; unpacking the literal fixture reproduces the expected value.
- Wrong-length payloads fail closed. ABI version remains 2.1.

## K02 — Gate / Method IDs

- Gate IDs frozen: FS=1, OBJECT=2, MEM=3.
- FS methods: OPEN=0, READ=1, WRITE=2, STAT=3, CLOSE=4, SEEK=5, FSTAT=6,
  LISTDIR=7.
- OBJECT methods: OPEN=0, CLOSE=1, LOOKUP=2, OPEN_WITH_RIGHTS=3.
- MEM methods: ALLOC=0, MAP=1, UNMAP=2, FREE=3, WRITE=4, READ=5.

## K03 — Rights bits

Frozen bit assignments: READ=1, WRITE=2, EXEC=4, MAP=8, GRANT=16, SEND=32,
WAIT=64, SIGNAL=128, ADMIN=256, PIN=512.

## K04 — MsError numeric values

All 17 existing errors are frozen as values 1 through 17 in declaration order;
0 remains success and unknown numeric values decode to None. The test checks
both forward (code_of) and reverse (from_code) mappings.

## K05 — Legacy caller compatibility

- Historical runtime.contract and runtime.mainspace export sets are checked.
- Legacy Mainspace.create_job, create_object, grant_handle,
  register_service, gate, and HandleTable inspection/rights calls remain
  usable.
- Both keyword and positional GateCall construction are exercised.
- Ambiguous/unknown Gate methods remain fail-closed through existing service
  registration metadata; this test does not introduce a permissive fallback.

## Validation

- Focused K01–K05 plus adjacent contract/Mainspace tests: 54 passed.
- Broader selected pure-memory B2 regression (all tests/contract, Mainspace
  lifecycle/rights/policy/concurrency, MemService and MockFsBackend):
  74 passed in 0.14s.
- Selected py_compile and git diff --check passed.
- Excluded all tests that create/write host temporary directories, all real
  path-based FsService tests, all tests/l5, namespace/mount/Landlock/seccomp,
  KVM/VM/Guest and hardware tests.

## Boundary

This accepts the Python-level ABI and compatibility fixtures only. It does not
validate a compiled foreign-language client, a real kernel ABI, wire transport
under hostile input, cross-process authority, or hardware isolation. No Gate
IDs, method IDs, rights values, error values or wire fields were changed.
