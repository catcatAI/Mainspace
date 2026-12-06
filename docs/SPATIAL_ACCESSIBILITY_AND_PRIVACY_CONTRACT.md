# Spatial Desktop — Accessibility & Privacy Contract

**Work package:** W4.10a-E  
**Status:** SPECIFIED — semantic, navigation and consent contract; no runtime implementation  
**Depends on:** W4.10a-A1 coordinate/surface ownership, B state/focus, C component ownership/capabilities, D visibility/motion; Theme state semantics; Presentation continuity  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`

## 1. Purpose and boundaries

This contract defines (1) how every meaningful Shell surface exposes an understandable, navigable and operable semantic representation independent of its spatial appearance, and (2) how private content is protected from unintended disclosure, reading, AI-context inclusion and submission.

Accessibility and privacy are related but distinct: accessibility exposes meaning and authorized actions to the user and assistive technology; privacy constrains which actors and services may observe or process content. A screen reader is an authorized presentation channel, not an unrestricted data reader. A semantic node does not grant access to its underlying file/message payload.

This is a design/semantic contract. It does not implement an accessibility tree, screen reader, keyboard/input runtime, permission broker, content resolver, encryption, retention engine or AI session. It does not claim WCAG/AT conformance or security isolation has been proven.

## 2. Non-negotiable invariants

1. **Semantic parity:** every meaningful visible control/content state has a semantic representation; every essential operation has a non-spatial route. Visual coordinates, color, opacity, motion, hover and icon shape alone are never sufficient.
2. **Single source of truth:** a semantic tree is an immutable/versioned projection of canonical component state. It does not own business data, file content, focus authority, capability or lifecycle.
3. **Owner-validated actions:** assistive activation emits a typed request to the target's canonical owner, which revalidates identity, generation, current state and capability. A semantic action is not a permission grant.
4. **Stable identity:** semantic node identity is owner-scoped and generation-aware. Labels, paths, display names and list positions are not identity. Stale nodes fail closed; they are never rebound to a different same-name object.
5. **Focus separation:** keyboard focus, accessibility navigation cursor, pointer hover, selection and visual attention are distinct dimensions. Accessibility navigation does not silently steal keyboard focus; explicit activation/focus transfer is owner-mediated.
6. **Privacy by default:** spatial proximity, selection, hover, drag, folder opening, screen-reader traversal and preview do not authorize arbitrary content reads or AI-context inclusion.
7. **Explicit data-flow stages:** reference, metadata inspection, content read, AI-context inclusion, and submission are separate operations with separate scope and audit identity.
8. **No silent disclosure:** sensitive content is not spoken, announced, previewed, copied into diagnostics or submitted merely because a surface becomes visible or a service reconnects.
9. **Safe failure:** missing/stale semantic data, unavailable policy, uncertain consent or revoked authority produces a clear unavailable/denied state, not a permissive fallback.
10. **Continuity:** App failure or AI unavailability cannot remove OS accessibility navigation, SystemRail, system recovery or the user's ability to inspect/cancel pending consent.

## 3. Semantic representation contract

### 3.1 Semantic node envelope

Each published node must provide the applicable fields below in an immutable snapshot:

| Field | Meaning | Rule |
|---|---|---|
| `semantic_node_id` | Stable owner-scoped identity | Opaque; never derived solely from label/path/index |
| `owner_id`, `object_id`, `generation` | Canonical owner and target identity | Owner validates all actions; stale generation rejected |
| `role` | Standardized semantic role | Button, text, heading, list, list item, landmark, textbox, dialog, status, progress, etc.; unsupported roles fail to generic named group, not guessed interaction |
| `name` | Concise accessible name | Localized; identifies purpose, not merely appearance |
| `description` | Optional additional context | Must not duplicate the name or disclose hidden payload |
| `value` | Current user-relevant value | Only when policy permits; redact sensitive values by default |
| `state` | Enabled/disabled, selected, expanded/collapsed, checked, busy, invalid, required, read-only, current | Explicit typed state; not inferred from color/alpha |
| `actions` | Supported semantic actions | Typed action identifiers; target owner revalidates |
| `relations` | Labelled-by, described-by, controls, owns/contains, member-of, flow-to | Referentially valid within the published tree generation |
| `order_key` | Deterministic logical traversal order | Independent of pixel position and animation |
| `landmark` / `group` | Navigation region identity | Stable, localized, non-duplicated |
| `live_policy` | Announcement class and priority | Explicit; no announce-every-frame behavior |
| `sensitivity` | Public/private/sensitive/restricted content label | Derived from canonical owner/policy; consumers cannot downgrade |
| `redaction` | Safe alternative text/value | Does not leak original payload, filename or secret metadata |
| `locale` / `text_direction` | Language and direction metadata | Locale-aware names, numbers, dates and reading order |
| `bounds_ref` | Optional geometry reference | Advisory for spatial navigation only; never sole route or identity |
| `snapshot_version` | Tree version and mapping generation | Consumers reject stale action targets and mixed generations |

A node must not publish arbitrary file bytes, full conversation payloads or secrets as its accessible `description`. For content nodes, expose only the content that the current actor is authorized to read. If content is private, expose a safe label such as “Private item” or an owner-approved redacted summary.

### 3.2 Tree structure and updates

- Each component publishes a bounded semantic subtree under a stable root/landmark. The Shell composes projections; it does not rewrite their canonical content.
- Tree snapshots are immutable and versioned. Incremental updates identify the exact owner/node/generation and are applied atomically; malformed, cyclic, duplicate-identity or cross-generation relations are rejected.
- Tree replacement preserves the navigation cursor by stable node identity where valid. If the node disappears, move to the nearest valid owner-provided semantic anchor (parent, next logical sibling, or surface landmark) and announce the change only when useful.
- Virtualized/off-screen content must expose an equivalent logical collection model, item count/range where known, and deterministic next/previous navigation. Do not fabricate unloaded item names or silently enumerate protected content.
- Decorative-only elements are excluded from the semantic tree unless they convey information; informative decoration receives a concise semantic equivalent.
- Duplicate announcements are suppressed by event identity/version; re-rendering the same snapshot does not repeat announcements.
- Unknown role, state or action versions fail to a safe generic representation with no unsupported activation.

### 3.3 Text, labels and status

- Every actionable control has a unique, localized name in its current context, an explicit role, state and supported action.
- Icon-only controls require an accessible name. Emoji, color, shape, animation and spatial placement cannot be the only label.
- Error, warning, progress, disabled, selected, focused, required and recovery states use explicit semantic state plus non-color visual cues.
- Dates, timestamps, numbers, units and directionality expose locale-aware spoken forms without changing canonical stored values.
- Truncated visual text must retain a meaningful accessible name; do not expose raw implementation identifiers as user-facing labels.
- User-generated content is not automatically treated as trusted instructions or UI labels. Escape/quote untrusted text in assistive announcements and prevent it from impersonating OS-owned status.

## 4. Navigation and operation parity

### 4.1 Navigation dimensions

Keep these independent:

- **Keyboard focus:** OS FocusPolicy's single active keyboard input target.
- **Accessibility navigation cursor:** current semantic node being explored; may move without activating or moving keyboard focus.
- **Selection:** state owned by the relevant component (for example selected files or text).
- **Pointer hover:** hit-test result only.
- **Visual attention:** presentation effect only.

An explicit activate/edit command may request keyboard focus transfer. The focus owner validates that the target is visible or otherwise operable, enabled, current-generation and authorized. Focus restoration uses the B contract's generation-scoped token and safe-anchor fallback.

### 4.2 Deterministic keyboard traversal

- Every essential action has a keyboard route, including open/close surfaces, move between landmarks, navigate lists/timelines, select items, invoke context actions, add/remove attachments, inspect consent, confirm/cancel and recover from errors.
- Traversal order is semantic and deterministic: OS landmarks → active workspace/surface → local logical order → explicit action controls. Exact key bindings remain an Input contract decision (W4.13); this contract does not invent platform shortcuts.
- Spatial Start is exposed as one named navigation landmark with two named axes and their ordered branches/items. It is not announced as four axes or as an arbitrary geometric coordinate grid.
- StartFolder is a named folder region with a main content collection and parallel identity/tab relationship; the tab is not a third navigation axis.
- ConversationHistory is a labelled chronological list/collection with stable message identity, author, timestamp and status. Composer is a separate labelled input landmark and is not part of the scrolling history collection.
- ContextDock actions are discoverable from the current selection and have an explicit return path; opening the Dock does not steal focus unless the user activates it.
- SystemRail, SystemTray and OS recovery have stable landmarks and cannot be trapped behind App-only navigation.
- No essential operation requires pointer precision, drag-and-drop, hover, animation timing, spatial coordinates or a color distinction.

### 4.3 Equivalent interaction routes

| Spatial/pointer interaction | Required equivalent route |
|---|---|
| Hover an X-axis branch | Keyboard/semantic navigation to the named axis and branch; touch focus/selection route |
| Scroll the selected Spatial Start axis | Semantic next/previous item or explicit axis navigation command |
| Open StartFolder | Activate named folder entry from Spatial Start/search/list |
| Drag file to Composer | Select item(s) → explicit “Add to conversation” action; confirm target and pending state |
| Remove attachment chip | Navigate to attachment item → explicit remove action |
| Open ContextDock | Invoke context actions for the current selection; list actions in semantic order |
| Scroll ConversationHistory | Navigate previous/next message or move by logical collection range |
| Timeline fade/edge cue | Explicit start/end/older/newer navigation and collection position; fade is not semantic state |
| Pin/unpin surface | Named action with current pinned state and clear result |
| Dismiss notification | Owner-validated named dismiss/acknowledge action with result |

Touch, speech and switch-control support may be added by their respective input adapters, but cannot bypass the same owner/capability checks. Voice recognition must show/confirm consequential actions rather than silently infer consent.

### 4.4 Focus and announcement behavior

- Only the focused editable control receives text input. Accessibility navigation alone does not redirect keystrokes into a Composer or App.
- Focus changes are announced once when meaningful; pointer hover and decorative motion are not announced as focus.
- Live announcements are classified: `critical`, `action_required`, `polite_status`, `progress`, `decorative_none`. Only the owner can assign severity; Apps cannot promote arbitrary text to OS-critical.
- Coalesce repeated progress/status updates; announce meaningful transitions (started, completed, failed, cancelled), not every frame/percentage tick.
- Modal/recovery surfaces must expose their purpose, available actions and safe exit/return route. No inaccessible keyboard trap; OS policy may require a blocking confirmation, but it must remain fully operable and announce why.
- When a focused node is removed/disabled/revoked, move focus through the B safe-anchor policy and announce a concise reason without reading protected payload.

## 5. Accessibility preferences and presentation interaction

Accessibility preferences are user policy inputs, not capabilities and not hints that components may ignore:

- High Contrast uses D's post-compositing contrast requirements and non-color cues; essential status cannot disappear.
- Reduced Motion uses D's static/instant alternatives without changing semantic order, final state or focus.
- Reduced Transparency uses opaque/outlined surfaces and must not alter semantic availability.
- Text scaling/reflow must preserve logical traversal, visible focus indication, labels and action reachability. Exact breakpoints and minimum target metrics remain OPEN for later component previews and accessibility validation.
- Captions/transcripts or text equivalents are required for meaningful audio-only status/media where supported. Sound never becomes the sole notification or consent signal.
- No flashing/strobing or rapidly repeating motion is required to perceive state.
- A user can inspect and change accessibility preferences through a stable OS-owned route even when ordinary Apps or AI are unavailable.

## 6. Privacy classification and disclosure model

### 6.1 Content classes

Classification is assigned by the canonical data owner/policy service, inherited conservatively by projections and attachments, and cannot be downgraded by UI code or an App:

| Class | Meaning | Default presentation/access |
|---|---|---|
| `public` | Explicitly designated for broad display/use | May be shown in authorized surfaces; external/AI use still requires the relevant service policy |
| `private` | User/workspace content not intended for ambient disclosure | Show only in authorized context; avoid unsolicited announcements/previews |
| `sensitive` | Personal, confidential or high-impact content | Redact in ambient surfaces/notifications/diagnostics; require explicit scoped access for content read and AI use |
| `restricted` | Secret, credential, security/recovery material or policy-prohibited content | No ordinary preview, screen-reader announcement, indexing or AI-context inclusion; only dedicated OS policy-authorized flow if one exists |

Unknown classification is treated as `sensitive` for disclosure decisions. Classification is not inferred from filename extension, visual appearance or user identity alone. Source owner may raise classification; lowering requires an explicit owner-controlled reclassification workflow and audit event.

### 6.2 Disclosure stages — never collapse them

1. **Reference:** create/store a stable reference to an object. No payload read.
2. **Metadata inspection:** obtain only explicitly listed safe metadata (for example type/size/source label); metadata can itself be sensitive and is filtered by policy.
3. **Content read/processing:** controlled resolver reads bytes or extracts text under a separate `content.read` authorization, bounded size/time/memory and exact source version.
4. **AI-context inclusion:** user authorizes specific selected content, target AI/session, purpose and scope. Inclusion creates a versioned context grant; it is not implied by read permission.
5. **Submission/transmission:** explicit confirmation sends the selected message and authorized context to the named session/service. A context grant alone does not submit.

Each stage records its own request/event identity, actor, owner, target, source version, purpose, scope, decision and result. Denial at a later stage does not retroactively authorize or imply earlier stages.

### 6.3 Consent record

A consent grant must be explicit, informed, scoped and revocable, with at least:

- `consent_id`, `policy_version`, `actor_id` and authenticated interaction context;
- exact `source_owner`, `object_id`, `generation` and immutable source/version or snapshot identity;
- exact target `service_id` and `session_id` (no wildcard “any AI” default);
- allowed operation (`read`, `extract`, `include_in_context`, `submit`) as separate permissions;
- purpose, selected range/items and whether recursive/container expansion is allowed;
- disclosure class and any redaction/transformation applied;
- creation time, expiry/one-shot semantics and revocation state;
- user-visible summary and audit event identity.

A consent UI must state what is selected, what will be read, which service/session receives it, whether a folder/container expands, and whether the action sends now or only prepares a draft. Defaults are least-privilege: selected items only, no recursive folder traversal, no background monitoring, no indefinite grant, no automatic submission.

### 6.4 Revocation and races

- Revocation prevents new reads, extraction, context refresh and submissions using that grant. In-flight operations receive cancellation and must re-check authorization immediately before publishing/committing results.
- If cancellation races with an external submission and the outcome is uncertain, report `outcome_unknown` and reconcile with the target service; never claim unsent or retractable unless confirmed.
- Revocation does not imply deletion of source files or guarantee erasure of data already transmitted/retained by an external service. Explain the boundary and provide available session/context removal controls where supported.
- Consent expires on source generation change, target session change, purpose/scope change, policy-version incompatibility or explicit revocation. Never silently rebind to same-name content.
- A retry after denial/expiry requires a new explicit consent decision. No hidden background retry after a user cancels.

## 7. Conversation, notification and attachment privacy

### 7.1 ConversationHistory

- History is a read-only projection of canonical conversation records. Privacy filters apply before rendering, indexing, search snippets, semantic tree publication and assistive announcements.
- The default ambient/locked/overview presentation must not expose sensitive message bodies, attachment names or previews. Use redacted placeholders and require an explicit authorized reveal action.
- Search results/snippets inherit the source message's classification. Search must not become a side channel for restricted text.
- Author, timestamp and message status may be exposed only when policy allows; even metadata can be sensitive. Do not assume timestamps are harmless.
- A user may hide/redact a message from a particular projection without mutating the canonical conversation record. Canonical deletion/retention is a separate Conversation service operation.
- Screen-reader navigation follows the same authorization and redaction as visual presentation. It must not read hidden/occluded/faded payload merely because the node exists.

### 7.2 ConversationComposer and PendingAttachmentSet

- Draft text, pending attachment references, resolved content, AI context and submitted message are distinct states and stores/owners.
- Adding a reference to PendingAttachmentSet does not authorize content read, AI inclusion or submission. The UI must show pending/awaiting-consent where needed.
- Attachment list semantics expose safe name/type/status only; sensitive names/metadata are redacted until reveal is authorized.
- Before submit, revalidate every source reference, generation, classification, consent grant, target session and operation scope. A stale/denied item blocks that item and is reported explicitly; no silent substitution.
- Removing an attachment removes the pending reference/grant associated with that item, not the source object. It must also prevent later background resolution under the removed pending request.
- Draft recovery is local owner policy; it must not silently restore old consent or re-submit after crash/reconnect.

### 7.3 Folder and ContentHandoff

- Folder listing is a metadata projection under folder-read/list policy. Opening a folder does not recursively read file contents.
- Drag/drop, keyboard “Add to conversation”, touch “Share” and assistive activation all invoke the same ContentHandoffController and same consent sequence.
- Drop creates only a pending reference. No implicit content read, OCR, indexing, recursive traversal, AI inclusion or submission.
- Whole-folder handoff requires a separate explicit scope choice and visible item count/range where available; default is no recursion. Symlinks/external references and hidden items require explicit policy decisions, never implicit traversal.
- If a source is inaccessible, preserve a redacted failed/denied item rather than leak its name/content or silently discard it.

### 7.4 Notifications and OS surfaces

- NotificationService owns canonical notification data and sensitivity. SystemRail/Tray/History expose policy-filtered projections only.
- Sensitive notification previews are redacted in ambient, locked or shared-display contexts; explicit reveal requires user action and current authorization.
- Screen readers announce a safe notification summary by default. Reading full content is an explicit reveal action; restricted content is never announced through ordinary notification flow.
- Apps cannot label their own notification as system-critical, suppress redaction or imitate OS security/recovery UI.
- OS recovery/security content remains accessible but must avoid echoing credentials/secrets into announcements, logs or App-visible semantic nodes.

## 8. Diagnostics, audit and retention

- Diagnostics record decision metadata, stable event IDs, policy version, outcome/error class and bounded reason codes; never log raw message bodies, file bytes, credentials, access tokens, secret paths or extracted private text by default.
- Audit records for consent/read/context/submit/revoke are themselves privacy-controlled and bounded. Access to audit data is owner-authorized; Apps cannot inspect another App's consent history.
- Redaction is applied before fan-out to notifications, logs, crash reports, telemetry, semantic trees, previews and AI context.
- Retention periods, durable storage, cryptographic erasure and external-service retention are not defined here; the canonical service owner must define them before production data use. Until then, no claim of deletion/erasure guarantees.
- Backup, synchronization, export and cross-device restore must preserve classification, consent scope and revocation state. A restored draft must not resurrect expired grants.

## 9. Component policy matrix

| Component | Semantic contract | Privacy contract |
|---|---|---|
| SystemRail/SystemTray | Stable OS landmarks, status roles, named actions, recovery route | Filter notification/status previews; never expose credentials/secrets |
| SpatialStart | Named landmark, two named axes, ordered branches/items, non-spatial traversal | App names/status follow workspace visibility policy; no content reads from hover |
| StartFolder | Folder landmark, main collection, parallel tab relation, item counts where authorized | Listing metadata only; no recursive content reads; source classification inherited |
| ContextDock | Named action group, provider/action descriptions, result announcements | Revalidate selected object/version/capability at invocation; hide unauthorized actions |
| ConversationHistory | Chronological collection, message identity/author/time/status, previous/next navigation | Redact sensitive body/metadata before display, search, semantic exposure and speech |
| ConversationComposer | Separate textbox landmark, draft/validation/submit state, attachment collection | Draft/pending/context/submitted separation; per-item consent and pre-submit revalidation |
| PendingAttachmentSet | Item status, safe name/type, add/remove/retry actions | Reference != read != context != submit; remove cancels pending work, not source |
| AppCapsule/Overview | Named App/workspace collections and explicit recall/move actions | Only authorized App metadata; no hidden process/window content disclosure |
| NotificationService projection | Status/live-region class and acknowledge/dismiss actions | Owner classification, ambient redaction, explicit reveal, safe announcement |
| OS recovery/security | Always reachable semantic landmark and deterministic actions | Avoid exposing credentials/secrets; OS-only protected details |

## 10. Failure and degraded-mode behavior

- If semantic snapshot is unavailable/stale, retain the last valid semantic projection only if its source generation and policy remain valid; otherwise expose a clear unavailable landmark with OS recovery/navigation actions.
- If the screen reader/assistive output provider disconnects, preserve semantic state and user navigation position; do not mark actions complete. Reconnect requires a fresh snapshot and authorization revalidation.
- If a content resolver, consent broker or AI session is unavailable, do not read or submit. Keep a visible/semantic pending or unavailable state and allow cancel/remove.
- Under resource pressure, preserve OS landmarks, focus indication, essential labels, consent/review/cancel actions and privacy redaction. Degrade decorative semantics, optional announcements, large previews and nonessential indexing first.
- If policy/classification cannot be resolved, treat content as `sensitive`; if consent status cannot be resolved, treat it as not granted.
- App/AI failure must not remove the ability to inspect pending items, revoke/cancel consent, navigate system recovery or continue using other surfaces.

## 11. Acceptance checklist

- [ ] Semantic node envelope includes stable owner-scoped identity, generation, role, name, state, actions, relations, order, sensitivity and policy-safe value/description.
- [ ] Semantic snapshots are immutable/versioned, bounded, atomic and reject stale/malformed/cross-generation relations.
- [ ] Meaningful controls have localized names/roles/states/actions; no color/icon/position/motion-only information.
- [ ] Keyboard and assistive traversal is deterministic and independent of pixel layout; all essential actions have non-pointer equivalents.
- [ ] Keyboard focus, accessibility cursor, selection, hover and attention remain separate; activation is owner-validated.
- [ ] Spatial Start is semantically two axes; Folder is one content collection with a parallel tab relation; History and Composer are separate landmarks.
- [ ] Screen-reader announcements obey owner severity, redaction, event identity and coalescing policy.
- [ ] High Contrast, Reduced Motion, Reduced Transparency and text scaling preserve semantic order, labels, focus and actions.
- [ ] Content classification defaults unknown data to sensitive; consumers cannot downgrade it.
- [ ] Reference, metadata, content read, AI-context inclusion and submission are separate operations and authorization stages.
- [ ] Consent identifies exact source version, target service/session, purpose, selected scope, operation, expiry and revocation state.
- [ ] Folder drop/selection/assistive handoff creates only a pending reference; no implicit read, recursion, AI inclusion or submit.
- [ ] Submit revalidates source generation, classification, consent, target and operation immediately before commit.
- [ ] Revocation cancels future/in-flight work where possible, blocks retries and handles uncertain external outcomes honestly.
- [ ] History/search/notifications/semantic output/diagnostics redact before fan-out; no raw sensitive payload in default logs.
- [ ] Draft restore never restores expired consent or auto-submits.
- [ ] Degraded mode preserves system navigation, semantic access, consent review/cancel, redaction and LKG; unknown policy fails closed.
- [ ] Later validation uses pure in-memory semantic snapshots, deterministic traversal/replay, fake policy/consent/resolver providers and redaction assertions; no real user content or external AI submission.

## 12. Explicit OPEN items

- Exact standardized role/action vocabulary and interoperability mapping for target assistive technologies.
- Concrete semantic wire schema, serialization, IPC, version negotiation and resource quotas.
- Exact keyboard key bindings, navigation gestures, switch-control protocol and speech command confirmation (W4.13 and later adapters).
- Text scaling breakpoints, minimum target dimensions, focus-ring metrics and full responsive reflow fixtures.
- Locale fallback, pronunciation dictionaries, braille output, captions/transcripts and per-user speech preferences.
- Exact privacy classification taxonomy per domain, reclassification authority and policy conflict resolution.
- Consent UX visual design, confirmation phrase requirements for high-impact actions, delegated/guardian flows and session-sharing model.
- Durable consent/audit retention, cryptographic erasure, backup/sync, external AI provider retention and deletion guarantees.
- Multi-user/shared-display/remote-session threat model and locked-screen policy details.
- Accessibility conformance testing with real assistive technologies; none is claimed by this semantic contract.
- Runtime semantic tree provider, screen-reader bridge, consent broker, content resolver and AI session enforcement remain unimplemented and separately gated.

## 13. Safety and maturity

Documentation-only semantic/privacy contract. No runtime code or tests changed/executed. No pytest, broad discovery, py_compile, filesystem content reads, VM/Guest, kernel, namespace, mount, L5, GPU/display/audio/input hardware, device access or external AI submission. The daily host remains protected under the A-grade boundary. No commit/push.

**Acceptance maturity:** SPECIFIED policy and semantic contract only. It does not prove accessibility conformance, privacy isolation, consent enforcement, data erasure, external service behavior or production security.
