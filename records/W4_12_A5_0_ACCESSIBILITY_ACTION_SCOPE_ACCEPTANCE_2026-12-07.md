# W4.12-A5.0 — Semantic Action / Target-Owner Revalidation Scope Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — static only  
**Next:** W4.12-A5.1 typed assistive action bridge contract and bounded implementation

## Inspected source

- runtime/accessibility_semantic_tree.py — exact SemanticActionKind, SemanticActionRef, SemanticNodeSnapshot.actions.
- runtime/window_manager_model.py — RequestRef, CapabilityDecision, CapabilityId, _guard, _commit, activation/visibility/move/close reducers.
- runtime/window_manager.py — synchronous WindowManagerService façade and operation result.
- runtime/window_manager_replay.py — owner order, capability issuance, workspace prerequisite, focus decision and presentation boundary.
- runtime/policy_capability.py and runtime/policy.py — canonical policy adapter and fail-closed query behavior.
- runtime/workspace_service.py — WorkspaceRequestRef, WorkspaceDecision, bounded replay and revision-fenced selection acknowledgement.
- runtime/focus_policy.py and runtime/spatial_contracts.py — separate keyboard focus request/decision.
- docs/ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md, docs/SPATIAL_COMPONENT_CONTRACTS.md, docs/SPATIAL_CANONICAL_OWNER_MATRIX.md, docs/WINDOW_MANAGER_ARCHITECTURE_CONTRACT.md.
- tests/test_window_manager_model.py, tests/test_window_manager_replay.py, tests/test_workspace_service.py, tests/test_focus_policy.py.

## Findings

1. A2 has immutable action descriptors but no implemented action request/ack protocol.
2. WindowManager already provides exact requester/target generation, request fingerprint, idempotency, source sequence high-water, exact capability subject binding, policy-generation fencing and bounded receipts.
3. WorkspaceService independently provides the equivalent owner/policy/request/subject/replay fencing and a revisioned selection acknowledgement.
4. PolicyCapabilityAdapter maps canonical PolicyModule results; query exceptions fail closed as DEFER. A bridge must never manufacture ALLOW.
5. Window activation can return a separate Workspace prerequisite and a separate FocusRequest. Neither is a hidden side effect of cursor navigation.
6. Only ACTIVATE has a plausible currently implemented target endpoint, and even that requires a trusted exact WindowRef resolver plus fresh canonical capability evaluation.
7. SET_VALUE, EXPAND, COLLAPSE, SCROLL_FORWARD, SCROLL_BACKWARD and DISMISS have no generic typed target-owner endpoints in the inspected runtime.
8. Semantic action descriptors contain target owner/object/generation and bounded parameters but do not authenticate callers or grant capabilities.
9. A3.2 live component adapters and canonical Privacy/Consent remain independently gated; A5 cannot bypass them.
10. No cross-owner atomic transaction is implemented. The bridge must expose separate owner acknowledgements and avoid automatic retry after uncertain mutation.

## Frozen A5.1 boundary

- New immutable request/ack envelope binds exact tree/node/action, requester and target owner generations, idempotency/fingerprint/sequence, target typed ref, capability context and bounded deadline.
- Target-owner registry/resolver must resolve exact current typed refs; no name/path/label lookup or arbitrary callback.
- Re-query canonical capability for every new request; target owner independently revalidates.
- Initial operation candidate: exact trusted WindowRef + WindowManager WINDOW_ACTIVATE, only if resolver and canonical PolicyModule are available.
- Workspace prerequisite and FocusPolicy transfer remain distinct requests/acknowledgements.
- Other semantic action kinds explicitly return unavailable pending real typed target-owner APIs.
- Target acknowledgement is passed through; no synthetic success or direct state mutation.

## Exact A5.1 allowlist

New:
- runtime/accessibility_action_bridge.py
- tests/test_accessibility_action_bridge.py
- docs/ACCESSIBILITY_ASSISTIVE_ACTION_ARCHITECTURE.md
- records/W4_12_A5_1_ACCESSIBILITY_ACTION_BRIDGE_ACCEPTANCE_2026-12-07.md

Index/status:
- plans/MAINSPACE_ACCESSIBILITY_PLAN.md
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- PROJECT_STATUS.md
- docs/README.md
- records/README.md

Existing A2/A4, WindowManager, Workspace, Policy, FocusPolicy and spatial shared contracts/tests are outside the allowlist. If A5.1 needs any of those changed, stop and create a separate scope slice.

## Acceptance

Static source/API and ownership review completed. No runtime or test files changed. No pytest or py_compile run because A5.0 is documentation-only. git diff --check and plan/index consistency audit are the only technical checks required.

No commit or push performed.
