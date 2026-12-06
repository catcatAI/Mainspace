# W4.10a-G — Test & Acceptance Model

**Date:** 2026-12-06  
**Status:** ACCEPTED — test architecture / acceptance oracle specification only  
**Scope:** Convert W4.10a-A1/B/C/D/E/F into deterministic, safe, traceable acceptance requirements.

## 1. Delivered

Added docs/SPATIAL_DESKTOP_TEST_AND_ACCEPTANCE_MODEL.md.

The model includes:
- G0–G4 validation layers and explicit evidence maturity vocabulary.
- Canonical immutable in-memory fixture model and deterministic event replay.
- 18 cross-contract invariants.
- 26 fault-injection scenarios with required assertions and forbidden side effects.
- A–F traceability matrix separating upstream component evidence from Spatial integration evidence.
- Exact 10-file upstream regression candidate allowlist (171 top-level test functions).
- Daily-host forbidden test classes and separate approval requirements.
- Explicit non-claims: no Spatial runtime exists yet; no executable Spatial conformance is claimed.

## 2. Static audit performed

AST-inspected exactly:
- tests/test_presentation.py — 8 top-level tests
- tests/test_presentation_supervisor.py — 28
- tests/test_frame_scheduler.py — 13
- tests/test_resource_priority.py — 17
- tests/test_resource_budget.py — 8
- tests/test_resource_decision.py — 13
- tests/test_theme.py — 31
- tests/test_theme_adapters.py — 22
- tests/test_theme_preview.py — 12
- tests/test_presentation_asset_pipeline.py — 19

Total: 171 top-level test functions. No tmp_path/tmpdir fixtures or direct filesystem/process calls were found. The parameter name request in three files is a local decoder/shaper input, not pytest's request fixture. This static audit does not prove hidden runtime behavior or that the tests exercise Spatial Desktop integration.

## 3. Acceptance checks

- [x] A–F contracts mapped to explicit invariants and scenario IDs.
- [x] Focus/hover/cursor/selection, owner/generation, mapping, LKG, privacy/consent and resource priority have independent oracles.
- [x] Failure, cancellation race, stale completion, provider loss and recovery scenarios specified.
- [x] Existing upstream tests distinguished from future Spatial integration tests.
- [x] Exact candidate test allowlist audited; no broad pytest discovery.
- [x] Daily-host A-grade hardware boundary preserved.
- [x] git diff --check passed.
- [x] Markdown relative-link audit passed: 15 links checked, 0 missing.
- [x] Eight G source/evidence paths checked, 0 missing.

## 4. Scope and evidence

Documentation and static source inspection only. No pytest, py_compile, runtime, VM/Guest, kernel, namespace, mount, L5, host metrics, GPU/display/audio/input hardware, device access, filesystem-backed test, external AI submission or commit/push.

W4.10a-G acceptance is SPECIFIED test-model maturity. G1/G2/G3 executable Spatial tests remain blocked until their reference model/runtime exists and is separately scoped. This acceptance does not release W4.11 by itself; H and I remain in sequence.
