# Cross-domain State Contract Extraction Scope

**Status:** PROPOSAL / STATIC INVENTORY SCOPE ONLY  
**Candidate:** STATE-CONTRACT-A0  
**Authority:** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md  
**Related review:** records/EXTERNAL_MAINSPACE_ARCHITECTURE_REVIEW_DISPOSITION_2026-12-08.md  
**Implementation status:** NOT AUTHORIZED  
**Global ordering:** Does not change the current global NEXT candidate W4.14-A1.

## 1. Purpose

Determine whether Mainspace has a genuinely cross-domain state-contract vocabulary that should be extracted into a neutral foundation layer.

The target is not to make every subsystem use one universal state object. The target is to identify which semantics are truly shared, which are domain-specific, and how authority, freshness, revocation and provenance remain verifiable across subsystem boundaries.

This scope exists because several domains use related concepts—owner, identity, generation, revision, sequence, epoch, cursor, fence, receipt and provenance—while the current shared primitives may be placed inside a domain-specific contract module. Naming similarity alone is not proof of semantic equivalence.

## 2. Questions to answer

1. Which types identify an owner, an owner instance, a domain object, a stream, a device, a request or a transaction?
2. Which generation counters belong to distinct identity domains and must never be compared or substituted?
3. Which revisions describe canonical owner state, source state, projections, policies, mappings, schemas or content?
4. Which counters are monotonic sequences, replay high-water marks, cursors, epochs or fence prefixes?
5. Who creates each stamp, who validates it, who may revoke it, and which consumers rely on it?
6. Which facts are process-local only, and which claim durable or cross-process meaning?
7. Which provenance records identify source facts, derived decisions, observations, or proposed changes?
8. Can any existing primitive be moved to a neutral leaf module without changing meaning, import direction, public API or compatibility?
9. Which domain-specific semantics must remain separate even if they share a common identity envelope?

## 3. Read-only inventory scope

Inspect, without editing:

- Runtime modules and their imports, public exports, dataclasses, protocols and call sites.
- Existing domain contract documents under docs/ and architecture principles under DESIGN.md/design/.
- Relevant plans and acceptance records that define lifecycle, replay, freshness, revocation and compatibility.
- Existing tests that assert identity-domain separation, generation high-water, revision freshness, duplicate/stale handling, fence ordering and provenance.

Search terms are discovery aids, not a closed vocabulary:
owner, owner_id, owner_generation, instance_id, identity, generation, revision, source_revision, sequence, epoch, cursor, high_water, fence, receipt, stamp, provenance, decision_record, ChangeSet, transaction, mapping, target_generation, stream_generation.

Do not assume every match is a state contract. Classify each occurrence by semantics and lifecycle.

## 4. Required inventory fields

For each candidate type or field, record:

| Field | Meaning |
|---|---|
| Domain / module | Current owning subsystem and source location |
| Type / field | Exact symbol and field name |
| Semantic class | Owner identity, instance identity, object identity, generation, revision, sequence, cursor, fence, provenance, decision, change |
| Canonical owner | Component allowed to issue or publish the fact |
| Scope | Process, owner instance, object, device, stream, transaction, graph, policy, content, etc. |
| Creation | Who creates it and under what transition |
| Monotonicity | Whether it must increase, remain stable, or is opaque |
| Freshness | Exact comparison rules and source revision |
| Revocation | What invalidates it and how consumers learn |
| Replay | Duplicate, stale, gap, conflict and high-water behavior |
| Persistence | In-process, serialized, durable, cross-process, or unspecified |
| Consumers | Exact readers, validators and adapters |
| Compatibility | Legacy fields, positional APIs, projections and migration constraints |
| Evidence | Source/test/document references and unresolved assumptions |

## 5. Semantic classes that must remain distinguishable

The inventory must explicitly test these distinctions:

- Owner identity vs owner instance identity.
- Owner generation vs domain object generation.
- State revision vs source revision vs projection revision.
- Revision vs event sequence vs transaction sequence.
- Sequence high-water vs read cursor vs acknowledgement cursor.
- Fence generation vs fence sequence vs delivered-prefix acknowledgement.
- Device generation vs stream generation vs Seat/session generation.
- Provenance of an input fact vs provenance of a derived decision.
- Immutable state snapshot vs mutable owner vs detached projection/cache.
- Process-local reservation/token vs durable lease/epoch.

A candidate common primitive may represent only the genuinely common envelope. Domain-specific values and their transition rules remain in their owning domain.

## 6. Import and ownership constraints

Any future neutral module must:

1. Be a leaf dependency with no imports from Input, Spatial, WindowManager, ResMgr, Graph, Audio or other domain owners.
2. Contain value types and validation only; it must not become a global mutable state manager or global lock.
3. Avoid owning domain lifecycle, sequence allocation, fence delivery, persistence or policy decisions.
4. Preserve domain-specific typed wrappers where the same field shape has different semantics.
5. Avoid cycles and preserve existing public import paths through explicit compatibility exports/adapters where required.
6. Never make a generic stamp sufficient proof of authorization; authority and policy remain with the owning subsystem.

Potential module names such as runtime/state_contracts.py are placeholders only. The final package location must follow the import graph and existing contract layout, not be pre-decided by this scope.

## 7. Acceptance criteria for A0

A0 is complete only when it delivers:

1. A source-backed inventory of all in-scope occurrences, not a hand-picked sample.
2. A semantic classification for each candidate field/type.
3. An explicit list of non-equivalent concepts that must remain separate.
4. A dependency/import graph showing which modules can depend on a neutral foundation.
5. A compatibility matrix for public constructors, serialization, legacy projections and consumers.
6. A candidate minimal shared vocabulary, with each proposed field justified by at least two independent domains.
7. A no-extraction list for domain-specific lifecycles and counters.
8. A migration sequence that starts with one low-risk consumer and retains legacy adapters.
9. A bounded test strategy for exact identity, stale generation, revision freshness, replay, revocation and provenance.
10. A list of unresolved questions and a recommendation: extract, retain local, or defer.

A0 is a static review. It must not modify Runtime, tests, schemas, public APIs or existing shared contracts. It does not run tests unless a separately approved test-only evidence check is required.

## 8. Candidate later slices (not authorized)

- **A1 — Neutral shared value contract:** only after A0 demonstrates a minimal semantic intersection and exact module/import boundary.
- **A2 — First consumer migration:** one low-risk domain, with compatibility exports and exact tests.
- **A3 — Cross-domain conformance:** add a second independent consumer and prove the shared primitive does not erase domain distinctions.
- **Graph Text consumer:** only after W2 CAS/storage and W3.12 schema/read-write dependencies are satisfied; Graph Text must retain its own schema, revision and ChangeSet semantics.

No bulk migration of a presumed 26-file set is authorized. The count and candidate list must come from A0 evidence.

## 9. Explicit exclusions

- No universal State object or global revision counter.
- No automatic rename of owner_generation/source_revision/target_generation fields.
- No Runtime or test changes.
- No schema freeze or migration.
- No persistence, WAL, cross-process transaction or distributed consistency claims.
- No replacement of domain-specific owner, sequence, cursor, fence or receipt contracts.
- No changes to W4.13 accepted Input boundaries.
- No change to W4.14-A1 or current global NEXT.
- No commit/push.

## 10. Scheduling gate

This is a proposal for a future static review, not an active work package. Before execution, the master plan must compare its dependency value against W4.14-A1, W1.13 remainder, W2/W3 prerequisites and W3.12 Graph Text GT0. Only the master plan may assign its global order. A0 requires a separate explicit authorization before starting.
