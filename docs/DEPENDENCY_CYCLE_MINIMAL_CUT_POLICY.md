# Dependency-Cycle Root-Cause and Minimal-Cut Policy

- Status: Normative engineering planning/review policy
- Applies to: architecture, plans, contracts, Runtime ownership, resource lifecycles, implementation sequencing and phase closure.
- Authority: plans/MAINSPACE_MASTER_EXECUTION_PLAN.md remains the sole global ordering authority. This document defines how dependency cycles are diagnosed and resolved; it does not create a parallel schedule.

## 1. Core rule

When two or more problems, owners, contracts or work packages depend on one another in a closed loop, do not expand the plan by adding patches or another layer for every observed symptom.

First identify the causal root and the smallest closed dependency structure that is sufficient to reproduce the loop. Then choose the smallest architectural cut that removes the circular dependency while preserving required behavior.

A phase is not a solution merely because it adds an adapter, retry, callback, cache, duplicated revision, synchronization flag or another work package. It must demonstrate that the causal cycle has been removed rather than relocated.

## 2. Six dependency dimensions

Inspect the dependency types already required by the master plan:

1. import / module dependency;
2. call / control-flow dependency;
3. data / identity / revision dependency;
4. lifecycle / initialization / shutdown dependency;
5. resource / lease / lock / retirement dependency;
6. security / authority / capability dependency.

A cycle may exist in one dimension or across several. Draw the edges with their direction and exact contract. Do not label two components "mutually dependent" without naming the edges and the operation that closes the loop.

## 3. Minimal cycle-core procedure

For each suspected cycle:

1. State the failure or blocked decision precisely. Identify the observable symptom, reproduction or static evidence, and what cannot proceed.
2. Trace causal ownership. For every required fact, identify the one owner that creates it, changes it, revokes it and can authoritatively answer whether it is current.
3. Build the smallest directed cycle. Remove unrelated consumers, optional integrations and downstream consequences. Retain the smallest set of owner/contract nodes and dependency edges that still forms a closed loop.
4. Separate root cause from symptoms. Common root causes include missing canonical identity, duplicated state authority, an owner asking a consumer to validate its own output, callbacks under locks, shared mutable state without a single writer, and a revision/counter that duplicates another authority's counter.
5. Choose a minimal cut. Prefer one or more of:
   - one canonical owner with all other domains consuming immutable projections;
   - a neutral, versioned value contract that removes implementation imports;
   - a one-way capability or immutable receipt issued by the authority;
   - one-way command/event flow with no consumer callback into the producer's internal state;
   - explicit staged reservation → work outside locks → exact revalidation → publication;
   - a stable shared primitive for serialization, without making it a new domain owner.
6. Prove direction after the cut. Re-draw the dependency graph. Show that no owner imports/calls a downstream consumer, that lifecycle transitions do not call back into the producer through a reverse path, and that no duplicate authority or revision counter was introduced.
7. Check the cut did not merely move the cycle. Inspect transitive dependencies and all six dimensions, not only Python imports.
8. Plan implementation only after the design is acyclic. If the smallest cycle cannot yet be cut safely, isolate the blocked boundary and specify what evidence/authority is missing. Do not create speculative implementation phases for every dependent symptom.

## 4. What counts as a valid resolution

A valid resolution states:
- the minimal cycle core (nodes and directed edges);
- the causal root, not just the visible symptoms;
- the selected cut and why it is the smallest safe one;
- the canonical owner and immutable contract after the cut;
- the permitted dependency direction;
- lifecycle ordering for create, activate, revoke, close and replacement;
- lock/gate order and callback boundaries, if relevant;
- bounded state/retention and failure/backpressure behavior;
- what remains independently blocked and why;
- a falsifiable test or static oracle that would detect the old cycle returning.

A cycle may be retained intentionally as a temporal feedback loop (for example request then acknowledgement) only when it is not a mutual ownership/import cycle: the protocol must have one initiator/authority, typed messages, bounded outstanding work, explicit timeout/cancel/replay semantics, and no re-entrant callback into the peer's mutable internals.

## 5. Anti-patch checks

Before accepting a plan or implementation, ask:
- Did we add a second counter for a fact already represented by a canonical revision?
- Did we duplicate state in an adapter and then add synchronization to keep the copies equal?
- Did we add a callback from owner A to B while B already calls A?
- Did we add a Gate around a cycle without removing the ownership dependency?
- Did we split one root defect into several sequential phases that still wait on one another?
- Did we make every consumer depend on a new central coordinator that now owns too many domains?
- Did we move the same ambiguity from application_id to another descriptive string?
- Can a smaller immutable receipt, capability or projection solve the boundary?

If yes, revisit the root and minimal cut before adding work.

## 6. Planning and phase-closure requirements

- Record observations as evidence while a phase is active; consolidate and classify at phase closure.
- At closure, group symptoms by shared root cause, identify the minimal cycle core, and deduplicate follow-up work.
- Schedule root-cause work before dependent integrations. Independent dependency lanes may proceed separately when their contract boundary is stable.
- Do not force independent lanes into an artificial serial chain merely because they share a final integration consumer.
- The master plan must contain one global NEXT candidate. Subplans may describe parallel prerequisites but cannot create competing global NEXT items.
- Reopen an accepted phase only when new evidence materially changes its causal model or falsifies its acceptance oracle.

## 7. W4.15-A3.7 application

The AppInstance/frame issue is not solved by adding AppInstanceRef fields to SceneFrame, Presentation, AssetAsync, GlyphMasks and the compositor independently. The minimal authority structure is:
- GraphApplicationSupervisor is the sole issuer/revoker of AppInstanceRef-bound frame-source capability.
- FramePublicationAuthority assigns per-instance frame_source_revision and creates immutable frame publication envelopes from that capability and a trusted coordinate-space snapshot.
- Presentation, asset/glyph preparation, Shell visual catalog and compositor consume the immutable envelope; none becomes a second lifecycle or frame-revision authority.
- Lifecycle source and frame publication share a short serialization Gate for lifecycle transitions/publication. The Gate is infrastructure only, not another owner. Callbacks and rendering never run while it is held.
- The frame authority consumes a neutral capability contract; it does not call back into GraphApplicationSupervisor. GraphApplicationSupervisor does not import SceneFrame, Presentation, Shell or asset implementations.
- Shell supplies an immutable coordinate-space snapshot later; frame publication does not call Shell to discover geometry. The exact snapshot identity is carried forward and revalidated by the eventual consumer.

The detailed contract and evidence are in docs/FRAME_PUBLICATION_AUTHORITY_CONTRACT.md and the W4.15-A3.7 acceptance record.
