# Accessibility Runtime Scope — W4.12-A0

**Status:** ACCEPTED — static owner-boundary review only  
**Date:** 2026-12-07  
**Next:** W4.12-A1 — Semantic tree contract and snapshot schema

## 1. Decision

W4.12 owns the global semantic projection and accessibility navigation cursor. It does not own component data, keyboard focus, physical input, target actions, speech synthesis or content privacy policy. Semantic tree publication is permitted only from source fragments already filtered by an authorized Privacy/Consent owner. Since that runtime owner does not exist yet, A1 must define the fail-closed dependency but must not invent a local consent authority inside Accessibility.

## 2. Source evidence

Reviewed:

- `docs/SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md` §§1–4, 5–10, 11–13.
- `docs/SPATIAL_CANONICAL_OWNER_MATRIX.md` owner rules and Accessibility row.
- `docs/SPATIAL_COMPONENT_CONTRACTS.md` AccessibilityInputAdapter and semantic action ownership.
- `docs/SPATIAL_DESKTOP_CROSS_CONTRACT_GATE_REVIEW.md` E semantics, privacy ordering, accessibility maturity and W4.12 requirement.
- `docs/WINDOW_MANAGER_ARCHITECTURE_CONTRACT.md`, `docs/FOCUS_POLICY_ARCHITECTURE.md`, `docs/SHELL_COMPOSITION_ARCHITECTURE.md` and accepted D3H1 integration boundaries.
- `runtime/presentation.py::SemanticNode`, `runtime/scene.py` semantic annotations, `runtime/theme_adapters.py::ThemeStateSemantics`.
- Exact tests `tests/test_presentation.py`, `tests/test_theme_adapters.py`, `tests/test_focus_policy.py`, `tests/test_spatial_integration_harness.py` and the W4.11 E1 selected regression evidence.

## 3. Findings

### 3.1 What exists

- `SemanticNode` is an immutable recursive value with local `node_id`, role, label, optional description/value, string action labels and child tuples. It validates interactive labels, supported roles and duplicate sibling child IDs.
- `SceneNode`/`DrawCommand` can carry optional `SemanticNode` annotations. They are scene-local semantic payloads, not a global tree provider.
- `ThemeStateSemantics` provides token-derived label key, visual cues, severity and announce boolean. It does not dispatch screen-reader output.
- FocusPolicy already separates keyboard focus and Shell focus targets. W4.11 contracts explicitly assign accessibility cursor to W4.12 and normalized input/device behavior to W4.13.
- W4.10a-E defines semantic parity, immutable/versioned tree, owner-validated actions, stable identity, cursor/focus separation, deterministic traversal, announcement policy, privacy classification, disclosure stages, consent and revocation semantics at SPECIFIED maturity.

### 3.2 What does not exist

Static source search found no canonical runtime:

- semantic tree owner, tree snapshot revision, stable semantic-node ref or source-fragment adapter;
- semantic navigation cursor, traversal engine, cursor event journal or GAP/RESET handling;
- typed semantic action request bridge and target-owner revalidation coordinator;
- assistive output announcement queue/provider bridge or screen-reader integration;
- content classification owner, Consent Broker/lease, consent expiry/revocation runtime, redaction-before-fan-out pipeline or AI-session enforcement.

`PolicyModule` capability grants are not content consent. `SemanticNode.actions` are strings, not typed authority. `ThemeStateSemantics.announce` is a description flag, not evidence of announcement delivery.

## 4. Frozen owner boundaries

| Domain | Owner | A1 schema consequence |
|---|---|---|
| Component business/content state | Source component owner | Semantic fragments must reference source owner/object/generation; no payload ownership |
| Global semantic tree | W4.12 Semantic Tree owner | Immutable snapshot + revision + bounded source fragments + deterministic ordering |
| Accessibility cursor | W4.12 Navigation owner | Independent cursor ref/revision; no FocusPolicy mutation |
| Keyboard focus | W4.11 FocusPolicy | Explicit separate focus request after semantic activation only |
| Input/device events | W4.13 InputRouter | W4.12 consumes normalized semantic intents, not device streams |
| Target action | Target canonical owner | Semantic action carries target identity/generation; target returns authoritative ack |
| Privacy/classification/consent/redaction | Separate unassigned Privacy/Consent owner | Tree builder accepts only privacy-filtered values; unknown decision yields safe redacted node |
| Speech/audio delivery | W4.14 Audio | W4.12 emits bounded announcement intent; no TTS/device API |

## 5. A1 exact allowlist

A1 is authorized for a documentation-only semantic tree contract/schema freeze:

- `docs/ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md` (new)
- `records/W4_12_A1_SEMANTIC_TREE_CONTRACT_ACCEPTANCE_2026-12-07.md` (new)
- `plans/MAINSPACE_ACCESSIBILITY_PLAN.md`
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
- `PROJECT_STATUS.md`
- `docs/README.md`
- `records/README.md`

No runtime/test implementation is authorized in A1. It must freeze the typed identity/snapshot/action/relationship/event schema, resource quotas and privacy-filtered input envelope before A2 pure model work. If the privacy owner remains unavailable, A1 defines an opaque `PrivacyDecisionRef` dependency and fail-closed behavior only; it must not create or impersonate the privacy authority.

## 6. Explicit gates

- Privacy/Consent owner must be separately assigned before any semantic tree publishes sensitive labels, values, descriptions or announcements.
- W4.13 must define normalized input/event envelope before physical keyboard/touch/switch integration.
- W4.14 owns speech/audio output; W4.12 may only emit semantic announcement intents.
- Accessibility conformance is not established by local semantic node tests. Platform bridges and real assistive technologies require separate acceptance.

## 7. A0 verification and acceptance

- Static review only; no runtime/test changes and no pytest/py_compile.
- `git diff --check` and Markdown link audit required.
- No filesystem/user data, process, IPC/network, VM/Guest, kernel, device or hardware operation.
- No commit/push.

**Decision:** A0 ACCEPTED. A1 is unblocked only within the exact documentation allowlist above.
