# Mainspace Storage Fabric Implementation Plan


> **計畫治理：** 本文件是專項技術計畫；全專案排序、依賴裁決與唯一 NEXT 以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。本文件不得自行改變跨子系統執行順序。

**Status:** PLANNED  
**Architecture:** `docs/MAINSPACE_STORAGE_FABRIC_ARCHITECTURE.md`  
**Safety:** A-class daily-host boundary applies; initial work is pure in-memory only.


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-GOV-001；R-APP-001；R-AI-001（條件式：Memory persistence）**。
- **階段對應：** SF0–SF8：SF1–SF5 查 CAS/Graph/Registry；Memory persistence integration 才查 R-AI-001 owner/atomicity/retention 缺口；SF6/SF8 另受 R-HW-001 與核准限制。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## Goals

Build an OS-managed virtual storage namespace and explainable placement planner, reusing CAS/Graph/ResMgr concepts without prematurely integrating physical disks. Separate logical placement from physical migration and device claiming.

## Work packages

### SF0 — Existing storage implementation audit (RESEARCH — COMPLETE)
- Audit CAS, dmcache, migration, snapshot, GC, ResMgr capacity, graph catalog and FS-C1 boundaries.
- Record actual API, persistence assumptions, lock behavior, invariants and gaps.
- Explicitly reconcile `design/05-storage.md` legacy assumptions with this architecture; do not silently treat automatic RAID or universal pooling as accepted policy.
- Do not probe physical devices.
- Result: `research/MAINSPACE_STORAGE_FABRIC_SF0_AUDIT_2026-12-05.md`. Existing CAS/Graph/dmcache/Migration/Snapshot/GC/ResMgr/FS-C1 boundaries and gaps recorded.

### SF1 — Storage domain contracts (SPECIFIED)
- Define `StorageDeviceDescriptor`, `FailureDomain`, `StoragePoolDescriptor`, `StorageObjectTraits`, `PlacementPolicy`, `PlacementSnapshot`, `PlacementDecision` and schema versions.
- Represent telemetry as value + source + timestamp + confidence; `UNKNOWN` is first-class.
- Define pool states and immutable identity rules; no `/dev/sdX` identity.

### SF2 — Pure in-memory inventory and placement planner (IMPLEMENTED)
- Implement fake inventory/object providers with no OS reads.
- Hard-filter safety/durability/ownership constraints before ranking.
- Deterministic explainable decisions: KEEP/PLACE/PROMOTE/DEMOTE/REPLICATE/DEFER/REJECT.
- Add hysteresis, minimum residence, deterministic tie-breaking and stale-snapshot rejection.
- Unit tests only over Python data structures; no tmp_path or host filesystem dependency.

### SF3 — Capacity reservation and placement accounting (IMPLEMENTED)
- Per-pool/device capacity ledgers.
- Reserve destination + temporary copy + metadata + snapshot/COW + replica overhead before scheduling.
- Idempotent reservation lifecycle; commit actual bytes, release unused reservation; fail closed on stale capacity generation.
- Integrate conceptually with ResMgr but do not call real device APIs.

### SF4 — In-memory migration transaction simulator (IMPLEMENTED)
- State machine PLANNED/RESERVED/COPYING/VERIFYING/SWITCH_PENDING/COMMITTED/RETIRE_PENDING/COMPLETE plus failure/cancel/rollback.
- Simulated source/destination byte objects, digest verification, source-generation pin, object lease and atomic root-generation switch.
- Inject failures at each stage; source remains authoritative until commit; reclaim requires lease drain and grace period.
- Keep all bytes in memory; no filesystem access.

### SF5 — CAS and Graph integration design (SPECIFIED)
- Define adapters for CAS immutable blobs, graph metadata and root generation publication.
- Define lease/pin/GC interactions, snapshot COW accounting and application-registry roots.
- No physical multi-root CAS implementation until contracts and concurrency review pass.

### SF6 — Device observation interface (SPECIFIED; implementation gated)
- Define read-only provider contract and provenance/freshness model.
- Any host provider requires a separate safety review; no raw block operations, writes, ioctl, SMART self-tests or configuration changes.
- First implementation may consume manually supplied fixture descriptors only.

### SF7 — Expert/ordinary storage UI model (SPECIFIED)
- Ordinary virtual namespace and semantic user intent.
- Expert physical topology, placement explanations, migration and capacity diagnostics.
- No UI action can bypass safety, ownership, recovery or durability invariants.

### SF8 — Disposable VM validation (FUTURE, separately approved)
- Only after SF0–SF7 and an explicit new risk approval.
- Disposable images, no passthrough of the daily host's physical disks, bounded resources and clear teardown.
- This plan does not authorize such testing.

## Dependency order

`SF0 -> SF1 -> SF2 -> SF3 -> SF4 -> SF5 -> SF6/SF7`; SF8 is a separate future gate.

## Definition of done

- Each package has versioned contracts, positive/negative tests, resource bounds, failure/cancel/retry behavior, traceable records and explicit limitations.
- No package may claim physical tiering, device health monitoring, redundancy or hardware fault tolerance based solely on synthetic tests.
- No automatic device adoption, formatting, RAID, repartitioning or live-root relocation.
- No commit/push unless separately requested.
