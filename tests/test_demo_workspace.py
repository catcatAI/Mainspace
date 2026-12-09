import os
from pathlib import Path

import pytest

from runtime.demo_contracts import (
    DEMO_WORKSPACE_REF_SCHEMA, DemoWorkspacePath, DemoWorkspaceRef,
)
from runtime.demo_workspace import (
    DemoWorkspace, DemoWorkspaceClosedError, DemoWorkspaceCommitUncertainError,
    DemoWorkspaceEntryKind, DemoWorkspaceExistsError, DemoWorkspaceLimitError,
    DemoWorkspaceNotEmptyError, DemoWorkspaceNotFoundError, DemoWorkspacePathError,
    DemoWorkspaceUnsupportedEntryError,
)


def ref(namespace="demo-data", generation=1):
    return DemoWorkspaceRef(DEMO_WORKSPACE_REF_SCHEMA, "demo-runtime", namespace, generation)


def path(workspace, *parts):
    return DemoWorkspacePath(workspace.workspace_ref, tuple(parts))


@pytest.fixture
def workspace(tmp_path):
    item = DemoWorkspace(tmp_path / "demo-data", ref())
    yield item
    item.close()


def test_workspace_root_is_private_and_root_descriptor_survives_path_rename(tmp_path):
    root = tmp_path / "demo-data"
    item = DemoWorkspace(root, ref())
    assert root.stat().st_mode & 0o777 == 0o700
    (root / "note.txt").write_bytes(b"hello")
    moved = tmp_path / "renamed-root"
    root.rename(moved)
    assert item.read_file(path(item, "note.txt")) == b"hello"
    item.close()


def test_workspace_rejects_symlink_in_any_root_ancestor(tmp_path):
    real_parent = tmp_path / "real-parent"
    real_parent.mkdir()
    linked_parent = tmp_path / "linked-parent"
    linked_parent.symlink_to(real_parent, target_is_directory=True)
    with pytest.raises(DemoWorkspacePathError):
        DemoWorkspace(linked_parent / "demo-data", ref())


def test_workspace_rejects_symlink_root_and_non_private_root(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "workspace-link"
    link.symlink_to(outside, target_is_directory=True)
    with pytest.raises(DemoWorkspacePathError):
        DemoWorkspace(link, ref())
    shared = tmp_path / "shared"
    shared.mkdir(mode=0o755)
    with pytest.raises(DemoWorkspacePathError):
        DemoWorkspace(shared, ref())


def test_create_read_write_replace_and_list_are_bounded(workspace):
    note = path(workspace, "notes", "draft.txt")
    workspace.create_directory(path(workspace, "notes"))
    created = workspace.create_file(note)
    assert created.kind is DemoWorkspaceEntryKind.FILE
    assert workspace.read_file(note) == b""
    workspace.write_file(note, b"first version")
    assert workspace.read_file(note) == b"first version"
    workspace.write_file(note, b"second version")
    assert workspace.read_file(note) == b"second version"
    entries = workspace.list_directory(path(workspace, "notes"))
    assert [(entry.name, entry.kind) for entry in entries] == [
        ("draft.txt", DemoWorkspaceEntryKind.FILE)
    ]


def test_create_file_is_exclusive_and_parent_must_exist(workspace):
    item = path(workspace, "one.txt")
    workspace.create_file(item)
    with pytest.raises(DemoWorkspaceExistsError):
        workspace.create_file(item)
    with pytest.raises(DemoWorkspaceNotFoundError):
        workspace.create_file(path(workspace, "missing", "child.txt"))


def test_read_and_write_limits_are_enforced(tmp_path):
    item = DemoWorkspace(tmp_path / "demo-data", ref(),
                         max_read_bytes=4, max_write_bytes=8, max_file_bytes=8)
    try:
        file = path(item, "small.txt")
        item.write_file(file, b"1234")
        assert item.read_file(file) == b"1234"
        with pytest.raises(DemoWorkspaceLimitError):
            item.write_file(file, b"123456789")
        item.write_file(file, b"12345678")
        with pytest.raises(DemoWorkspaceLimitError):
            item.read_file(file)
    finally:
        item.close()


def test_symlink_final_and_intermediate_components_are_never_followed(workspace, tmp_path):
    outside = tmp_path / "secret.txt"
    outside.write_bytes(b"secret")
    (workspace_path := tmp_path / "demo-data")
    (workspace_path / "link").symlink_to(outside)
    with pytest.raises(DemoWorkspaceUnsupportedEntryError):
        workspace.read_file(path(workspace, "link"))
    assert workspace.list_directory(path(workspace))[0].kind is DemoWorkspaceEntryKind.UNSUPPORTED

    external_dir = tmp_path / "external"
    external_dir.mkdir()
    (external_dir / "secret.txt").write_bytes(b"secret")
    (workspace_path / "jump").symlink_to(external_dir, target_is_directory=True)
    with pytest.raises(DemoWorkspaceUnsupportedEntryError):
        workspace.read_file(path(workspace, "jump", "secret.txt"))


def test_special_files_are_not_read_or_deleted(workspace):
    # Create a FIFO through the retained root descriptor, simulating an unsupported entry.
    os.mkfifo("pipe", dir_fd=workspace._root_fd)
    entries = workspace.list_directory(path(workspace))
    assert entries[0].kind is DemoWorkspaceEntryKind.UNSUPPORTED
    with pytest.raises(DemoWorkspaceUnsupportedEntryError):
        workspace.read_file(path(workspace, "pipe"))
    with pytest.raises(DemoWorkspaceUnsupportedEntryError):
        workspace.delete(path(workspace, "pipe"))


def test_rename_is_workspace_local_no_overwrite_and_rejects_descendant(workspace):
    workspace.create_directory(path(workspace, "folder"))
    workspace.write_file(path(workspace, "folder", "a.txt"), b"data")
    moved = workspace.rename(path(workspace, "folder", "a.txt"),
                             path(workspace, "folder", "b.txt"))
    assert moved.name == "b.txt"
    assert workspace.read_file(path(workspace, "folder", "b.txt")) == b"data"
    workspace.write_file(path(workspace, "folder", "c.txt"), b"existing")
    with pytest.raises(DemoWorkspaceExistsError):
        workspace.rename(path(workspace, "folder", "b.txt"),
                         path(workspace, "folder", "c.txt"))
    with pytest.raises(DemoWorkspacePathError):
        workspace.rename(path(workspace, "folder"),
                         path(workspace, "folder", "child", "folder"))


def test_cross_workspace_reference_is_rejected(workspace):
    other = DemoWorkspaceRef(DEMO_WORKSPACE_REF_SCHEMA, "demo-runtime", "other", 1)
    with pytest.raises(DemoWorkspacePathError):
        workspace.read_file(DemoWorkspacePath(other, ("file.txt",)))


def test_delete_files_and_only_empty_directories(workspace):
    workspace.create_directory(path(workspace, "folder"))
    workspace.write_file(path(workspace, "folder", "note.txt"), b"hello")
    with pytest.raises(DemoWorkspaceNotEmptyError):
        workspace.delete(path(workspace, "folder"))
    workspace.delete(path(workspace, "folder", "note.txt"))
    workspace.delete(path(workspace, "folder"))
    with pytest.raises(DemoWorkspaceNotFoundError):
        workspace.stat(path(workspace, "folder"))


def test_workspace_root_cannot_be_deleted_or_renamed(workspace):
    with pytest.raises(DemoWorkspacePathError):
        workspace.delete(path(workspace))
    with pytest.raises(DemoWorkspacePathError):
        workspace.rename(path(workspace), path(workspace, "new-root"))


def test_directory_entry_limit_is_enforced(tmp_path):
    item = DemoWorkspace(tmp_path / "demo-data", ref(), max_directory_entries=1)
    try:
        item.create_file(path(item, "a"))
        item.create_file(path(item, "b"))
        with pytest.raises(DemoWorkspaceLimitError):
            item.list_directory(path(item))
    finally:
        item.close()


def test_failed_atomic_replace_preserves_previous_file(workspace, monkeypatch):
    target = path(workspace, "important.txt")
    workspace.write_file(target, b"known-good")
    def fail_replace(*args, **kwargs):
        raise OSError(5, "injected replace failure")
    monkeypatch.setattr(os, "replace", fail_replace)
    from runtime.demo_workspace import DemoWorkspaceIOError
    with pytest.raises(DemoWorkspaceIOError):
        workspace.write_file(target, b"candidate")
    monkeypatch.undo()
    assert workspace.read_file(target) == b"known-good"
    assert all(not entry.name.endswith(".tmp") for entry in workspace.list_directory(path(workspace)))


def test_directory_sync_failure_reports_uncertain_commit(workspace, monkeypatch):
    target = path(workspace, "note.txt")
    original = os.fsync
    calls = {"count": 0}
    def fail_second(fd):
        calls["count"] += 1
        if calls["count"] == 2:
            raise OSError(5, "injected directory sync failure")
        return original(fd)
    monkeypatch.setattr(os, "fsync", fail_second)
    with pytest.raises(DemoWorkspaceCommitUncertainError):
        workspace.write_file(target, b"written")
    monkeypatch.setattr(os, "fsync", original)
    assert workspace.read_file(target) == b"written"


def test_closed_workspace_rejects_operations_and_close_is_idempotent(tmp_path):
    item = DemoWorkspace(tmp_path / "demo-data", ref())
    item.close()
    item.close()
    with pytest.raises(DemoWorkspaceClosedError):
        item.list_directory(DemoWorkspacePath(item.workspace_ref, ()))


def test_workspace_manifest_is_deterministic_and_tracks_file_content(tmp_path):
    item = DemoWorkspace(tmp_path / "manifest-workspace", ref())
    try:
        item.create_directory(path(item, "notes"))
        item.write_file(path(item, "notes", "a.txt"), b"first")
        first = item.snapshot_manifest()
        second = item.snapshot_manifest()
        assert first == second
        assert first.entry_count == 2
        assert first.total_file_bytes == 5
        assert first.revision == int(first.sha256[:16], 16)
        assert b"/home/" not in first.canonical_bytes
        item.write_file(path(item, "notes", "a.txt"), b"second")
        third = item.snapshot_manifest()
        assert third.sha256 != first.sha256
        assert third.revision != first.revision
    finally:
        item.close()


def test_workspace_manifest_enforces_entry_total_and_symlink_bounds(tmp_path):
    item = DemoWorkspace(tmp_path / "manifest-limits", ref())
    try:
        item.create_file(path(item, "one.txt"))
        item.create_file(path(item, "two.txt"))
        with pytest.raises(DemoWorkspaceLimitError):
            item.snapshot_manifest(max_entries=1)
        with pytest.raises(ValueError):
            item.snapshot_manifest(max_total_bytes=64 << 20 | 1)
        (tmp_path / "manifest-limits" / "link.txt").symlink_to("/etc/passwd")
        with pytest.raises(DemoWorkspaceUnsupportedEntryError):
            item.snapshot_manifest()
    finally:
        item.close()


def test_workspace_manifest_enforces_total_content_bytes(tmp_path):
    item = DemoWorkspace(tmp_path / "manifest-total-bytes", ref())
    try:
        item.write_file(path(item, "payload.bin"), b"12345")
        with pytest.raises(DemoWorkspaceLimitError):
            item.snapshot_manifest(max_total_bytes=4)
    finally:
        item.close()
