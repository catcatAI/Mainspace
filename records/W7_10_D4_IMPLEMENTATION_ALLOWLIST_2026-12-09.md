# W7.10-D4 — Local Checkpoint and Serialized Autosave Implementation Allowlist

**Date:** 2026-12-09  
**Status:** FROZEN BEFORE IMPLEMENTATION  
**Parents:** docs/LOCAL_DEMO_APPLICATION_AND_WORKSPACE_CONTRACT.md; docs/SYSTEM_AUTOSAVE_AND_CHECKPOINT_POLICY.md; W7.10-D3.2

## Goal
Implement a bounded, local-process checkpoint publication owner for Demo metadata and app logical state, bound to the exact canonical workspace content manifest. Integrate periodic autosave into the existing single-threaded HTTP serve loop. This is not a replacement for W1.11-G2/W2.16 and must not be described as power-loss durable or cross-process safe.

## Exact allowlist
- runtime/demo_contracts.py — bump unused checkpoint envelope schema to v2 and add exact workspace manifest SHA-256 binding.
- runtime/demo_workspace.py — add bounded, descriptor-relative, no-follow content manifest snapshot; no change to normal file CRUD semantics.
- runtime/demo_checkpoint.py — new checkpoint store/manager, bounded canonical serialization/read-back, previous-generation fallback, local process serialization, interval policy/status.
- ui/server.py — instantiate checkpoint owner after host start; expose status/manual save/interval setting; invoke immediate checkpoint after successful important workspace/app commits; tick between bounded HTTP requests; checkpoint before orderly host close.
- ui/index.html — show checkpoint status, manual save, enable toggle and 10–60 minute interval setting.
- tests/test_demo_checkpoint.py — storage publication/readback/fallback/owner/schema/size/interval/failure/deadline tests.
- tests/test_demo_contracts.py — checkpoint envelope schema-v2 and workspace-manifest binding validation.
- tests/test_demo_workspace.py — manifest stability/content mutation/limits/no-follow tests.
- tests/test_demo_server.py — route and immediate-commit integration tests.
- docs/LOCAL_DEMO_APPLICATION_AND_WORKSPACE_CONTRACT.md
- docs/LOCAL_DEMO_BUNDLED_APPLICATION_REGISTRATION_AND_CAPABILITY_DESIGN.md
- docs/README.md
- records/README.md
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- PROJECT_STATUS.md
- one dated D4 acceptance record.

## Contract
- Schema: mainspace.demo-checkpoint/2; include owner_id/generation, monotonic checkpoint generation, timestamp, opaque workspace_revision plus exact workspace_manifest_sha256, bounded app states, per-app hashes, whole-envelope canonical fingerprint and previous generation.
- Workspace manifest: deterministic sorted relative paths, entry kinds, file sizes and SHA-256 content hashes; reject symlinks/special entries; bounded to 4096 entries and 64 MiB total file content; hash computed from canonical manifest bytes. Revision is the first 64 bits of the manifest SHA-256 and is an opaque content revision token, not a monotonic counter.
- App checkpoint payloads contain only bounded logical JSON state. Current three apps have no volatile model state to restore; their payload is the canonical empty object. User documents are stored by DemoWorkspace and referenced through exact manifest binding. Never serialize AppInstanceRef, GraphRuntime, handles, locks, callbacks, pointers or process memory.
- Store writes a unique generation candidate, reads it back and verifies schema/hash/owner, then atomically updates the latest pointer. Keep the previous verified generation. Failure never advances last-success or replaces the previous valid pointer.
- Process-local single-thread serialization only. No cross-process lock/fencing claim. Corrupt current generation may fall back to the previous verified generation.
- Autosave default 30 minutes; accepted ordinary range 10–60 minutes, whole minutes. No timer thread: call tick from the existing HTTPServer loop timeout. No overlapping save. Failure leaves pending true and preserves last success.
- Explicit important workspace commits publish a checkpoint immediately after the workspace transaction succeeds. Workspace CRUD already fsyncs file/parent as currently implemented; this checkpoint is a metadata/recovery marker, not the document durability primitive.
- UI must show local checkpoint publication guarantee and explicitly not claim power-loss durability/cross-process recovery. User can enable/disable periodic autosave, choose 10–60 minutes and manually save.
- On startup validate latest checkpoint and compare workspace manifest. Do not roll back or rewrite user documents if the manifest differs; report workspace-changed-since-checkpoint. No app instances are resurrected automatically.

## Validation
- Exact py_compile changed Python files.
- Exact tests: D4 tests plus D3.2/D3.1/host/server/workspace/contracts selected tests.
- Verify current-generation corruption falls back to previous; pointer corruption recovery; owner mismatch fail-closed; no latest pointer advancement after injected publication failure; restart read-back; changed workspace manifest is reported and never rolled back; manual and immediate saves; 30-minute deadline and 10–60 minute bounds.
- HTML CSP/no-inline-handler audit; Node --check; git diff --check; Markdown links; unique NEXT counts.
- No broad pytest, cloud, AWS, VM, kernel, hardware, real devices, commit or push.

## Scope reconciliation

The implementation required updating tests/test_demo_contracts.py because the existing DemoCheckpointEnvelope fixture and schema rejection tests had to assert the new mandatory workspace_manifest_sha256/revision binding. This file is now explicitly included in the final allowlist record; no unrelated contract tests were changed.
