# Accessibility Navigation Cursor Scope — W4.12-A4.0

**Status:** ACCEPTED — static owner/API scope review only  
**Date:** 2026-12-07  
**Next:** W4.12-A4.1 — bounded in-process Accessibility Navigation cursor owner

## 1. Decision

A4.1 may introduce one independent Accessibility Navigation owner consuming immutable `SemanticTreeSnapshot` values from A3.1. It owns only semantic exploration position and deterministic traversal. It does not own keyboard focus, pointer capture, visual selection, application state, target actions or speech output.

A4.1 must not modify the accepted A2 semantic model, A3.1 tree owner, W4.11 FocusPolicy, W4.13 InputRouter or existing component owners. Tree snapshots are supplied explicitly by a trusted caller; no nested owner calls or global transaction claim.

## 2. Existing source/API evidence

- A2 provides immutable `SemanticTreeSnapshot`, `SemanticNodeSnapshot`, `SemanticNodeRef`, `SemanticTreeRef`, logical `order_key`, typed children/relations and `HIDDEN_FROM_NAVIGATION` state. It validates reachability, deterministic order, generation identity and finite quotas.
- A3.1 provides `SemanticTreeOwner.snapshot() -> SemanticTreeSnapshot | None` and immutable model state. It promotes complete candidates and preserves prior snapshots on provider failure. Its internal event journal is bounded but it has no public event-batch/cursor API; A4.1 therefore uses explicit full-snapshot refresh/rebase, not direct private journal access.
- W4.11 FocusPolicy is the sole keyboard-focus arbiter and consumes exact WM + Shell scope. Accessibility navigation cannot call or mutate it implicitly.
- W4.13 InputRouter owns raw/normalized device events, pointer capture, keyboard/touch/switch device identity and IME. A4.1 accepts typed semantic navigation requests only.
- Target component owners retain activation/value/scroll/dismiss authority. A4.1 emits no target action request; that is A5.
- Audio/W4.14 owns speech synthesis and device output. A4.1 emits no announcement or audio request; that is A6.

Static runtime search found no existing `AccessibilityCursor`, navigation traversal owner or cursor event journal. `SemanticNodeState.CURRENT` is a semantic source state and must not be repurposed as the navigation cursor.

## 3. A4.1 owner boundary

A4.1 may implement:

1. `AccessibilityCursorRef`: owner-scoped cursor identity and generation.
2. `AccessibilityCursorSnapshot`: cursor revision, exact tree ref/revision, current node and trusted safe anchor.
3. `NavigationCommand` and `NavigationRequest`: typed `NEXT`, `PREVIOUS`, `PARENT`, `FIRST_CHILD`, `NEXT_LANDMARK`, `PREVIOUS_LANDMARK`, `FIRST`, `LAST`, `HOME`, `END`, and explicit `MOVE_TO_NODE` operations, each bound to cursor/tree revisions and idempotency identity.
4. `NavigationOutcome`: `MOVED`, `DUPLICATE`, `AT_BOUNDARY`, `REJECTED`, `STALE`, `UNAVAILABLE`, `BACKPRESSURE`.
5. `AccessibilityNavigationOwner`: deterministic traversal and bounded receipt/high-water handling over one immutable tree snapshot.

The owner receives snapshots explicitly via `update_tree(snapshot)`; it does not call `SemanticTreeOwner` while holding its own lock. This preserves the single-owner lock boundary and makes source revision provenance visible.

## 4. Traversal contract

- Traversal is deterministic depth-first pre-order using exact `roots` and each node's ordered `children`; it never sorts by pixel bounds, z-order, visual animation or screen coordinates.
- Nodes marked `HIDDEN_FROM_NAVIGATION` and `SEPARATOR` are skipped. Disabled controls remain discoverable but activation availability is outside A4.1.
- `LANDMARK`, `HEADING`, `TEXT`, interactive controls, lists/menus, dialogs, status/progress and structured content are navigable when not hidden. `ROOT`/`GROUP`/`ROW`/`CELL`/`GENERIC` remain navigable only when they carry an explicit landmark or meaningful child structure; exact predicate is frozen in A4.1 tests.
- `NEXT`/`PREVIOUS` do not wrap. At either end return `AT_BOUNDARY` and preserve the cursor.
- `PARENT` selects the nearest navigable ancestor; `FIRST_CHILD` selects the first navigable direct child; landmark traversal skips non-landmarks.
- Required OS landmarks are supplied as exact trusted `SemanticNodeRef` values at owner construction, not inferred from labels. `SystemRail`, `SystemTray` and recovery landmarks remain reachable. A missing required anchor makes initial navigation unavailable or rejects a replacement snapshot; the owner never fabricates an OS landmark.

## 5. Cursor/tree revision and fallback

- Cursor stores exact `SemanticTreeRef` and `tree_revision` plus its own independent `cursor_revision`.
- If an updated snapshot has the same tree generation and current node still exists and is navigable, preserve that exact `SemanticNodeRef`; update the bound tree revision.
- If current node disappears or becomes hidden, fallback order is: nearest surviving navigable ancestor from the prior tree, next logical navigable node after the prior position, previous logical navigable node, then configured safe OS landmark.
- If tree generation changes, never rebind by same label/path/index. Reset to the exact configured safe OS landmark; if absent, publish unavailable cursor state.
- A request with stale cursor revision, tree ref or tree revision returns `STALE`; caller must refresh from the latest full snapshot and retry with a new request identity.
- Duplicate request ID with identical payload is idempotent; conflicting reuse rejects; retained receipts and high-water are bounded. No persistence/restart recovery.

## 6. Authority separation

- Moving the accessibility cursor does not move keyboard focus, alter `WindowManagerState`, change selected Workspace, change visual selection, acquire pointer capture, or activate an action.
- A later explicit activation belongs to A5 and must be revalidated by the target owner. Any requested keyboard focus transfer is a separate FocusPolicy request/ack.
- A4.1 does not consume raw key/touch/switch events; W4.13 converts input into typed navigation commands.
- A4.1 does not emit speech; A6 creates privacy-filtered announcement intents for Audio/W4.14.

## 7. Exact A4.1 implementation allowlist

- `runtime/accessibility_navigation.py` (new)
- `tests/test_accessibility_navigation.py` (new)
- `docs/ACCESSIBILITY_NAVIGATION_ARCHITECTURE.md` (new)
- `records/W4_12_A4_1_ACCESSIBILITY_NAVIGATION_ACCEPTANCE_2026-12-07.md` (new)
- `plans/MAINSPACE_ACCESSIBILITY_PLAN.md`
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
- `PROJECT_STATUS.md`
- `docs/README.md`
- `records/README.md`

No edits to A2 semantic model, A3.1 tree owner, FocusPolicy, InputRouter, WindowManager, existing contracts or existing tests. A4.1 is a pure in-process cursor owner with explicit immutable snapshot input and deterministic offline tests only.

## 8. A4.1 acceptance matrix

- Cursor identity/generation/revision is independent from tree revision and FocusPolicy.
- Deterministic logical traversal, non-wrapping boundaries, parent/child and landmark navigation.
- Hidden/separator skip; disabled nodes remain discoverable; no action side effects.
- Exact node identity preservation; deterministic fallback when a node disappears or becomes hidden.
- Tree-generation replacement never rebinds by label/path/index; safe OS anchor required.
- Stale tree/cursor requests reject; exact replay duplicate; conflict rejects; bounded receipts/high-water.
- Provider failure/invalid tree update leaves prior safe cursor/tree binding intact or publishes unavailable without fabricating nodes.
- Required OS landmarks remain reachable; missing anchor fails closed.
- No FocusPolicy, InputRouter, target owner, Audio, filesystem, IPC, process, persistence or hardware operation.

## 9. Explicit non-goals

No semantic action dispatch (A5), announcement/audio output (A6), actual source adapters (A3.2), Privacy/Consent authority, real screen reader/native assistive bridge, raw device events, FocusPolicy mutation, visual/pointer selection, IPC/persistence, platform conformance or hardware.

**Decision:** A4.0 ACCEPTED. A4.1 is unblocked only within the exact allowlist above.
