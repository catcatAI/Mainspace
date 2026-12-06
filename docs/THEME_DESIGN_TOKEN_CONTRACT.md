# Mainspace Theme & Design Token Contract

**Workstream:** W4.10-A1  
**Status:** SPECIFIED — schema/contract draft 1.0; no runtime implementation  
**Depends on:** W4.9 AssetManifest/CAS, ColorBuffer/ColorSpace, TextShapeService, SceneGraph, SoftwareRasterizer and PresentationSupervisor reference contracts  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`; implementation details remain in `plans/MAINSPACE_THEME_DESIGN_SYSTEM_PLAN.md`

## 1. Purpose and boundaries

A Theme is an immutable, versioned collection of semantic presentation values and licensed asset references. Design Tokens are the stable interface between semantic components and concrete presentation adapters.

The contract separates:

- **Semantic role:** what a value means (for example `color.surface.canvas`, `color.content.primary`, `color.focus.indicator`, `typography.body.default`).
- **Token identity:** stable namespaced ID, independent of a theme's selected value.
- **Token type:** the validated value shape and units.
- **Theme value:** the actual value selected by a particular immutable theme version.
- **Asset identity:** exact version/hash references to fonts, icons, textures or other licensed assets.
- **Resolved snapshot:** the immutable, bounded result consumed by a presentation frame/component adapter (defined in W4.10-A2).

Theme is presentation data only. It does not own or grant permissions, capabilities, trust, focus, hit testing, input routing, application lifecycle, process priority, resource priority, or system recovery authority. Theme metadata and asset metadata are descriptive data, never executable instructions.

## 2. Versioning and identity

### Theme manifest

A Theme manifest must carry:

| Field | Contract |
|---|---|
| `schema_version` | Positive integer; initial schema is `1`; unknown versions fail closed |
| `theme_id` | Stable namespaced identifier, 1–128 UTF-8 bytes |
| `theme_version` | Non-empty immutable version string, 1–64 UTF-8 bytes; never mutate a published version |
| `display_name_key` | Localization key, not user-facing translated text |
| `description_key` | Optional localization key |
| `minimum_runtime_contract` | Explicit minimum Theme contract version supported |
| `required_features` | Bounded, unique list of required token/adapter features; unknown required feature rejects the Theme |
| `tokens` | Unique token IDs with typed values and fallback policy |
| `asset_refs` | Exact AssetManifest identity references (asset ID, version, SHA-256) |
| `provenance` | Author/source/review record and license references for included/referenced assets |

The manifest identity is `(theme_id, theme_version, canonical_manifest_hash)`. Reusing a `theme_id` with a new version creates a new immutable identity. A content hash mismatch is an integrity failure, not a fallback opportunity.

### Token identity

Each token contains:

- `token_id`: stable namespaced ID, 1–128 UTF-8 bytes;
- `token_type`: one of the closed type identifiers in §4;
- `semantic_role`: stable semantic role identifier, not a display label;
- `value_version`: positive integer for the value contract;
- `value`: type-specific bounded value;
- `fallback`: explicit policy in §6;
- optional bounded `description_key` for localized explanatory text.

Token IDs are case-sensitive and canonical lowercase ASCII using dot-separated segments. Duplicate IDs are rejected. A token ID cannot silently change type or semantic meaning in a compatible version. A breaking semantic/type change requires a new token ID or an explicitly incompatible Theme contract version.

## 3. Serialization and boundedness

The serialized manifest is canonical UTF-8 JSON with deterministic key ordering and compact separators. Parsing rejects duplicate object keys, unknown required fields, invalid UTF-8, non-finite numbers, duplicate token/asset IDs, unsupported schema versions and malformed hashes.

Initial normative ceilings for the v1 contract:

| Item | Maximum |
|---|---:|
| Serialized manifest | 256 KiB |
| Tokens per Theme | 4,096 |
| Asset references | 512 |
| Token ID / semantic role | 128 UTF-8 bytes each |
| Theme ID | 128 UTF-8 bytes |
| Theme version | 64 UTF-8 bytes |
| Required feature identifiers | 64 entries; 128 bytes each |
| Fallback hops | 8 |
| Numeric magnitude | Must fit each token type's declared finite range |

These are schema/resource ceilings, not measurements of runtime memory or CPU. W4.10-A2 must enforce the ceilings before allocating a resolved snapshot.

V1 does not support executable expressions, scripts, callbacks, arbitrary code, filesystem paths, URLs as asset authority, unbounded inheritance, or runtime token mutation. V1 has no implicit parent-theme inheritance. Composition/overrides, if later required, need a separately versioned and bounded contract.

## 4. Token types and semantic roles

### 4.1 Color token

Value fields:

- `color_space`: explicit `srgb`, `linear-srgb`, `display-p3` or `linear-display-p3`;
- `rgba`: four finite normalized channel values in `[0,1]`;
- `alpha_mode`: `straight` for authored Theme colors in v1.

Authored Theme colors use straight alpha. Conversion to `ColorBuffer`, working color space and linear-premultiplied pixels occurs only through the W4.10-A3 adapter and existing color-management contract. Theme colors are not assumed to be display-ready. No implicit ICC profile, monitor profile, HDR or gamut-mapping behavior is implied.

Initial semantic role families include:

- `color.surface.*`
- `color.content.*`
- `color.border.*`
- `color.focus.*`
- `color.selection.*`
- `color.status.info|success|warning|error`
- `color.system.critical|recovery`

A role must communicate a meaning, not merely a palette slot such as “blue-3”. A color token alone cannot represent a state; components must also expose a non-color cue (text/label, icon, shape, outline, pattern or semantic state).

### 4.2 Typography token

Value fields:

- exact primary font reference: `(asset_id, version, content_hash)`;
- ordered fallback font references, each exact and bounded;
- `font_size`: positive finite `logical_px` value;
- `weight`: integer 1–1000;
- `style`: `normal`, `italic` or `oblique`;
- optional `line_height`: positive finite `logical_px`;
- optional `letter_spacing`: finite `logical_px`.

Initial role families include `typography.display.*`, `typography.heading.*`, `typography.body.*`, `typography.label.*`, `typography.caption.*`, `typography.code.*` and `typography.system.*`.

The Theme selects font assets and visual scale; it does not choose the language/script/direction of content. `TextRun` remains authoritative for per-content language, script, direction, features and logical text. The adapter must preserve exact source text and use only declared fallback assets. Missing font/glyph behavior must be explicit and bounded; no silent fabricated glyphs.

### 4.3 Geometry token

V1 supports finite, non-negative `logical_px` values for spacing, dimensions, stroke width, corner radius and outline width. Values are logical presentation units; they are not physical pixels or device density. Any conversion to raster coordinates requires an explicit scale input supplied by a future display/session contract. The Theme must not inspect host display hardware or guess DPI.

Initial role families include `geometry.spacing.*`, `geometry.size.*`, `geometry.stroke.*`, `geometry.radius.*` and `geometry.outline.*`.

### 4.4 Opacity token

A finite normalized value in `[0,1]`, with a semantic role such as `opacity.disabled`, `opacity.overlay` or `opacity.deemphasized`. Opacity is presentation only. It cannot determine authorization, focus, visibility policy, process scheduling or whether a critical state exists. Critical text/status/recovery must remain perceivable under the selected theme.

### 4.5 Depth token

A bounded, non-negative presentation hint for visual elevation/layer emphasis. It does not set `SceneNode.z_index`, input hit order, focus order, trust or compositor security layers. Logical stacking and hit-testing remain owned by Window/Scene/Input contracts.

### 4.6 Motion token

A bounded optional hint containing duration in milliseconds and a closed easing identifier. A motion token must declare a deterministic Reduced Motion alternative (`instant`, `static`, or `fade` with its own bounded duration). Motion cannot change logical geometry, hit regions, focus, state, system priority or lifecycle. V1 forbids unbounded repeating/background animation in Theme tokens. Runtime execution is outside A1/A4 schema design and remains gated by resource policy.

### 4.7 Asset reference

A token may reference an AssetManifest only by exact `(asset_id, version, content_hash)` identity. The referenced manifest must independently pass existing media, byte, license and provenance checks. A Theme does not make an unapproved asset trusted. Locale/variant fallback must be explicit and cannot substitute a different content hash under the same identity.

### 4.8 Unsupported types

Unknown token types, unknown required roles/features, malformed values and incompatible contract versions fail explicitly. They are never reinterpreted as a different type. Optional unknown data may be retained only as bounded opaque metadata and must not affect rendering or authorization.

## 5. Semantic states and accessibility requirements

Theme/component contracts must provide distinguishable representations for focus, selected, pressed, disabled, loading, warning, error, recovery and OS-owned critical states. No state may rely only on color hue, opacity, blur, depth or animation. Each interactive component must preserve a semantic name/role/state/action path for the future W4.12 accessibility tree.

Theme values must not assume a single language, script, writing direction, text length or font coverage. Localized text remains in localization/content resources, not embedded as translated literals in Theme tokens. Layout adaptation and assistive navigation are not implemented by A1; the token schema must not prevent them.

## 6. Fallback policy

Every token declares one of these policies:

- `required`: absence, unsupported type or invalid value rejects the Theme/snapshot;
- `token`: names one explicit fallback token ID; fallback must have the same type and compatible semantic role, must resolve within the bounded fallback-hop ceiling, and must not form a cycle;
- `omit`: allowed only for explicitly optional decorative tokens; the consumer must define a deterministic absence behavior.

A component/adapter may declare a bounded required-token ID set; a Theme missing any required token is rejected before snapshot publication. No implicit “nearest color”, default font, random token, palette guessing or silent unit conversion is allowed. Required semantic roles used by OS shell/system state cannot use `omit`. If a required token cannot resolve, the candidate Theme is rejected and the active last-known-good Theme remains active.

## 7. Theme switching and lifecycle

A Theme version is immutable. A future switch creates a new candidate snapshot, validates token and asset identities, prepares bounded resources and only then asks the presentation owner to promote it. The active Theme and its resource leases remain pinned until successful replacement. Pending, stale, failed or backpressured preparation cannot clear or partially mutate the active Theme.

A theme transition cannot mutate existing `SceneFrame`, application state, asset identity, focus ownership or active frame leases in place. The PresentationSupervisor remains the owner of frame continuity; a Theme is not a supervisor or policy authority. Exact transition implementation is W4.10-A2/A5.

## 8. Compatibility with existing contracts

- `ColorBuffer` and `ColorTransformService` remain the color-space/alpha authority. A color token is an authored semantic input, not a replacement pixel buffer.
- `FontFaceRef`, `TextRun`, `TextShapeService` and `GlyphMaskProvider` remain the font identity/shaping/mask boundaries. Theme typography adapts into them; it does not parse fonts or rasterize glyphs.
- `SceneNode`/`DrawCommand` currently accept concrete RGBA and px values. Existing constructors and caller semantics must not be silently reinterpreted. W4.10-A3 must add an explicit token-resolution path and preserve legacy compatibility until a separately reviewed migration.
- `AssetManifest` remains the source of asset version/hash/license/provenance; Theme references do not duplicate or override that authority.
- `PresentationSupervisor` remains the last-known-good frame/resource lifecycle owner.
- Theme does not own WindowManager focus/workspace, W4.12 accessibility runtime, input routing, permissions, trust or resource priority.

## 9. Adapter boundary (W4.10-A3 ACCEPTED — CPU/in-memory)

`runtime/theme_adapters.py` implements explicit adapters over `ResolvedThemeSnapshot`:

- `ThemeColorAdapter` validates a color token and uses `ColorTransformService` to project it to the existing `SceneNode` sRGB/straight-alpha RGBA8 contract. The established 8-bit `ColorBuffer` boundary quantizes authored float channels; this is not HDR/floating-point display color.
- `ThemeTypographyAdapter` resolves exact version/hash font identities through an injected provider, checks `FontFaceRef` identity and weight/style, and returns a `ThemeTextStyle` that creates the existing `TextRun`. `TextShapeService` remains responsible for shaping and its license policy.
- `ThemeGeometryAdapter` returns explicit `logical_px` lengths and can create the existing `Rect` from caller-supplied logical x/y plus token-backed dimensions. It never guesses device scale.

A selected in-memory integration suite connects these adapters to the existing `SceneGraph` / `SceneNode` contracts; see `records/W4_10_A3_THEME_TOKEN_ADAPTERS_ACCEPTANCE_2026-12-06.md`. Legacy raw RGBA/px constructors remain valid and unchanged. No file/CAS/font parsing/native UI/GPU/display/hardware integration is included.

## 10. Motion and state adapters (W4.10-A4 ACCEPTED — pure-data/in-memory)

`runtime/theme_adapters.py` adds:

- `ThemeMotionAdapter` resolves a motion token and an explicit Reduced Motion preference into an immutable `ThemeMotionPlan`. Normal mode retains bounded duration/easing; Reduced Motion deterministically selects `instant`, `static`, or bounded `fade`. This is a decision record only, not an animation scheduler or runtime.
- `state-v1` tokens describe `focus`, `selected`, `pressed`, `disabled`, `loading`, `warning`, `error`, `recovery`, and `os-owned-critical`. Every state requires a localization/accessibility label key, non-color visual cue(s), severity and announce policy. Critical states cannot be omitted or made non-announceable.
- `ThemeStateAdapter` returns immutable descriptive semantics. `os-owned-critical` is only a presentation marker; it cannot assert actual OS ownership, trust, focus or capability.

The explicit seven-file pure/in-memory regression matrix passed 144 tests. See `records/W4_10_A4_MOTION_AND_STATE_SEMANTICS_ACCEPTANCE_2026-12-06.md`. No animation runtime, input/focus/accessibility tree, screen reader, localization engine, WindowManager, GPU, display or hardware integration is included.

## 11. Illustrative shape (not a final visual theme)

The following is a structural example only. Values are deliberately placeholders and are not Mainspace palette, spacing or typography decisions.

```json
{
  "schema_version": 1,
  "theme_id": "mainspace.example",
  "theme_version": "0.1.0",
  "display_name_key": "theme.example.name",
  "minimum_runtime_contract": "1",
  "required_features": ["semantic-color-v1", "typography-v1"],
  "tokens": [
    {
      "token_id": "color.surface.canvas",
      "token_type": "color",
      "semantic_role": "color.surface.canvas",
      "value_version": 1,
      "value": {
        "color_space": "srgb",
        "rgba": [0.0, 0.0, 0.0, 1.0],
        "alpha_mode": "straight"
      },
      "fallback": {"mode": "required"}
    }
  ],
  "asset_refs": [],
  "provenance": {"author": "example", "review_record_id": "example-only"}
}
```

This example does not define a complete valid production Theme, license approval, runtime resolver or visual design direction.

## 12. CPU preview and bounded acceptance (W4.10-A5 ACCEPTED)

`runtime/theme_preview.py` composes the resolved color/state/motion adapters into a bounded `SceneGraph` and existing CPU `SoftwareRasterizer`. The deterministic fixture covers light, dark and high-contrast palettes, focus/error visual cues, Reduced Motion invariance, exact fake font-provider identity and long-text advance overflow metrics. The three fixture content/panel pairs pass a 7:1 contrast assertion. Existing `PresentationSupervisor` is used to verify immutable version replacement, stale/backpressure rejection and last-known-good retention.

The explicit ten-file pure/in-memory regression matrix passed **209 tests**. See `records/W4_10_A5_CPU_THEME_PREVIEW_ACCEPTANCE_2026-12-06.md`.

This is a preview harness, not a Theme installation manager. No actual font/glyph rasterization, text wrapping/ellipsis, native asset loading, async CAS preparation, complete UI/WCAG conformance, accessibility runtime, WindowManager, GPU, display or hardware integration is claimed.

## 13. Acceptance and remaining work

W4.10-A1 is accepted as a schema/contract specification when:

- [x] Theme/token identity, type, semantic role, value version and immutable versioning are defined.
- [x] Supported types, units, finite ranges and bounded manifest ceilings are defined.
- [x] Color/alpha and typography/font references align with W4.9 contracts.
- [x] Fallback, unknown-type, compatibility and cycle behavior are explicit.
- [x] Asset provenance and last-known-good ownership remain with existing authorities.
- [x] Accessibility/localization requirements are preserved without claiming W4.12 implementation.
- [x] Theme is explicitly excluded from permission, trust, focus, lifecycle and resource-priority authority.
- [x] Existing raw SceneNode/DrawCommand/TextRun callers are protected from silent reinterpretation.

**Not accepted by A1:** runtime parser/resolver, immutable snapshot implementation, adapters, theme packs, final visual values, preview rendering, native font/color/display/GPU integration, or audience-layer UI. Those remain W4.10-A2–A5, W4.17 and W4.10b as registered in the master plan.
