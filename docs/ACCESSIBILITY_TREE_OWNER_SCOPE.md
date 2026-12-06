# W4.12-A3.0 — Semantic Tree Owner / Source Projection Scope Review

**Status:** ACCEPTED — static source/API review only  
**Date:** 2026-12-07  
**Prerequisite:** W4.12-A2 pure in-memory semantic tree model accepted  
**Next:** W4.12-A3.1 bounded in-process semantic tree owner and provider adapter

## 1. Review decision

A3.1 may introduce one in-process canonical semantic-tree owner that consumes explicitly supplied immutable semantic fragments. It must not infer semantic content by scraping arbitrary owner snapshots, UI labels, scene geometry or application payloads. The owner is an aggregator/projection authority only; component owners retain their source data and target owners retain action authority.

Existing source APIs are not yet general semantic-fragment providers. They expose domain snapshots, not privacy-approved accessibility projections. A3.1 therefore starts with a typed provider boundary and deterministic synthetic/static-public fixtures. It must not claim production component coverage or publish dynamic/user-derived values until a separately authorized Privacy/Consent owner can validate decision provenance, scope, freshness and revocation.

## 2. Source/API inventory

| Existing owner / source | Available API/evidence | What it can safely contribute to A3.1 | Gap / restriction |
|---|---|---|---|
| WindowManager | `WindowManagerService.snapshot() -> WindowManagerState` | Typed window identity/state as a future source input after an explicit semantic projection adapter is approved | No canonical accessibility names/roles/actions or privacy-filtered fragment API; do not scrape internal records into user-facing labels |
| WorkspaceService | `WorkspaceService.snapshot() -> WorkspaceSnapshot` | Stable Workspace refs/revisions for future projection binding | Snapshot is domain state, not an approved semantic fragment; names/metadata need privacy classification before publication |
| DisplayMappingProvider | provider `snapshot()` / exact `DisplayMappingSnapshot` | Mapping identity/revision as context/provenance only | Geometry is advisory and must never define semantic identity/order; no accessible label provider |
| FocusPolicy | `FocusPolicy.snapshot() -> FocusPolicySnapshot` | Focus state may later inform typed state only through an explicit policy-approved projection | FocusPolicy remains sole keyboard-focus owner; accessibility cursor cannot mutate or mirror focus implicitly |
| ShellComposition | `ShellCompositionCoordinator.snapshot()` | Shell composition revision/context may later fence a projection | Composition state is not a semantic tree and COMMITTED is not physical visibility |
| ApplicationSupervisor | `lifecycle_snapshot()` | Lifecycle availability can inform a future generic unavailable state | App lifecycle metadata is not app content, accessible labels or consent; no process inspection |
| Theme | resolved semantic/state token structures and `ThemeStateSemantics` | Safe visual-state hints only where an explicit mapping exists | Theme semantics are not global node identity, source provenance, or an accessibility provider |
| Presentation / Scene | scene semantics and prepared presentation metadata | Possible future source adapter after explicit privacy/identity contract | No canonical cross-owner tree; pixel bounds/order cannot define logical navigation; LKG cannot override privacy freshness |
| Privacy/Consent | No canonical runtime owner found in inspected runtime | None; only the A2 opaque structural receipt envelope exists | No receipt authentication, classification, scope, expiry, revocation, redaction fan-out or AI-session enforcement |

## 3. A3.1 architecture boundary

A3.1 may implement:

1. `SemanticTreeOwner`: owns exactly one tree identity/generation, current immutable snapshot/revision and bounded event/receipt state by composing the accepted A2 pure model.
2. `SemanticSourceProvider` protocol: returns an immutable, typed source fragment for an explicitly requested source identity; no generic `getattr`, reflection scrape or raw payload API.
3. `SemanticSourceRegistry`: trusted registration mapping source-owner identity to provider instance and declared source generation. Registration identity is injected by trusted construction; fragment self-assertion alone is not authentication.
4. `SemanticProjectionAdapter`: converts only explicit allowlisted typed fields into A2 `SemanticNodeSnapshot` values. It cannot read arbitrary source payload or call target action APIs.
5. `refresh()` / `publish()` operation: captures provider fragments, validates exact owner/generation/revision and quotas, builds a complete candidate tree, validates it with A2, then atomically promotes one immutable snapshot and contiguous event receipt. Any provider failure/stale generation/malformed fragment/backpressure preserves the previous non-sensitive snapshot; privacy freshness failure must not preserve stale sensitive values.

No external callbacks or provider calls may execute while the tree owner's state lock is held. Provider reads occur before candidate promotion; source revisions remain independent and cannot be described as a globally atomic cross-owner snapshot. The resulting tree records exact source refs and must expose source freshness limitations.

## 4. Privacy publication gate

- `STATIC_PUBLIC` is permitted only for genuinely static, non-user-derived labels whose source is explicitly trusted to make that declaration.
- `REDACTED` may publish a safe generic label and no value, description, action or announcement payload.
- `PRIVACY_FILTERED` remains structurally supported by A2, but A3.1 cannot treat a `PrivacyDecisionRef` as authenticated permission. No dynamic/user-derived content may be published merely because the reference is non-null.
- Until a canonical Privacy/Consent owner exists, production source providers must return only static-public or redacted projections. Any uncertain classification/consent fails closed.
- A3.1 does not implement or impersonate Privacy/Consent; that dependency is a separate future work package and release gate.

## 5. Failure, consistency and resource rules

- Owner generation changes require a new tree generation or authoritative rebuild; no identity rebinding by label/path/index.
- Source generation mismatch, stale revision, provider absence, malformed candidate or quota overflow rejects the whole candidate; no partial tree promotion.
- Provider calls are outside the tree state lock. One owner-local lock serializes promotion/revision/event receipt updates.
- Exact duplicate refresh/replay is idempotent; conflicting same identity/revision rejects; event tails must be contiguous; GAP/STALE requires a full authoritative rebuild.
- Existing A2 finite node/depth/source/relation/action/text/event/receipt quotas remain the hard bounds; A3 may tighten them but cannot exceed A2 hard maxima.
- The owner does not promise cross-owner atomicity, durable persistence, cross-process recovery or real-time latency.
- Tree publication does not move keyboard focus, accessibility cursor, visual presentation or application state.

## 6. Exact A3.1 implementation allowlist

- `runtime/accessibility_tree_owner.py` (new)
- `tests/test_accessibility_tree_owner.py` (new)
- `docs/ACCESSIBILITY_TREE_OWNER_ARCHITECTURE.md` (new)
- `records/W4_12_A3_1_SEMANTIC_TREE_OWNER_ACCEPTANCE_2026-12-07.md` (new)
- `plans/MAINSPACE_ACCESSIBILITY_PLAN.md`
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
- `PROJECT_STATUS.md`
- `docs/README.md`
- `records/README.md`

No edits to A2 model, shared contracts, existing canonical owners, existing tests or unrelated modules. If implementation discovers that the allowlist is insufficient, stop and perform a separate scope review before expanding it.

## 7. A3.1 acceptance matrix

- Trusted source registry rejects duplicate/foreign/unregistered owner identities and stale generations.
- Provider returns immutable, typed, bounded fragments; mutable caller collections and malformed identities reject.
- Full candidate tree is validated through A2; no partial promotion on any provider or validation failure.
- Exact source refs/revisions are retained; mixed source revisions are disclosed as independent snapshots, not globally atomic state.
- Duplicate refresh/event replay, conflicting identity, stale source, event GAP/STALE, generation reset and receipt eviction are deterministic.
- Provider calls never occur under owner state lock; no external callback occurs during promotion.
- Static-public and redacted projections work; dynamic/user-derived data is blocked absent an authenticated Privacy/Consent authority.
- A2 hard quotas remain enforced; backpressure/failure preserves safe prior state.
- Owner has no keyboard-focus, navigation-cursor, action-dispatch, input-device, audio, process, filesystem, IPC, persistence or hardware authority.

## 8. Explicit non-goals

No actual component scraping/adapters, real privacy decision verification, content classification/consent/revocation, navigation cursor (A4), assistive action bridge (A5), announcement output (A6), screen reader/native accessibility bridge, InputRouter/W4.13, Audio/W4.14, IPC/wire format/persistence, process/device/kernel/VM/GPU/display/hardware integration or WCAG/platform conformance claim.
