# Engineering Reorganization Record — 2026-12-05

## Scope

- Separated research evidence, execution plans, architecture specifications, and records into explicit document zones.
- Added a master execution plan and a cross-subsystem dependency map.
- Froze the original Unified-AI-Project observation point in a source manifest.
- No runtime code was moved or rewritten as part of the documentation reorganization.

## File organization changes

- Moved Mainspace audit, gap report, and hardware access inventory into `research/`.
- Moved host-safe development and Unified AI migration plans into `plans/`.
- Added `docs/README.md`, `research/README.md`, and `records/README.md`.
- Added `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` and `plans/IMPLEMENTATION_DEPENDENCY_MAP.md`.
- Updated path references and root README governance index.

## State corrections captured

- Graph Application Registry Phase 6.12 is implemented in the current worktree; it is not listed as pending.
- Presentation P0/P1 has contracts, bounded SceneGraph planning and mock audio only; it does not have a pixel renderer, complete window manager, asset pipeline, or real audio/display backend.
- Unified AI Mainspace M1 state contract exists as an initial software-only slice; it is not a complete AI runtime.
- Original Unified-AI-Project remains a separate reference repository; no original process, model, checkpoint, memory store, or hardware was executed or copied.

## Safety

- A-level host hardware protection remains unchanged.
- No guest, KVM, namespace/mount/Landlock integration, physical device, GPU, audio playback, or original AI execution was run.
- No commit or push was performed.

## Validation

- `git diff --check`: passed after file/path reorganization.
- Focused regression was rerun after the reorganization: 148 passed in 2.49s.
- Full test suite and kernel/hardware integration remain unclaimed.
