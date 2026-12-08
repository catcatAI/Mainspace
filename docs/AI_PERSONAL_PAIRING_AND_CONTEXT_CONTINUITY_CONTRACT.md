# AI Personal Pairing and Context Continuity Contract

- Status: W5.0 — SPECIFIED design foundation; Runtime implementation not authorized
- Scope: one human user profile ↔ one stable primary Personal AI identity; context continuity across conversations, sessions and execution-model changes.
- Authority: plans/MAINSPACE_MASTER_EXECUTION_PLAN.md controls global order. This contract defines a foundational W5 architecture dependency, not a second execution schedule.

## 1. Core product invariant

For an individual user profile, Mainspace establishes exactly one primary Personal AI identity. That pair is the durable root of the user's personal AI relationship and context continuity.

The invariant is **one user profile ↔ one primary Personal AI identity**, not one conversation ↔ one model process. Multiple conversations, tasks and temporary delegated agents may exist under the pair, but they do not create additional personal AI identities or independent personal-memory roots.

A multi-user environment creates a separate pair for each user profile. One Personal AI identity is never silently shared across users. Shared collaboration is a separate explicitly scoped collaboration context.

This is a foundational prerequisite. Multi-agent delegation, multi-user collaboration, model/provider switching and AI identity replacement are designed on top of this one-to-one baseline, not used to compensate for a broken baseline.

## 2. Identity domains — do not conflate them

The architecture must distinguish:

1. **UserProfileRef** — exact authenticated Mainspace user/profile identity and generation.
2. **PersonalAIRef** — stable identity of the user's primary AI relationship, independent of the underlying model/provider/runtime.
3. **PersonalPairRef** — exact binding of one UserProfileRef to one PersonalAIRef, with its own generation and lifecycle.
4. **ConversationRef** — one conversation/thread under the pair. A conversation is not the owner of all personal context.
5. **Task/WorkRef** — an ongoing task or project state owned by its appropriate workspace/task authority and linked to the pair when authorized.
6. **AgentExecutionRef** — a temporary delegated worker execution, scoped to a task and pair, not a new personal AI identity.
7. **ModelExecutionRef** — a specific provider/model/runtime execution and version. It is replaceable and is not PersonalAIRef.
8. **ContextSnapshotRef** — an immutable, versioned, provenance-bearing context projection assembled for a particular inference or action.

Display names, email addresses, provider names, model names, conversation titles and descriptive application IDs are not canonical identity keys.

## 3. Ownership and one-way dependency direction

- User/profile authority authenticates UserProfileRef and controls profile lifecycle.
- PersonalPairAuthority creates, activates, suspends, revokes and replaces the exact PersonalPairRef. It enforces one active primary pair per UserProfileRef generation and prevents one PersonalAIRef from being bound to multiple user profiles.
- PersonalContextAuthority owns canonical personal context records, approved memory, context revisions and provenance under the exact PersonalPairRef.
- ConversationAuthority owns conversation messages/order/drafts and links each personal conversation to the exact pair. It does not become the sole owner of personal memory.
- Task/workspace authorities own task state; PersonalContextAuthority stores only approved references/projections, not duplicate mutable task truth.
- Model adapters execute inference using an immutable ContextSnapshotRef. They do not own the pair, canonical memory or user identity.
- Delegated agents receive bounded task-scoped context capabilities and return provenance-bearing results/proposals. They do not directly mutate canonical personal memory or change the primary pair.
- The OS/composition root wires these authorities. No authority imports downstream consumer implementations or calls consumers to reconstruct its own identity.

A stable pair identity is not a global mutable context object. Each domain remains the canonical owner of its own state; PersonalContextAuthority composes authorized references and snapshots.

## 4. Context continuity is independent of conversation windows

The current conversation window/token context is a transient execution projection, not the source of truth.

Canonical context is layered:

- **Pair identity and lifecycle:** stable identity, generation, pairing status and policy.
- **Episodic conversation history:** canonical messages/events with exact ConversationRef and source provenance.
- **Approved personal memory:** user-approved durable facts/preferences/decisions with source, confidence, scope, revision, retention and correction/deletion lifecycle.
- **Ongoing work state:** exact task/project/workspace references and their owner revisions.
- **Working state:** resumable task progress, unresolved questions, plans, tool results and pending actions, each with provenance and revision.
- **Inference context projection:** bounded ContextSnapshot assembled from the above for one execution; it is disposable and reproducible from canonical sources subject to current authorization.

The model's hidden KV/cache/internal activations are execution-local optimizations. They are not the only copy of context, are not assumed portable across models, and cannot be treated as canonical memory.

A context snapshot must identify:
- exact PersonalPairRef and PersonalContext revision;
- relevant ConversationRef, Task/WorkRef and source owner revisions;
- included memory/event references and content hashes;
- provenance and freshness status;
- consent/policy receipt and target ModelExecutionRef;
- truncation/omission summary and unresolved gaps;
- schema/version and bounded resource accounting.

A context window reset, application restart, conversation switch or model backend change must not silently reset the pair's canonical context. If required sources are unavailable or stale, the AI must disclose the continuity gap rather than fabricate recall.

## 5. Model/provider switching preserves the Personal AI identity

Switching LLM, local model, remote provider, inference engine, hardware backend or model version changes ModelExecutionRef, not PersonalAIRef or PersonalPairRef.

The switch protocol:
1. Freeze the exact current pair/context/task revisions for the handoff.
2. Build a bounded, provenance-bearing ContextSnapshot for the target model's capabilities and context budget.
3. Mark omitted, summarized, unsupported or non-transferable state explicitly.
4. Apply current consent, data-classification, residency and provider policy before transmission.
5. Start the new ModelExecutionRef against the same PersonalPairRef.
6. Revalidate pair, task and policy revisions before accepting outputs or writes.
7. Preserve the prior execution as historical evidence; do not merge hidden model state or claim exact internal-state transfer.

A backend change must not create a new Personal AI identity by accident. Replacing the PersonalAIRef itself is a separate explicit pairing/handover operation with user-visible provenance and consent.

## 6. Delegated agents are workers, not additional personal AIs

- Each AgentExecutionRef is created for a bounded task, purpose, capability set and expiry.
- Delegation receives only the minimum authorized context snapshot/references needed for that task.
- Delegates cannot enumerate all personal memory, other conversations or other users by default.
- Delegate outputs carry source identity, model execution, task revision, tool/action provenance and confidence/limitations.
- Writes to personal memory, conversation history or task truth are proposals/typed events submitted to the owning authority for validation; a delegate does not write another owner's state directly.
- Cancellation, expiry, parent-pair revocation or task-generation change invalidates new work and rejects late results.
- Parallel agents may work independently, but the Personal AI identity remains the single user-facing relationship and owns the coordination/summary boundary.

## 7. Multi-user and shared collaboration

- Every user profile has its own PersonalPairRef and private context namespace.
- Shared rooms/projects/conversations use an explicit CollaborationContextRef with membership, roles, purpose, revision and consent.
- Personal memories are not automatically copied into collaboration context; collaboration content is not automatically promoted into every participant's personal memory.
- A user joining/leaving a shared context does not transfer or merge their personal AI identity.
- Cross-user context access requires explicit policy/consent and is limited to named data, operation, purpose, recipients and validity.
- User/profile switch must atomically change the active pair/context projection and clear prior user's transient UI/model/tool context before exposing the new profile.

## 8. Memory write, correction and retention

- The AI may propose a memory update with source evidence, scope, confidence and reason; it does not silently turn every utterance into durable personal memory.
- The canonical memory authority validates policy, provenance, contradiction, retention and user controls before publication.
- User correction creates a new revision with provenance; it does not silently rewrite the historical source event.
- Forget/delete requests apply to canonical records and their derived indexes/caches/projections under the retention policy. External providers may retain already transmitted data; the system must disclose that boundary.
- Sensitive data requires explicit scoped consent and is excluded by default from broad context snapshots, delegated agents, diagnostics and external model requests.
- Memory retrieval failure, stale source, revoked consent or unavailable authority fails closed for the affected content; it must not be filled with guessed facts.

## 9. Lifecycle and failure invariants

- Pair creation, activation, suspension, revocation and replacement have explicit generations and revisioned events.
- Conversation/session close does not delete the pair or approved personal memory.
- Model crash/restart does not destroy canonical pair context or claim that hidden model state was restored.
- Pair revocation prevents new inference/context reads and invalidates in-flight snapshots before publication; already transmitted external data cannot be recalled by local revocation.
- Pair replacement is not a transparent mutation of identity. It requires explicit handover policy, context export scope, user approval and audit provenance.
- Capacity/backpressure must be explicit. Never silently evict canonical memory or reset pair/context revision to make room.
- If continuity cannot be established, show an explicit recovered/partial/unavailable state and offer a controlled resume path.

## 10. Acceptance oracles

At minimum, future deterministic tests must cover:
- one user profile cannot have two active primary pairs in the same generation;
- one PersonalAIRef cannot be bound to two users;
- two users have isolated pair/context namespaces even when they share the same model/provider;
- multiple conversations under one pair can retrieve authorized shared personal memory without merging conversation drafts;
- closing/reopening a conversation preserves pair memory and task progress;
- context-window truncation/restart reconstructs from canonical sources and reports omissions;
- model/provider switch preserves PersonalPairRef and revalidates policy/consent;
- hidden model state is never treated as portable canonical memory;
- delegated agent cannot read/write outside its task capability and late results are rejected;
- shared collaboration does not leak or auto-promote private memory;
- profile switching clears old transient context before new profile publication;
- memory correction/revocation invalidates derived projections and caches;
- unavailable/stale memory source is reported, not hallucinated;
- pair replacement requires explicit handover and preserves audit lineage.

## 11. Explicit non-goals

This contract does not select an LLM/provider, define neural weights or learning algorithms, promise perfect recall, make model hidden state portable, implement multi-agent scheduling, implement multi-user collaboration, authorize external data transmission, or implement durable storage/encryption. Those are separate contracts and implementation gates.

W5.0 is design foundation only. Runtime implementation and tests require separate static scope review and exact authorization.

## 12. External reference policy

The Unified-AI-Project source and all AI/product/interaction references are indexed centrally in [MAINSPACE_REFERENCE_CATALOG.md](MAINSPACE_REFERENCE_CATALOG.md), entry R-AI-001. Detailed source evidence remains in [W5_0_UNIFIED_AI_PROJECT_REFERENCE_REVIEW_2026-12-08.md](../records/W5_0_UNIFIED_AI_PROJECT_REFERENCE_REVIEW_2026-12-08.md).

Reference patterns that may be adapted after independent verification include request-scoped identity propagation, explicit state/checkpoint schemas, integrity hashes, bounded state size, one-writer/version checks, and refusal rather than silent reset. The reference project's own architecture limitations explicitly state that multi-user concurrent isolation is unsupported; per-user display names and per-session state files do not establish one-to-one Personal AI identity or end-to-end multi-user safety.

Mainspace must not copy its single-user/global-singleton assumptions, treat session_id as the personal identity root, or treat simple session JSON persistence as canonical durable context without owner binding, integrity, atomicity, writer serialization, boundedness and provenance. Every proposed adaptation requires a source audit, failure/leakage probes, boundedness analysis and explicit accept/adapt/reject decision. W5.0 remains the normative authority; the reference repository is not.
