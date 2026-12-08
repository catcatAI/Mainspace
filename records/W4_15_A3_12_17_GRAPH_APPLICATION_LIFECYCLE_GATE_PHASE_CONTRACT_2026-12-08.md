# W4.15-A3.12.17 — Graph Application Lifecycle Gate Phase Contract

**Disposition:** ACCEPTED — documentation-only lifecycle phase/API contract. Runtime implementation NOT READY.  
**Date:** 2026-12-08  
**Contract:** `docs/GRAPH_APPLICATION_LIFECYCLE_GATE_PHASE_CONTRACT.md`

## Decisions

- GraphApplicationSupervisor remains canonical AppInstanceRef lifecycle owner.
- Exact shared Gate protects short lifecycle transitions, not factory/dispatcher/close/wait.
- START and INVOKE use ordinary admission; per-instance STOP/revocation/completion and close_all use mandatory intents.
- The existing 32-instance limit plus one close_all barrier matches the Gate's 33 mandatory-intent capacity, provided there is at most one coalesced intent per AppInstanceRef.
- START, INVOKE, STOP and CLOSE_ALL use explicit operation tokens and reserve → external work → mandatory revalidate/finalize phases.
- App frame capability exists only for exact RUNNING AppInstanceRef; STOPPING/FAILED revokes before Gate release.
- start_registered registry lookup and all callbacks remain outside Gate.
- No public-method blanket decorator and no nested Gate acquisition.

## Open implementation blocker

The actual FramePublicationAuthority mint/revoke API must be inspected to prove it can participate in the same Gate without nested acquisition or reverse callback. A3.12.18 is a source/API readiness review for that exact seam.

## Validation

- Documentation-only; no Runtime/test changes.
- No tests, py_compile, E0 measurement, host stress, VM/kernel/device/driver/display/hardware.
- `git diff --check`: PASS.
- No commit/push/history rewrite.

## Next

**W4.15-A3.12.18 — Graph Lifecycle / FramePublicationAuthority Gate Integration Source Readiness Review (static source review).** Inspect the exact AppInstance capability mint/revoke and FramePublicationAuthority API, source revision ownership and callback/lock paths. Decide whether the Graph phase contract can be implemented with one exact Gate and no reverse calls; freeze a minimal exact allowlist only if READY.
