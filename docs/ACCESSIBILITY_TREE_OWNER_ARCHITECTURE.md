# Accessibility Semantic Tree Owner — W4.12-A3.1

**Status:** IMPLEMENTED — bounded synchronous in-process owner  
**Date:** 2026-12-07  
**Contract:** `semantic-tree/1`  
**Scope authority:** `docs/ACCESSIBILITY_TREE_OWNER_SCOPE.md` (A3.0 ACCEPTED)

## 1. Purpose

`runtime/accessibility_tree_owner.py` adds one canonical in-process semantic tree owner over explicitly registered typed source providers. It aggregates complete immutable semantic fragments, applies the A2 validator/reducer, and atomically promotes one full snapshot/event revision. It is a projection authority only; it does not own component content or target actions.

No existing component owner exposes a privacy-approved semantic fragment API. Therefore A3.1 provides the typed provider seam and synthetic/static-public fixtures only. It does not scrape WindowManager/Workspace/Scene/App snapshots or publish dynamic/user-derived values.

## 2. Components

| Component | Responsibility |
|---|---|
| `SemanticSourceFragment` | Immutable exact `SemanticSourceRef`, local roots and `SemanticNodeSnapshot` tuple; every node must bind the same source ref |
| `SemanticSourceProvider` | Narrow protocol: `read_semantic_fragment() -> SemanticSourceFragment`; no generic payload getter or reflection scrape |
| `SemanticSourceBinding` | Trusted constructor-injected source owner/generation, provider, static-public permission, OS-critical trust and approved redacted generic labels |
| `SemanticSourceRegistry` | Immutable sorted tuple of unique source-owner registrations (1–128); no runtime registration mutation |
| `SemanticProjectionAdapter` | Calls only explicitly registered provider methods and enforces disclosure/trust flags |
| `SemanticTreeOwner` | Owns one `SemanticTreeRef`, immutable model state, refresh serialization and atomic snapshot/event promotion |

## 3. Refresh pipeline

1. Acquire `_refresh_lock` to serialize concurrent refresh attempts.
2. Read the current immutable model state under `_state_lock`, then release `_state_lock`.
3. Call each registered provider in deterministic source-owner order. Provider calls occur outside `_state_lock`; each returns one typed immutable fragment.
4. Validate fragment owner identity and exact registered source generation. Foreign owner is rejected; generation mismatch is stale.
5. Enforce publication gate: `STATIC_PUBLIC` requires explicit binding permission; `REDACTED` must use a registered safe generic label; `PRIVACY_FILTERED` is always rejected until a real Privacy/Consent owner can authenticate receipt scope/freshness/revocation; `OS_CRITICAL` requires explicit trusted OS binding.
6. Compare source generation/revision against the prior snapshot. Regressed generation/revision is stale. Changed payload at an unchanged source revision is rejected. Reordered-but-equivalent tuples are normalized before comparison.
7. Merge all fragments into deterministic source/node/root order. Build one complete candidate and validate with `validate_snapshot(candidate, limits)` from A2.
8. Exact unchanged candidate returns DUPLICATE. Otherwise generate one contiguous `SemanticTreeEvent` with exact upserts/removals/source refs and apply through A2 `apply_event`.
9. Promote the complete immutable model state under `_state_lock`. Any provider/validation/quota failure preserves the previous snapshot.

The owner holds `_refresh_lock` while providers are read, but never holds `_state_lock` during provider calls. This serializes refresh calls without blocking readers of the previous immutable snapshot. It does not create a globally atomic cross-owner snapshot; source revisions remain independent.

## 4. Freshness and failure semantics

| Condition | Owner result | State behavior |
|---|---|---|
| Initial complete valid candidate | COMMITTED | Publish revision 0 |
| Exact unchanged fragments | DUPLICATE | Keep same revision |
| Source revision advances | COMMITTED | New tree revision/event; source provenance retained |
| Same source revision, changed payload | REJECTED | Preserve previous snapshot |
| Source revision/generation regresses | STALE | Preserve previous snapshot |
| Registered provider reports wrong owner | REJECTED | Preserve previous snapshot |
| Provider generation differs from registration | STALE | Preserve previous snapshot; new tree generation/registry required |
| Provider raises/unavailable | UNAVAILABLE | Preserve previous snapshot |
| Invalid fragment/tree relation/order | REJECTED | Preserve previous snapshot |
| A2 quota/capacity overflow | BACKPRESSURE | Preserve previous snapshot |
| Privacy-filtered dynamic node, even with opaque receipt | REJECTED | No publication; A3.1 cannot authenticate receipt |

A source generation replacement uses a new registry and a new `SemanticTreeRef` generation/new owner instance. A3.1 does not rebind a node by label, path or index.

## 5. Privacy and trust boundary

- Only `STATIC_PUBLIC` values from bindings explicitly configured `allow_static_public=True` may be published. This is a trusted provider declaration, not an automated content classifier.
- `REDACTED` nodes may publish only an allowlisted generic label and no value, description, actions or announcement payload.
- `PRIVACY_FILTERED` is blocked even when `PrivacyDecisionRef` is non-null. A2 validates only the receipt's shape; A3.1 cannot validate authenticity, scope, freshness or revocation.
- `OS_CRITICAL` requires both A2's OS source identifier rule and an explicit trusted OS binding. The binding itself is trusted constructor configuration, not cryptographic identity proof.
- No dynamic/user-derived content is production-publishable until a separately authorized Privacy/Consent owner exists.

## 6. Bounds and consistency

The registry is limited to 128 providers; each fragment is capped at the A2 hard node/root maximum; the merged tree is validated by A2 default/configured quotas. Event journal/receipts use A2 retention and high-water rules. No silent truncation or partial tree promotion occurs.

Provider reads are sequential, not a simultaneous cross-owner cut. The exact `SemanticSourceRef` set records each owner/object/generation/revision/fragment. A downstream source may advance after another source was read; A3.1 does not claim cross-owner atomicity.

## 7. Concurrency and callbacks

- `_refresh_lock` serializes refresh and candidate construction.
- `_state_lock` protects only current model-state read/promotion.
- Providers are called without `_state_lock`; this is explicitly tested using a separate thread attempting to acquire the state lock during provider execution.
- No UI, target-owner, input, focus, audio or arbitrary callback is invoked under `_state_lock`.
- The owner is synchronous and in-process; it provides no timeout, worker thread, IPC or durability guarantee.

## 8. Tests and maturity

`tests/test_accessibility_tree_owner.py` covers initial/duplicate/changed refresh, source freshness, provider failure, trusted registry, static-public/redacted/privacy-filtered gates, OS-critical trust, multi-provider merge, atomic failure preservation, quota backpressure, provider calls outside state lock, source generation replacement and provenance-only updates.

**Verification:** 25 focused tests passed; the 24-file selected compatibility regression passed 634 tests in 1.45s. `py_compile` passed for the new runtime and test modules.

## 9. Explicit non-goals

- No actual WindowManager/Workspace/DisplayMapping/Theme/Presentation/App component adapters or source scraping.
- No Privacy/Consent authority, receipt authentication, content classification, revocation/expiry, redaction engine or AI-session enforcement.
- No navigation cursor (A4), target action bridge (A5), announcement/Audio output (A6), screen reader or native assistive API.
- No FocusPolicy/InputRouter/IME/device authority.
- No filesystem, real user content, process, IPC/network, persistence, wire format, kernel/VM/GPU/display/hardware or WCAG conformance claim.

A3.1 is a bounded provider seam and in-process tree owner only.
