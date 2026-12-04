"""Phase 2 記憶體：zram 壓縮池（軟體層）。

軟體層 zram 模擬：壓縮/解壓縮匿名頁、追蹤壓縮比、CPU 成本估算。
無 kernel zram 依賴。
"""

from __future__ import annotations

import zlib
import time
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class ZramStats:
    total_pages: int = 0
    compressed_bytes: int = 0
    original_bytes: int = 0
    compression_count: int = 0
    decompression_count: int = 0
    failed_compressions: int = 0

    @property
    def ratio(self) -> float:
        if self.original_bytes == 0:
            return 1.0
        return self.compressed_bytes / self.original_bytes

    @property
    def savings_bytes(self) -> int:
        return self.original_bytes - self.compressed_bytes


class ZramPool:
    """軟體層 zram 壓縮池。"""

    def __init__(self, *, max_bytes: int = 2 * 1024 * 1024 * 1024,
                 min_compress_ratio: float = 0.5,
                 level: int = 6) -> None:
        self.max_bytes = max_bytes
        self.min_compress_ratio = min_compress_ratio
        self.level = level
        self._store: dict[str, bytes] = {}  # page_id -> compressed data
        self._original_sizes: dict[str, int] = {}
        self._used_bytes: int = 0
        self._stats = ZramStats()
        self._cpu_cost_per_byte: float = 3.0  # cycles/byte estimate

    def compress(self, page_id: str, data: bytes) -> dict[str, Any]:
        """壓縮一頁；若壓縮比不足則拒絕。"""
        original_size = len(data)
        try:
            compressed = zlib.compress(data, self.level)
        except Exception:  # noqa: BLE001
            self._stats.failed_compressions += 1
            return {"ok": False, "reason": "compression_error"}
        ratio = len(compressed) / original_size if original_size > 0 else 1.0
        if ratio > (1.0 - self.min_compress_ratio) and original_size > 0:
            # compression not beneficial enough
            self._stats.failed_compressions += 1
            return {"ok": False, "reason": "insufficient_ratio",
                    "ratio": round(ratio, 4)}
        if self._used_bytes + len(compressed) > self.max_bytes:
            return {"ok": False, "reason": "pool_full"}
        # store
        if page_id in self._store:
            self._used_bytes -= len(self._store[page_id])
        self._store[page_id] = compressed
        self._original_sizes[page_id] = original_size
        self._used_bytes += len(compressed)
        self._stats.total_pages += 1
        self._stats.compressed_bytes = self._used_bytes
        self._stats.original_bytes += original_size
        self._stats.compression_count += 1
        cpu_cost = int(original_size * self._cpu_cost_per_byte)
        return {"ok": True, "page_id": page_id,
                "original_size": original_size,
                "compressed_size": len(compressed),
                "ratio": round(ratio, 4),
                "cpu_cost_cycles": cpu_cost}

    def decompress(self, page_id: str) -> dict[str, Any]:
        """解壓縮一頁。"""
        compressed = self._store.get(page_id)
        if compressed is None:
            return {"ok": False, "reason": "unknown_page"}
        try:
            data = zlib.decompress(compressed)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "reason": f"decompress_error: {e}"}
        self._stats.decompression_count += 1
        return {"ok": True, "page_id": page_id, "data": data,
                "size": len(data)}

    def evict(self, page_id: str) -> bool:
        if page_id not in self._store:
            return False
        self._used_bytes -= len(self._store[page_id])
        del self._store[page_id]
        self._original_sizes.pop(page_id, None)
        self._stats.total_pages = max(0, self._stats.total_pages - 1)
        self._stats.compressed_bytes = self._used_bytes
        return True

    def contains(self, page_id: str) -> bool:
        return page_id in self._store

    def used_bytes(self) -> int:
        return self._used_bytes

    def free_bytes(self) -> int:
        return self.max_bytes - self._used_bytes

    def stats(self) -> dict[str, Any]:
        return {
            "total_pages": self._stats.total_pages,
            "used_bytes": self._used_bytes,
            "max_bytes": self.max_bytes,
            "free_bytes": self.free_bytes(),
            "original_bytes": self._stats.original_bytes,
            "compressed_bytes": self._stats.compressed_bytes,
            "compression_ratio": round(self._stats.ratio, 4),
            "savings_bytes": self._stats.savings_bytes,
            "compression_count": self._stats.compression_count,
            "decompression_count": self._stats.decompression_count,
            "failed_compressions": self._stats.failed_compressions,
        }

    def reset(self) -> None:
        self._store.clear()
        self._original_sizes.clear()
        self._used_bytes = 0
        self._stats = ZramStats()


@dataclass
class PagefileProjection:
    """客體 pagefile 投影（軟體層）。"""
    guest_claimed_size: int = 0
    pool_limit: int = 0
    truncated: bool = False
    actual_available: int = 0

    def project(self, claimed: int, pool_limit: int) -> "PagefileProjection":
        self.guest_claimed_size = claimed
        self.pool_limit = pool_limit
        if claimed > pool_limit:
            self.truncated = True
            self.actual_available = pool_limit
        else:
            self.truncated = False
            self.actual_available = claimed
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "guest_claimed_size": self.guest_claimed_size,
            "pool_limit": self.pool_limit,
            "truncated": self.truncated,
            "actual_available": self.actual_available,
        }


def smoke_zram() -> dict[str, Any]:
    pool = ZramPool(max_bytes=1024 * 1024, min_compress_ratio=0.3)
    # compressible data
    data = b"hello world " * 1000
    r1 = pool.compress("page1", data)
    # decompress
    r2 = pool.decompress("page1")
    # incompressible data
    import os
    random_data = os.urandom(1000)
    r3 = pool.compress("page2", random_data)
    # pagefile projection
    pf = PagefileProjection().project(64 * 1024 * 1024 * 1024, 4 * 1024 * 1024 * 1024)
    return {
        "ok": r1["ok"] and r2["ok"] and r2["data"] == data,
        "compress": r1,
        "decompress_ok": r2["ok"],
        "incompressible_rejected": not r3["ok"],
        "pagefile": pf.to_dict(),
        "stats": pool.stats(),
    }


__all__ = ["ZramPool", "ZramStats", "PagefileProjection", "smoke_zram"]