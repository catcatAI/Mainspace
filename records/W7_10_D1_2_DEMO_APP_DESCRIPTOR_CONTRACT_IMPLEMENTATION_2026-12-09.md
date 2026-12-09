# W7.10-D1.2 — Neutral Demo App Descriptor / Capability Contract Acceptance

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — bounded neutral data contracts only  
**Files:** runtime/demo_contracts.py; tests/test_demo_contracts.py

## 1. Implemented

- Frozen/slotted DemoAppDescriptor with schema, application/version identity, Graph catalog/root/plan identity, artifact digest, entry interface, closed factory key, sorted immutable capability tuple, workspace namespace and UI/data schema keys.
- Closed DemoFactoryKey enum for calculator, text editor and file/resource manager. Factory keys are opaque fixed identifiers; no module path, import string, shell command or callable field.
- DemoAppCapability vocabulary for workspace list/read/create/write/rename/delete and checkpoint read/write.
- DemoWorkspaceRef and component-based DemoWorkspacePath; absolute paths and traversal are not representable in the contract.
- DemoAppCheckpoint with immutable bytes, per-app payload limit and SHA-256 verification.
- DemoCheckpointEnvelope with owner/generation/revision identity, sorted unique app states, previous-generation ordering, aggregate payload bound and canonical fingerprint.
- Canonical serialization helper supports only declared dataclass/enum/tuple/bytes/scalar values; arbitrary objects are rejected.
- All contracts are data-only; no Graph, UI, filesystem, storage, cloud, process or app implementation imports.

## 2. Limits

Demo-only explicit contract caps:
- identifier: 256 UTF-8 bytes (path component 255);
- workspace path: 4096 bytes / 64 components;
- 8 capabilities per app;
- 8 app states per checkpoint;
- 1 MiB per app checkpoint payload;
- 4 MiB total checkpoint payload.

These are bounded first-Demo product limits, not measured OS-wide resource profiles. They may only be changed with explicit compatibility/test review.

## 3. Validation

- python3 -m py_compile runtime/demo_contracts.py — PASS.
- pytest -q tests/test_demo_contracts.py — **20 passed**.
- AST import audit — only Python standard-library modules.
- git diff --check — PASS.
- No other Runtime/Tests files changed by this slice.
- No filesystem owner, UI, Graph lifecycle, checkpoint publisher, cloud, VM, Guest, kernel, driver, device or hardware work.

## 4. Initial implementation feedback

The first focused run found two test/design issues:
- workspace namespace was only a generic identifier and could admit path separators; tightened to lowercase token grammar;
- total checkpoint cap test initially violated per-app cap before reaching aggregate cap; corrected to exercise four maximum-size app states plus an additional byte.

The corrected focused suite passes.

## 5. Next

**W7.10-D1.3 — Dedicated DemoWorkspace Owner Implementation (PROPOSED; exact two-file Runtime/test allowlist).** Add runtime/demo_workspace.py and tests/test_demo_workspace.py. Use a retained root directory descriptor and descriptor-relative no-follow operations, bounded regular-file reads/writes/list/create/rename/delete, and same-directory atomic replacement. Do not modify existing FsService or UI in this slice.
