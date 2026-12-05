"""Phase 2 儲存：CAS + chunk（軟體層）。

Content-Addressable Storage：以 SHA-256 為鍵儲存不可變 blob；
大 blob 切 chunk 去重；manifest 記錄組成。純軟體、無硬體依賴。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import fcntl
import tempfile
from contextlib import contextmanager
from threading import RLock
from pathlib import Path
from typing import Any

CHUNK_SIZE = 64 * 1024  # 64 KiB
MAX_MANIFEST_BYTES = 1024 * 1024


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_chunk_manifest_v0(
    manifest: Any, digest: str, max_bytes: int
) -> tuple[int, int, tuple[str, ...]]:
    """Validate the legacy unversioned chunk manifest without reading files."""
    if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise ValueError("artifact digest must be a lowercase SHA-256 hex string")
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 0:
        raise ValueError("max_bytes must be a non-negative integer")
    required = {"digest", "size", "chunk_size", "chunks", "chunk_count"}
    if not isinstance(manifest, dict) or set(manifest) != required:
        raise ValueError("invalid legacy chunk manifest fields")
    if manifest["digest"] != digest:
        raise ValueError("chunk manifest digest does not match requested artifact")
    size = manifest["size"]
    chunk_size = manifest["chunk_size"]
    chunk_count = manifest["chunk_count"]
    chunks = manifest["chunks"]
    if isinstance(size, bool) or not isinstance(size, int) or size < 0 or size > max_bytes:
        raise ValueError("chunk manifest size is invalid or exceeds bounded read limit")
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size <= 0:
        raise ValueError("chunk manifest chunk_size must be a positive integer")
    if isinstance(chunk_count, bool) or not isinstance(chunk_count, int) or chunk_count <= 0:
        raise ValueError("chunk manifest chunk_count must be a positive integer")
    if not isinstance(chunks, list) or len(chunks) != chunk_count:
        raise ValueError("chunk manifest count does not match chunk list")
    expected_count = max(1, (size + chunk_size - 1) // chunk_size)
    if chunk_count != expected_count:
        raise ValueError("chunk manifest count does not match declared size")
    if any(not isinstance(item, str) or re.fullmatch(r"[0-9a-f]{64}", item) is None for item in chunks):
        raise ValueError("chunk manifest contains an invalid chunk digest")
    return size, chunk_size, tuple(chunks)


class CASStore:
    """Content-addressable store rooted at `root/cas`."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.cas_dir = self.root / "cas"
        self.cas_dir.mkdir(parents=True, exist_ok=True)
        self.manifests_dir = self.root / "manifests"
        self.manifests_dir.mkdir(parents=True, exist_ok=True)
        self.roots_path = self.root / "roots.json"
        self._roots_lock = RLock()
        self.leases_dir = self.root / "leases"
        self.leases_dir.mkdir(parents=True, exist_ok=True)
        self._gc_lock_path = self.root / "gc.lock"

    @contextmanager
    def _coordination_lock(self, *, exclusive: bool = False):
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(self._gc_lock_path, flags, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    @contextmanager
    def write_transaction(self):
        """Prevent GC from interleaving with a multi-blob publication."""
        with self._coordination_lock():
            yield

    def acquire_root_lease(self, digest: str) -> "CASRootLease":
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("root digest must be a lowercase SHA-256 hex string")
        with self._coordination_lock():
            if not self.has_blob(digest):
                raise ValueError("cannot lease a missing CAS root")
            path = self.leases_dir / (digest + ".lock")
            flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(path, flags, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_SH)
            except BaseException:
                os.close(fd)
                raise
        return CASRootLease(digest, fd)

    @staticmethod
    def _fsync_directory(path: Path) -> None:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    @staticmethod
    def _write_temp_file(directory: Path, prefix: str, payload: bytes) -> Path:
        fd, name = tempfile.mkstemp(prefix=prefix, suffix=".tmp", dir=directory)
        path = Path(name)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return path

    def _blob_path(self, digest: str) -> Path:
        # sharded: cas/ab/cdef... 
        return self.cas_dir / digest[:2] / digest[2:]

    def _put_blob_locked(self, data: bytes) -> str:
        d = sha256(data)
        p = self._blob_path(d)
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._write_temp_file(p.parent, f".{d}.", data)
            try:
                os.replace(tmp, p)
                self._fsync_directory(p.parent)
            finally:
                tmp.unlink(missing_ok=True)
        return d

    def put_blob(self, data: bytes) -> str:
        """Store a blob, return its digest. Deduplicates."""
        with self._coordination_lock():
            return self._put_blob_locked(data)

    def put_pinned_blob(self, data: bytes) -> str:
        """Publish a blob and pin it atomically with respect to garbage collection."""
        with self._coordination_lock(exclusive=True), self._roots_lock:
            digest = self._put_blob_locked(data)
            roots = self.list_roots()
            roots.add(digest)
            self._write_roots(roots)
            return digest

    def get_blob(self, digest: str) -> bytes | None:
        p = self._blob_path(digest)
        if not p.exists():
            return None
        return p.read_bytes()

    def get_blob_bounded(self, digest: str, max_bytes: int) -> bytes | None:
        """Read one raw CAS blob with a hard in-memory byte ceiling.

        This intentionally addresses raw blobs only; chunk-manifest streaming
        requires a separate bounded reader and is not silently reassembled here.
        """
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("blob digest must be a lowercase SHA-256 hex string")
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 0:
            raise ValueError("max_bytes must be a non-negative integer")
        path = self._blob_path(digest)
        flags = (os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
                 | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        try:
            fd = os.open(path, flags)
        except FileNotFoundError:
            return None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("CAS blob is not a regular file")
            if info.st_size > max_bytes:
                raise ValueError("CAS blob exceeds bounded read limit")
            with os.fdopen(fd, "rb") as stream:
                fd = -1
                payload = stream.read(max_bytes + 1)
            if len(payload) > max_bytes:
                raise ValueError("CAS blob grew beyond bounded read limit")
            return payload
        finally:
            if fd >= 0:
                os.close(fd)

    @staticmethod
    def _read_regular_file_bounded(path: Path, max_bytes: int) -> bytes | None:
        flags = (os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
                 | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        try:
            fd = os.open(path, flags)
        except FileNotFoundError:
            return None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("CAS metadata is not a regular file")
            if info.st_size > max_bytes:
                raise ValueError("CAS metadata exceeds bounded read limit")
            with os.fdopen(fd, "rb") as stream:
                fd = -1
                payload = stream.read(max_bytes + 1)
            if len(payload) > max_bytes:
                raise ValueError("CAS metadata grew beyond bounded read limit")
            return payload
        finally:
            if fd >= 0:
                os.close(fd)

    def get_bounded(self, digest: str, max_bytes: int) -> bytes | None:
        """Read and verify raw or legacy chunked content under a hard byte cap.

        Manifest metadata is capped separately. Every chunk is read through the
        no-follow regular-file reader, checked against its own digest and exact
        expected length, then the reconstructed artifact is checked against
        the requested content digest.
        """
        if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise ValueError("artifact digest must be a lowercase SHA-256 hex string")
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 0:
            raise ValueError("max_bytes must be a non-negative integer")
        manifest_path = self.manifests_dir / (digest + ".json")
        manifest_raw = self._read_regular_file_bounded(manifest_path, MAX_MANIFEST_BYTES)
        if manifest_raw is None:
            raw = self.get_blob_bounded(digest, max_bytes)
            if raw is not None and sha256(raw) != digest:
                raise ValueError("CAS raw blob hash mismatch")
            return raw
        try:
            manifest = json.loads(manifest_raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("CAS chunk manifest is not valid JSON") from exc
        size, chunk_size, chunks = validate_chunk_manifest_v0(manifest, digest, max_bytes)
        out = bytearray()
        for index, chunk_digest in enumerate(chunks):
            expected_size = (
                chunk_size if index < len(chunks) - 1
                else size - chunk_size * (len(chunks) - 1)
            )
            chunk = self.get_blob_bounded(chunk_digest, expected_size)
            if chunk is None:
                raise ValueError("CAS chunk is missing")
            if len(chunk) != expected_size:
                raise ValueError("CAS chunk length does not match manifest")
            if sha256(chunk) != chunk_digest:
                raise ValueError("CAS chunk hash mismatch")
            out.extend(chunk)
        if len(out) != size:
            raise ValueError("reassembled CAS artifact size mismatch")
        if sha256(out) != digest:
            raise ValueError("reassembled CAS artifact hash mismatch")
        return bytes(out)

    def has_blob(self, digest: str) -> bool:
        return self._blob_path(digest).exists()

    def chunk(self, data: bytes, chunk_size: int = CHUNK_SIZE) -> list[bytes]:
        out = []
        for i in range(0, len(data), chunk_size):
            out.append(data[i:i + chunk_size])
        if not out:
            out.append(b"")
        return out

    def put(self, data: bytes, chunk_size: int = CHUNK_SIZE) -> dict[str, Any]:
        """Store data as chunks; return manifest dict."""
        with self.write_transaction():
            chunks = self.chunk(data, chunk_size)
            chunk_digests = []
            for c in chunks:
                chunk_digests.append(self.put_blob(c))
            manifest = {
                "digest": sha256(data),
                "size": len(data),
                "chunk_size": chunk_size,
                "chunks": chunk_digests,
                "chunk_count": len(chunk_digests),
            }
            # atomic manifest write
            mpath = self.manifests_dir / (manifest["digest"] + ".json")
            payload = json.dumps(manifest, indent=2).encode("utf-8")
            tmp = self._write_temp_file(self.manifests_dir, f".{manifest['digest']}.", payload)
            try:
                os.replace(tmp, mpath)
                self._fsync_directory(self.manifests_dir)
            finally:
                tmp.unlink(missing_ok=True)
            return manifest

    def get(self, digest: str) -> bytes | None:
        """Reassemble data from manifest by digest."""
        mpath = self.manifests_dir / (digest + ".json")
        if not mpath.exists():
            # maybe a raw blob
            b = self.get_blob(digest)
            return b
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        out = bytearray()
        for cd in manifest["chunks"]:
            b = self.get_blob(cd)
            if b is None:
                return None
            out += b
        return bytes(out)

    def has(self, digest: str) -> bool:
        if (self.manifests_dir / (digest + ".json")).exists():
            return True
        return self.has_blob(digest)

    def delete_manifest(self, digest: str) -> bool:
        mpath = self.manifests_dir / (digest + ".json")
        if mpath.exists():
            mpath.unlink()
            return True
        return False

    def pin_root(self, digest: str) -> None:
        """Persistently retain a CAS root until explicitly unpinned."""
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("root digest must be a lowercase SHA-256 hex string")
        with self._coordination_lock(exclusive=True), self._roots_lock:
            if not self.has_blob(digest):
                raise ValueError("cannot pin a missing CAS root")
            roots = self.list_roots()
            roots.add(digest)
            self._write_roots(roots)

    def unpin_root(self, digest: str) -> bool:
        """Remove one persistent root pin; does not immediately delete blobs."""
        with self._coordination_lock(exclusive=True), self._roots_lock:
            roots = self.list_roots()
            if digest not in roots:
                return False
            roots.remove(digest)
            self._write_roots(roots)
            return True

    def list_roots(self) -> set[str]:
        if not self.roots_path.exists():
            return set()
        try:
            data = json.loads(self.roots_path.read_text(encoding="utf-8"))
            if data.get("format") != "mainspace.cas-roots/1" or not isinstance(data.get("roots"), list):
                raise ValueError("invalid root registry")
            roots = data["roots"]
            if any(not isinstance(item, str) or not re.fullmatch(r"[0-9a-f]{64}", item) for item in roots):
                raise ValueError("invalid root digest")
            return set(roots)
        except (OSError, ValueError, AttributeError, json.JSONDecodeError) as exc:
            raise ValueError("CAS root registry is corrupt; refusing unsafe collection") from exc

    def _write_roots(self, roots: set[str]) -> None:
        payload = {"format": "mainspace.cas-roots/1", "roots": sorted(roots)}
        encoded = json.dumps(payload, sort_keys=True).encode("utf-8")
        tmp = self._write_temp_file(self.root, ".roots.", encoded)
        try:
            os.replace(tmp, self.roots_path)
            self._fsync_directory(self.root)
        finally:
            tmp.unlink(missing_ok=True)

    def gc(self) -> dict[str, Any]:
        with self._coordination_lock(exclusive=True):
            return self._gc_locked()

    def _active_lease_roots(self) -> set[str]:
        active: set[str] = set()
        for path in self.leases_dir.glob("*.lock"):
            digest = path.name[:-5]
            if not re.fullmatch(r"[0-9a-f]{64}", digest):
                continue
            flags = os.O_RDWR | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
            try:
                fd = os.open(path, flags)
            except FileNotFoundError:
                continue
            try:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    active.add(digest)
                else:
                    fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)
        return active

    def _gc_locked(self) -> dict[str, Any]:
        referenced: set[str] = set()
        for mpath in self.manifests_dir.glob("*.json"):
            try:
                m = json.loads(mpath.read_text(encoding="utf-8"))
                for cd in m.get("chunks", []):
                    referenced.add(cd)
                if "digest" in m:
                    referenced.add(m["digest"])
            except (json.JSONDecodeError, OSError):
                continue
        # Graph catalog roots recursively retain their shard metadata and every
        # artifact hash named by their node descriptors. Abort before sweeping
        # if any pinned graph metadata is corrupt or missing.
        roots = self.list_roots() | self._active_lease_roots()
        pending = [(digest, "root") for digest in roots]
        while pending:
            digest, expected_kind = pending.pop()
            if digest in referenced:
                continue
            raw = self.get_blob(digest)
            if raw is None or sha256(raw) != digest:
                raise ValueError(f"pinned CAS root missing or corrupt: {digest}")
            referenced.add(digest)
            try:
                value = json.loads(raw)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                if expected_kind == "graph-shard":
                    raise ValueError("pinned graph shard is not valid JSON") from exc
                continue  # pinned opaque payload
            if expected_kind == "graph-shard":
                if (not isinstance(value, dict) or not isinstance(value.get("nodes"), list)
                        or not isinstance(value.get("outgoing"), dict)):
                    raise ValueError("pinned graph shard is malformed")
                for node in value["nodes"]:
                    content_hash = node.get("content_hash") if isinstance(node, dict) else None
                    if not isinstance(content_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", content_hash):
                        raise ValueError("pinned graph shard contains invalid artifact hash")
                    referenced.add(content_hash)
            elif isinstance(value, dict) and value.get("format") == "mainspace.graph-catalog/1":
                shards = value.get("shards")
                if not isinstance(shards, dict) or any(
                    not isinstance(item, str) or not re.fullmatch(r"[0-9a-f]{64}", item)
                    for item in shards.values()
                ):
                    raise ValueError("pinned graph catalog has invalid shard index")
                pending.extend((item, "graph-shard") for item in shards.values())
            elif isinstance(value, dict) and value.get("format") in {
                "mainspace.application-registry/1", "mainspace.application-registry/2"
            }:
                applications = value.get("applications")
                if not isinstance(applications, dict):
                    raise ValueError("pinned application registry is malformed")
                for entry in applications.values():
                    if not isinstance(entry, dict):
                        raise ValueError("pinned application registry entry is malformed")
                    if value.get("format") == "mainspace.application-registry/1":
                        definitions = [entry]
                    else:
                        versions = entry.get("versions")
                        if not isinstance(versions, dict) or not versions:
                            raise ValueError("pinned application registry has invalid versions")
                        definitions = list(versions.values())
                    for definition in definitions:
                        if not isinstance(definition, dict):
                            raise ValueError("pinned application registry version is malformed")
                        catalog_hash = definition.get("catalog_hash")
                        if not isinstance(catalog_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", catalog_hash):
                            raise ValueError("pinned application registry has invalid catalog reference")
                        pending.append((catalog_hash, "root"))
        removed = 0
        freed = 0
        for blob in self.cas_dir.rglob("*"):
            if not blob.is_file():
                continue
            # reconstruct digest from path
            rel = blob.relative_to(self.cas_dir)
            digest = str(rel).replace(os.sep, "")
            if digest in referenced:
                continue
            try:
                freed += blob.stat().st_size
                blob.unlink()
                removed += 1
            except OSError:
                pass
        # remove empty shard dirs
        for d in sorted(self.cas_dir.rglob("*"), reverse=True):
            if d.is_dir() and not any(d.iterdir()):
                try:
                    d.rmdir()
                except OSError:
                    pass
        return {"removed_blobs": removed, "freed_bytes": freed}

    def stats(self) -> dict[str, Any]:
        blobs = list(self.cas_dir.rglob("*"))
        blob_count = sum(1 for b in blobs if b.is_file())
        total_bytes = sum(b.stat().st_size for b in blobs if b.is_file())
        manifest_count = len(list(self.manifests_dir.glob("*.json")))
        return {
            "blob_count": blob_count,
            "manifest_count": manifest_count,
            "total_bytes": total_bytes,
            "root": str(self.root),
        }


class CASRootLease:
    """Explicit process-lifetime lease; the kernel releases it on process exit."""
    def __init__(self, digest: str, fd: int) -> None:
        self.digest = digest
        self._fd: int | None = fd
        self._lock = RLock()

    @property
    def closed(self) -> bool:
        return self._fd is None

    def close(self) -> None:
        with self._lock:
            if self._fd is None:
                return
            fd, self._fd = self._fd, None
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    def __enter__(self) -> "CASRootLease":
        if self.closed:
            raise RuntimeError("CAS root lease is closed")
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


__all__ = ["CASStore", "CASRootLease", "sha256", "CHUNK_SIZE"]