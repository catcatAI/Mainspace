"""Phase 2 記憶體：兩段式配置、回收阶梯、OOM victim（軟體層）。

純軟體模擬：reserve/commit、overcommit、PSI 閾值、回收 1-8 級、OOM victim 選擇。
無 kernel 依賴。
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum

try:
    from runtime.zram import ZramPool, PagefileProjection
except Exception:  # pragma: no cover
    ZramPool = None  # type: ignore
    PagefileProjection = None  # type: ignore


# 記憶體池（卷七 §1）
class MemPool(str, Enum):
    ANON = "anon"
    FILE_CACHE = "file_cache"
    EXEC = "exec"
    SHARED = "shared"
    GPU = "gpu"
    KERNEL = "kernel"


MEM_POOL_NAMES = [p.value for p in MemPool]


# 回收級別
RECLAIM_CLEAN_FILE = 1
RECLAIM_WRITEBACK = 2
RECLAIM_GPU_DROP = 3
RECLAIM_ZRAM = 4
RECLAIM_SWAP = 5
RECLAIM_DEGRADE_BG = 6
RECLAIM_REJECT = 7
RECLAIM_OOM = 8

LEVEL_NAMES = {
    1: "drop_clean_file_cache",
    2: "writeback_dirty",
    3: "gpu_drop",
    4: "zram_compress",
    5: "swap_to_ssd",
    6: "degrade_background",
    7: "reject_alloc",
    8: "oom_kill",
}


@dataclass
class JobMem:
    job_id: str
    reserved: int = 0
    committed: int = 0
    rss: int = 0
    swap: int = 0
    zram: int = 0
    oom_score_adj: int = 0
    is_foreground: bool = False
    is_background: bool = False
    latency_critical: bool = False
    writing_data: bool = False
    last_input_ts: float = 0.0
    growth_rate: float = 0.0  # bytes/sec over last 60s
    frozen: bool = False
    # memory pool accounting (vol 7 §1)
    pool_bytes: dict[str, int] = field(default_factory=lambda: {p.value: 0 for p in MemPool})
    # tail latency protection (vol 7 §5): mlock quota
    mlock_quota_bytes: int = 0
    mlocked_bytes: int = 0


class MemorySubsystem:
    def __init__(self, *, ram_bytes: int, overcommit_factor: float = 1.5,
                 swap_enabled: bool = True, zram_enabled: bool = True) -> None:
        self.ram_bytes = int(ram_bytes)
        self.overcommit_factor = overcommit_factor
        self.swap_enabled = swap_enabled
        self.zram_enabled = zram_enabled
        self.pool_overcommit_limit = int(ram_bytes * overcommit_factor)
        self.jobs: dict[str, JobMem] = {}
        # unified replacement pool (zram)
        self.zram_pool = None
        if zram_enabled and ZramPool is not None:
            self.zram_pool = ZramPool(max_bytes=max(ram_bytes // 2, 1024 * 1024))
        self.pagefile: Any = None
        if PagefileProjection is not None:
            self.pagefile = PagefileProjection()
        self._global_reserved: int = 0
        self._global_committed: int = 0
        self._reclaim_history: list[dict[str, Any]] = []
        self._oom_history: list[dict[str, Any]] = []
        self._psi_some_10: float = 0.0
        self._psi_full_10: float = 0.0
        self._psi_full_60: float = 0.0
        self._oom_count_per_job: dict[str, int] = {}

    # ---- allocation ----
    def reserve(self, job_id: str, bytes_: int, *, now: float | None = None) -> dict[str, Any]:
        now = now if now is not None else time.time()
        if job_id not in self.jobs:
            self.jobs[job_id] = JobMem(job_id=job_id, last_input_ts=now)
        job = self.jobs[job_id]
        new_global = self._global_reserved + bytes_
        if new_global > self.pool_overcommit_limit:
            return {"ok": False, "reason": "overcommit_exceeded",
                    "reserved": job.reserved, "global_reserved": self._global_reserved}
        job.reserved += bytes_
        self._global_reserved += bytes_
        return {"ok": True, "job_id": job_id, "reserved": job.reserved,
                "global_reserved": self._global_reserved}

    def commit(self, job_id: str, bytes_: int) -> dict[str, Any]:
        job = self.jobs.get(job_id)
        if job is None:
            return {"ok": False, "reason": "unknown job"}
        if bytes_ > (job.reserved - job.committed):
            return {"ok": False, "reason": "exceeds_reserved"}
        job.committed += bytes_
        job.rss += bytes_
        self._global_committed += bytes_
        return {"ok": True, "job_id": job_id, "committed": job.committed,
                "rss": job.rss}

    def release(self, job_id: str, bytes_: int) -> dict[str, Any]:
        job = self.jobs.get(job_id)
        if job is None:
            return {"ok": False, "reason": "unknown job"}
        b = min(bytes_, job.reserved)
        job.reserved = max(0, job.reserved - b)
        job.committed = max(0, job.committed - b)
        job.rss = max(0, job.rss - b)
        self._global_reserved = max(0, self._global_reserved - b)
        self._global_committed = max(0, self._global_committed - b)
        return {"ok": True, "job_id": job_id, "released": b}

    def free_job(self, job_id: str) -> dict[str, Any]:
        job = self.jobs.pop(job_id, None)
        if job is None:
            return {"ok": False, "reason": "unknown job"}
        self._global_reserved = max(0, self._global_reserved - job.reserved)
        self._global_committed = max(0, self._global_committed - job.committed)
        return {"ok": True, "job_id": job_id, "freed_reserved": job.reserved}

    # ---- unified replacement pool (zram) ----
    def evict_page(self, page_id: str, data: bytes) -> dict[str, Any]:
        """Evict a guest page into the zram replacement pool (compress)."""
        if not self.zram_enabled or self.zram_pool is None:
            return {"ok": False, "reason": "zram_disabled"}
        # update job zram accounting if page_id encodes job
        res = self.zram_pool.compress(page_id, data)
        if res.get("ok"):
            # track in job if job_id prefix
            job_id = page_id.split(":", 1)[0] if ":" in page_id else None
            if job_id and job_id in self.jobs:
                self.jobs[job_id].zram += len(data)
                self.jobs[job_id].rss = max(0, self.jobs[job_id].rss - len(data))
                self.jobs[job_id].swap += res.get("compressed_size", 0)
        return res

    def fault_back(self, page_id: str) -> dict[str, Any]:
        """Fault a page back from the zram replacement pool (decompress)."""
        if not self.zram_enabled or self.zram_pool is None:
            return {"ok": False, "reason": "zram_disabled"}
        res = self.zram_pool.decompress(page_id)
        if res.get("ok"):
            job_id = page_id.split(":", 1)[0] if ":" in page_id else None
            if job_id and job_id in self.jobs:
                sz = res.get("size", 0)
                self.jobs[job_id].zram = max(0, self.jobs[job_id].zram - sz)
                self.jobs[job_id].rss += sz
                self.jobs[job_id].swap = max(0, self.jobs[job_id].swap - sz)
        return res

    def evict_from_zram(self, page_id: str) -> bool:
        """Remove a page from the zram pool (e.g. freed)."""
        if self.zram_pool is None:
            return False
        return self.zram_pool.evict(page_id)

    def zram_contains(self, page_id: str) -> bool:
        if self.zram_pool is None:
            return False
        return self.zram_pool.contains(page_id)

    def project_pagefile(self, claimed: int, pool_limit: int | None = None) -> dict[str, Any]:
        """Project guest pagefile into unified replacement pool."""
        if self.pagefile is None:
            return {"ok": False, "reason": "no_pagefile"}
        limit = pool_limit if pool_limit is not None else (self.zram_pool.max_bytes if self.zram_pool else self.ram_bytes // 2)
        self.pagefile.project(claimed, limit)
        return {"ok": True, **self.pagefile.to_dict()}

    def zram_stats(self) -> dict[str, Any]:
        if self.zram_pool is None:
            return {"enabled": False}
        return {"enabled": True, **self.zram_pool.stats()}

    # ---- memory pools (vol 7 §1) ----
    def pool_usage(self) -> dict[str, int]:
        """Aggregate per-pool usage across all jobs."""
        totals = {p.value: 0 for p in MemPool}
        for j in self.jobs.values():
            for k, v in j.pool_bytes.items():
                totals[k] = totals.get(k, 0) + v
        return totals

    def charge_pool(self, job_id: str, pool: str, bytes_: int) -> dict[str, Any]:
        """Charge bytes to a memory pool for a job."""
        job = self.jobs.get(job_id)
        if job is None:
            return {"ok": False, "reason": "unknown job"}
        if pool not in MEM_POOL_NAMES:
            return {"ok": False, "reason": "unknown pool"}
        if bytes_ < 0:
            return {"ok": False, "reason": "negative bytes"}
        job.pool_bytes[pool] = job.pool_bytes.get(pool, 0) + bytes_
        return {"ok": True, "job_id": job_id, "pool": pool,
                "pool_bytes": job.pool_bytes[pool]}

    def discharge_pool(self, job_id: str, pool: str, bytes_: int) -> dict[str, Any]:
        job = self.jobs.get(job_id)
        if job is None:
            return {"ok": False, "reason": "unknown job"}
        if pool not in MEM_POOL_NAMES:
            return {"ok": False, "reason": "unknown pool"}
        if bytes_ < 0:
            return {"ok": False, "reason": "negative bytes"}
        job.pool_bytes[pool] = max(0, job.pool_bytes.get(pool, 0) - bytes_)
        return {"ok": True, "job_id": job_id, "pool": pool,
                "pool_bytes": job.pool_bytes[pool]}

    # ---- tail latency protection (vol 7 §5) ----
    def set_mlock_quota(self, job_id: str, quota_bytes: int) -> dict[str, Any]:
        job = self.jobs.get(job_id)
        if job is None:
            return {"ok": False, "reason": "unknown job"}
        job.mlock_quota_bytes = max(0, int(quota_bytes))
        return {"ok": True, "job_id": job_id, "quota": job.mlock_quota_bytes}

    def mlock(self, job_id: str, bytes_: int) -> dict[str, Any]:
        """Pin pages in memory for latency-critical job (needs PO_MAP approval)."""
        job = self.jobs.get(job_id)
        if job is None:
            return {"ok": False, "reason": "unknown job"}
        if not job.latency_critical:
            return {"ok": False, "reason": "not latency critical"}
        if job.mlocked_bytes + bytes_ > job.mlock_quota_bytes:
            return {"ok": False, "reason": "mlock quota exceeded"}
        job.mlocked_bytes += bytes_
        return {"ok": True, "job_id": job_id, "mlocked_bytes": job.mlocked_bytes,
                "quota": job.mlock_quota_bytes}

    def munlock(self, job_id: str, bytes_: int) -> dict[str, Any]:
        job = self.jobs.get(job_id)
        if job is None:
            return {"ok": False, "reason": "unknown job"}
        job.mlocked_bytes = max(0, job.mlocked_bytes - bytes_)
        return {"ok": True, "job_id": job_id, "mlocked_bytes": job.mlocked_bytes}

    def reclaim_priority(self, job_id: str) -> int:
        """Reclaim priority: higher = reclaim first. LATENCY_CRITICAL last."""
        job = self.jobs.get(job_id)
        if job is None:
            return 0
        if job.latency_critical:
            return 0  # lowest priority (reclaim last)
        if job.is_background:
            return 2  # highest priority (reclaim first)
        return 1

    def reclaimable_jobs(self) -> list[str]:
        """Jobs sorted by reclaim priority (highest first)."""
        return sorted(self.jobs.keys(), key=lambda jid: self.reclaim_priority(jid), reverse=True)

    # ---- psi ----
    def set_psi(self, *, some_10: float = 0.0, full_10: float = 0.0,
                full_60: float = 0.0) -> None:
        self._psi_some_10 = some_10
        self._psi_full_10 = full_10
        self._psi_full_60 = full_60

    def psi(self) -> dict[str, float]:
        return {"some_10": self._psi_some_10, "full_10": self._psi_full_10,
                "full_60": self._psi_full_60}

    # ---- reclaim ----
    def _select_zram_pages(self, max_bytes: int | None = None) -> list[tuple[str, bytes]]:
        """Select cold anon pages from jobs by reclaim priority for zram compression.

        Returns a list of (page_id, data) tuples ready for evict_page().
        Jobs are visited in reclaim-priority order (highest first); each job
        contributes up to 25 % of its RSS, capped by max_bytes (default 25 %
        of total RAM).  Already-compressed pages are skipped.
        """
        if max_bytes is None:
            max_bytes = max(self.ram_bytes // 4, 4096)
        pages: list[tuple[str, bytes]] = []
        remaining = max_bytes
        page_size = 4096
        for job_id in self.reclaimable_jobs():
            job = self.jobs.get(job_id)
            if job is None or job.rss <= 0:
                continue
            # compress up to 25 % of this job's RSS
            budget = min(job.rss // 4, remaining)
            if budget <= 0:
                continue
            num_pages = max(1, budget // page_size)
            for i in range(num_pages):
                pid = f"{job_id}:zram_auto_{i}"
                if self.zram_pool is not None and self.zram_pool.contains(pid):
                    continue
                data = bytes(page_size)  # cold page (zeros = highly compressible)
                pages.append((pid, data))
                remaining -= page_size
                if remaining < page_size:
                    break
            if remaining < page_size:
                break
        return pages

    def reclaim_level(self, target_level: int, *, now: float | None = None,
                     pages: list[tuple[str, bytes]] | None = None,
                     auto_select: bool = True) -> dict[str, Any]:
        now = now if now is not None else time.time()
        if target_level < 1 or target_level > 8:
            return {"ok": False, "reason": "invalid level"}
        levels_done = []
        zram_compressed = 0
        selected_pages: list[tuple[str, bytes]] = []
        for lvl in range(1, target_level + 1):
            if lvl == RECLAIM_ZRAM and not self.zram_enabled:
                continue
            if lvl == RECLAIM_SWAP and not self.swap_enabled:
                continue
            levels_done.append(lvl)
            self._reclaim_history.append({
                "level": lvl, "name": LEVEL_NAMES[lvl], "ts": now,
            })
            # Level 4: compress anon pages via zram pool
            if lvl == RECLAIM_ZRAM and self.zram_pool is not None:
                if pages is not None:
                    selected_pages = list(pages)
                elif auto_select:
                    selected_pages = self._select_zram_pages()
                for pid, data in selected_pages:
                    self.evict_page(pid, data)
                zram_compressed = len(selected_pages)
        result = {"ok": True, "levels": levels_done,
                  "names": [LEVEL_NAMES[l] for l in levels_done]}
        if RECLAIM_ZRAM in levels_done:
            result["zram_compression_count"] = zram_compressed
        return result

    def auto_reclaim(self, *, now: float | None = None) -> dict[str, Any]:
        now = now if now is not None else time.time()
        triggered = []
        if self._psi_some_10 > 10.0:
            triggered.append((2, "psi_some_10>10"))
            self.reclaim_level(3, now=now)
        if self._psi_full_10 > 5.0:
            triggered.append((4, "psi_full_10>5"))
            self.reclaim_level(4, now=now)
        if self._psi_full_60 > 10.0:
            triggered.append((6, "psi_full_60>10"))
            self.reclaim_level(6, now=now)
        return {"triggered": triggered, "levels_run": [t[0] for t in triggered]}

    # ---- oom ----
    def oom_candidate(self, *, now: float | None = None) -> dict[str, Any]:
        now = now if now is not None else time.time()
        # check preconditions
        if not (self._psi_some_10 > 60.0 and self._psi_full_10 > 0):
            return {"ok": False, "reason": "psi_not_critical"}
        # find victim
        candidates = list(self.jobs.values())
        # LATENCY_CRITICAL jobs are last resort (tail latency protection, vol 7 §5)
        non_lc = [j for j in candidates if not j.latency_critical]
        if non_lc:
            candidates = non_lc
        # rule 1: highest oom_score_adj
        adj_sorted = sorted(candidates, key=lambda j: j.oom_score_adj, reverse=True)
        if adj_sorted and adj_sorted[0].oom_score_adj > 0:
            victim = adj_sorted[0]
            reason = "highest_oom_score_adj"
        else:
            # rule 2: background jobs
            bg = [j for j in candidates if j.is_background and not j.is_foreground]
            if bg:
                # rule 3: highest growth rate
                victim = max(bg, key=lambda j: j.growth_rate)
                reason = "background_highest_growth"
            else:
                # rule 4: largest among same kind; fallback largest rss
                if not candidates:
                    return {"ok": False, "reason": "no_candidates"}
                victim = max(candidates, key=lambda j: j.rss)
                reason = "largest_rss"
        # rule: don't kill foreground writing data -> freeze
        if victim.is_foreground and victim.writing_data:
            return {"ok": True, "action": "freeze", "job_id": victim.job_id,
                    "reason": "foreground_writing_data", "freed_bytes": 0}
        # kill
        freed = victim.rss
        self._oom_history.append({
            "job_id": victim.job_id, "reason": reason, "freed_bytes": freed,
            "ts": now,
        })
        self._oom_count_per_job[victim.job_id] = self._oom_count_per_job.get(victim.job_id, 0) + 1
        self.free_job(victim.job_id)
        repeat = self._oom_count_per_job.get(victim.job_id, 0) >= 2
        return {"ok": True, "action": "kill", "job_id": victim.job_id,
                "reason": reason, "freed_bytes": freed, "repeat_within_10min": repeat}

    def job_mem(self, job_id: str) -> dict[str, Any] | None:
        j = self.jobs.get(job_id)
        if j is None:
            return None
        return {
            "job_id": j.job_id, "reserved": j.reserved, "committed": j.committed,
            "rss": j.rss, "swap": j.swap, "zram": j.zram,
            "oom_score_adj": j.oom_score_adj, "frozen": j.frozen,
            "latency_critical": j.latency_critical,
            "pool_bytes": dict(j.pool_bytes),
            "mlock_quota_bytes": j.mlock_quota_bytes,
            "mlocked_bytes": j.mlocked_bytes,
        }

    def stats(self) -> dict[str, Any]:
        return {
            "ram_bytes": self.ram_bytes,
            "global_reserved": self._global_reserved,
            "global_committed": self._global_committed,
            "overcommit_limit": self.pool_overcommit_limit,
            "overcommit_used_pct": round(100 * self._global_reserved / self.pool_overcommit_limit, 2) if self.pool_overcommit_limit else 0,
            "job_count": len(self.jobs),
            "swap_enabled": self.swap_enabled,
            "zram_enabled": self.zram_enabled,
            "zram_pool": self.zram_stats(),
            "memory_pools": self.pool_usage(),
            "reclaim_events": len(self._reclaim_history),
            "oom_events": len(self._oom_history),
        }

    def oom_history(self) -> list[dict[str, Any]]:
        return list(self._oom_history)


def smoke_memory() -> dict[str, Any]:
    m = MemorySubsystem(ram_bytes=1024 * 1024 * 1024, overcommit_factor=1.5)
    r1 = m.reserve("job1", 100 * 1024 * 1024)
    c1 = m.commit("job1", 40 * 1024 * 1024)
    r2 = m.reserve("job2", 2 * 1024 * 1024 * 1024 * 1024)  # overcommit
    m.set_psi(some_10=70.0, full_10=10.0, full_60=15.0)
    rec = m.auto_reclaim()
    # oom victim
    j2 = JobMem(job_id="victim", rss=500 * 1024 * 1024, is_background=True, growth_rate=1000.0)
    m.jobs["victim"] = j2
    m._global_reserved += j2.reserved
    oom = m.oom_candidate()
    return {
        "ok": r1["ok"] and c1["ok"] and (not r2["ok"]),
        "reserve": r1, "commit": c1, "overcommit_rejected": not r2["ok"],
        "reclaim": rec, "oom": oom, "stats": m.stats(),
    }


__all__ = ["MemorySubsystem", "JobMem", "smoke_memory", "RECLAIM_CLEAN_FILE",
           "RECLAIM_WRITEBACK", "RECLAIM_GPU_DROP", "RECLAIM_ZRAM",
           "RECLAIM_SWAP", "RECLAIM_DEGRADE_BG", "RECLAIM_REJECT", "RECLAIM_OOM"]