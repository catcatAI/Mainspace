# Mainspace FS / Object Service Lifecycle Audit — 2026-12-05

**Scope:** Static review of runtime/services/fs.py, runtime/services/objects.py, Mainspace Gate contracts, policy points and existing tmp_path tests. No kernel, device or host filesystem integration was performed by this audit.

## FS service observed behavior

- FsService creates/resolves its sandbox root at construction; this is a filesystem side effect and must remain a test tmp_path or explicitly managed runtime sandbox.
- Each OPEN creates a Mainspace FILE object whose data stores an absolute path string, flags and logical position. It does not retain an OS file descriptor.
- READ/WRITE reopen the path on every operation; READ loads the entire file before slicing, WRITE reads/rebuilds/writes the entire file.
- SEEK mutates object position; FSTAT/STAT/LISTDIR query filesystem metadata.
- CLOSE only releases the Handle/Object reference. Persistent file contents are intentionally not deleted.
- One FsService RLock serializes all handler operations in this process, including different file objects. This is conservative and correct for in-process shared mutable positions, but limits concurrency.
- Mainspace per-object locks add a second serialization layer for operations on the same object.
- Paths are normalized and resolved beneath root; lexical traversal and already-existing symlink escapes are rejected at resolution time.
- The path is reopened later by pathname. An external process can replace path components between resolution and use; this is a TOCTOU boundary. The service is not a substitute for L5 pinned-dirfd/openat2 isolation.
- No file-size, read-size, write-size, directory-entry or total sandbox quota is enforced. Large files/directories can cause memory/time pressure.
- Reopening the same path creates a new FILE object named by the absolute path; duplicate opens in one Job/namespace can collide with the name index.
- FS method policy points are explicit, but OPEN policy metadata currently declares static RIGHT_READ rather than deriving the actual requested rights from flags. Handle grant separately enforces the requested rights.
- F_TRUNC originally mutated the file before Handle grant policy completed. This was corrected in B2.9 by granting first, then mutating, and by requiring RIGHT_WRITE for truncation.

## Object service observed behavior

- METHOD_OPEN chooses object type/namespace from numeric args and uses a generated name based on len(ms.objects).
- It requests 0xFFFFFFFF rights, which is overly broad and should be replaced by an explicit requested-rights contract after ABI review.
- A failed grant previously left an unreferenced object. B2.9 now calls discard_unreferenced_object and returns MS_E_POLICY.
- The generated name reads the shared object count outside the Mainspace lock; this should be replaced by an atomic naming/creation API or caller-supplied stable name.
- The service has no explicit authorization model for namespace/type combinations beyond Mainspace ownership checks and PO_OBJECT_CREATE/PO_HANDLE_GRANT.

## B2.9 correction

- FS OPEN now rejects unknown flags and F_TRUNC without F_WRITE.
- FS OPEN creates the Mainspace object and obtains a Handle before creating/truncating the sandbox file.
- Handle grant denial leaves no Mainspace object and does not create a new file or truncate an existing file.
- A filesystem creation error closes the unpublished Handle and removes the object through the ordinary lifecycle.
- Object service grant failure now discards the unpublished object and fails with MS_E_POLICY.

## Tests

- Handle-grant denial does not create a file or leave a Mainspace object.
- Handle-grant denial does not truncate an existing file.
- Read-only truncation is rejected without modifying the file.
- Mainspace / FS / Object / Policy / ResMgr / Wire / metrics / benchmark focused suite: **125 passed**.

## Remaining risks

- Path-based TOCTOU remains; no openat2/dirfd conversion was attempted here.
- No resource quotas or bounded streaming I/O.
- FS service currently serializes every request under one service lock.
- Persistent filesystem data has no quota-aware object finalizer or lifecycle retention policy.
- Object service still grants all rights and needs an ABI/policy redesign before being considered least-privilege.
- None of these observations upgrades the legacy FS service to Hardware-Safe or L5 isolation.


## B2.10 follow-up — Object Service correction

The original observations above are historical findings and have now been corrected as follows:

- Legacy METHOD_OPEN is now read-only (RIGHT_READ), not 0xFFFFFFFF.
- METHOD_OPEN_WITH_RIGHTS (new method ID 3) accepts an explicit rights mask in args[2], bounded by ObjectType-specific ceilings. GRANT/ADMIN/PIN are never granted through this service.
- Invalid ObjectType/Namespace values fail with MS_E_NOTSUP; invalid rights fail with MS_E_RIGHTS.
- UUID object names replace the unsynchronized len(ms.objects) naming scheme.
- Focused validation: 36 passed across Object Service rights, Mainspace, FS OPEN rollback and Gate policy tests.

The broader FS risks above remain unchanged: path-based TOCTOU, unbounded I/O, service-wide locking and missing filesystem quotas.


## B2.9 follow-up — duplicate path opens

The earlier observation that duplicate opens of the same absolute path collide in the PER_JOB name index is resolved in the current working tree: FsService now assigns a unique open-description name per OPEN while retaining the canonical path in object data. This does not remove pathname TOCTOU risk, and the service-wide lock is conservative rather than path-granular.


## B2.12 follow-up — FS resource bounds

The earlier findings that FS reads/writes loaded and rebuilt whole files have been partially corrected:

- READ is now bounded streaming I/O (default 1 MiB per request).
- WRITE is capped at 1 MiB per request and writes in place; individual file growth is capped at 64 MiB by default.
- LISTDIR caps entries at 4096 and does not sort/materialize the full directory before applying the cap.
- Paths are limited to 4096 UTF-8 bytes and 128 components by default; NUL is rejected.

Remaining: aggregate sandbox quota, directory creation quota, path-level/cross-process locking, and path-string TOCTOU. This is still not an L5-safe filesystem boundary.


## FS capability-boundary direction

The next implementation should stop storing/reopening absolute paths as the file object's identity. Use an opaque pinned-root capability and a stable FileDescription backend handle, with close-once finalization. Start with a deterministic in-memory backend and mocked syscall boundary. Reserve real openat2/kernel behavior for a separately approved disposable VM. Detailed sequence and quota semantics: plans/MAINSPACE_FS_CAPABILITY_BOUNDARY_PLAN.md.
