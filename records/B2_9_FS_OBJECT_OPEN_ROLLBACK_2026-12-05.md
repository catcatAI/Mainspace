# B2.9 — FS / Object OPEN Rollback

**Status:** First implementation complete in working tree; not committed.

## Changes

- FS OPEN rejects unknown flags.
- F_TRUNC requires F_WRITE.
- Mainspace FILE object and Handle grant are completed before create/truncate filesystem mutation.
- Handle grant DENY/DEFER/exception leaves no Mainspace object and does not create a new file or truncate existing content.
- Filesystem create/truncate failure closes the unpublished Handle through the ordinary lifecycle.
- Object service grant failure now discards its unreferenced object and returns MS_E_POLICY instead of leaking an object or reporting success with handle_out=0.

## Tests

- Grant denial does not create a new file.
- Grant denial does not truncate existing content.
- Read-only truncation is rejected.
- Object service grant denial discards the unpublished object and name-index entry.
- Mainspace / FS / Object / Policy / ResMgr / Wire / metrics / benchmark focused suite: **127 passed**.

## Remaining risks

- FS remains pathname-based and vulnerable to external TOCTOU changes; not L5-safe.
- No bounded read/write/listdir budgets or sandbox quota.
- Object service still requests 0xFFFFFFFF rights and needs a versioned ABI/policy design.
- Duplicate opens of the same absolute path can collide in the object name index.
- See research/MAINSPACE_FS_OBJECT_SERVICE_AUDIT_2026-12-05.md for observed boundaries.


## Follow-up — duplicate OPEN path identity

- Two OPEN calls for the same path previously collided because the Mainspace object name was the absolute path.
- FsService now assigns each open description a unique Mainspace name while keeping the canonical path in object data.
- This preserves independent per-open file offsets and rights while still serializing filesystem access through the conservative FsService lock.
- Regression: open the same path twice, close one handle, read successfully through the other, then close the second; both objects are reclaimed independently.
