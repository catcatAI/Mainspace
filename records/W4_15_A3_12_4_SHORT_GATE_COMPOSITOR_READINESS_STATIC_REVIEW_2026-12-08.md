# W4.15-A3.12.4 — Short-Gate Compositor Readiness Static Review

**Status:** ACCEPTED — static review; implementation NOT READY.  
**Date:** 2026-12-08.  
**Boundary:** No Runtime/test allowlist, source/test changes, tests, py_compile, hardware, device, display backend, kernel, VM or storage operations.  
**References:** R-GOV-001 required; R-UX-002/005/006 inherited; R-APP-001 not triggered.

## Evidence inspected

Runtime: software_compositor.py, compositor_domain.py, owner_mutation.py, window_manager.py, shell_composition.py, display_mapping.py, presentation_supervisor.py, rasterizer.py. Test definitions inspected only: test_software_compositor.py, test_compositor_domain.py, test_shell_composition.py, test_presentation_supervisor.py. No tests were run.

## Conclusion

A3.12.3 corrected the contract, but Runtime remains the accepted A2.6 implementation. Corrected prose is not enforcement. A2.6 remains accepted unchanged within its bounded single-window CPU software-reference scope.

## Confirmed findings

- **F01 Long Gate hold:** software_compositor.py:137-285 holds gate.hold() across owner snapshots, validation, transforms, command expansion, rasterizer.render(), deadline check and LKG replacement.
- **F02 No candidate reservation:** compositor has only _lock, _last_known_good and _sequence (lines 60-62); no placeholder, non-reused token, reservation state machine, pre-admitted budget or exact-token retirement.
- **F03 Shell freshness absent:** snapshot() returns only accepted ShellCompositionSnapshot (shell_composition.py:128-130); update_policy() replaces _policy (132-147) without an atomic token containing exact current policy and source revisions.
- **F04 Presentation generation stale:** set_policy() changes _mode/_shell (presentation_supervisor.py:171-192) and set_system_message() replaces _shell (194-198) without advancing _generation.
- **F05 Raw outputs escape:** last_known_good returns raw SoftwareOutput (software_compositor.py:64-67); compose() returns another raw reference (273-281). No OutputLease or bounded retired-output accounting.
- **F06 Critical Shell authority absent:** no typed critical-surface manifest/catalog, activation/revocation authority or trusted failsafe API. Generic SystemShellSurface and app-keyed SystemFallbackSurface are not substitutes.
- **F07 Aggregate profile absent:** rasterizer limits are per-render ceilings; no CompositorResourceProfile or aggregate accounting owner/measured profile. LKG, retired leases, candidate, bytearray + immutable copy, scratch, metadata and prepared resources must be counted. No guessed cap.
- **F08 Test matrix absent:** current tests cover transforms, one successful four-owner composition and LKG retention, not short-Gate concurrency, reservation, freshness, leases, aggregate admission, exception cleanup or critical-surface invalidation.

## Minimal cut

Gate + brief compositor reservation/capture; capture each immutable owner snapshot under Gate with one owner lock at a time; compute outside all locks within a pre-admitted aggregate budget; revalidate under Gate; brief exact-token/LKG compare-and-publish; OutputLease owns external output lifetime. Two independent prerequisites remain: trusted Shell critical-surface authority/failsafe and a measured aggregate resource profile. Do not merge them into generic callbacks or duplicate owners/counters. Preserve all six dependency dimensions per docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md.

## Next step

**Sole next candidate: W4.15-A3.12.5 — Trusted Shell Critical-Surface Authority and Failsafe Contract Design (PROPOSED; documentation-only; pending separate authorization).**

Design the minimum Shell-owned typed authority for critical security/recovery surfaces, owner/generation/revision binding, lifecycle activation/revocation, immutable freshness snapshot and trusted logical failsafe. Define compositor consumption/revalidation without importing Shell internals or making compositor a Shell owner. Preserve accessibility, input reachability, privacy and OS-critical priority. No Runtime/test allowlist.

After A3.12.5, address the independent aggregate resource-profile evidence lane before another short-Gate readiness review. No tests, py_compile, Runtime/test changes, commit or push.

