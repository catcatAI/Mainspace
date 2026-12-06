# Spatial Desktop — Conversation Timeline & Composer Contract

**Work package:** W4.10a-H
**Version:** 0.1
**Date:** 2026-12-06
**Status:** ACCEPTED — semantic/design contract only; runtime NOT IMPLEMENTED
**Depends on:** W4.10a-A1/B/C/D/E/F/G
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` is the sole global execution authority.

## 1. Purpose and boundary

This contract completes the Conversation Timeline experience: a vertically ordered history, semantic Timeline Rail, viewport fade boundary, independent Composer, input/IME transaction semantics, virtualization identity, accessibility parity, privacy-safe projections and continuity under reflow/failure.

It is a semantic and ownership contract, not a pixel specification or runtime implementation. It does not implement WindowManager, compositor, input router, IME adapter, persistence engine, search index, notification service or AI session runtime. Numeric geometry, fade curves, API/wire schemas, platform key bindings and runtime quotas remain open unless explicitly frozen below.

## 2. Canonical ownership and data domains

| Domain | Canonical owner | Timeline/Composer responsibility | Forbidden ownership |
|---|---|---|---|
| Conversation messages and conversation event log | Conversation/History service | Immutable records and canonical per-conversation order | View, rail, virtual cell or Composer cannot create a second message store |
| Notification records and notification state | NotificationService | Read-only event projection by stable notification/event identity | Timeline cannot acknowledge/dismiss or rewrite notification state |
| OS/system events | Originating OS service | Publish immutable event references through its authorized event contract | Timeline cannot impersonate the originating service |
| Timeline viewport, cursor and local projection state | OS Shell surface controller | Viewport range, anchor, scroll/navigation state, fade presentation | Cannot mutate canonical records or infer consent |
| Composer surface and editing session | OS Shell | Draft/editing workspace, focus request, local selection and composition state | Cannot claim message delivery/persistence authority |
| Submit/delivery and durable message creation | Conversation service via authorized adapter | Validate request and publish resulting canonical message/event | Composer cannot report delivery before owner acknowledgement |
| Pending attachments and handoff | OS Shell handoff coordinator | Pending reference set, per-item status, removal/cancel | No implicit read, recursive traversal, submit or source mutation |
| AI context inclusion | Explicit consent/policy authority + authorized service | Request inclusion only after separate consent | Opening History, selecting, scrolling or attaching grants no consent |
| Search index | Authorized history/search service | Search results are projections referencing canonical IDs | Search index is not canonical history and must not expose redacted payload |

Timeline is a **read-only composite projection**, not a new canonical event database. Conversation records remain owned by Conversation/History service; notification records remain owned by NotificationService. A timeline item carries its origin domain and stable source identity. Actions are routed back to the source owner and revalidated there.

### 2.1 Ordering and time semantics

- Within one conversation, canonical message order is the source owner's immutable sequence/order, never the order in which virtual cells happen to be created or rendered.
- Each item may expose `occurred_at` (source event time) and `recorded_at` (owner acceptance/persistence time) as distinct metadata. Neither client wall-clock time nor display position may rewrite canonical order.
- A composite view merges owner-published ordered streams with a deterministic k-way merge: it may compare only the current head item from each source stream, so it can never invert that source owner’s canonical order. Among eligible stream heads, it orders by normalized source event time and uses `(origin_domain, source_id)` as a stable tie-break. The UI must not imply that this merge establishes a globally causal order across independent owners.
- If source time is missing or uncertain, show an explicitly unknown/approximate time grouping; do not fabricate precision. Canonical per-source order remains intact.
- Grouping, separators, date labels and Timeline Rail marks are projections. They never split, merge, renumber or delete canonical records.

## 3. Timeline structure and Timeline Rail

- The history flow is a single vertical chronological sequence. The selected chronology direction is stable within a session and must be explicitly represented to accessibility APIs; the initial profile is oldest-to-newest in reading order, with newest content at the end.
- Timeline Rail is a semantic companion to the message stream, not an independent navigation authority. It may encode message groups, meaningful time gaps, event classes and state transitions.
- Every rail mark must map to a stable item/group identity and expose a text/semantic equivalent. Decorative marks have no hit target and no implied action.
- Selecting a rail mark navigates to its referenced item/group through the timeline owner; it does not change message order, focus, consent or notification state.
- Author identity is explicit metadata and accessible text. Color, avatar, position or shape alone cannot distinguish user, assistant, service or system authorship.
- Time labels distinguish source event time from recorded/received time when that difference matters. Locale/time-zone formatting is presentation only; stored timestamps remain source metadata.
- Empty, loading, partial, unavailable and redacted states are distinct. Failure to load one provider must not fabricate an empty conversation or erase already valid items.

## 4. Viewport, fade boundary and scroll state

- Timeline scrolling changes only the viewport projection and viewport anchor. It cannot mutate canonical history, source order, retention, searchability, consent or owner state.
- A fade boundary may progressively reduce visual prominence near the viewport edge. It is a rendering effect only; it must not change hit geometry, item identity, text selection, semantic-tree presence, search results or canonical record availability.
- Focused items, active selection, text being copied/selected, active accessibility cursor targets and pending user actions must remain fully perceivable. If a fade would obscure them, pin/temporarily neutralize the fade for that target.
- Reduced Transparency uses clipping, mask-free edge separation or an explicit divider; it must preserve the same item order and navigation semantics.
- Reduced Motion removes scroll-linked motion/interpolation while preserving the final viewport and anchor. No information is conveyed only by fade, movement or color.
- Scroll position is represented by a stable anchor `(item_id, intra_item_offset)` plus a projection generation, not by an unqualified pixel offset alone. Reflow re-resolves the anchor against the new geometry generation.
- Scroll position, keyboard focus, accessibility cursor and text-selection/caret position are separate state dimensions. A scroll must not silently move keyboard focus or the semantic cursor.
- Wheel/pointer scrolling is routed only when the pointer is inside the Timeline viewport hit region. It must not intercept Spatial Start axis navigation, FolderContentViewport, Composer editing or unrelated surfaces.

## 5. Composer is an independent workspace

- Composer is a separate OS Shell-owned surface with its own stable identity, lifecycle, editing session and focus target. It remains fixed or explicitly recallable while History scrolls, virtualizes, reflows or changes responsive profile.
- History scroll never scrolls the Composer away, changes its draft, commits/cancels IME composition or moves the caret.
- Composer state includes draft content, selection/caret, IME composition transaction, pending attachment identities/status, editing generation and current focus identity. Each dimension is preserved independently.
- Composer may be compacted or collapsed only through an explicit presentation transition that leaves a stable recall route. Compaction cannot silently discard text, selection or attachments.
- Composer submit is an explicit user action. A successful key gesture creates a submit request; it does not itself mean accepted, persisted, delivered or processed. The UI distinguishes `editing`, `submitting`, `accepted`, `rejected`, `failed` and `cancelled` outcomes as owner-confirmed states.
- Submission captures an immutable snapshot of draft and selected attachment references for that request. Edits made after submission belong to a new draft generation and cannot mutate the in-flight request.
- Closing or hiding the Composer is not message submission, draft deletion or consent grant.

## 6. Keyboard, Enter and IME transaction contract

This section freezes safe semantics while deliberately leaving platform-specific key maps open.

1. **IME composition takes precedence.** While the IME reports an active composition transaction, Enter/Return is delivered to the IME/composition adapter first. It must never be interpreted as Composer submit by the shell during that transaction.
2. **Commit is not submit.** An IME commit finalizes the current composition into the draft only. It does not submit the message.
3. **Shift+Enter** inserts a line break when the Composer is in ordinary editing mode and no IME transaction claims the key. If a platform/IME uses the combination for composition, the IME owns it until composition ends.
4. **Enter/Return** may request submit only when the Composer is the active keyboard-focus target, no IME composition is active, no modal/OS policy intercepts the key, and the effective user-configured key policy explicitly maps Enter to submit. Otherwise it follows the configured newline/IME behavior; no hidden default is inferred from a visual icon.
5. A visible Send action and an accessible Send command provide an unambiguous explicit submission route independent of Enter preference.
6. Escape/cancel during active composition follows the IME adapter's explicit cancel/commit response. The shell cannot silently discard or submit partially composed text.
7. Focus loss, overlay activation, History scroll, responsive reflow, surface virtualization or provider failure cannot silently commit, submit or discard active composition. The composition is preserved if the adapter supports suspension; otherwise the transition must request an explicit commit/cancel outcome and remain blocked until resolved or safely aborted.
8. If IME state is unknown, stale or unavailable, fail closed against implicit submit. Preserve the draft and expose an explicit Send action only when the input state is safe.
9. Key repeat, duplicate key-up/down, delayed composition callbacks and stale completion are idempotently fenced by editing-session and composition generations.
10. Exact physical key names, platform shortcuts, timeout values and IME-specific protocol/API schemas remain OPEN for W4.13/platform adapters.

## 7. Virtualization, recycling and stale identity safety

- Virtualization is a presentation/resource optimization. It may create, recycle or release visual cells, but it never deletes, acknowledges, reorders or changes canonical history records.
- Every bound visual cell is keyed by `(origin_domain, source_id, source_generation, projection_generation)`. Rebinding a recycled cell must replace all content, semantic labels, actions and privacy state atomically.
- Async content, thumbnail, layout or accessibility completions must revalidate item identity, source generation, projection generation and current privacy policy before publication. A completion for a recycled/stale cell is discarded.
- A recycled cell must not retain prior author's text, selection, accessible name, attachment preview, action handler, focus target or sensitive pixels.
- Focused/selected/actively edited targets are pinned or represented by a stable semantic proxy while their visual cell is recycled. Recycling cannot orphan keyboard focus, accessibility cursor or selection.
- A history item removed from the current viewport remains retrievable through canonical history/search subject to current retention and privacy policy. Viewport eviction is not data retention policy.
- Virtualization bounds the number of live presentation cells and outstanding per-cell work. Exact limits, prefetch distance and memory quotas remain OPEN for implementation profiling; no unbounded eager materialization is permitted.

## 8. Attachments and handoff

- Pending attachments are independent from message draft text and from canonical message records. Each item retains stable source identity/generation, reference semantics, validation state and a remove/cancel route.
- Dragging from Start Folder or another surface adds a pending reference only. It does not move/copy/delete the source, read content, recurse into folders, submit the message or grant AI context consent.
- Content resolution is performed by an authorized bounded service only after the appropriate explicit stage of authorization. Preview, parsing, submit and AI-context inclusion are distinct stages and may require distinct consent.
- Source mutation, source disappearance, capability revocation, parse failure, size/type rejection or provider loss marks only the affected item stale/denied/failed; other pending items and draft remain intact.
- Removing an attachment changes only the pending set; it never deletes the source. Submission snapshots exact attachment identities/generations and revalidates them at the owner boundary.

## 9. Privacy, redaction and consent

- History visibility, searchability, attachment preview/read, message submission and AI-context inclusion are separate authorization decisions. None implies another.
- Opening History, scrolling to a message, selecting text, focusing Composer, adding a pending attachment or seeing a notification projection does not grant AI context consent.
- Classification is resolved before content read/render/index/announcement/notification/diagnostic fan-out. Unknown classification or unavailable policy/consent authority is treated as sensitive and fails closed.
- Redaction is applied before visual rendering, semantic-tree publication, search result publication, Timeline Rail labels, notifications, diagnostics, audio/announcement and any external service request.
- Revocation, expiry, lock/shared-display transition, owner/session change or policy-generation change invalidates affected projections immediately. Privacy freshness outranks visual LKG continuity; stale sensitive pixels or cached labels cannot be restored.
- A redacted item may preserve a stable placeholder identity and safe metadata only when policy allows. The placeholder must not leak message body, source path/name, attachment metadata, secret-bearing labels or inferential summaries.
- Consent is scoped by subject, target session, purpose, data identity/generation, operation stage and validity period. A fresh stage or changed target requires fresh authorization.
- Search indexes, caches, previews and virtualized cells are derivative projections and must be invalidated/redacted under the same policy generation; deleting a visual cell is not sufficient if a derivative cache remains.

## 10. Accessibility and modality parity

- Timeline items, groups, time markers and author identity expose stable semantic roles, names, state and relationships independent of visual rail geometry.
- Keyboard navigation provides previous/next item, previous/next group, jump to newest/oldest, and return-to-Composer paths. Exact key bindings remain configurable/open; the semantic actions are required.
- Screen-reader navigation exposes chronological order, author, source type, time metadata and redaction/unavailable state without announcing decorative rail marks as controls.
- Touch/pointer users can reach the same items/actions through stable hit regions; precision scrolling is not the sole route. Focus/cursor state remains independent of scroll position.
- Selecting a Timeline item does not automatically focus Composer or alter AI consent. A deliberate Reply/Continue action may transfer focus through OS FocusPolicy and must preserve the previous focus restoration token.
- Fade, opacity, depth and animation cannot remove semantic nodes or make active targets inaccessible. Reduced Motion/Transparency must preserve equivalent navigation and status cues.

## 11. Lifecycle, continuity and failure handling

- Timeline and Composer have separate surface lifecycles and generations. Closing/recreating the Timeline cannot destroy the Composer editing session; hiding Composer cannot delete canonical history.
- Responsive profile change, locale/RTL reflow, font scaling, theme change or display mapping replacement preserves stable item identity, viewport anchor, focus/cursor, draft, composition, selection and pending attachment references.
- Timeline provider failure yields a bounded unavailable/partial state and retains valid already-published content only while its privacy and generation checks remain current.
- Composer adapter/provider failure preserves draft and attachments, disables unsafe submit, and offers retry/cancel/recovery. It cannot claim delivery or discard editing state.
- Resource pressure may reduce prefetch, animation, preview resolution and nonessential rail decoration before affecting canonical history access, active editing, input recovery or OS status.
- Cancellation and recovery are generation-aware. A stale completion cannot overwrite newer draft, viewport, policy, focus or source state.
- Diagnostics expose bounded reason codes, safe counters and generation identifiers only; no message bodies, source names, attachment metadata or credentials.

## 12. Deterministic acceptance model additions

The W4.10a-G model is extended by the following H-specific invariants and scenarios. These are future test oracles, not evidence that runtime tests exist.

### 12.1 Invariants

| ID | Invariant | Required failure behavior |
|---|---|---|
| H-INV-01 | Canonical per-conversation order and source-owner identity are independent of viewport/cell order | Reject projection mutation; preserve source order |
| H-INV-02 | Timeline is a read-only composite projection; notification writes remain with NotificationService | Reject projection write; route owner action |
| H-INV-03 | Fade/scroll/virtualization never deletes, reorders or changes canonical records/searchability | Keep records; change only viewport presentation |
| H-INV-04 | Composer lifecycle/draft is independent from History scroll/lifecycle | Preserve editing snapshot and recall route |
| H-INV-05 | Active IME composition prevents implicit submit; IME commit only updates draft | Reject submit; preserve composition/draft |
| H-INV-06 | Submit requires explicit action and owner acknowledgement; request snapshot is immutable | Do not report accepted/delivered prematurely |
| H-INV-07 | Recycled cell async completion must match item/source/projection generations and current privacy policy | Discard stale completion and clear old cell state |
| H-INV-08 | Focus, accessibility cursor, scroll anchor and text selection/caret are orthogonal | No implicit cross-state movement |
| H-INV-09 | Redaction/revocation precedes every projection/fan-out and outranks LKG | Replace sensitive projection before further publication |
| H-INV-10 | Attachment pending/reference state never implies content read, source mutation, submit or AI consent | Keep reference-only; require explicit stage authorization |
| H-INV-11 | Cross-source timeline merge is deterministic but does not claim global causality | Stable tie-break; disclose approximate/unknown time |
| H-INV-12 | Reflow/failure/recovery preserves draft, composition, selection, attachments and viewport anchor | Restore valid state or explicit safe recovery; never auto-submit |

### 12.2 Scenarios

| ID | Scenario | Required assertions |
|---|---|---|
| H-S01 | Scroll to viewport edge and fade an item | Canonical record, order, search identity and semantic presence unchanged |
| H-S02 | Scroll History while Composer contains draft and active IME composition | Draft/composition/caret/focus unchanged; no submit/commit |
| H-S03 | IME active and Enter pressed | Key routed to IME; no submit request |
| H-S04 | IME commits text with Enter | Draft updated; no submit request |
| H-S05 | Shift+Enter in ordinary editing mode | Newline inserted; no submit |
| H-S06 | Enter mapped to submit with no active IME | Immutable submit request created; acceptance waits for service owner |
| H-S07 | Submit rejected/provider fails after request | Draft and attachments recoverable; no false delivery state |
| H-S08 | Composer hidden/recalled or responsive profile changes | Draft, selection, composition, attachments and focus restoration preserved |
| H-S09 | Virtual cell recycled while async content/layout callback is pending | Old generation callback discarded; no old content/labels/actions leak |
| H-S10 | Recycled cell previously displayed sensitive item | Old pixels/semantic labels/actions cleared before new item publication |
| H-S11 | Timeline merges conversation, notification and OS events with equal/missing timestamps | Deterministic tie-break; source order preserved; no false causal claim |
| H-S12 | Notification dismissed in Tray while Timeline remains open | NotificationService owns state transition; historical event remains per policy |
| H-S13 | Consent revoked while item is visible, cached and indexed | Redact/invalidate every projection before next fan-out; LKG cannot restore payload |
| H-S14 | Search result refers to redacted/stale item | Safe placeholder or omission per policy; no payload leak |
| H-S15 | Attachment source changes/disappears after pending handoff | Only affected item marked stale; source unchanged; no submit/read |
| H-S16 | Resource pressure disables prefetch/animation | Canonical history, active Composer input and OS recovery remain available |
| H-S17 | Screen-reader cursor moves while pointer scrolls | Cursor identity remains independent unless user explicitly navigates |
| H-S18 | Cancellation races submit/provider completion | Generation and policy revalidated; cancelled/stale completion cannot publish |

Each scenario records immutable initial state, ordered synthetic events, source-owner responses, generation transitions, expected canonical state, projection state and forbidden side effects. Use fake clocks and in-memory synthetic content only.

## 13. Explicitly OPEN for later implementation

- Numeric viewport geometry, Timeline Rail dimensions, fade distance/curve/minimum contrast and prefetch window.
- Exact typed schemas, wire/API compatibility, source event envelopes and cross-service subscription protocol.
- Durable history retention, encryption, compaction, deletion/legal hold and crash recovery policy.
- Exact IME adapter protocol, platform key maps, shortcut customization and suspend/resume support.
- Virtualization cell/byte/queue quotas, cache policy and performance profiles.
- Search ranking, indexing consistency and cross-source time-zone presentation details.
- Final visual art, author glyphs, rail state icons, motion/audio cues and localization assets.
- Runtime focus/input/accessibility integration and platform testing, all separately scoped and gated.

These OPEN items do not weaken the semantic invariants above. Numeric/API/runtime decisions must be made in their owning implementation slices and added to deterministic tests before implementation is accepted.

## 14. Safety and maturity

Documentation-only contract. No runtime/source code, test code or hardware-facing path was changed or executed. No pytest, py_compile, VM/Guest, kernel, namespace, mount, L5, filesystem-backed fixture, host metrics, GPU/display/audio/input hardware, device operation, user data or external AI submission was used. Daily host A-grade hardware protection remains in force. No commit/push.

**Acceptance maturity:** SPECIFIED semantic/design contract. This does not prove IME behavior, persistence, search, virtualization, accessibility conformance, runtime resource bounds or physical presentation.
