# Mainspace Storage Fabric SF0 — Existing Storage Audit

**Date:** 2026-12-05  
**Status:** RESEARCH COMPLETE (static source review only)  
**Scope:** `runtime/cas.py`, `runtime/graph_store.py`, `runtime/dmcache.py`, `runtime/migration.py`, `runtime/snapshot.py`, `runtime/gc.py`, `runtime/resmgr.py`, `runtime/services/fs_backend.py`, and `design/05-storage.md`.

## 1. Executive finding

The repository contains useful storage primitives and software models, but no integrated multi-device Storage Fabric. Existing code must not be described as physical SSD tiering, device health management, automatic placement across disks, redundant storage or physical migration.

## 2. Component findings

### CAS — `runtime/cas.py`

Observed:
- SHA-256 raw blobs under one configured `root/cas` directory, sharded by digest prefix.
- Chunked manifests, atomic temp-file publication, file and directory `fsync`, root pins, `flock` coordination, shared root leases and GC coordination.
- `get_blob_bounded()` uses no-follow/nonblocking open, regular-file and size checks, bounded read.
- CAS write transaction coordinates GC against multi-blob publication.

Gaps for Storage Fabric:
- One filesystem root; no backend/device/pool abstraction or extent map across physical devices.
- No per-device capacity reservation or placement metadata.
- `get_blob()` is unbounded; chunked `get()` reassembles payload rather than providing a cross-device streaming reader.
- CAS content integrity does not provide replica repair or independent failure domains.
- GC scans manifests and CAS directory in this root; it is not a distributed multi-pool collector.

### Graph catalog — `runtime/graph_store.py`

Observed:
- CAS-backed graph root/shards, lazy metadata loading, deferred dependency resolution and root lease.

Gaps:
- It resolves application graph metadata, not physical data placement.
- A graph node content hash is not a device location, replica map or extent allocation.

### Software dm-cache — `runtime/dmcache.py`

Observed:
- Tracks per-key size, hits, access time, fast/capacity tier, promotion/demotion and a JSON manifest.

Gaps / correctness concerns:
- It does not move bytes between storage backends; tier membership is metadata only.
- No device descriptors, actual I/O telemetry, capacity reservation, concurrency contract, durability or replica model.
- Promotion is based on a hit threshold; no hysteresis/cooldown or cost-benefit estimate.
- `touch()` updates `last_access` before its inline idle-demotion check, making that check ineffective; actual demotion is delegated to `demote_idle()`.
- New entries add to capacity accounting and promotion subtracts from it; capacity-tier capacity is not enforced on insertion.
- Manifest persistence uses a fixed `.tmp` suffix and does not fsync the containing directory after replace; it is weaker than the CAS publication protocol.
- The implementation should remain a cache-policy prototype, not be promoted into a device manager.

### Migration — `runtime/migration.py`

Observed:
- In-memory `MigrationJob` stores the entire source `data: bytes`, builds a destination `bytearray`, copies in bounded per-tick chunks, verifies SHA-256, supports pause/cancel/failure injection and delayed recyclable marking.

Gaps:
- It is a software simulation; no physical backend I/O.
- No destination reservation, device/pool identity, object generation, object lease, snapshot/COW integration or durable metadata-root switch.
- Commit callback is an injected callback; no demonstrated atomic CAS root publication contract.
- Existing `ResMgr.schedule_migration()` rejects custom copier callbacks pending a safer protocol (B2.11).
- Must not be wired directly to live host paths or block devices.

### Snapshot — `runtime/snapshot.py`

Observed:
- In-memory snapshot records reference manifest IDs and estimate potential COW cost; restore returns manifest references; retention pruning is modeled.

Gaps / risks:
- Not physically integrated with CAS roots, device pools, replica maps or active runtime leases.
- Capacity callbacks `add_used_fn` / `remove_used_fn` exceptions are swallowed; accounting may silently diverge. Storage Fabric integration must use explicit reservation/commit results and fail closed rather than relying on these callbacks as-is.
- Snapshot cost is an estimate; it does not track actual per-pool COW divergence.

### GC — `runtime/gc.py`

Observed:
- In-memory mark/sweep model with roots, candidates and delayed collection; capacity accounting callbacks.
- CASStore has a separate filesystem-backed GC with root pins/leases and graph/application-registry traversal.

Gaps / risks:
- `GCManager` is not a multi-device extent collector and does not share the CASStore reachability implementation.
- Candidate/accounting transitions are in-memory; no durable crash-recovery protocol.
- It has no replica, migration, snapshot-generation or per-device lease model.
- The two GC implementations must not be conflated; integration needs one explicit authoritative reachability model.

### ResMgr — `runtime/resmgr.py`

Observed:
- Existing capacity accounting and migration scheduling façade; broad instance RLock.
- User callbacks were moved outside the global lock for update verification; custom migration copier is rejected at the facade boundary pending a two-phase protocol.

Gaps:
- Existing capacity ledger is not yet a per-device/per-pool extent reservation service.
- Do not hold ResMgr's global lock across blocking backend I/O.
- Direct public child-manager attributes can bypass façade serialization (already recorded in G0 audit).

### FS-C1 — `runtime/services/fs_backend.py`

Observed:
- `RootCapability`, `FileDescription`, `DirectoryDescription`, `MockFsBackend` over in-memory Python structures.
- Independent file offsets, rights, append, seek, fstat, bounded reads/writes and close lifecycle.

Gaps:
- Not connected to FsService and not a persistent object store.
- No Linux openat2 or device backend; no host filesystem access by the mock.

## 3. Legacy design reconciliation

`design/05-storage.md` has sound goals around CAS, COW, integrity, migration and user-facing logical capacity, but some proposals are not accepted as default policy without revision:
- automatically adding all internal persistent devices to a default pool;
- automatically mirroring solely because two same-class devices exist;
- RAID5/6 assumptions for bulk data;
- assuming all metadata/journal must always live on FAST;
- treating tier as a simple device speed class.

These need explicit ownership, controller/enclosure/power failure-domain evidence, workload measurements, recovery semantics and separate destructive approval. The Storage Fabric architecture is the updated policy baseline for future work; it does not erase the historical design file.

## 4. Reference machine facts and unknowns

From user-supplied inventory only:
- SPCC SATA SSD: EFI and ext4 root partitions are present; treat these as system-owned/pinned.
- Crucial CT1000P3PSSD8 NVMe: GPT is reported, but the supplied excerpt does not establish partition/mount ownership or free extents. Treat as observed/unclaimed only in a future inventory model; do not assume blank.
- Swapfile path is shown under `/media/cxuo/<UUID>/`; its underlying device is not established by the excerpt.
- Intel VMD controller is present; device failure-domain topology requires evidence.
- Link speeds are not workload benchmarks.

No device probing was performed for this audit.

## 5. Recommended integration sequence

1. Define versioned Storage Fabric contracts and telemetry provenance (`UNKNOWN` supported).
2. Build pure-memory deterministic placement planner; hard constraints before performance ranking.
3. Build per-pool capacity reservation ledger including staging, COW, snapshots and replicas.
4. Build pure-memory transactional migration simulator with generation pins, lease drain and rollback injection.
5. Specify adapters to CAS/Graph/Registry/ResMgr; do not conflate graph metadata with physical placement.
6. Only after static contracts and tests pass, consider a read-only inventory provider under a separate safety review.

## 6. Validation and safety

- Static source inspection only.
- No test suite was run for this audit; no implementation changes made by SF0.
- No host filesystem probing, `/dev`, sysfs, ioctl, SMART, mount, partition, benchmark, block write or firmware action.
- No tests/l5, VM/Guest or hardware integration.
