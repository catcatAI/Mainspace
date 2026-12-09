"""Bounded local Demo workspace using descriptor-relative no-follow I/O.

The workspace confines reviewed bundled applications to one private directory.
It is not a hostile-process sandbox against another process running as the same
OS user.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import errno
import hashlib
import json
import os
from pathlib import Path
import stat
import threading
import unicodedata
import uuid
from contextlib import contextmanager
from typing import Iterator

from runtime.demo_contracts import DemoWorkspacePath, DemoWorkspaceRef


class DemoWorkspaceError(RuntimeError):
    pass


class DemoWorkspaceClosedError(DemoWorkspaceError):
    pass


class DemoWorkspacePathError(DemoWorkspaceError):
    pass


class DemoWorkspaceNotFoundError(DemoWorkspaceError):
    pass


class DemoWorkspaceExistsError(DemoWorkspaceError):
    pass


class DemoWorkspaceLimitError(DemoWorkspaceError):
    pass


class DemoWorkspaceUnsupportedEntryError(DemoWorkspaceError):
    pass


class DemoWorkspaceNotEmptyError(DemoWorkspaceError):
    pass


class DemoWorkspaceCommitUncertainError(DemoWorkspaceError):
    """A mutation occurred, but parent-directory sync did not complete."""


class DemoWorkspaceIOError(DemoWorkspaceError):
    pass


class DemoWorkspaceEntryKind(str, Enum):
    FILE = "file"
    DIRECTORY = "directory"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True, slots=True)
class DemoWorkspaceEntry:
    name: str
    kind: DemoWorkspaceEntryKind
    size_bytes: int
    modified_at_ns: int


@dataclass(frozen=True, slots=True)
class DemoWorkspaceManifest:
    revision: int
    sha256: str
    entry_count: int
    total_file_bytes: int
    canonical_bytes: bytes


class DemoWorkspace:
    """One private workspace root, retained by an open directory descriptor."""

    def __init__(
        self,
        root: Path | str,
        workspace_ref: DemoWorkspaceRef,
        *,
        max_read_bytes: int = 1 << 20,
        max_write_bytes: int = 1 << 20,
        max_file_bytes: int = 16 << 20,
        max_directory_entries: int = 1024,
    ) -> None:
        if not isinstance(workspace_ref, DemoWorkspaceRef):
            raise TypeError("workspace_ref must be a DemoWorkspaceRef")
        for value, label in (
            (max_read_bytes, "max_read_bytes"),
            (max_write_bytes, "max_write_bytes"),
            (max_file_bytes, "max_file_bytes"),
            (max_directory_entries, "max_directory_entries"),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{label} must be a positive integer")
        if max_read_bytes > max_file_bytes or max_write_bytes > max_file_bytes:
            raise ValueError("read/write limits cannot exceed max_file_bytes")
        required_flags = ("O_NOFOLLOW", "O_DIRECTORY")
        if any(not hasattr(os, name) for name in required_flags) or not hasattr(os, "supports_dir_fd"):
            raise DemoWorkspaceError("platform lacks required descriptor-relative no-follow operations")
        if os.open not in os.supports_dir_fd or os.stat not in os.supports_dir_fd:
            raise DemoWorkspaceError("platform lacks descriptor-relative open/stat support")

        self._ref = workspace_ref
        self.max_read_bytes = max_read_bytes
        self.max_write_bytes = max_write_bytes
        self.max_file_bytes = max_file_bytes
        self.max_directory_entries = max_directory_entries
        self._lock = threading.RLock()
        self._closed = False

        path = Path(root).absolute()
        if not path.name:
            raise DemoWorkspacePathError("filesystem root cannot be used as a Demo workspace")
        parent_fd = None
        try:
            parent_fd = os.open(
                path.anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
                | getattr(os, "O_CLOEXEC", 0),
            )
            for component in path.parent.parts[1:]:
                next_fd = os.open(
                    component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
                    | getattr(os, "O_CLOEXEC", 0),
                    dir_fd=parent_fd,
                )
                os.close(parent_fd)
                parent_fd = next_fd
            try:
                os.mkdir(path.name, 0o700, dir_fd=parent_fd)
            except FileExistsError:
                pass
            root_stat = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
            if stat.S_ISLNK(root_stat.st_mode) or not stat.S_ISDIR(root_stat.st_mode):
                raise DemoWorkspacePathError("workspace root must be a real directory, not a symlink")
            if root_stat.st_uid != os.geteuid():
                raise DemoWorkspacePathError("workspace root must be owned by the current user")
            if root_stat.st_mode & 0o077:
                raise DemoWorkspacePathError("workspace root permissions must be private (0700)")
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
            self._root_fd = os.open(path.name, flags, dir_fd=parent_fd)
            opened = os.fstat(self._root_fd)
            if not stat.S_ISDIR(opened.st_mode) or (opened.st_dev, opened.st_ino) != (
                root_stat.st_dev, root_stat.st_ino
            ):
                os.close(self._root_fd)
                raise DemoWorkspacePathError("workspace root identity changed during open")
        except DemoWorkspaceError:
            raise
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                raise DemoWorkspacePathError("workspace path contains a symlink or non-directory component") from exc
            raise DemoWorkspaceIOError("cannot create or open workspace root") from exc
        finally:
            if parent_fd is not None:
                os.close(parent_fd)

    @property
    def workspace_ref(self) -> DemoWorkspaceRef:
        return self._ref

    def _ensure_open(self) -> None:
        if self._closed:
            raise DemoWorkspaceClosedError("workspace is closed")

    def _validate_path(self, path: DemoWorkspacePath) -> tuple[str, ...]:
        if not isinstance(path, DemoWorkspacePath):
            raise DemoWorkspacePathError("operation requires a DemoWorkspacePath")
        if path.workspace != self._ref:
            raise DemoWorkspacePathError("workspace reference mismatch")
        return path.components

    def _map_component_open_error(
        self, exc: OSError, component: str, parent_fd: int, action: str
    ) -> DemoWorkspaceError:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            try:
                info = os.stat(component, dir_fd=parent_fd, follow_symlinks=False)
            except OSError:
                pass
            else:
                if stat.S_ISLNK(info.st_mode):
                    return DemoWorkspaceUnsupportedEntryError(
                        f"{action}: symlink traversal is forbidden"
                    )
        return self._map_os_error(exc, action)

    @staticmethod
    def _map_os_error(exc: OSError, action: str) -> DemoWorkspaceError:
        if exc.errno in (errno.ENOENT, errno.ENOTDIR):
            return DemoWorkspaceNotFoundError(f"{action}: entry not found or parent is not a directory")
        if exc.errno in (errno.EEXIST,):
            return DemoWorkspaceExistsError(f"{action}: entry already exists")
        if exc.errno in (errno.ELOOP,):
            return DemoWorkspaceUnsupportedEntryError(f"{action}: symlink traversal is forbidden")
        if exc.errno in (errno.ENOTEMPTY, errno.EEXIST):
            return DemoWorkspaceNotEmptyError(f"{action}: directory is not empty")
        return DemoWorkspaceIOError(f"{action}: {exc.strerror or 'I/O error'}")

    @contextmanager
    def _parent_fd(self, components: tuple[str, ...]) -> Iterator[tuple[int, str]]:
        if not components:
            raise DemoWorkspacePathError("operation is not valid for the workspace root")
        current = os.dup(self._root_fd)
        try:
            for component in components[:-1]:
                flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
                try:
                    next_fd = os.open(component, flags, dir_fd=current)
                except OSError as exc:
                    raise self._map_component_open_error(exc, component, current, "open parent directory") from exc
                info = os.fstat(next_fd)
                if not stat.S_ISDIR(info.st_mode):
                    os.close(next_fd)
                    raise DemoWorkspaceUnsupportedEntryError("path component is not a directory")
                os.close(current)
                current = next_fd
            yield current, components[-1]
        finally:
            os.close(current)

    def _open_directory(self, components: tuple[str, ...]) -> int:
        current = os.dup(self._root_fd)
        try:
            for component in components:
                flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
                try:
                    next_fd = os.open(component, flags, dir_fd=current)
                except OSError as exc:
                    raise self._map_component_open_error(exc, component, current, "open directory") from exc
                os.close(current)
                current = next_fd
            return current
        except BaseException:
            os.close(current)
            raise

    @staticmethod
    def _kind(mode: int) -> DemoWorkspaceEntryKind:
        if stat.S_ISREG(mode):
            return DemoWorkspaceEntryKind.FILE
        if stat.S_ISDIR(mode):
            return DemoWorkspaceEntryKind.DIRECTORY
        return DemoWorkspaceEntryKind.UNSUPPORTED

    @classmethod
    def _entry(cls, name: str, info: os.stat_result) -> DemoWorkspaceEntry:
        kind = cls._kind(info.st_mode)
        if name:
            try:
                encoded = name.encode("utf-8")
                safe_name = (
                    name == unicodedata.normalize("NFC", name)
                    and name == name.strip()
                    and name not in {".", ".."}
                    and "/" not in name and "\\" not in name
                    and len(encoded) <= 255
                    and not any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in name)
                )
            except UnicodeEncodeError:
                safe_name = False
            if not safe_name:
                kind = DemoWorkspaceEntryKind.UNSUPPORTED
        return DemoWorkspaceEntry(
            name=name,
            kind=kind,
            size_bytes=info.st_size if kind is DemoWorkspaceEntryKind.FILE else 0,
            modified_at_ns=max(0, info.st_mtime_ns),
        )

    def list_directory(self, path: DemoWorkspacePath) -> tuple[DemoWorkspaceEntry, ...]:
        components = self._validate_path(path)
        with self._lock:
            self._ensure_open()
            fd = self._open_directory(components)
            try:
                names = os.listdir(fd)
                if len(names) > self.max_directory_entries:
                    raise DemoWorkspaceLimitError("directory entry count exceeds limit")
                entries = []
                for name in names:
                    try:
                        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                    except OSError as exc:
                        raise self._map_os_error(exc, "stat directory entry") from exc
                    entries.append(self._entry(name, info))
                entries.sort(key=lambda item: item.name)
                return tuple(entries)
            finally:
                os.close(fd)

    def stat(self, path: DemoWorkspacePath) -> DemoWorkspaceEntry:
        components = self._validate_path(path)
        with self._lock:
            self._ensure_open()
            if not components:
                info = os.fstat(self._root_fd)
                return self._entry("", info)
            with self._parent_fd(components) as (parent_fd, name):
                try:
                    info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
                except OSError as exc:
                    raise self._map_os_error(exc, "stat") from exc
                entry = self._entry(name, info)
                if entry.kind is DemoWorkspaceEntryKind.UNSUPPORTED:
                    raise DemoWorkspaceUnsupportedEntryError("symlink or special file is unsupported")
                return entry

    def read_file(self, path: DemoWorkspacePath) -> bytes:
        components = self._validate_path(path)
        if not components:
            raise DemoWorkspacePathError("cannot read the workspace root as a file")
        with self._lock:
            self._ensure_open()
            with self._parent_fd(components) as (parent_fd, name):
                flags = (os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
                         | getattr(os, "O_NONBLOCK", 0))
                try:
                    fd = os.open(name, flags, dir_fd=parent_fd)
                except OSError as exc:
                    raise self._map_os_error(exc, "open file for read") from exc
                try:
                    info = os.fstat(fd)
                    if not stat.S_ISREG(info.st_mode):
                        raise DemoWorkspaceUnsupportedEntryError("only regular files may be read")
                    if info.st_size > self.max_read_bytes:
                        raise DemoWorkspaceLimitError("file exceeds read byte limit")
                    chunks = []
                    total = 0
                    while True:
                        block = os.read(fd, min(65536, self.max_read_bytes + 1 - total))
                        if not block:
                            break
                        chunks.append(block)
                        total += len(block)
                        if total > self.max_read_bytes:
                            raise DemoWorkspaceLimitError("file grew beyond read byte limit")
                    return b"".join(chunks)
                finally:
                    os.close(fd)

    def create_file(self, path: DemoWorkspacePath) -> DemoWorkspaceEntry:
        components = self._validate_path(path)
        if not components:
            raise DemoWorkspacePathError("cannot create a file at workspace root")
        with self._lock:
            self._ensure_open()
            with self._parent_fd(components) as (parent_fd, name):
                flags = (os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                         | getattr(os, "O_CLOEXEC", 0))
                try:
                    fd = os.open(name, flags, 0o600, dir_fd=parent_fd)
                except OSError as exc:
                    raise self._map_os_error(exc, "create file") from exc
                try:
                    try:
                        os.fsync(fd)
                    except OSError as exc:
                        raise DemoWorkspaceCommitUncertainError(
                            "file was created but file sync failed"
                        ) from exc
                finally:
                    os.close(fd)
                try:
                    os.fsync(parent_fd)
                except OSError as exc:
                    raise DemoWorkspaceCommitUncertainError(
                        "file was created but parent-directory sync failed"
                    ) from exc
                return self.stat(path)

    def create_directory(self, path: DemoWorkspacePath) -> DemoWorkspaceEntry:
        components = self._validate_path(path)
        if not components:
            raise DemoWorkspacePathError("workspace root already exists")
        with self._lock:
            self._ensure_open()
            with self._parent_fd(components) as (parent_fd, name):
                try:
                    os.mkdir(name, 0o700, dir_fd=parent_fd)
                except OSError as exc:
                    raise self._map_os_error(exc, "create directory") from exc
                try:
                    os.fsync(parent_fd)
                except OSError as exc:
                    raise DemoWorkspaceCommitUncertainError(
                        "directory was created but parent-directory sync failed"
                    ) from exc
                return self.stat(path)

    @staticmethod
    def _write_all(fd: int, payload: bytes) -> None:
        view = memoryview(payload)
        offset = 0
        while offset < len(view):
            written = os.write(fd, view[offset:])
            if written <= 0:
                raise OSError(errno.EIO, "short write")
            offset += written

    def write_file(self, path: DemoWorkspacePath, payload: bytes) -> DemoWorkspaceEntry:
        components = self._validate_path(path)
        if not components:
            raise DemoWorkspacePathError("cannot replace the workspace root")
        if not isinstance(payload, bytes):
            raise TypeError("payload must be immutable bytes")
        if len(payload) > self.max_write_bytes or len(payload) > self.max_file_bytes:
            raise DemoWorkspaceLimitError("write payload exceeds byte limit")
        with self._lock:
            self._ensure_open()
            with self._parent_fd(components) as (parent_fd, name):
                try:
                    try:
                        existing = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
                    except FileNotFoundError:
                        existing = None
                    if existing is not None and not stat.S_ISREG(existing.st_mode):
                        raise DemoWorkspaceUnsupportedEntryError(
                            "write target must be absent or a regular file; symlinks are not followed"
                        )
                except OSError as exc:
                    raise self._map_os_error(exc, "inspect write target") from exc

                temp_name = f".mainspace-demo-{uuid.uuid4().hex}.tmp"
                flags = (os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                         | getattr(os, "O_CLOEXEC", 0))
                try:
                    fd = os.open(temp_name, flags, 0o600, dir_fd=parent_fd)
                except OSError as exc:
                    raise self._map_os_error(exc, "create temporary file") from exc
                published = False
                try:
                    self._write_all(fd, payload)
                    os.fsync(fd)
                    os.close(fd)
                    fd = -1
                    try:
                        os.replace(temp_name, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
                    except OSError as exc:
                        raise self._map_os_error(exc, "publish file") from exc
                    published = True
                    try:
                        os.fsync(parent_fd)
                    except OSError as exc:
                        raise DemoWorkspaceCommitUncertainError(
                            "file replacement occurred but parent-directory sync failed"
                        ) from exc
                except BaseException:
                    if fd >= 0:
                        os.close(fd)
                    if not published:
                        try:
                            os.unlink(temp_name, dir_fd=parent_fd)
                        except FileNotFoundError:
                            pass
                    raise
                return self.stat(path)

    def rename(self, source: DemoWorkspacePath, target: DemoWorkspacePath) -> DemoWorkspaceEntry:
        src = self._validate_path(source)
        dst = self._validate_path(target)
        if not src or not dst:
            raise DemoWorkspacePathError("workspace root cannot be renamed")
        if src == dst:
            return self.stat(source)
        if len(dst) > len(src) and dst[:len(src)] == src:
            raise DemoWorkspacePathError("cannot move a directory into its own descendant")
        with self._lock:
            self._ensure_open()
            with self._parent_fd(src) as (src_fd, src_name):
                with self._parent_fd(dst) as (dst_fd, dst_name):
                    try:
                        src_info = os.stat(src_name, dir_fd=src_fd, follow_symlinks=False)
                    except OSError as exc:
                        raise self._map_os_error(exc, "inspect rename source") from exc
                    if not (stat.S_ISREG(src_info.st_mode) or stat.S_ISDIR(src_info.st_mode)):
                        raise DemoWorkspaceUnsupportedEntryError("rename source is a symlink or special file")
                    try:
                        os.stat(dst_name, dir_fd=dst_fd, follow_symlinks=False)
                    except FileNotFoundError:
                        pass
                    except OSError as exc:
                        raise self._map_os_error(exc, "inspect rename target") from exc
                    else:
                        raise DemoWorkspaceExistsError("rename target already exists")
                    try:
                        os.rename(src_name, dst_name, src_dir_fd=src_fd, dst_dir_fd=dst_fd)
                    except OSError as exc:
                        raise self._map_os_error(exc, "rename") from exc
                    try:
                        os.fsync(src_fd)
                        if os.fstat(src_fd).st_ino != os.fstat(dst_fd).st_ino or os.fstat(src_fd).st_dev != os.fstat(dst_fd).st_dev:
                            os.fsync(dst_fd)
                    except OSError as exc:
                        raise DemoWorkspaceCommitUncertainError(
                            "rename occurred but parent-directory sync failed"
                        ) from exc
                    return self.stat(target)

    def delete(self, path: DemoWorkspacePath) -> None:
        components = self._validate_path(path)
        if not components:
            raise DemoWorkspacePathError("workspace root cannot be deleted")
        with self._lock:
            self._ensure_open()
            with self._parent_fd(components) as (parent_fd, name):
                try:
                    info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
                except OSError as exc:
                    raise self._map_os_error(exc, "inspect delete target") from exc
                if stat.S_ISREG(info.st_mode):
                    operation = os.unlink
                elif stat.S_ISDIR(info.st_mode):
                    operation = os.rmdir
                else:
                    raise DemoWorkspaceUnsupportedEntryError("symlinks and special files cannot be deleted through DemoWorkspace")
                try:
                    operation(name, dir_fd=parent_fd)
                except OSError as exc:
                    if exc.errno in (errno.ENOTEMPTY, errno.EEXIST):
                        raise DemoWorkspaceNotEmptyError("directory is not empty; recursive delete is disabled") from exc
                    raise self._map_os_error(exc, "delete") from exc
                try:
                    os.fsync(parent_fd)
                except OSError as exc:
                    raise DemoWorkspaceCommitUncertainError(
                        "delete occurred but parent-directory sync failed"
                    ) from exc

    def snapshot_manifest(
        self, *, max_entries: int = 4096, max_total_bytes: int = 64 << 20
    ) -> DemoWorkspaceManifest:
        """Return a deterministic bounded content manifest under the workspace lock.

        File contents are hashed through descriptor-relative O_NOFOLLOW reads;
        no absolute host path is included in the manifest.
        """
        for value, label in ((max_entries, "max_entries"), (max_total_bytes, "max_total_bytes")):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{label} must be a positive integer")
        if max_entries > 4096 or max_total_bytes > 64 << 20:
            raise ValueError("workspace manifest bounds exceed the Demo profile")

        records = []
        total_bytes = 0
        with self._lock:
            self._ensure_open()

            def read_for_hash(path: DemoWorkspacePath) -> tuple[int, str]:
                components = self._validate_path(path)
                with self._parent_fd(components) as (parent_fd, name):
                    flags = (os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
                             | getattr(os, "O_NONBLOCK", 0))
                    try:
                        fd = os.open(name, flags, dir_fd=parent_fd)
                    except OSError as exc:
                        raise self._map_os_error(exc, "open file for manifest") from exc
                    try:
                        info = os.fstat(fd)
                        if not stat.S_ISREG(info.st_mode):
                            raise DemoWorkspaceUnsupportedEntryError(
                                "workspace manifest only supports regular files and directories"
                            )
                        if info.st_size > self.max_file_bytes:
                            raise DemoWorkspaceLimitError("file exceeds manifest per-file byte limit")
                        digest = hashlib.sha256()
                        size = 0
                        while True:
                            block = os.read(fd, min(65536, self.max_file_bytes + 1 - size))
                            if not block:
                                break
                            size += len(block)
                            if size > self.max_file_bytes:
                                raise DemoWorkspaceLimitError("file grew beyond manifest per-file byte limit")
                            digest.update(block)
                        return size, digest.hexdigest()
                    finally:
                        os.close(fd)

            def visit(components: tuple[str, ...]) -> None:
                nonlocal total_bytes
                if len(components) > 64:
                    raise DemoWorkspaceLimitError("workspace manifest path depth exceeds 64")
                entries = self.list_directory(DemoWorkspacePath(self._ref, components))
                for item in entries:
                    path_components = components + (item.name,)
                    if item.kind is DemoWorkspaceEntryKind.UNSUPPORTED:
                        raise DemoWorkspaceUnsupportedEntryError(
                            "workspace manifest encountered a symlink or special entry"
                        )
                    if len(records) >= max_entries:
                        raise DemoWorkspaceLimitError("workspace manifest entry count exceeds limit")
                    if item.kind is DemoWorkspaceEntryKind.DIRECTORY:
                        records.append({"path": list(path_components), "kind": "directory"})
                        visit(path_components)
                    else:
                        size, digest = read_for_hash(DemoWorkspacePath(self._ref, path_components))
                        total_bytes += size
                        if total_bytes > max_total_bytes:
                            raise DemoWorkspaceLimitError("workspace manifest total bytes exceed limit")
                        records.append({
                            "path": list(path_components), "kind": "file",
                            "size_bytes": size, "sha256": digest,
                        })

            visit(())
        payload = json.dumps(
            {"format": "mainspace.workspace-manifest/1", "entries": records},
            ensure_ascii=True, sort_keys=True, separators=(",", ":"),
        ).encode("ascii")
        digest = hashlib.sha256(payload).hexdigest()
        return DemoWorkspaceManifest(
            revision=int(digest[:16], 16), sha256=digest,
            entry_count=len(records), total_file_bytes=total_bytes,
            canonical_bytes=payload,
        )

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            os.close(self._root_fd)

    def __enter__(self) -> "DemoWorkspace":
        with self._lock:
            self._ensure_open()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


__all__ = [
    "DemoWorkspaceError", "DemoWorkspaceClosedError", "DemoWorkspacePathError",
    "DemoWorkspaceNotFoundError", "DemoWorkspaceExistsError",
    "DemoWorkspaceLimitError", "DemoWorkspaceUnsupportedEntryError",
    "DemoWorkspaceNotEmptyError", "DemoWorkspaceCommitUncertainError",
    "DemoWorkspaceIOError", "DemoWorkspaceEntryKind", "DemoWorkspaceEntry",
    "DemoWorkspace",
]
