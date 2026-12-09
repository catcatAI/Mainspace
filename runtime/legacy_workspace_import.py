"""Explicit copy-only legacy workspace import for the local Demo.

The owner previews the anonymous installation-root workspace, copies it into
a private staging tree inside the authenticated profile's DemoWorkspace
(through the DemoWorkspace API only), verifies a canonical content manifest,
and publishes with one rename. The source workspace and legacy checkpoints
are read-only inputs and are never modified, moved or deleted. This is a
single-process owner: the Demo server's installation instance lock (D6.5.1)
guarantees at most one server process per state root.
"""
from __future__ import annotations

from dataclasses import dataclass
import errno
import hashlib
import json
import os
from pathlib import Path
import secrets
import stat
import threading
import unicodedata

from runtime.demo_contracts import DemoWorkspacePath
from runtime.demo_workspace import (
    DemoWorkspace,
    DemoWorkspaceCommitUncertainError,
    DemoWorkspaceEntryKind,
    DemoWorkspaceError,
    DemoWorkspaceExistsError,
    DemoWorkspaceLimitError,
    DemoWorkspaceNotFoundError,
    DemoWorkspaceUnsupportedEntryError,
)


MANIFEST_SCHEMA = "mainspace.legacy-import-manifest/1"
MAX_TOTAL_ENTRIES = 4096
MAX_PER_DIRECTORY_ENTRIES = 1024
MAX_DEPTH = 64
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_FILE_BYTES = 1 * 1024 * 1024
MAX_PREVIEWS = 8
IMPORT_ROOT_NAME = "legacy-imports"
STAGING_PREFIX = ".staging-"


class LegacyImportError(RuntimeError):
    """Base error for legacy workspace import operations."""


class LegacyImportNotAvailableError(LegacyImportError):
    """The legacy source workspace does not exist."""


class LegacyImportLimitError(LegacyImportError):
    """A preview/copy bound (entries, depth or bytes) was exceeded."""


class LegacyImportUnsupportedError(LegacyImportError):
    """The source contains a symlink, special file, unsafe name or unreadable entry."""


class LegacyImportPreviewStaleError(LegacyImportError):
    """Unknown preview, profile mismatch, or the source changed after preview."""


class LegacyImportCollisionError(LegacyImportError):
    """The destination for this import already exists with different content."""


class LegacyImportCommitUncertainError(LegacyImportError):
    """Publication may have occurred; retry reconciles by final-manifest verification."""


@dataclass(frozen=True, slots=True)
class LegacyImportPreview:
    preview_id: str
    manifest_sha256: str
    entry_count: int
    total_bytes: int


@dataclass(frozen=True, slots=True)
class LegacyImportReceipt:
    preview_id: str
    manifest_sha256: str
    entry_count: int
    total_bytes: int
    destination_relative_path: str
    profile_id: str
    profile_generation: int
    published: bool = True


@dataclass(frozen=True, slots=True)
class _SourceEntry:
    components: tuple[str, ...]
    kind: str  # "directory" | "file"
    size_bytes: int
    sha256: str | None
    dev: int
    ino: int


@dataclass
class _PreviewRecord:
    preview_id: str
    profile_id: str
    profile_generation: int
    manifest_sha256: str
    entries: tuple[_SourceEntry, ...]
    total_bytes: int
    source_root_identity: tuple[int, int]
    published_maybe: bool = False
    receipt: LegacyImportReceipt | None = None


def _safe_source_name(name: object) -> bool:
    """Mirror DemoWorkspace's safe-name rules so imported entries stay usable."""
    if not isinstance(name, str) or not name:
        return False
    try:
        encoded = name.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return (
        name == unicodedata.normalize("NFC", name)
        and name == name.strip()
        and name not in {".", ".."}
        and "/" not in name
        and "\\" not in name
        and len(encoded) <= 255
        and not any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in name)
    )


def _canonical_digest(records: list[dict]) -> str:
    payload = json.dumps(
        {"format": MANIFEST_SCHEMA, "entries": records},
        ensure_ascii=True, sort_keys=True, separators=(",", ":"),
    ).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def _manifest_records(entries: list[_SourceEntry] | list[tuple[tuple[str, ...], str, int, str | None]]) -> list[dict]:
    records = []
    for item in sorted(entries, key=lambda e: e.components if isinstance(e, _SourceEntry) else e[0]):
        if isinstance(item, _SourceEntry):
            components, kind, size, sha = item.components, item.kind, item.size_bytes, item.sha256
        else:
            components, kind, size, sha = item
        if kind == "directory":
            records.append({"path": list(components), "kind": "directory"})
        else:
            records.append({
                "path": list(components), "kind": "file",
                "size_bytes": size, "sha256": sha,
            })
    return records


class LegacyWorkspaceImportOwner:
    """Bounded copy-only import from the anonymous workspace into one profile."""

    def __init__(
        self,
        source_root: Path | str,
        workspace: DemoWorkspace,
        *,
        profile_id: str,
        profile_generation: int,
    ) -> None:
        if not isinstance(workspace, DemoWorkspace):
            raise TypeError("workspace must be a DemoWorkspace")
        if not isinstance(profile_id, str) or not profile_id:
            raise ValueError("profile_id must be a non-empty string")
        if isinstance(profile_generation, bool) or not isinstance(profile_generation, int) or profile_generation <= 0:
            raise ValueError("profile_generation must be a positive integer")
        if not hasattr(os, "O_NOFOLLOW") or os.open not in getattr(os, "supports_dir_fd", set()):
            raise LegacyImportError("platform lacks descriptor-relative no-follow operations")
        self._source_root = Path(source_root).absolute()
        self._workspace = workspace
        self._workspace_ref = workspace.workspace_ref
        self._profile_id = profile_id
        self._profile_generation = profile_generation
        self._lock = threading.RLock()
        self._previews: dict[str, _PreviewRecord] = {}

    # -- identity ---------------------------------------------------------

    def _validate_profile(self, profile_id: object, profile_generation: object) -> None:
        if profile_id != self._profile_id or profile_generation != self._profile_generation:
            raise LegacyImportPreviewStaleError("profile identity does not match this import owner")

    # -- source scanning ----------------------------------------------------

    def _open_source_root(self) -> tuple[int, tuple[int, int]]:
        flags = (
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
        )
        try:
            fd = os.open(self._source_root, flags)
        except FileNotFoundError as exc:
            raise LegacyImportNotAvailableError("legacy source workspace is not available") from exc
        except PermissionError as exc:
            raise LegacyImportUnsupportedError("legacy source workspace is unreadable") from exc
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                raise LegacyImportUnsupportedError(
                    "legacy source workspace must be a real directory, not a symlink or file"
                ) from exc
            raise LegacyImportError("legacy source workspace could not be opened") from exc
        try:
            info = os.fstat(fd)
        except OSError as exc:
            os.close(fd)
            raise LegacyImportError("legacy source workspace could not be inspected") from exc
        if not stat.S_ISDIR(info.st_mode):
            os.close(fd)
            raise LegacyImportUnsupportedError("legacy source workspace is not a directory")
        if hasattr(os, "geteuid") and info.st_uid != os.geteuid():
            os.close(fd)
            raise LegacyImportUnsupportedError("legacy source workspace is not owned by the current user")
        return fd, (info.st_dev, info.st_ino)

    def _read_bounded(self, fd: int, *, limit: int) -> tuple[bytes, str]:
        digest = hashlib.sha256()
        chunks: list[bytes] = []
        total = 0
        while True:
            block = os.read(fd, min(65536, limit + 1 - total))
            if not block:
                break
            total += len(block)
            if total > limit:
                raise LegacyImportLimitError("legacy source file exceeds the per-file byte limit")
            digest.update(block)
            chunks.append(block)
        return b"".join(chunks), digest.hexdigest()

    def _scan_source(self) -> tuple[tuple[_SourceEntry, ...], tuple[int, int], int]:
        root_fd, root_identity = self._open_source_root()
        entries: list[_SourceEntry] = []
        total_bytes = 0
        try:
            def visit(dir_fd: int, components: tuple[str, ...]) -> None:
                nonlocal total_bytes
                try:
                    names = os.listdir(dir_fd)
                except OSError as exc:
                    raise LegacyImportUnsupportedError("legacy source directory is unreadable") from exc
                if len(names) > MAX_PER_DIRECTORY_ENTRIES:
                    raise LegacyImportLimitError("legacy source directory entry count exceeds the limit")
                for name in sorted(names):
                    if not _safe_source_name(name):
                        raise LegacyImportUnsupportedError("legacy source contains an unsafe entry name")
                    child = components + (name,)
                    if len(child) > MAX_DEPTH:
                        raise LegacyImportLimitError("legacy source path depth exceeds the limit")
                    try:
                        info = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
                    except OSError as exc:
                        raise LegacyImportUnsupportedError("legacy source entry is unreadable") from exc
                    if len(entries) >= MAX_TOTAL_ENTRIES:
                        raise LegacyImportLimitError("legacy source entry count exceeds the limit")
                    if stat.S_ISDIR(info.st_mode):
                        entries.append(_SourceEntry(child, "directory", 0, None, info.st_dev, info.st_ino))
                        flags = (
                            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
                            | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
                        )
                        try:
                            sub_fd = os.open(name, flags, dir_fd=dir_fd)
                        except OSError as exc:
                            raise LegacyImportUnsupportedError("legacy source directory is unreadable") from exc
                        try:
                            opened = os.fstat(sub_fd)
                            if not stat.S_ISDIR(opened.st_mode) or (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
                                raise LegacyImportUnsupportedError("legacy source entry identity changed during scan")
                            visit(sub_fd, child)
                        finally:
                            os.close(sub_fd)
                    elif stat.S_ISREG(info.st_mode):
                        if info.st_size > MAX_FILE_BYTES:
                            raise LegacyImportLimitError("legacy source file exceeds the per-file byte limit")
                        flags = (
                            os.O_RDONLY | os.O_NOFOLLOW
                            | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
                        )
                        try:
                            file_fd = os.open(name, flags, dir_fd=dir_fd)
                        except OSError as exc:
                            raise LegacyImportUnsupportedError("legacy source file is unreadable") from exc
                        try:
                            opened = os.fstat(file_fd)
                            if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
                                raise LegacyImportUnsupportedError("legacy source entry identity changed during scan")
                            data, sha = self._read_bounded(file_fd, limit=MAX_FILE_BYTES)
                        finally:
                            os.close(file_fd)
                        # Record the size actually read (bounded) together with
                        # its hash so the preview entry is internally consistent
                        # even if the source changed between stat and read; the
                        # copy phase revalidates size+hash+identity exactly.
                        size = len(data)
                        total_bytes += size
                        if total_bytes > MAX_TOTAL_BYTES:
                            raise LegacyImportLimitError("legacy source total bytes exceed the limit")
                        entries.append(_SourceEntry(child, "file", size, sha, info.st_dev, info.st_ino))
                    else:
                        raise LegacyImportUnsupportedError("legacy source contains a symlink or special entry")
            visit(root_fd, ())
        finally:
            os.close(root_fd)
        entries.sort(key=lambda e: e.components)
        return tuple(entries), root_identity, total_bytes

    def _read_source_file(self, record: _PreviewRecord, entry: _SourceEntry) -> bytes:
        root_fd, root_identity = self._open_source_root()
        current_fd = root_fd
        try:
            if root_identity != record.source_root_identity:
                raise LegacyImportPreviewStaleError("legacy source identity changed after preview")
            for component in entry.components[:-1]:
                flags = (
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
                    | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
                )
                try:
                    next_fd = os.open(component, flags, dir_fd=current_fd)
                except OSError as exc:
                    raise LegacyImportPreviewStaleError("legacy source changed after preview") from exc
                os.close(current_fd)
                current_fd = next_fd
            flags = (
                os.O_RDONLY | os.O_NOFOLLOW
                | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
            )
            try:
                file_fd = os.open(entry.components[-1], flags, dir_fd=current_fd)
            except OSError as exc:
                raise LegacyImportPreviewStaleError("legacy source changed after preview") from exc
            try:
                info = os.fstat(file_fd)
                if (
                    not stat.S_ISREG(info.st_mode)
                    or (info.st_dev, info.st_ino) != (entry.dev, entry.ino)
                ):
                    raise LegacyImportPreviewStaleError("legacy source entry identity changed after preview")
                data, sha = self._read_bounded(file_fd, limit=MAX_FILE_BYTES)
            finally:
                os.close(file_fd)
        finally:
            os.close(current_fd)
        if len(data) != entry.size_bytes or sha != entry.sha256:
            raise LegacyImportPreviewStaleError("legacy source content changed after preview")
        return data

    # -- destination helpers (DemoWorkspace API only) -----------------------

    def _path(self, components: tuple[str, ...]) -> DemoWorkspacePath:
        return DemoWorkspacePath(self._workspace_ref, components)

    def _destination_exists(self, components: tuple[str, ...]) -> bool:
        try:
            self._workspace.stat(self._path(components))
            return True
        except DemoWorkspaceNotFoundError:
            return False
        except DemoWorkspaceUnsupportedEntryError:
            return True
        except DemoWorkspaceError as exc:
            raise LegacyImportError("destination workspace could not be inspected") from exc

    def _ensure_import_root(self) -> None:
        components = (IMPORT_ROOT_NAME,)
        if self._destination_exists(components):
            entry = self._workspace.stat(self._path(components))
            if entry.kind is not DemoWorkspaceEntryKind.DIRECTORY:
                raise LegacyImportCollisionError("import destination root is not a directory")
            return
        try:
            self._workspace.create_directory(self._path(components))
        except DemoWorkspaceExistsError:
            return
        except DemoWorkspaceError as exc:
            raise LegacyImportError("import destination root could not be created") from exc

    def _subtree_digest(self, root_components: tuple[str, ...]) -> str | None:
        """Canonical manifest digest of a destination subtree, or None if absent."""
        records: list[tuple[tuple[str, ...], str, int, str | None]] = []

        def visit(components: tuple[str, ...], depth: int) -> None:
            if depth > MAX_DEPTH + 2:
                raise LegacyImportError("destination subtree exceeds the depth limit")
            try:
                listing = self._workspace.list_directory(self._path(components))
            except DemoWorkspaceNotFoundError:
                raise
            except DemoWorkspaceError as exc:
                raise LegacyImportError("destination subtree could not be verified") from exc
            for item in listing:
                if item.kind is DemoWorkspaceEntryKind.UNSUPPORTED:
                    raise LegacyImportError("destination subtree contains an unsupported entry")
                child = components + (item.name,)
                relative = child[len(root_components):]
                if item.kind is DemoWorkspaceEntryKind.DIRECTORY:
                    records.append((relative, "directory", 0, None))
                    visit(child, depth + 1)
                else:
                    try:
                        data = self._workspace.read_file(self._path(child))
                    except DemoWorkspaceError as exc:
                        raise LegacyImportError("destination subtree could not be verified") from exc
                    records.append((relative, "file", len(data), hashlib.sha256(data).hexdigest()))

        try:
            root_entry = self._workspace.stat(self._path(root_components))
        except DemoWorkspaceNotFoundError:
            return None
        except DemoWorkspaceError as exc:
            raise LegacyImportError("destination subtree could not be verified") from exc
        if root_entry.kind is not DemoWorkspaceEntryKind.DIRECTORY:
            raise LegacyImportCollisionError("import destination already exists and is not a directory")
        visit(root_components, 0)
        return _canonical_digest(_manifest_records(records))

    def _remove_tree(self, components: tuple[str, ...]) -> None:
        try:
            entry = self._workspace.stat(self._path(components))
        except DemoWorkspaceNotFoundError:
            return
        except DemoWorkspaceError as exc:
            raise LegacyImportError("import stage cleanup could not be verified") from exc
        if entry.kind is DemoWorkspaceEntryKind.DIRECTORY:
            try:
                listing = self._workspace.list_directory(self._path(components))
            except DemoWorkspaceError as exc:
                raise LegacyImportError("import stage cleanup is incomplete") from exc
            for item in listing:
                self._remove_tree(components + (item.name,))
        try:
            self._workspace.delete(self._path(components))
        except DemoWorkspaceNotFoundError:
            return
        except DemoWorkspaceError as exc:
            raise LegacyImportError("import stage cleanup is incomplete") from exc

    def _remove_tree_best_effort(self, components: tuple[str, ...]) -> None:
        try:
            self._remove_tree(components)
        except LegacyImportError:
            pass

    # -- public operations ----------------------------------------------------

    def preview(self, profile_id: str, profile_generation: int) -> LegacyImportPreview:
        with self._lock:
            self._validate_profile(profile_id, profile_generation)
            if len(self._previews) >= MAX_PREVIEWS:
                raise LegacyImportError("too many pending legacy import previews; cancel or import one first")
            entries, root_identity, total_bytes = self._scan_source()
            digest = _canonical_digest(_manifest_records(list(entries)))
            preview_id = "legacy-" + secrets.token_hex(16)
            self._previews[preview_id] = _PreviewRecord(
                preview_id=preview_id,
                profile_id=self._profile_id,
                profile_generation=self._profile_generation,
                manifest_sha256=digest,
                entries=entries,
                total_bytes=total_bytes,
                source_root_identity=root_identity,
            )
            return LegacyImportPreview(
                preview_id=preview_id,
                manifest_sha256=digest,
                entry_count=len(entries),
                total_bytes=total_bytes,
            )

    def _receipt_for(self, record: _PreviewRecord) -> LegacyImportReceipt:
        return LegacyImportReceipt(
            preview_id=record.preview_id,
            manifest_sha256=record.manifest_sha256,
            entry_count=len(record.entries),
            total_bytes=record.total_bytes,
            destination_relative_path=f"{IMPORT_ROOT_NAME}/{record.preview_id}",
            profile_id=record.profile_id,
            profile_generation=record.profile_generation,
            published=True,
        )

    def _stage(self, record: _PreviewRecord, staging: tuple[str, ...]) -> None:
        try:
            self._workspace.create_directory(self._path(staging))
        except DemoWorkspaceError as exc:
            raise LegacyImportError("import staging directory could not be created") from exc
        for entry in record.entries:
            destination = staging + entry.components
            try:
                if entry.kind == "directory":
                    self._workspace.create_directory(self._path(destination))
                else:
                    data = self._read_source_file(record, entry)
                    self._workspace.write_file(self._path(destination), data)
            except LegacyImportError:
                raise
            except DemoWorkspaceLimitError as exc:
                raise LegacyImportLimitError("import destination rejected staged content as over-limit") from exc
            except DemoWorkspaceError as exc:
                raise LegacyImportError("import staging copy failed") from exc

    def import_preview(self, preview_id: str, profile_id: str, profile_generation: int) -> LegacyImportReceipt:
        with self._lock:
            self._validate_profile(profile_id, profile_generation)
            if not isinstance(preview_id, str) or not preview_id:
                raise LegacyImportPreviewStaleError("unknown legacy import preview")
            record = self._previews.get(preview_id)
            if record is None:
                raise LegacyImportPreviewStaleError("unknown legacy import preview")
            if record.receipt is not None:
                # Idempotent retry after success: prove the published tree.
                final = (IMPORT_ROOT_NAME, record.preview_id)
                if self._subtree_digest(final) != record.manifest_sha256:
                    raise LegacyImportCollisionError("published legacy import no longer matches its receipt manifest")
                return record.receipt
            final = (IMPORT_ROOT_NAME, record.preview_id)
            staging = (IMPORT_ROOT_NAME, STAGING_PREFIX + record.preview_id)
            if self._destination_exists(final):
                if self._subtree_digest(final) == record.manifest_sha256:
                    record.receipt = self._receipt_for(record)
                    record.published_maybe = True
                    return record.receipt
                raise LegacyImportCollisionError("legacy import destination already exists with different content")
            self._ensure_import_root()
            if self._destination_exists(staging):
                if self._subtree_digest(staging) == record.manifest_sha256:
                    pass  # complete stage from an interrupted attempt: publish it
                else:
                    self._remove_tree(staging)
            if not self._destination_exists(staging):
                try:
                    self._stage(record, staging)
                except LegacyImportPreviewStaleError:
                    self._remove_tree_best_effort(staging)
                    del self._previews[preview_id]
                    raise
                except LegacyImportLimitError:
                    self._remove_tree_best_effort(staging)
                    raise
                # Other LegacyImportError (transient copy failure): stage may
                # remain for a validated retry; nothing was published.
            if self._subtree_digest(staging) != record.manifest_sha256:
                self._remove_tree_best_effort(staging)
                self._previews.pop(preview_id, None)
                raise LegacyImportPreviewStaleError("staged legacy import does not match the preview manifest")
            try:
                self._workspace.rename(self._path(staging), self._path(final))
            except DemoWorkspaceCommitUncertainError as exc:
                record.published_maybe = True
                raise LegacyImportCommitUncertainError(
                    "legacy import publication outcome is uncertain; retry to reconcile"
                ) from exc
            except DemoWorkspaceExistsError as exc:
                if self._subtree_digest(final) == record.manifest_sha256:
                    record.published_maybe = True
                    record.receipt = self._receipt_for(record)
                    return record.receipt
                raise LegacyImportCollisionError(
                    "legacy import destination already exists with different content"
                ) from exc
            except DemoWorkspaceError as exc:
                raise LegacyImportError("legacy import publication failed") from exc
            record.published_maybe = True
            try:
                final_digest = self._subtree_digest(final)
            except LegacyImportError as exc:
                raise LegacyImportCommitUncertainError(
                    "legacy import was published but read-back verification failed; retry to reconcile"
                ) from exc
            if final_digest != record.manifest_sha256:
                raise LegacyImportCommitUncertainError(
                    "legacy import was published but read-back manifest differs; retry to reconcile"
                )
            record.receipt = self._receipt_for(record)
            return record.receipt

    def cancel(self, preview_id: str, profile_id: str, profile_generation: int) -> None:
        with self._lock:
            self._validate_profile(profile_id, profile_generation)
            if not isinstance(preview_id, str) or preview_id not in self._previews:
                raise LegacyImportPreviewStaleError("unknown legacy import preview")
            record = self._previews[preview_id]
            if record.receipt is not None:
                # Already published: dropping the preview record is safe and
                # never deletes the published tree.
                del self._previews[preview_id]
                return
            final = (IMPORT_ROOT_NAME, record.preview_id)
            if record.published_maybe and self._destination_exists(final):
                raise LegacyImportCommitUncertainError(
                    "legacy import may already be published; retry the import to reconcile instead of cancelling"
                )
            staging = (IMPORT_ROOT_NAME, STAGING_PREFIX + record.preview_id)
            if self._destination_exists(staging):
                # Raises LegacyImportError on incomplete cleanup; the preview
                # is retained in that case and cancellation is not claimed.
                self._remove_tree(staging)
            del self._previews[preview_id]


__all__ = [
    "LegacyImportCollisionError",
    "LegacyImportCommitUncertainError",
    "LegacyImportError",
    "LegacyImportLimitError",
    "LegacyImportNotAvailableError",
    "LegacyImportPreview",
    "LegacyImportPreviewStaleError",
    "LegacyImportReceipt",
    "LegacyImportUnsupportedError",
    "LegacyWorkspaceImportOwner",
]
