# Spatial Desktop — Visibility & Motion Policy

**Work package:** W4.10a-D  
**Status:** SPECIFIED — semantic policy contract; no visibility/motion runtime  
**Depends on:** W4.10a-A1 coordinate/surface ownership, W4.10a-B state/focus, W4.10a-C component contracts, W4.10 Theme token contract, Presentation System and Resource Priority/Continuity contracts  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`; implementation remains gated behind W4.10a completion and later runtime slices.

## 1. Purpose and non-goals

This contract defines how Mainspace surfaces remain perceivable, distinguishable, reachable and recoverable while visual prominence, opacity, depth, motion and optional effects change. It covers normal presentation, user preferences, accessibility-oriented alternatives, attention cues, pinning and resource-pressure degradation.

It does not implement an animation scheduler, compositor, WindowManager, accessibility tree, input router, audio engine or display backend. It does not select final art assets, theme palettes or physical pixel geometry. Numeric timings below are policy ceilings/reference bands for later fixtures, not measured hardware guarantees.

## 2. Authority invariants

1. **Visibility is not authority.** Opacity, blur, depth, animation, z-like visual elevation, pinning and attention prominence cannot grant/revoke capability, trust, ownership, keyboard focus, input capture, process priority or lifecycle state.
2. **Presentation is not hit testing.** All hit regions and semantic bounds use the same stable logical geometry and DisplayMapping generation as defined by A1. A visual transition cannot move, resize or disable a hit region. A real layout change requires an explicit owner transaction that updates render, hit and semantic geometry together.
3. **Hidden is not destroyed.** A surface being visually subdued, occluded, collapsed or minimized does not delete its records, drafts, attachments, app state or source data. Minimize/suspend/terminate remain separate WindowManager lifecycle decisions.
4. **System continuity wins.** OS critical/recovery surfaces, SystemRail and the safe recovery entry remain perceivable and reachable. App content cannot cover, impersonate, dismiss or reduce their trusted presentation.
5. **No color/motion-only state.** Every meaningful state has a semantic label and at least one non-color, non-motion cue (text, icon with accessible name, outline, shape, pattern or explicit status marker).
6. **User preference is respected without breaking safety.** Reduced Motion, Reduced Transparency, High Contrast, text scaling and pinning change presentation policy only; they do not weaken OS policy or authorization.

## 3. Visibility state model

Visibility is a presentation dimension orthogonal to workspace mode, keyboard focus, pointer hover, accessibility cursor, selection and application lifecycle.

Each surface presentation snapshot must distinguish at least:

- `primary`: current principal working surface; fully presented under the active contrast/text policy.
- `secondary`: available neighboring surface; may be visually quieter but remains identifiable and reachable.
- `deemphasized`: intentionally lower visual prominence; must retain readable identity/essential status and stable hit/semantic bounds.
- `collapsed`: content body is not currently laid out; a stable owner-controlled recall affordance remains visible/reachable unless the user explicitly closed the surface.
- `occluded`: covered by another valid surface; underlying owner/state remains intact and the surface can be restored by navigation.
- `hidden_by_user`: explicitly hidden/closed at the surface layer; this is not data deletion or process termination.
- `system_critical`: OS-owned critical/recovery presentation; cannot be faded, blurred, hidden, pinned underneath App content or displaced by ordinary attention effects.

These are descriptive presentation states, not a universal linear enum. A surface may be `secondary` while retaining keyboard focus, or be visually `primary` without owning keyboard focus. The owner must publish an explicit reason and stable identity for transitions; consumers must not infer visibility from opacity alone.

### 3.1 Opacity and fade rules

- Opacity is an effect on rendered pixels only. It never changes existence, hit testing, focus, semantic-tree presence, authorization or lifecycle.
- Do not apply a global alpha multiplier to an entire interactive surface if it would make text, controls, focus indicators or status unreadable. Separate decorative background/elevation effects from content and control rendering.
- Essential text, control labels, selected/focused states, warnings, errors, system status and recovery affordances must remain fully legible. Their visibility cannot depend on a transient fade completing.
- A viewport-edge fade (for example ConversationHistory) may affect only the clipped visual content approaching the viewport boundary. It must not mutate history records, ordering, selection, editing state, focus, semantic availability or the stable Composer surface. A non-animated scroll/semantic navigation route must still expose the content.
- Decorative non-interactive material may fade to zero. An interactive or semantically essential item may not fade to zero while it remains an active target. If it must leave the layout, the owner first transfers/revokes interaction eligibility through an explicit state transition and retains a recall path where required.
- Never use opacity as the sole disabled-state indicator. Disabled controls need explicit disabled semantics and a non-color cue; their action owner must reject activation regardless of visual state.

### 3.2 Contrast and legibility

Contrast is evaluated after alpha compositing against the actual resolved backdrop, not from token values in isolation. A translucent surface must be checked against every backdrop it can legally overlap; if the backdrop is unknown or changes, use an opaque/safe fallback rather than assume contrast.

Policy targets for later fixtures:

| Content class | Target | Rule |
|---|---:|---|
| OS critical/recovery text and essential system status | 7:1 | Must remain readable in every supported presentation profile |
| Ordinary body text and essential control labels | 7:1 preferred; never below 4.5:1 | High Contrast must be able to raise contrast without relying on hue |
| Large text | 4.5:1 preferred; never below 3:1 | Size classification must be semantic/token-backed, not guessed from raster pixels |
| Non-text control boundaries, focus indicators and meaningful icons | 3:1 | Must remain distinguishable from adjacent colors/surfaces |
| Decorative content | No fixed ratio | May be omitted/degraded; must not carry unique state or action meaning |

These are design targets aligned to familiar contrast thresholds, not a claim that the whole UI is WCAG-conformant. W4.10a-E/W4.12 must define semantic measurement scope, text scaling, screen-reader exposure and complete accessibility validation. If contrast cannot be proven for a dynamic backdrop, the component must choose a solid backing, outline or alternate high-contrast treatment.

## 4. Focus, attention and visual prominence

### 4.1 Separate the signals

- Keyboard focus is owned only by OS FocusPolicy.
- Pointer hover is a hit-test result and may select the active Spatial Start axis; it is not keyboard focus.
- Selection belongs to the relevant component/domain owner.
- Accessibility navigation cursor belongs to Accessibility policy.
- Visual attention is a downstream presentation decision and never claims any of the above.

A component may request an attention treatment with a reason and bounded lifetime. The presentation adapter may accept, soften, defer or suppress the effect according to user preference, severity and resource state. It cannot synthesize focus or activate the target.

### 4.2 Attention classes

Use semantic classes rather than arbitrary per-App z-order:

1. `system_critical`: OS security/recovery or other policy-designated blocking state; rendered through OS-owned trusted surfaces and governed by OS policy.
2. `system_action_required`: important OS-owned action that needs user attention but is not automatically blocking; persistent status/recall affordance remains.
3. `user_directed`: the surface explicitly selected or invoked by the user; visual prominence follows the current workspace mode.
4. `contextual`: relevant to the current selection/task; must not steal keyboard focus or obscure the selected content by default.
5. `passive`: ordinary notifications, background progress and ambient updates; non-blocking, coalescible and quiet by default.
6. `decorative`: atmosphere and non-semantic embellishment; first to be reduced or removed.

Severity is assigned by the canonical OS/service owner, not by App-provided color, animation, sound volume or self-declared priority. Multiple items within a class are ordered by owner-provided event identity/time and policy, not by uncontrolled animation.

### 4.3 Spatial Start axis attention

- Pointer entry into either upper/lower branch selects its parent X-stroke axis; the entire axis receives the foreground visual treatment and the other axis recedes.
- Crossing center and positions outside both stable hit regions are neutral/equal-depth states.
- Four branches remain hit regions for two axes, never four axes. Depth is only a focus cue, never a third navigation axis.
- The non-active axis remains visible, identifiable, reachable by pointer/keyboard/touch/search and has unchanged logical positions/hit regions.
- Switching axes may animate visual depth only; no parallax/transform may alter hit geometry. Reduced Motion uses an instantaneous/static prominence swap.
- Hover-driven attention never steals keyboard focus from Composer, App or another valid focus owner. Explicit activation is required to navigate/focus a node.

### 4.4 Conversation Timeline fade

- Fade boundaries belong to the History viewport, not the underlying conversation record or Composer.
- The fade may communicate scroll continuation, but must not imply deletion, truncation, unread status or a message state change.
- Author identity, timestamps, selection, focus, editing/selection affordances and important status markers remain legible and semantically available.
- Reduced Transparency/High Contrast may replace the gradient with a hard viewport boundary, separator, edge marker or explicit continuation affordance.
- Composer remains a separate stable surface and is not faded because History scrolls.

## 5. Motion policy

Motion is an optional explanation of a state transition, never the state itself. The owner commits semantic state first; the presentation adapter may then animate between valid visual representations. If animation is interrupted, cancelled, skipped or unavailable, the final state must still be correct and immediately usable.

### 5.1 Allowed motion vocabulary

- `instant`: switch directly to the final presentation state.
- `fade`: bounded opacity interpolation for nonessential visual material only; essential content must remain legible throughout.
- `spatial_emphasis`: bounded visual elevation/depth emphasis for navigation feedback; logical geometry and hit regions remain fixed.
- `slide`: bounded presentation-only movement for a surface entering/leaving its visual region; semantic/layout target and interaction routing update through an owner transaction, not by following animated pixels.
- `progress`: bounded, determinate progress indication tied to an owner-provided progress state; no infinite decorative spinner when state is unknown.
- `static`: no transition animation; render the final state with non-motion cues.

Unknown motion types fail closed to `static` or `instant`, never to arbitrary execution.

### 5.2 Duration and interruption

- Normal interaction transitions should be short and purposeful. Initial reference band: 80–220 ms; any single transition is capped at 300 ms unless a separately reviewed, user-controlled media/education experience justifies a different contract.
- No transition may delay input, focus restoration, OS critical/recovery display, cancellation acknowledgement or state publication. Those operations complete independently of animation.
- No unbounded repeating/background animation in shell surfaces. Progress animation must be tied to a live bounded operation and stop on completion, cancellation, timeout or owner loss.
- Every transition supports interruption, cancellation, stale-generation rejection and deterministic snap-to-final-state. A newer owner generation supersedes the older visual transition.
- Motion cannot create false affordances: an item is not actionable merely because it is moving toward a location, and animation completion is not proof that an operation succeeded.

### 5.3 Reduced Motion

Reduced Motion is a first-class policy input, not a theme afterthought:

- Replace spatial depth/parallax, scaling, spring/bounce and sliding transitions with `static` or `instant` state changes.
- Optional fades may be replaced with instant/static; if a fade is retained, it must be short, bounded and never required to understand state.
- Remove decorative loops, pulsing, shimmer and animated backgrounds.
- Preserve state feedback with persistent shape, outline, label, icon, selection marker or layout placement.
- Reduced Motion must not change final geometry, hit regions, focus ownership, selection, operation result or semantic order.

## 6. Transparency and blur policy

Reduced Transparency is distinct from Reduced Motion:

- When enabled, prefer opaque or near-opaque surface fills, explicit borders/separators and solid focus backplates.
- Disable or reduce background blur, glass/translucent layering and backdrop-dependent effects. Do not simulate blur with expensive per-frame CPU work.
- Essential text/control contrast must be evaluated against the resulting solid surface. A component may not compensate for a weak backdrop by fading text.
- If backdrop sampling, composition or contrast resolution is unavailable, fail to a deterministic opaque surface.
- Transparency never expresses trust. OS-owned surfaces use explicit identity/semantic markers and protected ownership, not a special alpha value.

## 7. Pinning and user control

Pinning is a user-owned presentation preference interpreted by the surface owner:

- `pinned` means the surface retains its declared placement/recall prominence within its owner-defined workspace/layout policy; it does not mean always-on-top, keyboard focus, modal status, capability, scheduler priority or immunity from OS recovery.
- `unpin` returns the surface to normal automatic layout/visibility policy without changing its data or application lifecycle.
- User may disable automatic deemphasis/fade for supported surfaces. The system must still preserve layout safety, OS critical overlays, accessibility and resource budgets; it may substitute static compact presentation rather than force-hide pinned content.
- Pinning preference is versioned by stable surface identity and owner scope, not by screen coordinates or display name alone. If the surface identity/generation is invalid, do not attach the preference to a different surface by name/path.
- OS critical/recovery surfaces are not user-unpinnable in a way that removes their availability. Their placement remains OS-policy controlled.
- Pinned surfaces may be compacted/reflowed under constrained display profiles, but must retain a clear recall affordance and must not overlap system recovery or steal focus.

## 8. Resource-pressure degradation and recovery

This section is a **Presentation-local quality policy**, not a second global resource arbiter. The global resource-class admission, dispatch, throttling and protected-reserve order is owned by the existing Resource Priority / Resource Decision services and is specified by `docs/SPATIAL_RESOURCE_AND_CONTINUITY_CONTRACT.md` (F). **F has precedence over this section.** Spatial Desktop components, Theme and App code cannot override the global decision or create a competing priority ladder.

F §7 is the **single outer degradation/admission sequence**. D does not execute a second ladder after F or move work across F's steps. D supplies the Presentation-local detail at the corresponding F stages only:

| F global step | D Presentation-local detail | Constraint |
|---|---|---|
| F-2: decorative motion | Stop decorative/background animation, ambient particles and non-semantic motion | Preserve semantic state and deterministic Reduced Motion alternative |
| F-3: optional effects | Disable blur, backdrop filters, shadows, parallax and other expensive optional effects; use opaque/static equivalents | Never reduce essential legibility or trusted OS identity |
| F-4: replaceable updates | Reduce transition frequency and coalesce repeated visual updates; snap stale transitions to latest valid state | Do not coalesce canonical events, user actions or consent decisions |
| F-5: optional asset decode | Lower optional asset resolution/variant and defer nonessential high-resolution decode; retain validated LKG assets/frames | Exact approved manifest/hash/license and lease required |
| F-7: secondary surfaces | Collapse/reflow nonessential secondary surfaces into stable recall affordances | Preserve identity, focus/selection/draft/scroll state and OS-owned status |
| F-9: noncritical Presentation refresh | Reduce quality/resolution/refresh cost only within the protected Presentation budget and backend policy | F's arbiter and platform backend decide whether this step is feasible |

F-6 announcement coalescing remains in its original global sequence and is not reordered by D. F-1 speculative App/background admission and F-8 ordinary App frame throttling remain global decisions. D cannot demote OS critical work, consume protected reserves or alter the order between F steps. If F does not admit work, no D quality policy can make it eligible.

Never degrade by hiding OS critical/recovery status, removing SystemRail/safe recovery entry, making essential text unreadable, dropping focus/input recovery, changing hit geometry mid-frame, or treating a missing App frame as permission to clear the whole scene.

Recovery is gradual and hysteretic under the global resource owner's decision. Restore Presentation quality only when F reports stable capacity; apply quality improvements in reverse order within the Presentation-local layer. Do not restart all animations, decodes or App workloads simultaneously. The owner may keep a lower-quality but valid frame if promotion would exceed current budgets. Pressure decisions are advisory to the relevant owner and do not allow Theme/App code to change scheduler priority.

## 9. Component policy matrix

| Surface/component | Normal visibility | Deemphasis/fade | Motion fallback | Critical invariant |
|---|---|---|---|---|
| WorkspaceCanvas | Persistent spatial anchor | Decorative background may simplify | Static background | LKG composition retained |
| SystemRail | Persistent OS status/navigation | Never auto-fade essential status/recall | Instant/static | OS status and recovery remain reachable |
| SystemTray | Independent OS surface when invoked | May close only by explicit owner/user policy | Static open/close | Separate identity; valid focus restoration |
| SpatialStart | Two X axes visible | Non-active axis recedes, never disappears | Equal-depth/static swap | Stable hit regions and alternate navigation |
| StartFolder | Owner-controlled open/collapsed state | Content may be compacted, not silently detached | Static/instant | Folder identity and content state preserved |
| ContextDock | Contextual and non-blocking | May quiet when context stale/irrelevant | Instant/static | No automatic focus steal; action revalidated |
| ConversationHistory | Chronological viewport | Viewport-edge fade only | Hard boundary/static | Records/order/semantic access unchanged |
| ConversationComposer | Stable input surface | No automatic fade while editing/focused | No movement required for focus | Draft/IME state and focus remain intact |
| AppCapsule/ApplicationSurface | User/workspace policy | May be deemphasized/collapsed | Static recall | Presentation state != App lifecycle |
| OS recovery/security | Policy-designated persistent/overlay | Never fade/blur/occlude by App | Immediate static fallback | OS authority and recovery path preserved |

## 10. Required decision inputs and outputs

A future implementation must consume immutable/versioned inputs from their canonical owners:

- surface identity, owner identity and generation;
- semantic visibility state and reason;
- focus/hover/selection snapshots as separate dimensions;
- attention class and owner-assigned severity;
- Theme motion/opacity/color tokens and exact Theme version;
- Reduced Motion, Reduced Transparency, High Contrast and text-scale preferences;
- pinning/automatic-deemphasis preferences scoped to stable surface identity;
- current resource-pressure class and PresentationSupervisor continuity state;
- available backdrop/contrast evidence and DisplayMapping generation.

It may emit only presentation directives: effective prominence, effect allow/deny, motion plan, static fallback, surface compacting request and diagnostics. It must not emit focus grants, capability grants, lifecycle commands, process priority or authoritative hit geometry.

If required input is missing, stale or inconsistent, use the safer static/opaque/high-contrast/last-known-good presentation and report the reason. Do not guess from pixels, App labels or animation state.

## 11. Acceptance checklist

- [ ] Visibility, opacity, focus, attention, selection, accessibility navigation and App lifecycle are separate state dimensions.
- [ ] No opacity/depth/blur/motion/pinning treatment changes authority, focus, scheduling, hit geometry or semantic availability.
- [ ] Essential/system-critical content remains perceivable; no active essential target fades to zero.
- [ ] Contrast is evaluated after compositing; unknown backdrop falls back to opaque/safe treatment.
- [ ] Spatial Start preserves two-axis semantics, stable hit regions, neutral center/outside state and non-active-axis availability.
- [ ] Conversation fade is viewport-only; records and Composer are unaffected.
- [ ] Attention classes have canonical owner/severity; App cannot self-promote to system-critical.
- [ ] Motion is bounded, interruptible, cancellable and deterministic when skipped/stale.
- [ ] Reduced Motion removes spatial/decorative movement without changing final state/geometry/semantics.
- [ ] Reduced Transparency yields deterministic opaque/outlined surfaces and does not use transparency as trust.
- [ ] Pinning preserves user placement/recall intent without topmost/focus/priority privilege.
- [ ] Pressure degradation follows the ordered quality ladder and retains OS status, input recovery and LKG.
- [ ] Recovery restores optional quality gradually and does not create a burst of work.
- [ ] Later tests use explicit pure in-memory fixtures/replay; no broad pytest discovery, filesystem writes, VM/Guest, kernel, namespace, display, GPU, audio or input hardware.

## 12. Explicit OPEN items

- Final per-component numeric opacity/alpha limits and palette-specific contrast fixtures; D establishes semantic prohibitions and contrast targets, not a final theme.
- Exact attention severity taxonomy and policy mapping for every OS event class.
- Exact user preference persistence, scope inheritance and synchronization across workspaces/displays.
- Exact layout compaction order/breakpoints and pinned-surface conflict resolution under narrow/large-text layouts.
- Semantic tree/announcement and keyboard/touch alternate paths (W4.10a-E/W4.12/W4.13).
- Exact motion profile timing/easing and frame-budget integration; reference timing here is not a hardware guarantee.
- Audio cue/ducking policy and sound identity (W4.14/W4.17); sound may supplement but never replace visual/semantic state.
- Runtime policy resolver, animation scheduling and compositor enforcement remain unimplemented and separately gated.

## 13. Safety and maturity

This is a documentation-only semantic policy. It does not modify runtime code or execute tests. No pytest, py_compile, VM, Guest, namespace, mount, L5, GPU, display, audio, input hardware, host metrics or device access is performed. The daily host remains protected under the A-grade boundary. No commit/push.

**Acceptance maturity:** SPECIFIED policy contract only. It does not prove actual contrast, animation timing, frame continuity, accessibility conformance or physical display behavior.
