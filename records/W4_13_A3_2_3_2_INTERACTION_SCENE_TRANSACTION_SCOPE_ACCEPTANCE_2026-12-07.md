# W4.13-A3.2.3.2 — InteractionSceneOwner Adapter Preview/Commit Scope Acceptance

**Decision:** ACCEPTED — static/API scope only  
**Date:** 2026-12-07  
**Architecture:** docs/INTERACTION_SCENE_ADAPTER_TRANSACTION_SCOPE.md

## Result

The current scene owner mutators combine validation and publication. This is safe for a single owner call but unsafe for a multi-owner adapter that must also obtain InputRouter queue/capture admission. A Router BACKPRESSURE after scene resolution could leave scene sequence state advanced; a Router capture refusal after scene grant publication could leave an orphaned grant.

The accepted additive design separates:
- read-only pointer/touch preview;
- exact candidate capture-grant/contact-binding preparation;
- exact commit after Router admission;
- exact immutable expected-binding validation at commit.

Existing issue/resolve/bind APIs remain backward-compatible atomic single-owner wrappers. No callback, cross-owner lock, persistence or shared-contract change is permitted.

## Exact implementation allowlist

- runtime/interaction_scene.py
- tests/test_interaction_scene.py

## Verification boundary

Static source/contract review only. No runtime/test changes and no tests run in this scope-review slice. The selected A3.2.4.0 readiness review identified this prerequisite. No InputRouter, SeatInputStateOwner, shared contracts, FocusPolicy, Shell, WindowManager, DisplayMapping, Device Broker, OS, VM or hardware changes are authorized.

## Next

W4.13-A3.2.3.3 — implement the accepted bounded preview/commit/rollback seam and tests.
