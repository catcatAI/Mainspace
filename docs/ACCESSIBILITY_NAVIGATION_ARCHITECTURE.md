# Accessibility Navigation Cursor Architecture — W4.12-A4.1

**Status:** ACCEPTED — bounded in-process reference owner  
**Date:** 2026-12-07  
**Depends on:** W4.12-A2 semantic tree model, W4.12-A3.1 immutable tree snapshots, W4.12-A4.0 scope review  
**Historical next at acceptance:** W4.12-A5.0 assistive action bridge owner/API scope review (static only). Current W4.12 status and scheduling are governed by `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`.

## 1. Purpose and authority

runtime/accessibility_navigation.py implements an independent accessibility exploration cursor over caller-supplied immutable SemanticTreeSnapshot values.

It owns only one cursor identity/revision, the exact semantic tree identity/revision currently observed, the current navigable SemanticNodeRef, deterministic traversal policy, and bounded in-memory request receipts/high-water state.

It does not own semantic content, keyboard focus, pointer state, visual selection, application state, action execution, privacy decisions, input normalization, announcements or audio output.

The caller explicitly supplies a complete tree snapshot through update_tree(). The navigation owner never calls SemanticTreeOwner, reads A3.1 private state, or claims a cross-owner transaction.

## 2. Public API and bounds

- AccessibilityCursorRef(owner_id, cursor_id, generation) identifies one cursor owner/session generation. Each identifier is non-empty and limited to 128 UTF-8 bytes.
- AccessibilityCursorSnapshot publishes cursor identity, independent cursor_revision, exact SemanticTreeRef/tree_revision, exact current node ref and configured safe OS anchor.
- NavigationRequest binds a request ID (128 UTF-8 bytes maximum), positive caller sequence, exact cursor/tree refs, expected cursor/tree revisions, one NavigationCommand and an optional exact target ref for MOVE_TO_NODE.
- NavigationReceipt retains request fingerprint, outcome and immutable cursor snapshot.
- NavigationResult returns typed status, current snapshot when available and a diagnostic reason.

Commands: NEXT, PREVIOUS, PARENT, FIRST_CHILD, NEXT_LANDMARK, PREVIOUS_LANDMARK, FIRST, LAST, HOME, END, MOVE_TO_NODE.

Statuses: TREE_UPDATED, MOVED, DUPLICATE, AT_BOUNDARY, REJECTED, STALE, UNAVAILABLE, BACKPRESSURE. The current bounded receipt implementation evicts the oldest retained receipt and fences old sequences with its high-water mark; BACKPRESSURE is reserved and is not emitted by this implementation.

Configuration bounds:
- 1–32 exact required OS landmark refs.
- 1–16 unique trusted OS owner IDs, each no longer than 128 UTF-8 bytes.
- The safe anchor must be one of the exact required refs and belong to a configured trusted OS owner.
- 1–512 retained receipts.
- A2 validates incoming tree/node quotas and depth before traversal.

## 3. Tree acceptance and rebasing

update_tree(candidate) validates the complete A2 snapshot, derives deterministic navigation order and a unique structural parent map, and verifies every required OS landmark is present, trusted, navigable and reachable through visible ancestors.

Tree binding rules:
- First valid snapshot initializes the cursor at the exact configured safe anchor with cursor revision 0.
- Foreign tree owner/tree ID is rejected.
- Tree-generation regression is stale. A higher tree generation resets to the exact configured safe anchor; it never matches by label, path, index or screen position.
- Within the same generation, revision regression is stale; exact same-revision replay is duplicate; conflicting same-revision content is rejected. A newer complete snapshot may jump revisions because A4.1 consumes authoritative full snapshots, not event batches.
- Same-generation refresh preserves the exact current node if it remains navigable.
- If the current node disappears or becomes hidden, fallback order is: nearest surviving navigable ancestor from the prior tree; next surviving node in the prior logical traversal order; previous surviving node in that order; exact configured safe OS anchor.
- Invalid/foreign/stale replacement snapshots leave the last accepted tree and cursor unchanged. An invalid first snapshot returns UNAVAILABLE without fabricating a cursor target.
- Every accepted replacement snapshot advances cursor revision independently of tree revision, even when the current node is preserved.

A4.1 does not consume A2 event streams, event GAP receipts or partial batches. A3.1 currently exposes full immutable snapshots as its public boundary; full-snapshot refresh is therefore the only supported update path here.

## 4. Traversal semantics

Traversal is depth-first pre-order from exact snapshot roots, then each node's already validated, logically ordered children. It does not use pixel bounds, z-order, incidental dict order, animation or visual geometry.

- HIDDEN_FROM_NAVIGATION hides the entire subtree.
- SEPARATOR is skipped.
- Disabled controls remain discoverable; activation availability is not navigation eligibility.
- ROOT, GROUP, ROW, CELL and GENERIC are included only when they carry a landmark, an action ref or child structure.
- Other declared semantic roles are navigable unless hidden.
- NEXT/PREVIOUS do not wrap. A boundary result preserves cursor revision.
- PARENT selects the nearest navigable structural ancestor; FIRST_CHILD selects the first navigable direct child.
- Landmark traversal selects nodes with role LANDMARK or a non-empty landmark_id.
- MOVE_TO_NODE requires an exact current-tree ref that is navigable.

Required OS landmarks are validated against the derived traversal list, not merely their own state. A landmark beneath a hidden ancestor cannot satisfy the required OS anchor contract.

## 5. Request replay and bounded history

- Requests must carry the exact current cursor ref, tree ref, tree revision and cursor revision.
- Exact request-ID/fingerprint replay within the retained receipt window returns DUPLICATE with its recorded immutable result.
- Reusing a retained request ID with a different payload returns REJECTED.
- A sequence at or below the high-water mark, once no longer recognized as an exact retained replay, returns STALE.
- Sequence gaps are allowed; callers may allocate sequence numbers independently of tree revisions.
- Receipts are kept in a bounded FIFO tuple. Old receipts are evicted; the high-water mark remains to prevent old sequence replay after eviction.
- No durable replay, process-restart recovery or cross-process idempotency is claimed.

AT_BOUNDARY and rejected/stale recorded requests do not move the cursor. Only a successful movement or accepted tree update advances cursor revision.

## 6. Isolation from other authorities

| Domain | Authority | A4.1 behavior |
|---|---|---|
| Semantic content/tree | A2 model + A3.1 tree owner | Consumes immutable full snapshots only |
| Accessibility exploration position | A4.1 cursor owner | Owns cursor state and traversal |
| Keyboard focus | W4.11 FocusPolicy | No call or mutation |
| Raw input/device identity/pointer capture/IME | W4.13 InputRouter | No raw input consumption |
| Visual selection/hover/attention | Presentation/component owners | No mutation |
| Activation/value/scroll/dismiss | Target component owner; future A5 bridge | No action dispatch |
| Speech/announcements/audio | A6 / W4.14 | No announcement or audio request |
| Privacy/Consent | Separate canonical authority, not yet available | No classification, consent or redaction decision |

The cursor does not implicitly focus a window, change Workspace selection, acquire pointer capture, activate a semantic action or announce content. Any later focus transfer or action must be a separate typed request and revalidated by its canonical owner.

## 7. Implementation and test boundaries

The owner is synchronous, in-process and in-memory. It performs no filesystem, IPC, network, process, persistence, hardware, platform accessibility API or device operation. It has no callbacks or provider reads. Candidate validation/order derivation occurs before owner-state promotion; state and cursor are promoted together under the owner lock.

Tests use immutable local fixtures and deterministic owner calls. They cover exact OS anchors, hidden ancestors, empty tree rejection, deterministic traversal, non-wrapping boundaries, parent/child/landmark movement, disabled discoverability, exact target refs, tree/cursor revision fencing, generation reset, same-revision replay/conflict, request replay/conflict, receipt eviction/high-water, fallback precedence, multi-instance isolation and configuration bounds.

## 8. Known limits and next work

- This is a reference cursor owner, not a platform screen-reader bridge or accessibility conformance claim.
- BACKPRESSURE is reserved; the current receipt ring evicts oldest retained receipts.
- Caller identity/authentication is outside this in-process contract. Trusted OS owner IDs and refs are configuration inputs, not cryptographic credentials.
- The owner assumes the caller supplies authentic, current, complete snapshots from the canonical tree owner.
- A3.2 live source adapters remain blocked on typed component semantic APIs and a real Privacy/Consent authority.
- A5 must separately review target-owner action APIs, revalidation, authorization, stale target handling and explicit focus-transfer separation before implementing an assistive action bridge.
- A6 remains the separate announcement-intent/audio boundary.

**Decision:** W4.12-A4.1 is accepted as a bounded in-process navigation cursor reference owner only.
