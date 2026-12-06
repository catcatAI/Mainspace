# Mainspace Text Shaping Contract

**Workstream:** W4.9 / P6b.4  
**Status:** ACCEPTED — injected shaper / deterministic fake reference  
**Implementation:** `runtime/text_shaping.py`

## 1. Scope

This contract converts immutable logical text plus a declared font/fallback chain into positioned glyph metadata. It does not parse font files, rasterize glyphs, create a glyph atlas, perform color conversion or draw pixels. `TextShapeService.shape()` is synchronous as a reference API; it must be called by a bounded worker lane, never by the compositor/frame-critical path. Actual scheduling against `ResourceBudget` is deferred to P6b.6 integration.

## 2. Input

- `FontFaceRef` references an `AssetManifest`, not an arbitrary path. Only `font/ttf`, `font/otf` and `font/woff2` media identifiers are accepted.
- The default `AssetLicensePolicy` is checked for the primary font and every fallback candidate before the injected shaper runs. Font manifest encoded byte length is bounded.
- `TextRun` preserves the exact logical source string and carries font size, language, script, direction (`ltr`, `rtl`, `ttb`), OpenType feature `(four-character tag, uint16 value)` pairs, ordered fallback fonts, letter spacing and optional line height.
- Fallback font asset IDs and feature tags must be unique. Fallback/font/feature collections are immutable tuples.

## 3. Output model

- `ShapedGlyph`: glyph ID, half-open logical source cluster `[start,end)` in Unicode scalar indices, x/y advance and x/y offset.
- `GlyphRun`: one selected font identity, a contiguous logical source segment, glyphs, ascent/descent/line gap, run advances, shaping context and declared work units.
- `ShapedText`: source-text SHA-256 plus one or more font-segmented GlyphRuns. Runs must partition the full non-empty logical source in order with no gaps/overlaps. Empty text produces zero runs.
- Every selected font must belong to the declared primary/fallback chain and match its manifest version/content hash. Every run must preserve the source hash, language, script, direction and feature settings.

Cluster positions count Unicode scalar indices, not UTF-8 byte offsets. A ligature or combining sequence may map multiple source scalars to one glyph cluster. The injected shaper owns bidi, script shaping, ligature and grapheme behavior; this service validates boundaries and identity, not shaping quality.

## 4. Default bounds

| Limit | Default |
|---|---:|
| Input UTF-8 bytes | 16 KiB |
| Unicode scalars | 4,096 |
| Glyphs | 8,192 |
| Font-segmented runs | 32 |
| Fallback font candidates | 8 |
| Estimated output bytes | 512 KiB |
| Declared shaping work units | 32,768 |
| OpenType features | 32 |
| Font size | 512 px |
| Font asset manifest bytes | 16 MiB |
| Letter spacing magnitude | 256 px |
| Line height | 1,024 px |
| Font ID / version / family | 256 / 128 / 128 characters |
| Language tag | 35 characters |

The output byte estimate is a fixed-width wire-accounting estimate, not a measurement of Python heap allocation. `work_units` are declared by the injected shaper and validated, not measured CPU time. A production shaper must enforce real work/memory budgets in its isolated worker adapter.

## 5. Failure behavior

- Invalid Unicode, language/script/direction, feature settings, font identity, license, cluster mapping or run coverage fails closed.
- Exceeding input, fallback, font bytes, glyph, run, output or work limits raises a typed shaping budget error.
- The service does not substitute a font or fabricate glyphs. Font fallback selection must be explicitly returned by the shaper from the declared candidate chain.
- The original logical text remains authoritative for semantics/accessibility; shaped glyph output is a presentation projection only.

## 6. Safety and non-goals

- Tests use deterministic fake shapers and synthetic font manifests only.
- No font file is opened/read, no native font engine or shaping library is loaded, and no subprocess/display/GPU/device access occurs.
- No production HarfBuzz/FreeType/CoreText/DirectWrite implementation, glyph rasterization, font hinting, color font, variable font, emoji atlas or physical output is claimed.
- P6b.6 must schedule shaping off the render-critical path and integrate shaped output with shared presentation budgets.
