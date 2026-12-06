# Shell Composition Coordinator — W4.11-D3F1

**Maturity:** ACCEPTED — bounded pure-software, in-process owner
**Contract:** `shell-composition/1` (additive to `spatial/1`)
**Implementation:** `runtime/shell_composition.py`
**Tests:** `tests/test_shell_composition.py`

## 1. Responsibility and explicit maturity boundary

`ShellCompositionCoordinator` is the in-process owner for immutable, committed Shell composition snapshots. The first implementation slice coordinates complete WindowManager App-window projections per display, binds each candidate to one exact available `DisplayMappingSnapshot`, owns a global composition revision and fences transaction replay.

This implementation does **not** yet model or place SystemRail, SystemTray or SystemRecovery geometry. The current shared contracts do not provide typed OS-surface bounds/layout data or a canonical numeric z-order model. It does not invent either. `ShellCompositionPolicySnapshot` binds the trusted Shell owner/generation, surface-catalog revision, composition-policy revision and an already accepted Shell `FocusScopeSnapshot`; the accepted focus scope is published with a committed composition snapshot. This is not a replacement for the Shell surface catalog, FocusPolicy arbitration, Accessibility semantic tree or PresentationSupervisor.

A COMMITTED acknowledgement means only that this in-process owner validated and promoted the complete candidate in memory. It does not claim pixel rendering, hit-test publication, physical visibility, App frame/LKG promotion, privacy enforcement or cross-owner atomicity.

## 2. Public values

### `ShellCompositionLimits`

- `max_windows_per_display`: default 64; cannot exceed 64.
- `max_displays`: default 16; cannot exceed 16.
- `max_receipts`: default 256; cannot exceed 256.
- Every limit is a positive integer; booleans are rejected.

An over-capacity per-display candidate is rejected with `BACKPRESSURE`; it is never truncated. Receipt storage evicts the oldest retained receipt at capacity, while the transaction sequence high-water mark remains. Therefore an evicted old sequence is `STALE` and is never re-executed.

### `ShellCompositionPolicySnapshot`

Frozen input supplied by the trusted in-process Shell policy/catalog adapter:

- Shell owner ID and owner generation;
- positive surface-catalog revision;
- positive composition-policy revision;
- exact `FocusScopeSnapshot` owned by the same Shell owner/generation.

`update_policy()` permits monotonic catalog, composition-policy and focus-scope revisions. Shell owner identity/generation rotation requires constructing a new coordinator. A changed focus scope must advance its own revision. A transaction must bind the currently accepted catalog and composition-policy revisions.

### `ShellDisplayComposition` and `ShellCompositionSnapshot`

A display entry retains the exact DisplayMappingRef/provider generation/revision, WindowManager owner/generation/source revision, catalog/policy revisions and the complete sorted projection tuple. The top-level snapshot carries one global monotonically increasing `composition_revision`, the latest committed transaction, the sorted display entries and the accepted Shell focus scope.

A transaction replaces one display entry while retaining other entries from the same owner/policy generation domain. A WindowManager owner-generation rotation, DisplayMapping provider-generation rotation or global catalog/composition-policy revision change clears incompatible old display entries before the new candidate is promoted. The global composition revision itself never resets.

## 3. Input and complete-candidate derivation

The coordinator consumes:

1. one immutable `WindowManagerState`;
2. one exact `DisplayMappingSnapshot`;
3. one caller transaction envelope created against the coordinator's current Shell policy snapshot.

`WindowManagerService._update_result()` is intentionally not used: it may contain only changed windows. The coordinator derives its candidate directly from **all** `WindowManagerState.windows` whose `WindowRecord.geometry.mapping` equals the exact target `DisplayMappingRef`. It includes hidden, minimized, preparing, closing, failed and inactive-workspace windows; eligibility is recomputed using `WindowManagerState.is_composition_eligible()`. It sorts by `(WindowRef.owner_id, window_id, generation)`. An empty set is valid, including initial source revision zero.

Before deriving projections it verifies the mapping owner equals `WindowManagerState.display_owner`, the exact reference exists in `WindowManagerState.mappings`, the provider snapshot uses that reference, and viewport/safe-area geometry use the same mapping. It validates all records in the source snapshot against the canonical WindowManager, App runtime, Workspace and DisplayMapping identities. Duplicate WindowRefs, malformed records, missing Workspace membership and mixed/foreign identities fail closed. Each emitted `WindowProjection` carries the same source revision and exact mapping.

At most 64 windows are admitted per display. If a custom WindowManagerState exceeds this bound, the candidate returns `BACKPRESSURE`; no first-64 truncation or partial publication occurs. Mapping `available=False` returns `UNAVAILABLE` and preserves the previous committed snapshot.

The source snapshots are trusted in-process owner-adapter inputs. Owner IDs/generations and revisions are identity/freshness bindings, not cryptographic authentication or capabilities. The coordinator cannot prove that a supplied WindowManagerState is the latest live state and does not claim cross-owner atomicity.

## 4. Transaction creation and fingerprint

`make_transaction_ref()` creates a `ShellCompositionTransactionRef` with the frozen D3F0A field order and computes its fingerprint from the complete derived candidate. `submit()` independently derives the candidate and recomputes the fingerprint; caller-supplied partial tuples or asserted fingerprints are never treated as complete state.

Canonical fingerprint input includes:

- contract version, transaction ID, transaction sequence and idempotency key;
- Shell owner ID/generation, surface-catalog revision and composition-policy revision;
- WindowManager owner ID/generation, source revision and active WorkspaceRef;
- exact DisplayMappingRef, provider owner generation and provider revision;
- every deterministically sorted projection: WindowRef, AppInstanceRef, WorkspaceRef, logical geometry and mapping, lifecycle, visibility, App runtime state and recomputed composition eligibility.

Encoding is UTF-8 JSON with sorted keys, compact separators, `ensure_ascii=False` and `allow_nan=False`; SHA-256 is lowercase hexadecimal. No files, databases, network, subprocesses, timers or external callbacks are used.

## 5. Replay, freshness and atomic promotion

- Exact retained transaction reference/fingerprint returns `DUPLICATE` with its original composition revision and no second promotion.
- A retained transaction ID or idempotency key reused with conflicting bindings is `REJECTED`.
- New transaction sequences must strictly exceed one Shell-owner-generation high-water mark shared across displays; gaps are allowed.
- A sequence at/below high-water without an exact retained receipt is `STALE`, including after its receipt was evicted.
- Retained receipts are bounded to 256. Collision detection is limited to the retained window; a previously evicted key paired with a new higher sequence is a new transaction by the frozen contract.
- WindowManager source revision cannot regress within a WindowManager owner generation. A higher WindowManager owner generation is accepted as a new source epoch and clears old-generation display entries; owner identity cannot change within one coordinator lifetime.
- DisplayMapping provider owner generation/revision cannot regress within a provider generation. Mapping reference generation cannot regress within the same provider generation. Provider-generation rotation requires a fresh exact snapshot, resets its revision domain and clears old display entries from that provider generation.
- The same WindowManager source revision and DisplayMapping provider revision may support separate display transactions when their exact references match.
- The global `composition_revision` increments exactly once for each newly committed candidate. Rejected, stale, unavailable, duplicate and backpressured transactions do not increment it.
- Candidate construction/validation precedes publication. Under one in-process `RLock`, the owner replaces the immutable snapshot and advances replay/freshness state together. No external owner callback is invoked under the lock.
- Failure preserves the prior committed snapshot and composition revision.

Independent revision domains remain independent: Shell composition revision, WindowManager source revision/generation, DisplayMapping provider revision/generation, Shell catalog/policy revisions, FocusScope revision and PresentationSupervisor frame generation.

## 6. Focus and presentation boundaries

The accepted `FocusScopeSnapshot` supplied in `ShellCompositionPolicySnapshot` is copied into the committed Shell composition snapshot. `FocusPolicy` remains the sole keyboard-focus arbiter; this coordinator does not select a current focus target, grant focus, route keyboard input or capture pointers. InputRouter/modal pointer-routing integration remains W4.13.

The coordinator does not submit SceneFrames, manage App last-known-good frames, decode assets, rasterize pixels, publish Accessibility semantic trees, enforce privacy/consent generations or communicate with DisplayBroker. PresentationSupervisor, SceneGraph, Accessibility and privacy remain separate owners and later integration gates.

## 7. Failure outcomes

| Outcome | Meaning in this owner |
|---|---|
| COMMITTED | Complete candidate promoted in Shell memory |
| DUPLICATE | Exact retained retry; original composition revision returned |
| REJECTED | Malformed, inconsistent, foreign, duplicate-identity or fingerprint-invalid input |
| STALE | Owner/policy/source/mapping/sequence freshness regressed or no longer matches |
| UNAVAILABLE | Exact mapping exists but is marked unavailable |
| BACKPRESSURE | Per-display candidate or retained display capacity exceeds its bound |

All non-commit outcomes preserve the previous composition snapshot and revision. Acknowledgements are `ShellCompositionAck`, not `WindowProjectionAck` and not a presentation receipt.

## 8. Verification and exclusions

D3F1 is pure in-memory software only. It changes no WindowManager, Workspace, DisplayMapping, Capability Policy, FocusPolicy, PresentationSupervisor, SceneGraph, DisplayBroker, InputRouter or Accessibility implementation. It performs no filesystem/persistence, IPC, process/network, physical display probing, compositor, rasterizer, GPU, DRM/KMS, driver, kernel, VM/Guest or hardware operation.

Acceptance commands and exact results are recorded in `records/W4_11_D3F1_SHELL_COMPOSITION_ACCEPTANCE_2026-12-07.md`.
