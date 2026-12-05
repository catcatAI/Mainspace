# Storage Fabric Architecture Baseline — 2026-12-05

## Delivered

- Added `docs/MAINSPACE_STORAGE_FABRIC_ARCHITECTURE.md` describing virtual storage namespace, object catalog, device/failure-domain inventory, independent pools, explainable placement planner, transactional migration, integrity/recovery, user modes, resource priority and integration boundaries.
- Added `plans/MAINSPACE_STORAGE_FABRIC_PLAN.md` with SF0–SF8 work packages.
- Used the user-provided read-only machine inventory as a reference case: SPCC SATA SSD currently contains EFI/root; Crucial CT1000P3PSSD8 NVMe is a separate observed device; VMD topology and swapfile physical ownership require further evidence.

## Important design corrections

- Do not automatically pool/stripe/RAID all internal drives.
- A virtual namespace is not a concatenated block device and does not erase failure domains.
- The SATA root/EFI regions are system-owned and pinned in the initial policy.
- The NVMe is not assumed empty, unmounted or available based on the summary output.
- Link speed is not measured workload performance; unknown health/endurance/latency remain UNKNOWN.
- Cache copies do not count as durable replicas; two partitions or shared-controller devices are not automatically independent failure domains.
- Migration uses reserve → copy → verify → generation recheck → atomic reference switch → lease/grace-period retirement.

## Repository audit evidence

- Existing `runtime/dmcache.py` is a software hotness/tier accounting model, not a physical mover or device manager.
- `runtime/cas.py` supplies content-addressed blobs, bounded reads, pins, leases and GC, but its storage root is one filesystem path.
- `runtime/graph_store.py` resolves graph catalog metadata; it is not a physical placement planner.
- `runtime/migration.py`, `runtime/snapshot.py`, `runtime/gc.py` provide existing models but need stronger cross-integration for physical multi-device transactions.
- `runtime/services/fs_backend.py` FS-C1 is a pure-memory backend and is not connected to physical devices or FsService yet.

## Validation and safety

- Documentation-only change; no Python implementation or tests added in this package.
- No device probing, benchmark, mount/partition inspection, SMART command, ioctl, filesystem operation or block-device write performed.
- No tests/l5, VM/Guest, hardware tests, commit or push performed.
- Next safe step: SF0 static audit, then SF1 contracts and SF2 pure in-memory planner.
