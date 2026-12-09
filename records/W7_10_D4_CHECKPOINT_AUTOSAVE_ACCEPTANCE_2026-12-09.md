# W7.10-D4 — Local Checkpoint Store, Workspace Manifest Binding and Autosave Acceptance

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — bounded local-process checkpoint publication and HTTP-loop autosave integration  
**Frozen scope:** records/W7_10_D4_IMPLEMENTATION_ALLOWLIST_2026-12-09.md

## 1. Implemented

### Workspace manifest
- DemoWorkspace.snapshot_manifest() takes the existing workspace owner RLock and performs descriptor-relative O_NOFOLLOW reads.
- Deterministic manifest records relative path components, entry kind, file size and SHA-256 content digest. No host absolute path is serialized.
- Bounds: 4096 total entries, 64 MiB total file content, 16 MiB per file (inherited DemoWorkspace cap), path depth 64 and per-directory existing limit.
- Exact manifest SHA-256 is stored in checkpoint schema v2. workspace_revision is the first 64 bits of that digest, an opaque content-revision token, not a monotonic counter.

### Checkpoint envelope/store
- DemoCheckpointEnvelope schema is mainspace.demo-checkpoint/2 and requires workspace_manifest_sha256 bound to workspace_revision.
- DemoCheckpointStore writes unique generation files, validates bounded canonical JSON and per-app hashes, reads the candidate back, then publishes previous.json and latest.json pointers atomically.
- Latest pointer publication is the local commit point. If latest is corrupt, the previous pointer is used; the store does not promote an unpointed orphan candidate. Previous valid generation remains available.
- Failed pointer publication does not advance manager generation/last-success. If the pointer became visible but a later operation reports failure, manager reconciles by exact envelope equality rather than reusing a generation number.
- Store retains current and previous verified generations; failed/orphan candidates are never silently reused.
- Autosave settings are stored atomically and validated on load.

### Autosave and recovery
- Default enabled, 30 minutes; whole-minute interval 10–60 only.
- No timer thread. Existing single-threaded HTTPServer loop wakes at its bounded timeout and calls manager.tick().
- Clean state does not create redundant generations; dirty state is checkpointed at deadline. Failure remains pending and retries after bounded 60-second delay.
- Successful important commits through existing workspace routes and Graph app mutations publish immediately after the workspace transaction succeeds.
- Text Editor browser buffer uses a 1.2-second debounce to write through the Graph app into the canonical Workspace; successful write then publishes a checkpoint. A buffer still inside debounce/in-flight save can be lost if the browser/process terminates abruptly; UI warns before page unload.
- Manual save, enable/disable and interval configuration are exposed in UI. Status shows generation, last success, dirty/pending, recovery status and last error.
- Startup verifies owner/workspace/app schema identity. A changed workspace is reported and is not silently checkpointed over at startup; current user documents are never rolled back. The periodic deadline after restart is calculated relative to the last successful checkpoint, mapped onto the monotonic scheduler. Autosave deadline after restart is calculated relative to last successful checkpoint using wall-clock elapsed time mapped onto the monotonic scheduler. Current app checkpoint payloads are canonical empty objects because the three apps have no other volatile model state. App instances are never resurrected.

## 2. Validation and corrections

- Early test feedback showed the envelope needed an explicit content manifest digest, not only a 64-bit revision token; schema v2 now validates the exact digest and prefix relationship.
- Initial periodic test expected an unchanged clean workspace to write a redundant generation. Policy was tightened: periodic tick skips when no owner state is dirty, then reschedules from monotonic time.
- Publication recovery was tightened to use an explicit previous pointer. A corrupt latest pointer falls back to the previous verified generation; it does not promote an orphan generation file that might never have crossed the pointer commit point.
- Contract tests were updated to include the schema-v2 workspace manifest identity field; this is recorded as the allowlist scope reconciliation.

## 3. Validation

- D4 focused tests: 73 passed across checkpoint, workspace manifest, checkpoint contract and HTTP adapter.
- Final combined selected suite (D4 + D3.2 + D3.1 + Graph import compatibility + Supervisor compatibility): **119 passed**.
- py_compile on exact changed Python files — PASS.
- HTML CSP nonce / no inline event handlers / no style attributes — PASS.
- Node --check on inline JavaScript — PASS.
- git diff --check — PASS.
- Relevant Markdown relative links — 0 broken.
- Master Plan and PROJECT_STATUS each contain exactly one NEXT.

## 4. Guarantees and limitations

This is **local checkpoint publication with read-back integrity only**. It is not proven power-loss durable, cross-process safe, fenced against another writer, system-wide crash recovery or a replacement for W1.11-G2/W2.16. Workspace writes use their existing local file/parent sync behavior, but that does not elevate checkpoint publication into a verified durable storage backend.

The checkpoint captures app identity/schema markers and exact workspace content manifest. It does not serialize process memory, GraphRuntime, handles, callbacks, locks, AppInstanceRef or live UI buffers. Current apps have no other volatile model state. Documents live in Workspace and are not copied into the checkpoint.

No cloud, AWS, VM, Guest, kernel, driver, real device, hardware or power-loss test occurred.

## 5. Next

**W7.10-D5 — Fresh Local Demo Launch, Three-App End-to-End, Restart and Offline-Dependency Acceptance (PROPOSED).** Run the real software-launched Mainspace Demo with an isolated temporary root; verify all three apps through the loopback HTTP adapter, immediate checkpoint, clean shutdown, restart recovery and workspace persistence. Do not claim hardware OS or general Windows/Linux compatibility.
