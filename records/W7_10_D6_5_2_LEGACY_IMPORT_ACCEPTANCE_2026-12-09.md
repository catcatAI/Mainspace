# W7.10-D6.5.2 Legacy Workspace Import — Acceptance

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)** — owner, HTTP routes and Settings UI implemented and verified on Linux within the frozen allowlist; legacy checkpoints are never imported and the source is never modified.
- Contract: `docs/LOCAL_ACCOUNT_RECOVERY_AND_LEGACY_IMPORT_CONTRACT.md` sections 3-5
- Source review + allowlist: `records/W7_10_D6_5_2_LEGACY_IMPORT_SOURCE_READINESS_2026-12-09.md`, `records/W7_10_D6_5_2_IMPLEMENTATION_ALLOWLIST_2026-12-09.md`
- Implementation: new `runtime/legacy_workspace_import.py`; routes/wiring in `ui/server.py`; Settings card in `ui/index.html`.

## Implemented

- `LegacyWorkspaceImportOwner` bound to the exact profile ID/generation and the active profile `DemoWorkspace`; every operation revalidates the caller snapshot.
- Bounded dir_fd no-follow source scan (preview and copy): directories/regular files only; symlinks, special files, unsafe names and unreadable entries rejected; limits 4096 entries / 1024 per directory / depth 64 / 64 MiB aggregate / 1 MiB per file enforced incrementally in both phases.
- Canonical manifest (sorted relative records, SHA-256) shared by source preview, staged verification and final read-back; per-entry source identity (dev/ino/size/SHA-256) revalidated during copy; source mutation/growth after preview aborts before publication and drops the preview.
- Destination writes exclusively through the DemoWorkspace API into `legacy-imports/.staging-<id>`, verified, then one rename to `legacy-imports/<id>` (existing target refused) with final read-back verification. Retry with the same preview id reconciles idempotently; post-rename failures report COMMIT_UNCERTAIN; cancel removes only the owner's stage (never a published tree) and is not claimed complete if cleanup cannot be proven.
- Routes behind existing private session+CSRF gates: `GET /api/legacy-import/preview`, `POST /api/legacy-import`, `POST /api/legacy-import/cancel`. Responses carry only aggregate counts/bytes, digest, import id and workspace-relative destination; no file names/contents/absolute source paths. Successful import triggers the important-workspace-commit checkpoint.
- UI Settings card: bootstrap-flag availability, explicit preview → import → cancel, preview state cleared on lock and settings close, no automatic import on register/login.

## Evidence — exact commands and results

```
python3 -m pytest -q tests/test_local_identity.py tests/test_demo_server.py tests/test_legacy_workspace_import.py tests/test_supervisor_compat.py
# 113 passed in 15.68s (identity 22 + demo_server 61 + legacy_import 26 + supervisor_compat 4)

python3 -m py_compile ui/server.py runtime/local_identity.py runtime/legacy_workspace_import.py tests/test_demo_server.py tests/test_legacy_workspace_import.py
# passed; extracted inline UI script: node --check passed; git diff --check passed
```

Gate mapping (design/contract section 5 D6.5.2 matrix): empty/nested/Unicode round-trip byte-exact with empty directories preserved (`test_empty_source_preview_and_import_publishes_empty_tree`, `test_nested_unicode_tree_round_trips_byte_exact_and_preserves_hierarchy`); per-file, per-directory, depth, total-entry and aggregate limits (`test_per_file_limit_boundary`, `test_per_directory_limit`, `test_depth_limit_boundary`, `test_total_entry_limit`, `test_aggregate_byte_limit`); symlink/special/unsafe-name/unreadable/root-symlink rejection with source untouched (`test_source_symlink_file_rejected_and_source_untouched`, `test_source_symlink_dir_and_fifo_rejected`, `test_unsafe_names_rejected`, `test_unreadable_source_file_rejected`, `test_source_root_symlink_rejected`); mutation/growth after preview (`test_source_mutation_after_preview_aborts_without_publishing`, `test_source_growth_after_preview_aborts`); profile mismatch + unknown preview (`test_profile_mismatch_aborts_preview_and_import`, `test_unknown_preview_rejected`); preview capacity (`test_preview_capacity_fail_closed`); copy-failure retry and partial-stage re-stage (`test_copy_failure_leaves_no_final_and_retry_publishes`, `test_partial_stage_is_cleaned_and_restaged_on_retry`); uncertain commit reconciliation (`test_uncertain_commit_after_rename_reconciles_idempotently`); collision never overwrites (`test_collision_never_overwrites_existing_destination`); cancel semantics (`test_cancel_drops_preview_and_removes_only_stage`, `test_cancel_after_success_keeps_published_tree`); receipt privacy (`test_receipt_discloses_no_absolute_source_path`); private destination modes (`test_imported_files_are_private`). HTTP: `test_legacy_import_preview_gates_and_aggregate_only`, `test_legacy_import_success_copies_checkpoints_and_preserves_source`, `test_legacy_import_cancel_before_import_publishes_nothing`, `test_legacy_import_ui_contract_present_and_clears_preview_state`.

## Limitations

- Import limits are import-scoped (contract 3.2). Existing destination content is not subtracted from the caps; a near-cap import into a populated workspace may later exceed whole-workspace manifest caps at checkpoint time and fail closed there (pre-existing DemoWorkspace behavior).
- Legacy checkpoints are intentionally excluded; a checkpoints-only installation reports not-available for preview.
- Single-process owner (guaranteed by the D6.5.1 instance lock); no cross-process import coordination is claimed.
- Browser-level legacy flow is additionally exercised by the D6.5.3 E2E script (separate record).

D6.5.2 gates are satisfied within this bounded scope. Next per master plan: D6.5.3 browser E2E (executed in the same session; see its acceptance record).
