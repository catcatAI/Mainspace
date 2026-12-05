"""Pure in-memory filesystem backend used for host-safe contract tests.

This is a behavioral model only. It performs no OS filesystem operations and
provides no evidence about Linux openat2, kernel isolation, or hardware safety.
"""
from __future__ import annotations

from dataclasses import dataclass
import threading
import uuid
from typing import Any


class FsBackendError(Exception):
    """Stable backend error with a machine-readable code."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class RootCapability:
    """Opaque identity for one in-memory namespace."""

    token: str


@dataclass
class _Entry:
    is_dir: bool
    data: bytearray


@dataclass(frozen=True)
class DirectoryEntry:
    name: str
    is_dir: bool
    size: int


class FileDescription:
    """One OPEN instance: independent offset, rights, and close state."""

    def __init__(self, backend: "MockFsBackend", entry_key: str,
                 readable: bool, writable: bool, is_dir: bool) -> None:
        self._backend = backend
        self._entry_key = entry_key
        self.readable = readable
        self.writable = writable
        self.is_dir = is_dir
        self.offset = 0
        self.closed = False
        self._lock = threading.RLock()

    def _ensure_open(self) -> None:
        if self.closed:
            raise FsBackendError("CLOSED")

    def read(self, length: int) -> bytes:
        with self._lock:
            self._ensure_open()
            if not self.readable:
                raise FsBackendError("RIGHTS")
            if self.is_dir:
                raise FsBackendError("IS_DIRECTORY")
            if isinstance(length, bool) or not isinstance(length, int) or length < 0:
                raise FsBackendError("INVALID_ARGUMENT")
            if length > self._backend.max_read_bytes:
                raise FsBackendError("LIMIT")
            with self._backend._lock:
                entry = self._backend._entries.get(self._entry_key)
                if entry is None:
                    raise FsBackendError("NOT_FOUND")
                result = bytes(entry.data[self.offset:self.offset + length])
                self.offset += len(result)
                return result

    def write(self, data: bytes, *, append: bool = False) -> int:
        with self._lock:
            self._ensure_open()
            if not self.writable:
                raise FsBackendError("RIGHTS")
            if self.is_dir:
                raise FsBackendError("IS_DIRECTORY")
            if not isinstance(data, (bytes, bytearray, memoryview)):
                raise FsBackendError("INVALID_ARGUMENT")
            payload = bytes(data)
            if len(payload) > self._backend.max_write_bytes:
                raise FsBackendError("LIMIT")
            with self._backend._lock:
                entry = self._backend._entries.get(self._entry_key)
                if entry is None:
                    raise FsBackendError("NOT_FOUND")
                start = len(entry.data) if append else self.offset
                end = start + len(payload)
                if end > self._backend.max_file_bytes:
                    raise FsBackendError("NO_SPACE")
                if start > len(entry.data):
                    entry.data.extend(b"\x00" * (start - len(entry.data)))
                if end > len(entry.data):
                    entry.data.extend(b"\x00" * (end - len(entry.data)))
                entry.data[start:end] = payload
                self.offset = end
                return len(payload)

    def seek(self, offset: int, whence: int = 0) -> int:
        with self._lock:
            self._ensure_open()
            if isinstance(offset, bool) or not isinstance(offset, int):
                raise FsBackendError("INVALID_ARGUMENT")
            if whence == 0:
                base = 0
            elif whence == 1:
                base = self.offset
            elif whence == 2:
                with self._backend._lock:
                    entry = self._backend._entries.get(self._entry_key)
                    if entry is None:
                        raise FsBackendError("NOT_FOUND")
                    base = len(entry.data)
            else:
                raise FsBackendError("INVALID_ARGUMENT")
            position = base + offset
            if position < 0:
                raise FsBackendError("INVALID_ARGUMENT")
            self.offset = position
            return position

    def fstat(self) -> dict[str, Any]:
        with self._lock:
            self._ensure_open()
            with self._backend._lock:
                entry = self._backend._entries.get(self._entry_key)
                if entry is None:
                    raise FsBackendError("NOT_FOUND")
                return {"size": 0 if entry.is_dir else len(entry.data),
                        "is_dir": entry.is_dir, "offset": self.offset}

    def listdir(self, *, max_entries: int | None = None,
                max_bytes: int | None = None) -> tuple[DirectoryEntry, ...]:
        with self._lock:
            self._ensure_open()
            if not self.is_dir:
                raise FsBackendError("NOT_DIRECTORY")
            limit = self._backend.max_dir_entries if max_entries is None else max_entries
            if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
                raise FsBackendError("INVALID_ARGUMENT")
            limit = min(limit, self._backend.max_dir_entries)
            byte_limit = self._backend.max_dir_bytes if max_bytes is None else max_bytes
            if isinstance(byte_limit, bool) or not isinstance(byte_limit, int) or byte_limit < 0:
                raise FsBackendError("INVALID_ARGUMENT")
            byte_limit = min(byte_limit, self._backend.max_dir_bytes)
            prefix = "" if self._entry_key == "." else self._entry_key + "/"
            with self._backend._lock:
                names: dict[str, DirectoryEntry] = {}
                for key, entry in self._backend._entries.items():
                    if not key.startswith(prefix) or key == self._entry_key:
                        continue
                    tail = key[len(prefix):]
                    if not tail or "/" in tail:
                        continue
                    names[tail] = DirectoryEntry(tail, entry.is_dir,
                                                  0 if entry.is_dir else len(entry.data))
                ordered = tuple(names[name] for name in sorted(names))
                if len(ordered) > limit:
                    raise FsBackendError("LIMIT")
                response_bytes = sum(len(item.name.encode("utf-8")) + 32 for item in ordered)
                if response_bytes > byte_limit:
                    raise FsBackendError("LIMIT")
                return ordered

    def close(self) -> bool:
        with self._lock:
            if self.closed:
                return False
            self.closed = True
            self._backend._release_description(self)
            return True


class DirectoryDescription(FileDescription):
    """Directory-specific open description with bounded enumeration."""


class MockFsBackend:
    """Bounded in-memory backend. No pathlib, os, or host filesystem access."""

    def __init__(self, *, max_read_bytes: int = 1 << 20,
                 max_write_bytes: int = 1 << 20,
                 max_file_bytes: int = 64 << 20,
                 max_dir_entries: int = 4096,
                 max_dir_bytes: int = 1 << 20,
                 max_path_bytes: int = 4096,
                 max_path_components: int = 128) -> None:
        self.max_read_bytes = max(1, int(max_read_bytes))
        self.max_write_bytes = max(1, int(max_write_bytes))
        self.max_file_bytes = max(1, int(max_file_bytes))
        self.max_dir_entries = max(1, int(max_dir_entries))
        self.max_dir_bytes = max(1, int(max_dir_bytes))
        self.max_path_bytes = max(1, int(max_path_bytes))
        self.max_path_components = max(1, int(max_path_components))
        self._lock = threading.RLock()
        self._entries: dict[str, _Entry] = {".": _Entry(True, bytearray())}
        self._active: set[int] = set()
        self.root_capability = RootCapability(uuid.uuid4().hex)

    def _check_root(self, root: RootCapability) -> None:
        if root != self.root_capability:
            raise FsBackendError("INVALID_ROOT")

    def _path(self, path: str) -> str:
        if not isinstance(path, str) or "\\x00" in path or path.startswith(("/", "\\\\")):
            raise FsBackendError("INVALID_PATH")
        if len(path.encode("utf-8")) > self.max_path_bytes:
            raise FsBackendError("LIMIT")
        parts = [part for part in path.replace("\\\\", "/").split("/") if part not in ("", ".")]
        if len(parts) > self.max_path_components or any(part == ".." for part in parts):
            raise FsBackendError("INVALID_PATH")
        return "/".join(parts) or "."

    def mkdir(self, root: RootCapability, path: str, *, parents: bool = False) -> None:
        self._check_root(root)
        key = self._path(path)
        if key == ".":
            return
        with self._lock:
            parts = key.split("/")
            current = ""
            for index, part in enumerate(parts):
                current = part if not current else current + "/" + part
                existing = self._entries.get(current)
                if existing is not None:
                    if not existing.is_dir:
                        raise FsBackendError("NOT_DIRECTORY")
                    if index == len(parts) - 1:
                        raise FsBackendError("EXISTS")
                    continue
                if index != len(parts) - 1 and not parents:
                    raise FsBackendError("NOT_FOUND")
                self._entries[current] = _Entry(True, bytearray())

    def open(self, root: RootCapability, path: str, *, read: bool = False,
             write: bool = False, create: bool = False, truncate: bool = False) -> FileDescription:
        self._check_root(root)
        key = self._path(path)
        if not read and not write:
            raise FsBackendError("RIGHTS")
        if truncate and not write:
            raise FsBackendError("RIGHTS")
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                if not create:
                    raise FsBackendError("NOT_FOUND")
                parent = key.rpartition("/")[0] or "."
                parent_entry = self._entries.get(parent)
                if parent_entry is None or not parent_entry.is_dir:
                    raise FsBackendError("NOT_FOUND")
                entry = _Entry(False, bytearray())
                self._entries[key] = entry
            if entry.is_dir and write:
                raise FsBackendError("IS_DIRECTORY")
            if truncate:
                entry.data.clear()
            description_type = DirectoryDescription if entry.is_dir else FileDescription
            description = description_type(self, key, read, write, entry.is_dir)
            self._active.add(id(description))
            return description

    def stat(self, root: RootCapability, path: str) -> dict[str, Any]:
        self._check_root(root)
        key = self._path(path)
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                raise FsBackendError("NOT_FOUND")
            return {"size": 0 if entry.is_dir else len(entry.data),
                    "is_dir": entry.is_dir}

    def _release_description(self, description: FileDescription) -> None:
        with self._lock:
            self._active.discard(id(description))

    @property
    def active_descriptions(self) -> int:
        with self._lock:
            return len(self._active)
