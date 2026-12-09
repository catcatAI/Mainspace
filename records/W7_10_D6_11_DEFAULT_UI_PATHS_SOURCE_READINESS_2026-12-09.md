# W7.10-D6.11 Default UI Paths: Traditional Bootstrap + Native Resource Package — Source Readiness

- Date: 2026-12-09
- Status: SOURCE REVIEW COMPLETE; IMPLEMENTATION ALLOWLIST FROZEN (companion record)
- User direction this session: ensure both default UI paths (traditional invocation and the resource package) are genuinely complete and usable, with no placeholder UI anywhere.
- Contract: `plans/MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md` sections 7.1-7.4 (dual-track Traditional ↔ Native Resource Package, PackageRef, staged bootstrap with atomic post-boot switch and traditional fallback) and `records/W4_19_NATIVE_RESOURCE_PACKAGE_DESIGN_DECISION_2026-12-09.md`.

## Exact source findings

- Traditional path today: `GET /` reads `ui/index.html` directly from the repo directory per request. It is complete but is the *only* path — no package manifest, resolver, pinned reference, or integrity verification exists anywhere in `runtime/` or `ui/` (searched: PackageRef/Native Resource Package appear in plans/records only).
- Placeholder UI present today: three Settings cards are notice-only text (`尚未實作` App Permission / storage notices and the appearance/language/accessibility notice, the latter now partly superseded by the real language toggle), plus a privacy card whose real function (provider consent) lives in another card. These are exactly the placeholder surfaces to eliminate.
- The spatial shell (D6.10) preserved every ID/handler from the panel UI, so both delivery paths can serve the identical verified document; the package path must not fork UI behavior.

## Design decisions for this slice

1. **Traditional Bootstrap (Stage 0/4 fallback):** serving `ui/index.html` directly from the repo remains the always-available path. It must work with no package present, no resolver success, and no network. Existing pytest constructions (no package argument) keep exercising this path exclusively.
2. **Native Resource Package (Stage 1-3):** new `runtime/ui_resource_package.py` implements a strict manifest (identity, design version, schema, name/purpose/author/license, UI-contract compatibility list, entries with stable id/revision/sha256/size/media type, empty dependencies/conflicts for this slice, provenance), a builder CLI (`build`/`verify`), and a resolver that validates schema, compatibility intersection, entry lookup by pinned `PackageRef` (identity + version + manifest sha256 + entry id), path safety, size and content hash, and UTF-8 decodability — loading the verified asset bytes as an immutable candidate snapshot.
3. **Atomic switch:** the server resolves the configured package during construction (after the instance lock, before publishing); only a fully verified candidate is stored, otherwise it atomically stays on Traditional with a diagnostic status string (error type only, no paths/secrets). Serving uses the resolved snapshot bytes for `/` and `/index.html`; any tampering after startup cannot affect the served copy. A checked-in default package is generated from the current `ui/index.html` into repo-root `ui-package/` so the shipped default is inspectable; `main()` selects `--ui-package` / `$MAINSPACE_UI_PACKAGE` / that default directory when present.
4. **No placeholder UI:** remove the notice-only App Permissions and Storage cards entirely; replace the Privacy card with a live consent summary (real counts from the consents route + jump-to-provider-consent button); replace the Appearance card notice with real controls (language toggle button synced with the top select, keyboard/motion facts that are actually implemented). Acceptance asserts the string `尚未實作` no longer exists in `ui/index.html`.
5. **Dual-path verification:** pytest constructions prove Traditional serving; package constructions prove packaged serving byte-for-byte (marker asset), tamper fallback, incompatibility fallback, and schema strictness. The browser E2E subprocess (via `main()` defaults) exercises the packaged default path; the full regression suite exercises Traditional.

## Acceptance matrix to execute

- Builder/resolver: deterministic manifest, round-trip resolve, tampered asset, extra/missing manifest fields, incompatible UI contract, unknown entry, traversal entry path, non-empty dependencies, oversized manifest/asset.
- HTTP: packaged server serves marker asset at `/` with CSP nonce replacement; tampered/incompatible package falls back to Traditional document; no-package server unchanged.
- UI audit: zero `尚未實作` occurrences; privacy summary reflects real consent state; appearance card controls actually toggle language; removed cards absent by ID/text.
- No placeholder screens: loading texts are transient states that resolve to real content (existing flows), input `placeholder=` hints are field hints, not placeholder UI.

## Explicit exclusions

- Signed packages/trust chains, remote package fetching, multi-package composition/conflict resolution beyond fail-closed emptiness, CAS-backed delivery, and native (non-browser) shell rendering. Package dependencies/conflicts beyond the empty default are future slices.
- No behaviour change to any existing route or gate.
