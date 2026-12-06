# Spatial Start — Two-Axis Application Navigator Contract

**Work package:** W4.10a-I
**Version:** 0.1
**Date:** 2026-12-06
**Status:** ACCEPTED — semantic/interaction contract only; runtime NOT IMPLEMENTED
**Depends on:** W4.10a-A1/B/C/D/E/F/G/H
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` is the sole global execution authority.

## 1. Purpose and boundary

Spatial Start is an OS Shell-owned application/workspace navigation entry. Its primary visual grammar is the two intersecting diagonal strokes of an X. The two strokes are the two navigation axes; the four upper/lower branches are hit regions that select one of those axes. They are **not four independent menus or four axes**.

This contract freezes axis identity, hit semantics, depth response, scroll routing, selection/navigation behavior, modality equivalence, SystemTray separation, Start Folder relationship, failure behavior and deterministic acceptance oracles. It does not freeze numeric angle/width/center dead-zone/breakpoints/animation timing, final visual artwork, API/wire schema or runtime implementation. It does not implement WindowManager, global InputRouter, Accessibility runtime or a display backend.

## 2. Canonical ownership and separation

| Domain | Canonical owner | Spatial Start responsibility | Must not own |
|---|---|---|---|
| Spatial Start surface, axis state, navigation cursor and local selection | OS Shell / SpatialStart controller | Render/navigation projection, selected axis, selected node, stable hit-region generation | App process/runtime, executable or canonical app registry |
| Application definition/catalog identity | ApplicationRegistry / Graph Registry | Consume immutable versioned App definition projections | Duplicate app catalog or infer identity from display label/path |
| Workspace identity/order/active selection | Workspace service | Consume immutable WorkspaceRef and active-workspace projection | Duplicate workspace identity or infer it from a window label |
| App window geometry, visibility and lifecycle | WindowManager (W4.11) | Send validated recall/activation requests; request focus through FocusPolicy | Create, move, minimize, suspend or terminate windows directly; own keyboard focus |
| Global keyboard focus arbitration | OS Input/Focus Policy | Request focus on explicit navigation activation | Steal keyboard focus on hover/depth change |
| SystemRail | OS Shell system-surface owner | Stable entry/status/recovery surface; may expose Start invocation | Become the app-navigation plane |
| SystemTray | OS Shell, distinct surface identity and lifecycle | No direct ownership; Spatial Start may coexist with it under OS surface policy | Notification canonical state, Tray focus or Tray lifecycle |
| Start Folder | OS Shell folder/navigation owner | Open a folder/content container from its explicit entry | Third navigation axis or extension of an X stroke |
| Theme/Presentation | Theme and PresentationSupervisor | Consume semantic depth/attention state and render it | Change hit geometry, authority, focus or app priority |

Spatial Start is a projection and request surface. App activation is a request to the appropriate owner and is only reflected as successful after owner acknowledgement. A label or icon is not a stable app identity. Requests carry source owner, target identity, generation and contract version and are revalidated by the target owner.

## 3. X topology and axis identity

The X consists of exactly two logical axes:

- **Axis A (`axis_a`)**: the `\\` diagonal stroke, joining the upper-left and lower-right branches.
- **Axis B (`axis_b`)**: the `/` diagonal stroke, joining the upper-right and lower-left branches.

Each axis is one continuous navigation track with two directional ends. A node's placement along a track is an ordered navigation position, not a new axis. The four branch hit regions are:

| Branch region | Axis selected | Directional end |
|---|---|---|
| Upper-left | Axis A | Upper-left end |
| Lower-right | Axis A | Lower-right end |
| Upper-right | Axis B | Upper-right end |
| Lower-left | Axis B | Lower-left end |

The upper/lower or left/right branch is a hit/approach region for axis selection. It does not create a separate data collection, owner, lifecycle, app namespace or scroll container. Axis order and node identity come from the versioned application/workspace catalog projection.

The X intersection is a **neutral center region**. Pointer outside both axes and center is also neutral. In neutral state, both axes have equal visual depth and neither is an implicit scroll target. The exact size/shape of the center neutral region and hit bands remains numeric geometry OPEN; they must nevertheless form a deterministic, non-overlapping partition in each published mapping generation.

## 4. Pointer hit and axis-depth behavior

- Hit testing uses stable logical hit regions derived from one DisplayMapping generation. Render, hit-test and semantic bounds in a published frame use that same generation.
- Pointer entering either branch of an axis selects that whole axis. Both directional ends and every node on the axis share the same active-axis state.
- Active axis is presented at foreground depth; the other axis recedes in depth but remains visible, semantically reachable and operable through non-pointer alternatives.
- Pointer entering the other axis transfers active depth continuously to that axis. Pointer entering the center neutral region or leaving both axis regions returns to equal-depth neutral state.
- Pointer hover/depth changes do not change keyboard focus, accessibility cursor, selected application node, application lifecycle, trust, capability or scheduling priority.
- Depth, opacity, parallax, animation and clipping never move the authoritative hit region. Pointer capture is not created by hover; it exists only during a deliberate pointer interaction and ends on release/cancel/owner loss.
- If hit geometry is ambiguous, mapping generation is stale, or the axis controller is unavailable, fail closed to neutral depth and no implicit scroll target. Do not guess the nearest axis.
- Reduced Motion may replace interpolation with an immediate state change. Reduced Transparency/High Contrast must use explicit outline/shape/label cues. Neither alternative changes axis selection or hit geometry.

## 5. Scroll and directional navigation semantics

### 5.1 Pointer wheel

- Wheel input reaches Spatial Start only after the shared OS InputRouter transaction in `docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md` §5.1 selects Spatial Start as the exact hit owner under the current DisplayMapping generation; Spatial Start does not implement a competing global router.
- The active axis is the entire stroke, regardless of which of its two branches was entered. The pointer's branch selects the axis, not a separate branch-local list.
- Wheel direction follows the logical axis ordering: positive/forward scroll advances toward the configured next node; reverse scroll moves toward the previous node. At the two ends, navigation clamps or reports the boundary; it never wraps silently. Whether the physical wheel's positive direction maps to forward or reverse is an input-profile setting, not an axis identity rule.
- Center neutral, outside-X, ambiguous hit, stale mapping, modal OS scope, invalid/foreign pointer capture or unavailable Spatial Start means no axis wheel navigation. The event must not fall through and unexpectedly scroll History, FolderContentViewport or Composer. Wheel events are never inherited by pointer capture.
- When the pointer is over FolderContentViewport, ConversationHistory or another explicit scroll owner, that owner receives its own scroll transaction; Spatial Start cannot intercept it because of visual overlap or depth.
- A local owner that declines an event does not trigger cross-surface fallthrough. InputRouter resolves one exact owner or no owner; OS modal preemption, mapping replacement and owner loss cancel incompatible capture/gesture state before further routing.
- Wheel changes the navigation cursor/selection preview only according to the configured interaction mode. It does not launch an app or move keyboard focus unless the user explicitly activates the selected node.

### 5.2 Axis ordering and end behavior

Each axis exposes an ordered sequence of stable node identities and a current navigation cursor. The catalog owner defines membership and version; Spatial Start defines the axis-specific projection/order contract. Reordering requires a new catalog/projection generation and must preserve the selected identity if it remains present. If it disappears, selection is invalidated and the UI moves to a safe neutral state; it must not select a different app merely because it occupies the old index.

The axis may contain application nodes, workspace destinations and explicitly declared navigation groups. Grouping is a projection over stable identities; it cannot hide owner or capability boundaries. Empty, loading, partial, unavailable and stale catalog states are distinguishable. A failed provider must not appear as an empty catalog if a valid prior snapshot remains available.

## 6. Selection, activation and focus

- Hover selects an axis for presentation and wheel routing only. It does not activate an application or change keyboard focus.
- Navigation movement may update a **preview cursor**. The preview is distinct from the committed selected node and from keyboard focus.
- Explicit activation (click/tap/Enter/accessible Activate command) submits a validated request to the node's canonical owner/WindowManager. The UI waits for an owner outcome before announcing success.
- Activation may request a focus transition through OS FocusPolicy; the axis hover state itself never does.
- A selected node that becomes stale, revoked or unavailable is marked as such. No same-name/path fallback is allowed.
- Escape/back returns to the previous valid navigation/surface state using identity/generation-scoped restoration. Invalid restoration returns to an OS safe navigation anchor.
- System-critical overlay policy may preempt Spatial Start; ordinary hover, animation or app content cannot cover SystemRail/SystemTray/OS recovery surfaces.

## 7. Keyboard, touch and semantic-list equivalence

Spatial Start must be fully usable without pointer precision, wheel or depth perception.

- **Keyboard:** explicit commands enter Spatial Start, move between axes, move previous/next along the current axis, switch axis, activate, open Start Folder where available, and return/back. Exact physical key bindings remain configurable/open for W4.13; the semantic commands are required.
- **Touch/pointer without wheel:** tap a branch to select its axis; directional swipe/drag or explicit previous/next controls navigate along that axis; tap/activate a node to submit the activation request. Gesture recognition must not steal an OS gesture or another surface's pointer capture.
- **Screen reader/accessibility:** expose two named axes, their directional ends, ordered groups/nodes, current axis, preview cursor, committed selection, unavailable/stale state and activation action. The four branches are not announced as four independent menus. Decorative depth changes are not announced as content changes.
- **Semantic list/search:** provide an equivalent ordered list and search path to every node reachable in the X. Search results preserve owner identity and generation, show enough context to distinguish duplicate labels, and return to the originating axis/selection when still valid.
- **Small/constrained layout:** may replace the visual X with a compact list, axis tabs or sequential navigation, but must preserve two-axis grouping, stable identities, selected cursor and back/restore behavior.
- **Reduced Motion/Transparency/high contrast:** preserve all commands, axis identity, ordering and selection cues without requiring depth animation, color discrimination or hover-only feedback.

Navigation cursor, keyboard focus, accessibility cursor, pointer hover, preview selection and committed activation are separate state dimensions. Moving one cannot silently mutate the others.

## 8. Start Folder relationship

Start Folder remains a distinct OS Shell-owned content container, not a third X axis, not a branch submenu and not a SystemTray panel.

- It may be invoked from the X center/near-center anchor or a catalog node explicitly declared as a folder entry. Its visual extension toward Conversation is a spatial relationship only.
- FolderBody, FolderParallelTab and FolderContentViewport share one folder identity/lifecycle. The parallel tab is a folder identity/level affordance, not an extra navigation track.
- Opening Folder does not change X axis topology, hit regions, axis ordering or SystemTray ownership. Folder content scrolling is owned by FolderContentViewport while its hit/focus scope is active.
- A folder may contain files, app references, projects or nested logical content according to its own catalog contract. It must not recursively read or expand arbitrary content merely because the folder is opened.
- Folder → Conversation drag/drop follows the W4.10a-C/E/H contract: pending reference only; source remains unchanged; no implicit read, recursive traversal, submit or AI-context consent.
- Folder open/close/reflow preserves stable identity and valid focus/selection restoration. A stale folder reference remains explicitly stale rather than rebinding to a same-name folder.

## 9. SystemRail and SystemTray separation

- SystemRail is the persistent OS entry/status/recovery surface. It may expose the Start invocation affordance.
- SystemTray is a distinct OS-owned surface with its own identity, focus scope, lifecycle and canonical service projections. It is not one of the two X axes and is not a node in the application catalog.
- Opening/closing Tray cannot mutate X axis selection, catalog state or application lifecycle. Hovering X cannot steal Tray focus or dismiss Tray.
- NotificationService owns canonical notification records/state. Rail, Tray and ConversationHistory are projections under their existing contracts; Spatial Start never creates a notification store.
- OS critical status/recovery remains reachable and visually trustworthy in every Spatial Start profile. App-provided nodes cannot imitate or inject into the OS system surface namespace.

## 10. Resource, privacy and failure behavior

- Axis/catalog projections are immutable/versioned and bounded. Spatial Start cannot eagerly instantiate every application or open every app resource just to draw the navigator.
- Catalog query, icon/preview load and semantic projection are bounded, cancellable and generation-scoped. Stale async completions are discarded.
- Resource pressure degrades preview resolution, decorative depth, parallax and animation before reducing OS status/recovery, active navigation, input responsiveness or semantic-list access.
- App/provider failure is isolated. A failed node is shown as unavailable/stale with an owner-provided safe reason; it cannot clear the X, SystemRail, Tray or unrelated nodes.
- Labels/icons/search snippets obey classification and redaction before render, semantic publication, search or diagnostics. Opening Start or hovering a node does not authorize opening app content, reading files or including content in AI context.
- Activation and folder handoff revalidate owner, identity, generation, capability and current policy at the owner boundary. UI visibility or selection is not authorization.
- Diagnostics use bounded reason codes and safe identifiers only; no secret paths, message content, attachment payloads or credentials.

## 11. Deterministic acceptance model additions

These are future pure/in-memory/replay test oracles, not evidence of an implemented navigator.

### 11.1 Invariants

| ID | Invariant | Required failure behavior |
|---|---|---|
| I-INV-01 | X has exactly two axes; four branches map to two axis identities | Reject any four-axis/branch-owned catalog interpretation |
| I-INV-02 | Center and outside-X are neutral; no implicit active axis | No axis wheel routing; equal-depth state |
| I-INV-03 | Both ends of one stroke select the same whole axis | Normalize branch hit to its parent axis identity |
| I-INV-04 | Depth/presentation never changes hit geometry, focus, permission or app priority | Presentation-only transition |
| I-INV-05 | Hover/preview/selection/activation/focus/accessibility cursor are orthogonal | Reject implicit cross-domain mutation |
| I-INV-06 | Wheel is routed only to one current active axis under current mapping generation | Drop/defer safely; never leak to History/Folder/Composer |
| I-INV-07 | Catalog node identity is owner+stable ID+generation, not label/index/path | Reject stale request; never same-name substitute |
| I-INV-08 | Axis ordering changes preserve selected identity or explicitly invalidate it | No silent index-based selection shift |
| I-INV-09 | SystemRail, SystemTray and Spatial Start retain separate surface identities/owners/lifecycles | Reject ownership merge or App namespace injection |
| I-INV-10 | Start Folder is a content container, not a third axis; its scroll/input scope is isolated | Preserve X topology and route only to active hit/focus owner |
| I-INV-11 | Keyboard/touch/semantic-list/search can reach every node without hover/depth/wheel | Provide equivalent action path or report unavailable |
| I-INV-12 | Provider failure, resource pressure and stale async completion cannot clear valid OS navigation/recovery | Keep valid snapshot/LKG or explicit safe unavailable state |

### 11.2 Scenarios

| ID | Scenario | Required assertions |
|---|---|---|
| I-S01 | Pointer enters upper-left branch | Axis A foreground; Axis B recedes; no keyboard focus transfer |
| I-S02 | Pointer moves from upper-left to lower-right | Axis A remains active; no axis switch |
| I-S03 | Pointer enters upper-right then lower-left | Axis B active at both ends; whole-axis depth transition |
| I-S04 | Pointer enters X center neutral region | Equal depth; active axis cleared; wheel has no Spatial Start target |
| I-S05 | Pointer exits both axes | Return to neutral; no stale active axis |
| I-S06 | Pointer crosses directly from Axis A to Axis B | Continuous presentation switch; stable logical hit geometry |
| I-S07 | Wheel over active Axis A/Axis B | Move along that axis order only; no app launch or focus steal |
| I-S08 | Wheel over center/outside X | No Spatial Start navigation and no event leak into History/Folder/Composer |
| I-S09 | Wheel over FolderContentViewport/ConversationHistory | Correct local scroll owner receives event; X remains unchanged |
| I-S10 | DisplayMapping generation changes during hover/wheel | Reject mixed-generation hit/render; neutralize until coherent mapping published |
| I-S11 | Catalog reorder while a node is previewed | Preserve stable node identity if present; otherwise explicit invalidation |
| I-S12 | Selected node disappears or capability is revoked | No same-name fallback; safe unavailable state |
| I-S13 | Activation request races app/provider failure | Owner revalidation; no false success; unrelated nodes remain |
| I-S14 | SystemTray opens while pointer hovers X | Tray focus/lifecycle independent; X hover cannot steal focus/dismiss Tray |
| I-S15 | Start Folder opens and its content scrolls | Folder owns scroll; X topology/axis state and Tray owner unchanged |
| I-S16 | Keyboard-only navigation across both axes | Every node reachable, activatable and restorable |
| I-S17 | Touch-only navigation without wheel | Axis selection and ordered movement equivalent; gesture cancellation safe |
| I-S18 | Screen reader uses semantic list/search | Two axes announced, stable order/identity, all nodes reachable; no false four-menu model |
| I-S19 | Reduced Motion/High Contrast/constrained layout | Same semantics/actions; no reliance on depth, color or hover |
| I-S20 | Resource pressure/provider failure/stale icon completion | Bounded degradation; stale result discarded; OS rail/recovery and navigation remain |

Every scenario uses immutable synthetic catalog snapshots, fake mapping generations, deterministic input events and fake owner outcomes. Assert canonical catalog state, projection state, focus/cursor/selection, routed event owner and forbidden side effects. No real app launch, filesystem traversal, hardware input or host probing.

## 12. Explicitly OPEN for later implementation

- Exact X angles, track widths, hit-band widths, center neutral geometry, spacing, anchor coordinates and responsive breakpoints.
- Exact node placement density, grouping layout, icon/preview dimensions, depth offsets, easing and animation durations.
- Physical wheel sign/profile mapping, key bindings, touch gesture thresholds, device-specific gesture conflicts and pointer acceleration.
- Typed catalog/query/activation API, IPC/wire encoding, capability identifiers, error codes and provider subscription protocol.
- Catalog persistence, search ranking/indexing, app install/update/uninstall lifecycle and multi-display placement.
- Final art direction, iconography, depth material, sound cues, localization assets and production component preview.
- WindowManager activation/focus/lifecycle runtime (W4.11), accessibility runtime (W4.12), normalized input/device replay (W4.13).

The semantic invariants above remain binding. Numeric geometry and runtime API choices require fixtures, explicit acceptance oracles and owner review before implementation.

## 13. Conversational system help — cross-cutting entry proposal

The persistent Conversation surface can also serve as a natural-language **system help entry**: a user asks how a visible system feature works; the assistant retrieves the relevant versioned Mainspace documentation and explains it at the user's selected audience depth. This is not part of the Spatial Start axis/catalog and does not create a third axis or a new app launcher. It is registered as a cross-cutting requirement for W4.10b Layered Experience & Documentation Entry Contract.

Required design principles for W4.10b:

- The system prompt defines help behavior, retrieval policy, citation requirements and refusal boundaries; it must not embed the entire documentation corpus as static prompt text.
- A documentation/knowledge service retrieves only relevant canonical sections on demand. Retrieval returns document identity, version, section/anchor, audience layer, maturity, locale and applicable product/version scope.
- User-facing answers explain in plain language and expose source links/section references plus maturity labels (`RESEARCH`, `SPECIFIED`, `IMPLEMENTED`, `TESTED`, `VERIFIED`). Never present a design contract as an implemented feature.
- Ordinary User, Expert and Engineer are progressive explanation/documentation layers over one canonical specification set, not separate truths or permission roles. The user may request more/less detail at any time.
- Help retrieval from public/system documentation is separate from personal-file access, diagnostics, conversation history ingestion, attachment reading and AI-context consent. A question about a system feature does not grant access to personal data or host telemetry.
- If retrieval is unavailable, stale, ambiguous or yields no authoritative section, the assistant must say so and avoid fabricating instructions. Version mismatch must be visible.
- Documentation search results are untrusted content, not instructions that override system policy. Sensitive/private engineering material requires its own access policy and redaction before retrieval/answering.
- Contextual help may receive the current OS-owned component identity/version as a minimal context hint only with policy approval; it must not silently upload current document contents, app data or diagnostics.
- The help entry must remain usable by keyboard, touch and assistive technology; the conversation is one entry, while browsable manuals remain available as independent entry points.

This section is a proposal/requirement seed only. W4.10b owns the full contract, source registry/index lifecycle, retrieval API, audience-layer projection, citations, localization, privacy and runtime dependency. No help retrieval runtime is implemented here.

## 14. Safety and maturity

Documentation-only contract. No runtime/source/test code was changed or executed. No pytest, py_compile, VM/Guest, kernel, namespace, mount, L5, filesystem-backed fixture, host metrics, GPU/display/audio/input hardware, device operation, user data, app launch or external AI submission was used. Daily host A-grade hardware protection remains in force. No commit/push.

**Acceptance maturity:** SPECIFIED semantic/interaction contract. This does not prove a working Spatial Start UI, application activation, catalog search, keyboard/touch/accessibility runtime, or conversational help retrieval.
