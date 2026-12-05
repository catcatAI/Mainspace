# Mainspace Storage Fabric Architecture

**Status:** SPECIFIED (architecture proposal; no device integration)  
**Date:** 2026-12-05  
**Scope:** Mainspace logical storage, placement intelligence, physical-device abstraction, safe migration and user-facing storage views.

## 1. Purpose

Mainspace Storage Fabric treats storage as an OS-managed resource fabric rather than a collection of user-managed drive letters, mount points and folders. The user primarily interacts with one virtual storage space organized by application, project, content identity and relationships. Mainspace evaluates placement and lifecycle continuously, while exposing explanations and an expert control surface.

This is not a proposal to concatenate disks into one block device, automatically RAID every installed disk, or hide physical failure boundaries. Logical unity must not erase physical topology, ownership, durability or recovery semantics.

## 2. Evidence-based reference machine

The supplied read-only system inventory reports:

| Role observed | Device | Reported capacity/interface | Current evidence |
|---|---|---|---|
| Existing system disk | SPCC Solid State Disk, firmware 9A0 | 953.87 GiB, SATA 6.0 Gb/s | `/dev/sda1` EFI (512.1 MiB); `/dev/sda2` ext4 root (937.33 GiB) |
| Additional disk | Crucial CT1000P3PSSD8, firmware P9CR411 | 931.51 GiB, NVMe 63.2 Gb/s, 4 lanes | GPT reported; partitions, mount ownership and free extents are not established by the supplied excerpt |
| Swap | zram 3.85 GiB; 24 GiB swapfile | swap priorities 100 and 10 | swapfile path shown under `/media/cxuo/<UUID>/`; physical-device mapping is not established here |
| Controller topology | Intel VMD NVMe RAID Controller | VMD driver reported | Must be represented in topology; do not assume direct PCIe ownership or infer RAID membership |

Advertised link rates are not measured workload latency, IOPS or throughput. No benchmark, SMART query, mount probe, partition scan or device operation is authorized by this document. Device names such as `/dev/sda` are ephemeral and must never be persistent identities.

## 3. Design principles

1. **Logical unity, physical transparency on demand.** Ordinary mode hides placement complexity; diagnostics and expert mode explain it.
2. **Policy before optimization.** Safety, bootability, ownership, durability and access constraints are hard filters. Performance scoring only ranks eligible targets.
3. **No automatic destructive adoption.** A newly discovered device starts `OBSERVED` / `UNCLAIMED`, never silently formatted, repartitioned, pooled or repurposed.
4. **No implicit redundancy.** Two disks do not automatically imply a mirror or independent failure domains. Replication is an explicit data-protection policy and requires capacity accounting.
5. **No single-point claims disguised as pooling.** A unified namespace does not make a single copy redundant.
6. **Immutable content, mutable references.** Prefer CAS/content-addressed immutable blobs and versioned metadata roots; move data by copying and switching references, not in-place destructive relocation.
7. **Explainable, reversible decisions.** Every automatic placement/migration has a reason, policy version, source/destination, integrity result and rollback state.
8. **OS stability dominates placement optimization.** Boot/system-critical data, runtime control plane and recovery reserves outrank application locality and cache hit rate.
9. **Unknown is not zero.** Missing health, endurance, latency or topology information remains `UNKNOWN`; do not fabricate a score.
10. **A safe no-op is a valid decision.** If the model lacks evidence, capacity or recovery guarantees, leave data where it is.

## 4. Layered architecture

### 4.1 Virtual Storage Namespace

The user sees applications, projects, data collections, search and semantic relationships. Physical paths and devices are implementation details unless explicitly requested. A compatibility projection may expose conventional paths for legacy applications, but path projection is not the canonical identity of data.

### 4.2 Storage Object Catalog

Tracks stable object identity, content hash, logical size, chunk/extent references, graph relationships, version, owners, access class, retention, pin state and active readers/writers. ApplicationGraph/CAS catalog can describe object relationships, but the storage catalog must not assume every object is an executable graph node.

### 4.3 Device and Failure-Domain Inventory

A `StorageDeviceDescriptor` should include:
- stable device identity derived from trusted hardware identifiers, with privacy-preserving display aliases;
- transport/media/controller path and parent topology;
- capacity, logical/physical block sizes and alignment;
- read/write capability and current ownership/claim state;
- filesystem/volume membership where safely observable;
- health and endurance observations with source, timestamp and confidence;
- measured latency/throughput distributions only when measured by an approved non-disruptive method;
- power/removability characteristics;
- failure-domain identity (device, controller, enclosure, power domain where known).

A descriptor is observational metadata, not permission to issue raw block commands. Device inventory must be read-only in the first phase.

### 4.4 Pool and Placement Domain

Do not equate a pool with a physical concatenation. A logical pool is a policy and accounting domain over one or more independently managed backends. Initial implementation should use **separate per-device pools plus one virtual namespace**, not striping or a cross-device filesystem.

Pool states: `OBSERVED`, `UNCLAIMED`, `CLAIMED_READ_ONLY`, `MANAGED`, `DEGRADED`, `OFFLINE`, `RETIRED`. Claiming a device requires a separate explicit workflow, complete inventory, destructive-operation warning where applicable, backup/recovery plan and confirmation. The initial project phase does not implement claim/format operations.

### 4.5 Placement Planner

The planner consumes immutable snapshots of object traits, device descriptors, pool accounting, current pressure and policy. It emits a proposal, not a syscall. Decision stages:

1. Validate object and policy metadata.
2. Apply hard eligibility filters (system pin, read-only, failure domain, encryption, capacity reservation, durability, active lease, compatibility).
3. Estimate required capacity including metadata, temporary copy space, snapshots and replication.
4. Rank eligible placements using latency class, access pattern, measured performance, wear/endurance, thermal/health confidence, free capacity, contention and migration cost.
5. Apply hysteresis and minimum residence time to avoid oscillation.
6. Emit `KEEP`, `PLACE`, `PROMOTE`, `DEMOTE`, `REPLICATE`, `DEFER` or `REJECT` with a human-readable explanation.

A multi-object policy may use weighted optimization later, but v1 should use deterministic rules with explainable tie-breaking. Avoid a black-box score that can override hard constraints.

### 4.6 Migration Coordinator

Migration is an asynchronous, bounded, cancellable transaction. State machine:
`PLANNED -> RESERVED -> COPYING -> VERIFYING -> SWITCH_PENDING -> COMMITTED -> RETIRE_PENDING -> COMPLETE`.
Failure states include `DEFERRED`, `CANCELLED`, `ROLLED_BACK`, `FAILED`; source remains authoritative until commit is durable.

Required protocol:
1. Pin source generation and acquire object lease.
2. Reserve destination bytes, metadata and worst-case temporary space before copying.
3. Copy immutable chunks with bounded I/O and rate limits.
4. Verify byte length and cryptographic digest; verify all required replicas.
5. Re-check source generation and policy token; abort if stale.
6. Atomically publish a new metadata/root generation referencing destination.
7. Keep source data through a grace period and while old readers/leases exist.
8. Reclaim source only after durable commit, lease drain, retention and GC checks.

Concurrent writes use copy-on-write/new generation or are serialized through an object-level write protocol. Never copy a live mutable file and assume the result is consistent.

### 4.7 Integrity, Recovery and GC

CAS hash verification detects corruption but does not itself repair it. Repair requires a verified independent replica or trusted source. GC may delete only data proven unreachable from all active roots, registry roots, snapshots, runtime leases, migrations, quarantine and recovery generations. Unknown ownership means retain, not delete.

## 5. Placement classes and policy

Suggested object traits (independent dimensions, not a single tier enum):
- `criticality`: boot-critical, OS-critical, service-critical, application, user, cache;
- `access`: latency-sensitive, random, sequential, write-intensive, cold, streaming;
- `durability`: volatile, regenerable, durable, irreplaceable;
- `replica_requirement`: count plus required independent failure domains;
- `mobility`: pinned, movable, cache-only;
- `retention`: ephemeral, bounded, user-retained, system-retained;
- `security`: encryption/key domain, tenant/owner, confidentiality class;
- `size` and expected growth range.

Rules are evaluated in this order:
1. Boot/recovery/system pins and security constraints.
2. Durability and independent replica requirements.
3. Capacity reservations and active leases.
4. Access-pattern/performance placement.
5. Wear, thermal, power and contention optimization.
6. Cache promotion/demotion and reclamation eligibility.

Important distinctions:
- A cache copy is disposable and never satisfies a durable replica requirement.
- A second partition on the same physical SSD is not an independent replica.
- Two devices behind one controller may share a controller failure domain.
- `FAST`/`CAPACITY` are derived placement classes, not permanent device identities.
- A faster interface rate alone does not qualify a device as the fastest workload target.
- Journal and metadata placement must consider write amplification, durability and recovery, not blindly use the fastest tier.

## 6. User experience

### Ordinary mode
- One virtual storage space; no drive-letter or mount-point management required.
- Semantic organization by application/project/content and relationships.
- User intent controls: keep offline, retain permanently, pin for low latency, allow regeneration, protect from automatic removal.
- Capacity view separates usable, reserved, replicated, snapshot-retained, cache and reclaimable bytes.
- Every significant automatic move has a short explanation and undo/recovery path where possible.

### Expert mode
- Physical device topology, controller/failure domains, partitions/volumes, health evidence and confidence.
- Object-to-device placement map, pool states, reservations, migration queue and I/O budgets.
- Policy inspection, pin/unpin, exclude/include device, pause/resume migration, export/backup and retirement workflow.
- Destructive actions require explicit confirmation and a recovery plan; expert mode does not bypass OS boot/recovery invariants or security policy.

## 7. Resource priority and presentation continuity

Storage work participates in Mainspace's resource-priority model:
1. OS-critical reads/writes, boot/recovery and metadata commit path.
2. Presentation control-plane continuity and input/display recovery data.
3. Interactive application I/O.
4. Background migration, scrub, indexing, prefetch and cache warming.

Background storage work must be rate-limited and cancellable. Under pressure it pauses before it competes with OS-critical or presentation-control work. It must not hold global runtime locks while waiting for device I/O. The policy is advisory until a separately validated scheduler/I/O-control backend exists.

## 8. Applying the design to the reference machine

Initial *logical* policy proposal only:
- Existing SATA disk remains `SYSTEM_OWNED` and its EFI/root regions are pinned and excluded from automatic relocation or destructive pool adoption.
- NVMe is represented as a separate `OBSERVED` device/pool until its partitions, mountpoints, swapfile relationship, free capacity, health and ownership are verified through an explicitly approved read-only inventory workflow.
- Do not assume the NVMe is empty, unmounted or available merely because the supplied summary lists no partition rows.
- Do not move the live root filesystem, EFI partition or swapfile as an experiment.
- First safe use case, after future explicit approval: place newly created, regenerable or independently backed-up Mainspace data on a separately managed logical pool, while preserving the current OS installation unchanged.
- Do not automatically enable RAID, striping, LVM, dm-cache writeback, filesystem conversion or repartitioning.

## 9. Integration with existing Mainspace components

| Existing component | Intended responsibility | Boundary / gap |
|---|---|---|
| `runtime/cas.py` | Immutable content blobs, digest verification, root pins, leases and GC coordination | Currently rooted in one filesystem path; not a multi-device backend |
| `runtime/graph_store.py` | Graph metadata/catalog shards and lazy resolution | Graph metadata is not a physical placement planner |
| `runtime/dmcache.py` | Existing software fast/capacity hotness model | Not a physical data mover; currently has no device topology or robust policy/lease integration |
| `runtime/migration.py` | Existing migration job state/progress model | Needs storage-object generation, destination reservation, verification and durable commit integration before use for physical moves |
| `runtime/snapshot.py` | Snapshot retention/accounting model | Must coordinate physical extents, COW growth and root generations |
| `runtime/gc.py` | Reachability-based reclamation model | Must include active roots, leases, replicas, migration and recovery pins |
| `runtime/resmgr.py` | Resource reservation/accounting | Must expose per-pool/per-device reservations without holding global locks over I/O |
| `runtime/services/fs_backend.py` | Capability-oriented file-description abstraction and pure-memory mock backend | FS-C1 only; not connected to physical devices |

Existing modules are foundations, not evidence that Storage Fabric is already implemented.

## 10. Safety and non-goals

- No raw block-device writes, partition changes, filesystem creation/conversion, RAID assembly, firmware updates, SMART self-tests or destructive benchmarks on the daily host.
- No kernel dm-cache/bcache/LVM-cache activation or device passthrough as part of the software prototype.
- No physical migration until a separate disposable test environment and explicit risk approval exist.
- First prototypes use pure in-memory descriptors, synthetic metrics and a fake object store; tests must not touch host filesystem or block devices.
- No promise of real-time placement, guaranteed performance or fault tolerance without measured hardware validation.

## 11. Open design questions

1. Should the canonical storage unit be a CAS chunk, larger immutable object, pack, or a layered combination? Small-object packing and random-write workloads need explicit treatment.
2. How are filesystem-backed legacy objects imported without trusting path strings as durable identities?
3. What are the minimum replica and backup semantics for irreplaceable user data when only two physical devices exist?
4. How should controller-level failure domains be discovered and represented under VMD?
5. Which health/temperature/endurance sources are reliable across SATA and NVMe, and how is stale/unknown telemetry handled?
6. What is the policy for encrypted pools and key availability during boot/recovery?
7. How should capacity reservation account for snapshots, COW divergence, migration staging and replicas without double-counting?
8. What consistency contract governs writes while a graph node is being relocated?

## 12. Acceptance criteria for the first software prototype

- Deterministic planner output from immutable synthetic inventory and object snapshots.
- Unknown device properties never become fabricated measurements.
- System-pinned and unclaimed devices are never selected as migration targets.
- Capacity reservations include staging and replication overhead and cannot overcommit.
- Hysteresis prevents repeated promotion/demotion under noisy access patterns.
- Every decision contains reasons, policy version, evidence freshness and rejected alternatives.
- Migration simulation preserves source until verified durable commit; stale generation and cancellation roll back safely.
- Cache copies never satisfy durability/replica requirements.
- No OS filesystem, `/dev`, sysfs, ioctl, SMART command, mount, block write or hardware API is called by tests.
