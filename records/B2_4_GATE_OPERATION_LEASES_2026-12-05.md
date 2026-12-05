# B2.4 — Unique Handle Leases and Gate Dispatch Integration

**Status:** First implementation complete in working tree; not committed.  
**Scope:** In-process Gate/Handle lifetime. No kernel isolation or hardware access.

## Changes

- HandleTable.acquire(handle, required_rights) now returns a unique HandleLease token.
- Each lease has a unique ID and immutable HandleView snapshot.
- HandleTable.release accepts the lease token, not a raw handle integer.
- Duplicate release is rejected without decrementing another operation's refcount.
- Required rights are checked atomically with admission (within the current single-threaded table implementation).
- Mainspace.register_service accepts explicit method contracts or reads handler.__mainspace_contracts__.
- A method contract declares (handle_arg_index, required_rights); OPEN/ALLOC methods without input handles have no contract entry.
- Gate validates job existence/draining state, acquires the declared lease before handler invocation and releases it in finally.
- Handler exceptions still release the lease and return MS_E_IO.
- Lease release detaches a handle reference after CLOSING/REVOKING reaches FREED and automatically reaps a draining job.
- FS, Mem and Object service handlers now declare their handle-argument/right contracts.
- Service code and Mainspace close path use immutable HandleTable.inspect() rather than mutable lookup().

## Tests

- Unique lease release and double-release rejection.
- Acquire denies insufficient rights.
- Gate lease pins object during handler execution while concurrent close changes handle to CLOSING.
- New operations are denied after close begins.
- Final object is removed after the active handler exits.
- Handler exception releases lease.
- Job destruction during an active Gate operation completes automatically after lease release.
- Mainspace / Handle / Wire Gate / metrics / benchmark / L5 Translator focused suite: **61 passed**.

## Remaining limitations

- HandleTable/Mainspace are not thread-safe; tests demonstrate lifecycle ordering under threads but do not prove race-free synchronization. B2.8.
- Policy is not yet queried by Gate; B2.6.
- MemService FREE still releases its slot before object finalization; B2.7.
- Job drain has no deadline/condition wait; B2.5.
- Method contract metadata is currently attached to in-process handler functions; a versioned registry/schema is future work.
