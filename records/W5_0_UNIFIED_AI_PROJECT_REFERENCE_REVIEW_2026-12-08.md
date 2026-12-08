# W5.0 — Unified-AI-Project Initial Reference Review

- Reference catalog entry: [R-AI-001 — Mainspace Reference Catalog](../docs/MAINSPACE_REFERENCE_CATALOG.md#r-ai-001--unified-ai-project)
- This record stores detailed source observations; the catalog is the single discovery/index entry for all Mainspace reference sources.

- Date: 2026-12-08
- Status: INITIAL SOURCE-BASED REVIEW; ongoing research lane
- Reference: https://github.com/catcatAI/Unified-AI-Project
- Repository: public Python repository, default branch main.
- Inspected source excerpts: commit 400b515b80480f5c1f44507a1d8311dd9f737b05; repository metadata reported a push on 2026-12-07. Recheck branch HEAD before future detailed implementation comparison.
- Rule: reference evidence only. No direct code reuse, copying or implementation authorization.

## 1. Executive conclusion

The repository contains useful engineering patterns for:
- separating per-user identity presentation from process-global defaults;
- propagating request identity with ContextVar;
- keeping a state object/checkpoint outside the prompt;
- schema, weight-hash, checksum and size validation;
- refusing corrupt/incompatible state rather than silently resetting;
- serializing per-session writers with thread lock, advisory file lock and optimistic version checks;
- honest feature maturity/status matrices and recorded regression diagnoses.

It does not establish Mainspace's required one-user-profile ↔ one-stable-PersonalAI identity/context authority. Its own docs/architecture/limitations.md explicitly says multi-user concurrent session isolation is unsupported and parts of state/memory/session remain global singletons. It is a source of patterns and failure cases, not an architecture template to transplant.

## 2. Source inventory and evidence

### 2.1 Per-user naming and request propagation

Source: docs/03-technical-architecture/identity-and-workshop-persona.md

- User-specific AI display name stored under users[user_id].ai_name, with configured default fallback.
- Global rename is refused; user_id is required.
- ContextVar carries current user through asynchronous request; route binds it for the turn; child asyncio tasks inherit context.
- Handover between workshop host and user-named Angela is documented as an event that updates name and persona state together.
- Persona context is supplementary and cannot replace underlying AI identity.

Potentially reusable: request-scoped identity propagation and atomic identity/presentation handover.

Not sufficient for Mainspace: display name/persona state is not canonical PersonalAIRef or PersonalPairRef; user_id supplied by a client is not, by itself, authenticated UserProfileRef authority; ContextVar does not provide durable identity, storage isolation or authorization.

Source:
https://github.com/catcatAI/Unified-AI-Project/blob/main/docs/03-technical-architecture/identity-and-workshop-persona.md

### 2.2 Stateful runtime and per-session state

Source: apps/backend/src/ai/core/stateful_runtime.py

- Continuity is described as one state object outside the prompt.
- State is saved/loaded/advanced across turns.
- Per-session directory is derived from SHA-256 of session_id.
- Uses fixed striped in-process locks, advisory POSIX flock / Windows msvcrt file lock, and disk state_version check before saving.
- Lock timeout and unavailable cross-process lock are surfaced as refusal/availability limitations.
- Corrupt/unavailable/incompatible state is refused rather than silently replaced.
- Tokenizer is explicitly a placeholder (hash-bucket); state plumbing is not evidence of semantic memory quality.

Potentially reusable: persistent state object, one-writer rule, layered lock/version checks, refusal rather than silent reset, explicit placeholder disclosure.

Defect/risk confirmed in the inspected path: state_path_for() hashes only session_id. CoreState metadata includes user_id/session_id, but CoreState.load() validates field types/schema/weights/checksum and does not accept an expected user_id. ChatCoreRuntime._load_or_init() compares the loaded user_id only after core.attach_state(); a mismatched non-empty user_id is then refused. Thus identical session_id values under different users collide on one disk directory: the second user is refused rather than receiving an isolated state, and the existing state is loaded/attached before refusal. Empty caller user_id also bypasses the mismatch check. This is not correct namespace isolation and can create cross-user denial/collision. Mainspace must key by exact authenticated UserProfileRef/PersonalPairRef and ConversationRef as distinct dimensions, and validate ownership before attaching payloads.

Source:
https://github.com/catcatAI/Unified-AI-Project/blob/main/apps/backend/src/ai/core/stateful_runtime.py

### 2.3 Core state integrity contract

Source: apps/backend/src/ai/core/core_state.py

- State schema version and model kind are validated.
- Metadata includes user_id, session_id, model kind, weights hash, timestamps, ticks and monotonic state_version.
- SHA-256 checksum covers canonical JSON metadata plus tensor bytes.
- Tensor archive uses NumPy NPZ with allow_pickle=False.
- Per-session state size is capped at 10 MB.
- Save writes tensors before metadata; partial crash is expected to fail checksum on next load rather than be treated as valid state.
- Explicit state creation is distinguished from load; reset is not implicit.

Potentially reusable: versioned schema, canonical encoding, integrity verification, bounded serialized state and explicit reset semantics.

Not sufficient: checkpoint integrity does not establish ownership isolation, retention/consent, memory provenance, conflict resolution across context sources or exact model handoff.

Source:
https://github.com/catcatAI/Unified-AI-Project/blob/main/apps/backend/src/ai/core/core_state.py

### 2.4 MemoryContextManager

Source: apps/backend/src/ai/context/memory_context.py

- MemoryContextManager stores Memory objects in an in-process dictionary and also exposes save_session()/load_session() JSON persistence.
- save_session() serializes the manager's entire current memories dictionary into a file named from session_id; it does not filter records by an owning session or user.
- The file path is built directly as os.path.join(session_dir, f"{session_id}.json") without a visible canonical ID/path-component validation in this class. Untrusted session_id therefore requires path-traversal testing.
- The JSON envelope has session_id/saved_at/memory_count/memories but no schema version, owner UserProfileRef, PersonalPair identity, checksum, atomic temp+replace, writer lock, optimistic revision, or bounded payload check in these methods.
- load_session() merges loaded records into the existing in-memory dictionary; it does not clear the manager or prove the file belongs to the current authenticated user/pair. Error handling logs and returns False, which callers must distinguish from a genuine no-memory result.

Decision: do not use this as Mainspace canonical durable PersonalContextAuthority. The persistence feature exists, but its visible implementation is insufficient for identity isolation, crash-safe writes, concurrency control, integrity, boundedness and provenance. API/metadata ideas may be considered only after those gaps are independently solved.

Source:
https://github.com/catcatAI/Unified-AI-Project/blob/main/apps/backend/src/ai/context/memory_context.py

### 2.5 Explicit multi-user limitation

Source: docs/architecture/limitations.md

- Multi-user concurrent session isolation is explicitly unsupported.
- State (emotion, biological matrix, memory, session) is described as a single instance that can interfere across users.
- WebSocket session management exists, but underlying state matrix and memory are described as global singletons and not per-user isolated.

Decision: hard non-adoption boundary. Do not infer that per-user display names or per-session state files make the overall system multi-user safe.

Source:
https://github.com/catcatAI/Unified-AI-Project/blob/main/docs/architecture/limitations.md

### 2.6 Conversation route and tenant/session namespacing

Source: apps/backend/src/api/routes/chat_routes.py; GitHub search excerpt in inspected revision reports legacy session IDs namespaced as tenant::persona to avoid cross-tenant/persona collisions.

Potentially reusable: explicit namespace components in session identity.

Not sufficient: string concatenation of tenant/persona/session IDs is not a substitute for typed, generation-bound identity references, authenticated ownership checks or per-owner authorization. Exact endpoint path and all callers need full audit before deciding whether convention remains active on current HEAD.

Source:
https://github.com/catcatAI/Unified-AI-Project/blob/main/apps/backend/src/api/routes/chat_routes.py

## 3. Mainspace adaptation matrix

| Reference pattern | Decision | Mainspace treatment |
|---|---|---|
| ContextVar request identity propagation | ADAPT | derive from authenticated UserProfileRef/PersonalPairRef; ContextVar is request-local carrier, never authority |
| Per-user AI display name | ADAPT | presentation attribute owned by PersonalAI profile; never canonical identity |
| Host-to-personal-AI handover event | ADAPT | explicit Pair creation/activation transaction with audit and consent |
| Per-session persistent state | ADAPT | conversation state is child scope under PersonalPair; never personal-memory root |
| SHA-256 checkpoint integrity | ADAPT | versioned canonical serialization + checksum/content hash; add provenance, owner identity, policy and schema migration |
| Thread/file locks + optimistic version | INVESTIGATE | useful writer discipline, but Mainspace uses typed owner revisions/ChangeSets and owner transactions; do not copy platform-specific lock code blindly |
| Silent-reset refusal | ADOPT PRINCIPLE | missing/corrupt/stale context is explicit unavailable/partial; no false successful resume |
| MemoryContextManager JSON session persistence | REJECT AS CANONICAL STORE | all-manager dump per session, raw session_id path, no owner binding/integrity/atomicity/lock/budget; load merges into current dictionary |
| Single-user/global-singleton assumptions | REJECT | conflicts with per-user PersonalPair isolation |
| Model/session state as Personal AI identity | REJECT | ModelExecutionRef, ConversationRef and PersonalAIRef remain separate |

## 4. Required debugging/verification probes for future W5 phases

1. Same session_id under two distinct users/pairs cannot address or overwrite the same state.
2. Same user with two conversations has isolated drafts/turn order but can retrieve explicitly shared approved personal memory.
3. Different model weights/schema cannot silently load incompatible state; migration is explicit and provenance-preserving.
4. Concurrent same-pair writers cannot lose updates; stale revisions return conflict/rebase proposal rather than overwrite.
5. Process crash between payload and metadata writes yields detectable incomplete state; recovery does not claim success.
6. Memory retrieval distinguishes unavailable, stale, unauthorized and no-match.
7. MemoryContextManager save/load must be probed for session_id path traversal, cross-session full-dictionary serialization, cross-user file collision, merge-on-load behavior, concurrent writers, partial-write corruption and unbounded JSON size.
7. Background tasks retain exact pair/task scope and are revoked on profile switch/cancellation.
8. Model/provider switch preserves PersonalPairRef and carries only explicitly authorized ContextSnapshot.
9. Multi-user state, cache, vector indexes, logs, tool sessions and background tasks are isolated—not merely visible chat route.
10. Benchmarks report task set, sample count, error/abstention rates, leakage probes and reproducibility metadata.

## 5. W5.0 contract impact

W5.0 remains Mainspace authority:
- one exact UserProfileRef ↔ one stable primary PersonalAIRef via PersonalPairRef;
- ConversationRef is child scope, not canonical personal-memory root;
- PersonalContextAuthority owns approved durable context with provenance/revisions/retention;
- ModelExecutionRef is replaceable and never becomes PersonalAIRef;
- AgentExecutionRef is bounded delegation, not another Personal AI;
- each user has isolated private context; shared collaboration is a separate explicit context;
- context-window reset/provider switch must not silently reset canonical context.

This review does not weaken those invariants. It records candidate patterns and explicit non-adoption findings for future W5 work.

## 6. Review limitations

This is a focused initial review, not a full repository audit. Repository metadata reports size 502,467 KB. Some search results point to archived design documents. Current status YAML, active invocation paths, all memory backends, tenant/authentication boundaries, agent permissions and complete multi-user dataflow remain to be audited in later W5 stages. The repository's own status matrix and README are self-reported project evidence, not independent validation of every capability.
