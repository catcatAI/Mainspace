# W4.12-A6.0 — Assistive Output Intent Scope Review

**Date:** 2026-12-07  
**Status:** ACCEPTED — static/API review only  
**Depends on:** W4.12-A1/A2/A3.1; W4.10 Theme state semantics; W4.14 Audio reference owner  
**Next:** W4.12-A6.1 bounded AnnouncementIntent queue and publication adapter

## 1. Decision

The repository contains the semantic inputs and a design-level AnnouncementIntent contract, but no implemented AnnouncementIntent type, queue, receipt ledger, publication adapter or speech/text output bridge. A6.1 may implement only a bounded in-process announcement-intent owner/queue. It must not synthesize speech, play AudioCue assets, call AudioMixer, connect a screen reader or claim audible delivery.

The announcement queue is a publication boundary, not an audio owner. Audio/W4.14 remains the sole authority for speech synthesis, stream scheduling, mixing, captions/device policy and physical output. A6.1 should expose a typed pull/read interface so a later Audio adapter can consume accepted intents without granting Accessibility output authority.

## 2. Existing source/API inventory

### 2.1 Semantic tree live policy

runtime/accessibility_semantic_tree.py defines:
- SemanticLivePolicy.NONE
- POLITE_STATUS
- PROGRESS
- ACTION_REQUIRED
- OS_CRITICAL

SemanticNodeSnapshot carries live_policy, source identity/generation, disclosure kind, name, optional description/value and an optional opaque PrivacyDecisionRef. A2 validates shape only; it does not authenticate a privacy decision.

runtime/accessibility_tree_owner.py:
- accepts STATIC_PUBLIC only when the registered source explicitly allows it;
- accepts REDACTED only with an allowlisted generic label, and redacted nodes cannot carry value/description/actions/live announcements;
- rejects PRIVACY_FILTERED publication until a real Privacy/Consent authority can authenticate scope/freshness/revocation;
- requires trusted_os_source registration for OS_CRITICAL.

Therefore A6.1 may publish only from the exact current canonical tree snapshot and only for STATIC_PUBLIC nodes with a non-NONE live policy. REDACTED is never announced. PRIVACY_FILTERED must remain unavailable. Dynamic/user-derived announcements remain blocked until a canonical Privacy/Consent owner exists.

### 2.2 Existing AnnouncementIntent contract

docs/ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md §4.4 specifies AnnouncementIntent as an output request, not playback. It binds event ID, tree ref/revision, node ref, live policy, bounded privacy-filtered text, locale and deduplication key. It also requires duplicate suppression, progress coalescing and protection of OS-critical classification.

The A1 contract lists a pending announcement quota of 128 by default and 256 hard maximum. This is a design quota only; current SemanticTreeLimits does not implement announcement storage or quota accounting.

### 2.3 Theme state semantics

runtime/theme.py and runtime/theme_adapters.py provide bounded state severity, label_key, non-color visual cues and an announce Boolean. ThemeStateSemantics is a presentation hint only:
- announce=True is not an event, consent grant, privacy decision or permission to speak;
- Theme does not own announcement text, queue, deduplication or Audio output;
- severity must be derived from trusted semantic policy, not raised by an App or Theme token.

A6.1 must not turn Theme's announce flag into independent authorization.

### 2.4 Audio boundary

runtime/presentation.py defines AudioCue (asset-backed, category/priority/gain/group) and AudioPolicy. runtime/audio.py defines AudioMixer over MockAudioSink only. The current API has no text-to-speech operation, announcement-intent consumer or physical sink.

AudioCue is not a text announcement, and MockAudioSink is not audible output. A6.1 must not map announcement text to arbitrary asset IDs or call AudioMixer.play().

### 2.5 Privacy/Consent gap

No canonical Privacy/Consent runtime owner, classification authority, consent scope/expiry/revocation service or redaction-before-audio fan-out is implemented. An opaque PrivacyDecisionRef is not proof of authorization. The only safe A6.1 publication set is explicit STATIC_PUBLIC semantic text; unknown or non-public disclosure fails closed.

## 3. Frozen AnnouncementIntent record

A6.1 should introduce an immutable, bounded record with:
- contract version;
- deterministic event_id and deduplication_key;
- exact SemanticTreeRef and tree revision;
- exact SemanticNodeRef and source generation;
- SemanticLivePolicy;
- derived severity (fixed mapping, not caller supplied);
- bounded text and explicit locale;
- disclosure/provenance marker proving the text came from the exact STATIC_PUBLIC node name;
- stable creation sequence within the in-memory queue.

Text source rule:
- A6.1 uses only the current node's approved name field for the first implementation.
- Do not include value, description, arbitrary payload, action parameters, user-entered text, App messages or private notification/conversation content.
- No caller-supplied text override.
- If the node is absent, stale, redacted, privacy-filtered, NONE policy, or tree revision changes before enqueue, do not publish.

Fixed severity mapping:
- POLITE_STATUS → INFO
- PROGRESS → PROGRESS
- ACTION_REQUIRED → ACTION_REQUIRED
- OS_CRITICAL → CRITICAL, only when the exact source binding is trusted OS source.
- NONE → no intent.

The caller cannot upgrade severity or label a node OS_CRITICAL. Tree owner source registration and semantic schema remain the trust gates.

## 4. Deduplication, coalescing and retention

- Exact event identity is deterministic over tree identity/generation/revision, node identity/generation, live policy, locale and text fingerprint.
- Exact duplicate event returns DUPLICATE and does not enqueue a second copy.
- PROGRESS may coalesce only with a pending PROGRESS intent for the same tree and exact node identity; replace only with a newer valid tree revision.
- POLITE_STATUS may coalesce only under the same exact node/live-policy key and only when the newer snapshot is valid.
- ACTION_REQUIRED and OS_CRITICAL are never silently replaced by lower severity or decorative updates. Distinct event revisions remain distinct until acknowledged or explicitly backpressured.
- Pending queue default 128, hard maximum 256; retained dedup receipts are separately bounded (default 256, hard maximum 512).
- No silent eviction. Queue/receipt capacity exhaustion returns BACKPRESSURE before publication. A consumer acknowledgement explicitly retires an intent; unacknowledged critical/action-required intents remain retained within the bound.
- Pull/read calls return bounded immutable batches after rechecking current tree/source eligibility. POLITE_STATUS/PROGRESS stale text is retired; ACTION_REQUIRED/OS_CRITICAL historical event text remains eligible only while the exact source stays STATIC_PUBLIC, same-generation and under the same live policy.
- A consumer must call the final read-only currentness check immediately before any downstream fan-out. No callback runs under queue locks.

## 5. Failure and output semantics

- Tree unavailable/stale/revision mismatch → STALE or UNAVAILABLE; no intent.
- Non-public/redacted/privacy-filtered source → REJECTED/UNAVAILABLE; no text fan-out.
- Unknown locale, malformed text, invalid live policy or untrusted OS-critical source → reject.
- Duplicate → DUPLICATE with existing event identity; no duplicate enqueue.
- Capacity full → BACKPRESSURE; no silent drop.
- Consumer unavailable → intents remain bounded and readable until explicit acknowledgement or backpressure.
- Audio muted/unavailable is outside A6.1; an accepted AnnouncementIntent is not proof of playback or audibility.
- Text/semantic intent availability does not mean a screen reader or caption UI is implemented.

## 6. A6.1 exact allowlist proposal

New:
- runtime/accessibility_announcements.py
- tests/test_accessibility_announcements.py
- docs/ACCESSIBILITY_ANNOUNCEMENT_ARCHITECTURE.md
- records/W4_12_A6_1_ANNOUNCEMENT_INTENT_ACCEPTANCE_2026-12-07.md

Plan/status/index:
- plans/MAINSPACE_ACCESSIBILITY_PLAN.md
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- PROJECT_STATUS.md
- docs/README.md
- records/README.md

Do not modify:
- runtime/accessibility_semantic_tree.py / tests;
- runtime/accessibility_tree_owner.py / tests;
- runtime/accessibility_navigation.py / tests;
- runtime/audio.py, runtime/presentation.py, AudioPolicy/AudioCue or tests;
- runtime/theme.py / theme adapters / tests;
- Privacy/Consent (not implemented), WindowManager, Policy, FocusPolicy, InputRouter, platform or hardware APIs.

Any need for new semantic schema, authenticated Privacy/Consent authority, Audio output API or platform bridge requires a separate scope review.

## 7. A6.1 acceptance matrix

1. Only exact current STATIC_PUBLIC nodes with non-NONE live policy can produce intents.
2. REDACTED, PRIVACY_FILTERED, stale tree/node/source and NONE policy never publish.
3. Text is derived only from exact current node.name; caller text/value/description is not accepted.
4. Severity is fixed from SemanticLivePolicy; OS_CRITICAL requires trusted OS source binding.
5. Intent binds exact tree/node/source generations, revision, locale, event identity and dedup key.
6. Exact replay is DUPLICATE; conflicting event identity rejects.
7. PROGRESS/POLITE_STATUS coalescing is exact-node, newer-revision only; ACTION_REQUIRED/OS_CRITICAL cannot be silently replaced.
8. Pending and retained receipts are bounded at 128/256 and 256/512 respectively; no silent eviction.
9. Consumer reads bounded immutable batches and acknowledges exact event IDs; stale/foreign acknowledgements reject.
10. Consumer absence/backpressure preserves accepted intents within quota; no callbacks under lock.
11. No AudioMixer, AudioCue, TTS, screen reader, captions, hardware or physical output call is made.
12. No Privacy/Consent authorization, dynamic/user-derived content, durable queue or cross-process guarantee is claimed.

## 8. Static review result

**ACCEPTED.** A6.1 can implement a bounded in-process AnnouncementIntent queue over exact current STATIC_PUBLIC semantic nodes. Existing Theme and Audio APIs are descriptive/policy/mock primitives, not announcement publication or speech output services. Privacy/Consent remains a hard publication gate for dynamic/user-derived content. The exact allowlist and acceptance matrix above are frozen.
