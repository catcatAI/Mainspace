# B2.1 — HandleTable State and Inspection API

**Status:** Implemented in working tree; not committed.  
**Scope:** In-process contract and tests only.

## Changes

- Added immutable HandleView snapshots.
- Added HandleTable.inspect(handle) and snapshot().
- Changed all_entries() to return immutable copies.
- Mainspace no longer reads HandleTable._entries directly for generation checks or close invalidation.
- check_rights() now requires state VALID; FREED, CLOSING and REVOKING handles cannot pass a rights check.
- Legacy lookup() remains mutable for compatibility and is explicitly documented as legacy.

## Tests

- Rights checks reject CLOSING, REVOKING and FREED.
- HandleView is immutable.
- Snapshot enumeration returns immutable views.
- Close + final release transitions to FREED and slot reuse increments generation; old handle becomes stale.
- Mainspace/contract suite: **28 passed**.

## Deliberate non-claims

- HandleTable is not yet thread-safe.
- acquire/release still use handle integers rather than unique lease tokens; double release can still consume another operation's refcount. This is reserved for B2.4.
- Mainspace object references are not yet tracked.
- Gate dispatch does not yet acquire operation leases.
