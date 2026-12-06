# W4.12-A4.1 — Accessibility Navigation Cursor Owner Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — bounded in-process reference owner  
**Next:** W4.12-A5.0 assistive action bridge owner/API scope review (static only)

## Delivered

- runtime/accessibility_navigation.py: immutable cursor identity/snapshot, typed navigation commands/requests/receipts/results, independent cursor/tree revisions, exact tree/node generation binding, explicit full-snapshot input, deterministic traversal, safe-anchor rebase, bounded replay and fail-closed validation.
- tests/test_accessibility_navigation.py: **32 focused tests passed**.
- docs/ACCESSIBILITY_NAVIGATION_ARCHITECTURE.md: API, authority, traversal, rebasing, replay, bounds, limitations and next dependency.

The owner supports non-wrapping NEXT/PREVIOUS, PARENT/FIRST_CHILD, NEXT/PREVIOUS_LANDMARK, FIRST/LAST/HOME/END and exact MOVE_TO_NODE. Hidden subtrees and separators are skipped; disabled controls remain discoverable. Required OS landmarks must be present, trusted, navigable and reachable through visible ancestors.

## Acceptance matrix

| Area | Result |
|---|---|
| Initial cursor uses exact trusted safe OS anchor | PASS |
| Missing, hidden or unreachable required OS landmark fails closed | PASS |
| Empty tree does not fabricate a cursor target | PASS |
| Deterministic DFS logical order; hidden subtree/separator skip | PASS |
| Disabled controls remain discoverable | PASS |
| NEXT/PREVIOUS are non-wrapping; parent/child/landmark commands | PASS |
| Exact MOVE_TO_NODE target ref validation | PASS |
| Cursor revision independent from tree revision | PASS |
| Exact node preservation and deterministic disappearance fallback | PASS |
| Tree generation change resets to exact configured anchor | PASS |
| Stale tree/cursor requests fenced | PASS |
| Exact request replay duplicate; retained conflicting reuse rejected | PASS |
| Receipt eviction bounded; high-water survives eviction | PASS |
| Configuration/identity bounds | PASS |
| Separate owner instances do not share cursor state | PASS |
| No FocusPolicy/InputRouter/selection/pointer/action/audio side effects | PASS by API and dependency inspection |

## Verification

1. python3 -m pytest -q tests/test_accessibility_navigation.py — **32 passed**.
2. Expanded selected regression across navigation, semantic tree, tree owner, FocusPolicy, Theme, Theme adapters and spatial integration harness — **194 passed in 0.33s**.
3. python3 -m py_compile runtime/accessibility_navigation.py tests/test_accessibility_navigation.py — passed.
4. git diff --check — passed.

## Explicit limitations

- In-process/in-memory reference implementation only; no persistence, IPC, hardware, native accessibility API or screen-reader conformance.
- A3.2 live source adapters remain blocked pending typed component source APIs and canonical Privacy/Consent authority.
- A5 action dispatch/revalidation and A6 announcement/audio are not implemented here.
- BACKPRESSURE is reserved; current bounded receipts evict oldest retained receipts.
- No commit or push was performed.

**Acceptance:** W4.12-A4.1 is ACCEPTED within the W4.12-A4.0 allowlist. The next unique package is W4.12-A5.0 static target-owner action bridge scope review.
