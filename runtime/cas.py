"""Phase 2 儲存：CAS + chunk（軟體層）。

Content-Addressable Storage：以 SHA-256 為鍵儲存不可變 blob；
大 blob 切 chunk 去重；manifest 記錄組成。純軟體、無硬體依賴。
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

CHUNK_SIZE = 64 * 1024  # 64 KiB


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class CASStore:
    """Content-addressable store rooted at `root/cas`."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.cas_dir = self.root / "cas"
        self.cas_dir.mkdir(parents=True, exist_ok=True)
        self.manifests_dir = self.root / "manifests"
        self.manifests_dir.mkdir(parents=True, exist_ok=True)

    def _blob_path(self, digest: str) -> Path:
        # sharded: cas/ab/cdef... 
        return self.cas_dir / digest[:2] / digest[2:]

    def put_blob(self, data: bytes) -> str:
        """Store a blob, return its digest. Deduplicates."""
        d = sha256(data)
        p = self._blob_path(d)
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, p)
        return d

    def get_blob(self, digest: str) -> bytes | None:
        p = self._blob_path(digest)
        if not p.exists():
            return None
        return p.read_bytes()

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
        tmp = mpath.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, mpath)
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

    def gc(self) -> dict[str, Any]:
        """Garbage collect orphan blobs (not referenced by any manifest)."""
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


__all__ = ["CASStore", "sha256", "CHUNK_SIZE"]