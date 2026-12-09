import hashlib
import os
import stat
from pathlib import Path

import pytest

from runtime.demo_contracts import DEMO_WORKSPACE_REF_SCHEMA, DemoWorkspacePath, DemoWorkspaceRef
from runtime.demo_workspace import DemoWorkspace, DemoWorkspaceIOError
from runtime.legacy_workspace_import import (
    LegacyImportCollisionError, LegacyImportCommitUncertainError, LegacyImportError,
    LegacyImportLimitError, LegacyImportNotAvailableError, LegacyImportPreviewStaleError,
    LegacyImportUnsupportedError, LegacyWorkspaceImportOwner,
)

PROFILE_ID = "profile_import_test"
PROFILE_GENERATION = 1


def make_workspace(tmp_path):
    root = tmp_path / "dest" / "workspace"
    root.parent.mkdir(parents=True, mode=0o700)
    ref = DemoWorkspaceRef(DEMO_WORKSPACE_REF_SCHEMA, "test-owner", "user", 1)
    return DemoWorkspace(root, ref), ref, root


def make_owner(source, workspace):
    return LegacyWorkspaceImportOwner(
        source, workspace, profile_id=PROFILE_ID, profile_generation=PROFILE_GENERATION
    )


def tree_snapshot(root: Path):
    """Map relative path -> ('dir',) | ('file', sha256) | ('link', target) | ('special',)."""
    result = {}
    if not root.exists() and not root.is_symlink():
        return result
    result["."] = ("dir",)
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        base = Path(dirpath)
        for name in list(dirnames) + list(filenames):
            path = base / name
            rel = str(path.relative_to(root))
            if path.is_symlink():
                result[rel] = ("link", os.readlink(path))
                if path.is_dir() and not path.is_symlink():
                    pass
            elif path.is_dir():
                result[rel] = ("dir",)
            elif path.is_file():
                result[rel] = ("file", hashlib.sha256(path.read_bytes()).hexdigest())
            else:
                result[rel] = ("special",)
    return result


def dest_read(workspace, ref, *components):
    return workspace.read_file(DemoWorkspacePath(ref, components))


def dest_stat_kind(workspace, ref, *components):
    try:
        return workspace.stat(DemoWorkspacePath(ref, components)).kind.value
    except Exception:
        return None


def seed_tree(source: Path):
    (source / "docs" / "deep").mkdir(parents=True)
    (source / "empty-dir").mkdir()
    (source / "docs" / "note.txt").write_bytes("hello legacy".encode())
    (source / "docs" / "deep" / "資料.bin").write_bytes(bytes(range(256)))
    (source / "日本語ファイル.txt").write_bytes("unicode name".encode("utf-8"))


def test_empty_source_preview_and_import_publishes_empty_tree(tmp_path):
    workspace, ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    assert preview.entry_count == 0 and preview.total_bytes == 0
    receipt = owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    assert receipt.entry_count == 0
    assert receipt.destination_relative_path == f"legacy-imports/{preview.preview_id}"
    assert dest_stat_kind(workspace, ref, "legacy-imports", preview.preview_id) == "directory"


def test_nested_unicode_tree_round_trips_byte_exact_and_preserves_hierarchy(tmp_path):
    workspace, ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    seed_tree(source)
    (source / "docs" / "note.txt").chmod(0o755)  # exec bit must not be preserved
    before = tree_snapshot(source)
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    assert preview.entry_count == 6  # docs, docs/deep, empty-dir, 3 files
    receipt = owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    assert receipt.manifest_sha256 == preview.manifest_sha256
    base = ("legacy-imports", preview.preview_id)
    assert dest_read(workspace, ref, *base, "docs", "note.txt") == b"hello legacy"
    assert dest_read(workspace, ref, *base, "docs", "deep", "資料.bin") == bytes(range(256))
    assert dest_read(workspace, ref, *base, "日本語ファイル.txt") == "unicode name".encode()
    assert dest_stat_kind(workspace, ref, *base, "empty-dir") == "directory"
    assert tree_snapshot(source) == before


def test_missing_source_is_not_available(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    owner = make_owner(tmp_path / "absent", workspace)
    with pytest.raises(LegacyImportNotAvailableError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION)


def test_source_symlink_file_rejected_and_source_untouched(tmp_path):
    workspace, ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    (source / "real.txt").write_bytes(b"real")
    (source / "link.txt").symlink_to(source / "real.txt")
    before = tree_snapshot(source)
    owner = make_owner(source, workspace)
    with pytest.raises(LegacyImportUnsupportedError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION)
    assert tree_snapshot(source) == before
    assert dest_stat_kind(workspace, ref, "legacy-imports") is None


def test_source_symlink_dir_and_fifo_rejected(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_bytes(b"outside")
    (source / "linked-dir").symlink_to(outside, target_is_directory=True)
    owner = make_owner(source, workspace)
    with pytest.raises(LegacyImportUnsupportedError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION)
    (source / "linked-dir").unlink()
    os.mkfifo(source / "pipe")
    with pytest.raises(LegacyImportUnsupportedError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION)


def test_unsafe_names_rejected(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    (source / "trailing ").write_bytes(b"x")
    owner = make_owner(source, workspace)
    with pytest.raises(LegacyImportUnsupportedError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION)
    (source / "trailing ").unlink()
    (source / "back\\slash").write_bytes(b"x")
    with pytest.raises(LegacyImportUnsupportedError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION)


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root ignores file modes")
def test_unreadable_source_file_rejected(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    secret = source / "secret.txt"
    secret.write_bytes(b"secret")
    secret.chmod(0o000)
    try:
        owner = make_owner(source, workspace)
        with pytest.raises(LegacyImportUnsupportedError):
            owner.preview(PROFILE_ID, PROFILE_GENERATION)
    finally:
        secret.chmod(0o600)


def test_per_file_limit_boundary(tmp_path):
    workspace, ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    (source / "exact.bin").write_bytes(b"x" * (1024 * 1024))
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    receipt = owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    assert receipt.total_bytes == 1024 * 1024
    assert len(dest_read(workspace, ref, "legacy-imports", preview.preview_id, "exact.bin")) == 1024 * 1024
    (source / "exact.bin").write_bytes(b"y" * (1024 * 1024 + 1))
    with pytest.raises(LegacyImportLimitError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION)


def test_per_directory_limit(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    for index in range(1025):
        (source / f"f{index:04d}.txt").write_bytes(b"")
    owner = make_owner(source, workspace)
    with pytest.raises(LegacyImportLimitError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION)


def test_depth_limit_boundary(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    deep_ok = source.joinpath(*[f"d{i:02d}" for i in range(64)])
    deep_ok.mkdir(parents=True)
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    assert preview.entry_count == 64
    too_deep_parent = source.joinpath(*[f"e{i:02d}" for i in range(64)])
    too_deep_parent.mkdir(parents=True)
    (too_deep_parent / "leaf.txt").write_bytes(b"x")  # depth 65
    with pytest.raises(LegacyImportLimitError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION)


def test_total_entry_limit(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    for directory in range(5):
        folder = source / f"dir{directory}"
        folder.mkdir()
        for index in range(820):
            (folder / f"f{index:03d}").write_bytes(b"")
    # 5 dirs + 4100 files = 4105 entries > 4096 (per-dir counts stay legal)
    owner = make_owner(source, workspace)
    with pytest.raises(LegacyImportLimitError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION)


def test_aggregate_byte_limit(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    chunk = b"z" * (1024 * 1024)
    for index in range(65):  # 65 MiB > 64 MiB aggregate, each file legal
        (source / f"big{index:02d}.bin").write_bytes(chunk)
    owner = make_owner(source, workspace)
    with pytest.raises(LegacyImportLimitError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION)


def test_source_mutation_after_preview_aborts_without_publishing(tmp_path):
    workspace, ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    (source / "a.txt").write_bytes(b"before")
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    (source / "a.txt").write_bytes(b"after!")  # same size, different content
    with pytest.raises(LegacyImportPreviewStaleError):
        owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    # Preview is dropped, staging cleaned, nothing published, source untouched by owner.
    assert dest_stat_kind(workspace, ref, "legacy-imports", preview.preview_id) is None
    assert dest_stat_kind(workspace, ref, "legacy-imports", ".staging-" + preview.preview_id) is None
    assert (source / "a.txt").read_bytes() == b"after!"
    with pytest.raises(LegacyImportPreviewStaleError):
        owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)


def test_source_growth_after_preview_aborts(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    (source / "a.txt").write_bytes(b"1234")
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    with open(source / "a.txt", "ab") as handle:
        handle.write(b"5")
    with pytest.raises(LegacyImportPreviewStaleError):
        owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)


def test_profile_mismatch_aborts_preview_and_import(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    (source / "a.txt").write_bytes(b"data")
    owner = make_owner(source, workspace)
    with pytest.raises(LegacyImportPreviewStaleError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION + 1)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    with pytest.raises(LegacyImportPreviewStaleError):
        owner.import_preview(preview.preview_id, "profile_other", PROFILE_GENERATION)


def test_unknown_preview_rejected(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    owner = make_owner(source, workspace)
    with pytest.raises(LegacyImportPreviewStaleError):
        owner.import_preview("legacy-0000", PROFILE_ID, PROFILE_GENERATION)
    with pytest.raises(LegacyImportPreviewStaleError):
        owner.cancel("legacy-0000", PROFILE_ID, PROFILE_GENERATION)


def test_preview_capacity_fail_closed(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    owner = make_owner(source, workspace)
    previews = [owner.preview(PROFILE_ID, PROFILE_GENERATION) for _ in range(8)]
    with pytest.raises(LegacyImportError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION)
    owner.cancel(previews[0].preview_id, PROFILE_ID, PROFILE_GENERATION)
    owner.preview(PROFILE_ID, PROFILE_GENERATION)  # slot freed by cancel


def test_copy_failure_leaves_no_final_and_retry_publishes(tmp_path, monkeypatch):
    workspace, ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    seed_tree(source)
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    real_write = workspace.write_file
    calls = {"count": 0}

    def flaky_write(path, payload):
        calls["count"] += 1
        if calls["count"] == 2:
            raise DemoWorkspaceIOError("injected copy failure")
        return real_write(path, payload)

    monkeypatch.setattr(workspace, "write_file", flaky_write)
    with pytest.raises(LegacyImportError):
        owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    assert dest_stat_kind(workspace, ref, "legacy-imports", preview.preview_id) is None
    monkeypatch.setattr(workspace, "write_file", real_write)
    receipt = owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    assert dest_read(workspace, ref, "legacy-imports", preview.preview_id, "docs", "note.txt") == b"hello legacy"
    assert receipt.published is True


def test_uncertain_commit_after_rename_reconciles_idempotently(tmp_path, monkeypatch):
    workspace, ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    seed_tree(source)
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    real_rename = workspace.rename

    # DemoWorkspaceCommitUncertainError is the production uncertain signal:
    # perform the real rename, then report sync uncertainty.
    from runtime.demo_workspace import DemoWorkspaceCommitUncertainError

    def uncertain_rename(source_path, target_path):
        real_rename(source_path, target_path)
        raise DemoWorkspaceCommitUncertainError("injected rename sync failure")

    monkeypatch.setattr(workspace, "rename", uncertain_rename)
    with pytest.raises(LegacyImportCommitUncertainError):
        owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    monkeypatch.setattr(workspace, "rename", real_rename)
    receipt = owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    again = owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    assert receipt == again
    assert dest_read(workspace, ref, "legacy-imports", preview.preview_id, "docs", "note.txt") == b"hello legacy"
    # Exactly one published tree for this import id.
    names = [e.name for e in workspace.list_directory(DemoWorkspacePath(ref, ("legacy-imports",)))]
    assert names == [preview.preview_id]


def test_collision_never_overwrites_existing_destination(tmp_path):
    workspace, ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    (source / "a.txt").write_bytes(b"imported")
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    # Simulate a pre-existing unrelated tree at the destination identity.
    workspace.create_directory(DemoWorkspacePath(ref, ("legacy-imports",)))
    workspace.create_directory(DemoWorkspacePath(ref, ("legacy-imports", preview.preview_id)))
    workspace.write_file(
        DemoWorkspacePath(ref, ("legacy-imports", preview.preview_id, "keep.txt")), b"keep me"
    )
    with pytest.raises(LegacyImportCollisionError):
        owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    assert dest_read(workspace, ref, "legacy-imports", preview.preview_id, "keep.txt") == b"keep me"


def test_partial_stage_is_cleaned_and_restaged_on_retry(tmp_path):
    workspace, ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    (source / "a.txt").write_bytes(b"correct")
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    staging = ("legacy-imports", ".staging-" + preview.preview_id)
    workspace.create_directory(DemoWorkspacePath(ref, ("legacy-imports",)))
    workspace.create_directory(DemoWorkspacePath(ref, staging))
    workspace.write_file(DemoWorkspacePath(ref, staging + ("a.txt",)), b"WRONG")
    workspace.write_file(DemoWorkspacePath(ref, staging + ("extra.txt",)), b"extra")
    receipt = owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    base = ("legacy-imports", preview.preview_id)
    assert dest_read(workspace, ref, *base, "a.txt") == b"correct"
    assert dest_stat_kind(workspace, ref, *base, "extra.txt") is None


def test_cancel_drops_preview_and_removes_only_stage(tmp_path):
    workspace, ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    (source / "a.txt").write_bytes(b"data")
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    staging = ("legacy-imports", ".staging-" + preview.preview_id)
    workspace.create_directory(DemoWorkspacePath(ref, ("legacy-imports",)))
    workspace.create_directory(DemoWorkspacePath(ref, staging))
    workspace.write_file(DemoWorkspacePath(ref, staging + ("partial.txt",)), b"partial")
    owner.cancel(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    assert dest_stat_kind(workspace, ref, *staging) is None
    with pytest.raises(LegacyImportPreviewStaleError):
        owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)


def test_cancel_after_success_keeps_published_tree(tmp_path):
    workspace, ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    (source / "a.txt").write_bytes(b"published")
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    owner.cancel(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    assert dest_read(workspace, ref, "legacy-imports", preview.preview_id, "a.txt") == b"published"


def test_receipt_discloses_no_absolute_source_path(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    (source / "a.txt").write_bytes(b"data")
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    receipt = owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    assert str(tmp_path) not in repr(receipt)
    assert str(source) not in repr(receipt)
    assert receipt.profile_id == PROFILE_ID
    assert receipt.profile_generation == PROFILE_GENERATION


def test_source_root_symlink_rejected(tmp_path):
    workspace, _ref, _root = make_workspace(tmp_path)
    real = tmp_path / "real-legacy"
    real.mkdir(mode=0o700)
    (real / "a.txt").write_bytes(b"data")
    link = tmp_path / "legacy-link"
    link.symlink_to(real, target_is_directory=True)
    owner = make_owner(link, workspace)
    with pytest.raises(LegacyImportUnsupportedError):
        owner.preview(PROFILE_ID, PROFILE_GENERATION)


def test_imported_files_are_private(tmp_path):
    workspace, ref, root = make_workspace(tmp_path)
    source = tmp_path / "legacy"
    source.mkdir(mode=0o700)
    (source / "a.txt").write_bytes(b"data")
    (source / "a.txt").chmod(0o755)
    owner = make_owner(source, workspace)
    preview = owner.preview(PROFILE_ID, PROFILE_GENERATION)
    owner.import_preview(preview.preview_id, PROFILE_ID, PROFILE_GENERATION)
    info = os.stat(root / "legacy-imports" / preview.preview_id / "a.txt")
    assert stat.S_IMODE(info.st_mode) & 0o111 == 0
    assert info.st_mode & 0o444 == 0o400 or info.st_mode & 0o077 == 0
