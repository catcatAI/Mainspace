# Accessibility Announcement Intent Queue — W4.12-A6.1

**Status:** ACCEPTED — bounded in-process intent publication only  
**Contract:** announcement-intent/1  
**Implementation:** runtime/accessibility_announcements.py  
**Tests:** tests/test_accessibility_announcements.py

## 1. Authority boundary

The queue publishes immutable AnnouncementIntent records only. It is not a speech synthesizer, screen reader, caption renderer, AudioMixer, device driver or physical output owner. Audio/W4.14 remains the sole authority for synthesis, stream scheduling, mixing, device policy and output.

The queue consumes a canonical SemanticTreeOwner snapshot. It does not read App/provider data directly, infer privacy, or accept caller-supplied announcement text.

## 2. Publication eligibility

A node is eligible only when all conditions hold:
- exact SemanticNodeRef exists in the current canonical SemanticTreeSnapshot;
- the same tree identity/revision and exact node are still current immediately before queue admission;
- disclosure is STATIC_PUBLIC;
- live_policy is not NONE;
- exact source owner/generation is registered in the SemanticTreeOwner;
- OS_CRITICAL additionally requires the exact source binding's trusted_os_source flag.

REDACTED nodes are rejected and the semantic tree schema already forbids them from carrying live policy. PRIVACY_FILTERED is blocked by SemanticTreeOwner pending a real Privacy/Consent authority. Unknown/unavailable tree state fails closed.

The text is derived exclusively from node.name, bounded to 256 characters. The adapter never reads description/value and has no text override parameter. This first implementation intentionally excludes dynamic/user-derived messages, notification payloads, conversation text, form values and arbitrary App content.

## 3. Immutable intent record

AnnouncementIntent (announcement-intent/1) binds:
- deterministic event_id and deduplication_key;
- exact SemanticTreeRef/tree revision;
- exact SemanticNodeRef;
- source owner/generation/revision;
- STATIC_PUBLIC disclosure provenance;
- SemanticLivePolicy and derived severity;
- node-name text, explicit locale and text_source marker;
- bounded in-queue sequence.

Severity is fixed:
- POLITE_STATUS → INFO
- PROGRESS → PROGRESS
- ACTION_REQUIRED → ACTION_REQUIRED
- OS_CRITICAL → CRITICAL (trusted OS source only)
- NONE → no intent.

ThemeStateSemantics.announce and Theme severity are presentation metadata only; they cannot create an event, raise severity or authorize publication.

## 4. Identity, deduplication and coalescing

Event identity is deterministic over tree identity/generation/revision, node identity/generation, source revision, live policy, derived severity, text and locale. The stable deduplication key binds tree identity, exact node identity, live policy and locale.

- Exact event replay returns DUPLICATE.
- Identical node content/source revision already published returns DUPLICATE even if an unrelated node advanced the tree revision.
- PROGRESS and POLITE_STATUS may coalesce only for the exact same node/policy/locale key and only at a newer tree revision. The replaced intent is retained as a COALESCED receipt.
- ACTION_REQUIRED and OS_CRITICAL are never coalesced or silently replaced.
- Node/source/tree generations are never rebound by label, path or index.

## 5. Bounds and consumer protocol

Defaults and hard maxima:
- pending intents: 128 default / 256 hard maximum;
- retained event receipts: 256 default / 512 hard maximum;
- tracked node/policy/locale high-water keys: 4,096 default / 8,192 hard maximum;
- text: 256 characters;
- read batch: 16 default / 64 hard maximum.

No silent eviction occurs. Capacity exhaustion returns BACKPRESSURE. An acknowledgement retires only the exact pending event into a retained receipt; if receipt capacity is full, acknowledgement backpressures and the intent remains pending. High-water keys prevent an older revision from being republished after receipt state is exhausted.

read_batch returns a bounded immutable tuple without invoking callbacks. It revalidates the current tree/source before returning:
- POLITE_STATUS/PROGRESS are returned only while exact text and source revision remain current; stale pending status/progress is retired as a STALE receipt when capacity permits.
- ACTION_REQUIRED/OS_CRITICAL retain distinct historical event text while the exact node/source generation remains STATIC_PUBLIC and under the same live policy; they are never coalesced.
- Any redaction, missing node, source-generation change, policy change or loss of trusted OS binding prevents readout.

is_current(intent) provides a final read-only provenance recheck for a downstream consumer immediately before fan-out. Consumer acknowledgement is explicit and exact-event-ID scoped. Consumer absence leaves intents pending within the configured bound.

## 6. Failure semantics

- no canonical snapshot → UNAVAILABLE;
- missing node → STALE;
- non-STATIC_PUBLIC, NONE policy, invalid source or invalid locale → REJECTED;
- exact replay → DUPLICATE;
- stale tree revision/high-water → STALE;
- pending/receipt/tracked-key capacity → BACKPRESSURE;
- exact pending acknowledgement → ACKNOWLEDGED;
- already retired/coalesced event → DUPLICATE.

A successful intent publication does not prove that Audio accepted, synthesized, played or audibly delivered anything.

## 7. Verification and non-claims

Nineteen focused tests cover static-public name-only text, redacted/privacy-filtered/none-policy gates, trusted OS-critical severity, exact replay after acknowledgement, progress/status coalescing, action-required preservation, exact-node isolation, pending/receipt backpressure, immutable bounded reads and acknowledgement.

No AudioMixer, AudioCue, TTS, screen reader, captions UI, device or physical output is called. No Privacy/Consent authority, dynamic/user-derived content, durable queue, cross-process delivery, platform conformance or hardware behavior is claimed.
