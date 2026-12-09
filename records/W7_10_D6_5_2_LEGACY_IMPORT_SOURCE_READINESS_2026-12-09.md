# W7.10-D6.5.2 Legacy Workspace Import — Source Readiness

- Date: 2026-12-09
- Status: SOURCE REVIEW COMPLETE; IMPLEMENTATION ALLOWLIST FROZEN (see companion allowlist record)
- Contract: `docs/LOCAL_ACCOUNT_RECOVERY_AND_LEGACY_IMPORT_CONTRACT.md` sections 3-5 (D6.5.0)
- Predecessor gate: D6.5.1 ACCEPTED bounded (`records/W7_10_D6_5_1_RECOVERY_HTTP_AND_INSTANCE_LOCK_ACCEPTANCE_2026-12-09.md`)
- References: R-GOV-001 (host-safety/test boundaries; exact selected tests only, tmp_path fixtures); R-APP-001 catalog boundary re-checked (destination is the existing profile DemoWorkspace owner, no new application-model surface)

## Exact source findings

- Bootstrap legacy detection exists only as a boolean: `ui/server.py` GET `/api/bootstrap` reports `legacy_data_available` when `state_root/workspace` **or** `state_root/checkpoints` exists/is a symlink. No import owner, route or UI exists (`legacy` appears only in that flag). Note the flag can be true from checkpoints alone; per contract 3.4 checkpoints are never imported, so preview must fail closed "not available" when only checkpoints exist.
- Import source is the installation-root anonymous workspace `state_root/workspace`; the authenticated profile workspace is `state_root/profiles/<profile_id>/<generation>/workspace` (same derivation already used for the checkpoint root in `Handler._activate_host` and by `MainspaceDemoHost.paths.workspace_root`).
- `DemoWorkspace` (`runtime/demo_workspace.py`) is the canonical destination owner: descriptor-relative `O_NOFOLLOW` I/O, per-file read/write default 1 MiB, directory listing cap 1024, whole-workspace manifest caps 4096 entries / 64 MiB, manifest depth cap 64, `rename` refuses an existing target and fsyncs both parents, `write_file` is temp+fsync+replace+parent-fsync, `delete` is non-recursive. `snapshot_manifest()` re-reads the tree fresh, so files published by the import owner through the same API are immediately visible to workspace listing and checkpointing.
- Destination entry names must satisfy the workspace safe-name rules (NFC, trimmed, no `/`/`\`, <=255 UTF-8 bytes, no controls, not `.`/`..`); otherwise listings/snapshot mark the entry unsupported and checkpointing fails. The source walker therefore rejects unsafe names as unsupported entries.
- Authenticated private routes already gate on session + Origin + session CSRF (`_require_private_session`, `_validate_private_csrf`); mutating workspace routes publish a checkpoint via `checkpoint_manager.save_now("important-workspace-commit")` after success. Import routes will follow the same gates and checkpoint trigger.
- Server instance ownership is now single-process-per-state-root (D6.5.1 lock), so a process-local import owner with an internal lock is sufficient; no cross-process import coordination is claimed.

## Design decisions for this slice

1. New isolated owner `LegacyWorkspaceImportOwner` in new module `runtime/legacy_workspace_import.py`, constructed with the raw source root, the active profile `DemoWorkspace`, and the exact profile ID/generation. Every public method revalidates the caller's profile snapshot against the bound identity (session/profile-generation change aborts, contract section 4).
2. Destination writes go **exclusively through the `DemoWorkspace` API** (`create_directory`, `write_file`, `rename`, `list_directory`, `read_file`, `delete`). The owner never writes the destination by raw path and never touches the source except descriptor-relative no-follow reads. Staging directory: `legacy-imports/.staging-<import_id>`; final: `legacy-imports/<import_id>`; both only ever operated on inside the profile workspace.
3. Source traversal (preview and copy) is dir_fd-based with `O_NOFOLLOW`: regular files and directories only; symlinks/special files/unsafe names/unreadable entries reject fail-closed. Limits enforced at preview **and** copy: 4096 total entries, 1024 per directory, depth 64, 64 MiB aggregate, 1 MiB per file (counted incrementally; per-file size checked by fstat and by read growth).
4. Canonical manifest records (`path` components relative to the import root, kind, and for files size+SHA-256) are sorted and hashed identically for source preview, staged verification, and final read-back. Source identity (root dev/ino and per-entry dev/ino/size/SHA-256) is stored in the preview record and revalidated during copy; digest excludes inode so destination read-back can match.
5. Preview registry is process-local and bounded (max 8 live previews incl. completed receipts; a 9th preview is refused rather than evicting ambiguous state). Successful import consumes the preview into a completed-receipt state so a retry with the same import_id verifies the final tree and returns the prior receipt idempotently; cancel drops the preview (and removes only its stage) but never deletes a published final tree.
6. Publication: stage complete → verify staged subtree manifest == preview digest → `DemoWorkspace.rename` staging→final (existing target refused) → verify final subtree manifest == preview digest. Any failure after the rename reports `COMMIT_UNCERTAIN`; retry reconciles by final-manifest verification before any new copy. Deterministic source-change/limit failures abort before publication and remove the stage; transient copy failures may leave the stage, and retry revalidates it fully (mismatch → clean only our stage and re-stage).
7. Routes (all behind the existing private gates): `GET /api/legacy-import/preview`, `POST /api/legacy-import {preview_id}`, `POST /api/legacy-import/cancel {preview_id}`. Responses contain only aggregate counts/bytes, manifest digest, import_id and the workspace-relative destination path — no file names, no file contents, no absolute source path. Successful import triggers the same important-workspace-commit checkpoint as other workspace mutations.
8. UI: one Settings card (availability from the bootstrap flag, preview → summary → explicit import button → cancel), preview state cleared on lock/settings-close, no automatic import on login/registration, no browser persistence of preview ids beyond page memory.
9. Known limitation (recorded, not hidden): import limits are import-scoped per contract 3.2; existing destination content is not subtracted from the 4096/64 MiB caps. A near-cap import into a populated workspace can therefore later exceed `DemoWorkspace` whole-workspace manifest caps at checkpoint time and fail closed there (pre-existing behavior for any large workspace). This slice does not change those caps.

## Acceptance matrix to execute

Owner (`tests/test_legacy_workspace_import.py`): empty source; nested/Unicode tree round-trip byte-exact with hierarchy and empty dirs preserved; per-file/dir/total/depth limit boundaries (preview + copy growth); symlink/special/unsafe-name/unreadable rejection with source untouched; source mutation between preview and copy aborts pre-publication with no final tree; profile mismatch aborts; staging failure leaves no final and retry publishes; uncertain commit after rename reconciles idempotently (same receipt, single final tree); destination collision never overwrites; cancel removes only the stage and drops the preview; completed retry returns prior receipt; legacy checkpoints path never read as source (missing source → not-available even if checkpoints exist).

HTTP (`tests/test_demo_server.py`): unauthenticated preview/import/cancel denied; preview without legacy workspace → not-available; preview→import success with checkpoint generation advancing and imported file readable via workspace routes; source tree byte-identical after import; cancel before import leaves no destination; UI contract markers present and preview state cleared on lock.

## Explicit exclusions

- No legacy checkpoint import or adoption (3.4); no source modification/movement/deletion ever.
- No merge into workspace root and no overwrite of any existing destination path.
- No browser-automation dependency installation (D6.5.3 only); no SecretStore/provider/external calls; no new third-party dependency; no schema changes to account/workspace formats.
- No commit/push (standing authorization excludes it).
