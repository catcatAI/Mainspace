# W7.10-D6.12 Default UI Package Spec Completion — Source Readiness

- Date: 2026-12-09
- Status: SOURCE REVIEW COMPLETE; IMPLEMENTATION ALLOWLIST FROZEN (companion record)
- User direction this session: ensure the default UI (traditional invocation) and the UI resource package are genuinely complete and usable per the plans/docs, not placeholder UI re-labelled as done.
- Contract: `plans/MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md` sections 7.1 (minimum package structure), 7.2 (traditional vs PackageRef division, deterministic resolution, no forced extraction, atomic publication, safe fallback), 7.3 (dual-stage bootstrap and version layers), 7.4 (multi-entry packages and profiles).

## Gap audit against the shipped D6.11 package

Present and verified: strict manifest schema, pinned PackageRef, compatibility intersection, SHA-256/size integrity, path safety, atomic snapshot serving, Traditional fallback, deterministic builder, checked-in default package.

Missing versus section 7.1 minimum structure:
- Asset index lacks semantic `tags` and required/optional distinction (`required` flag): a single undifferentiated entry cannot express lazy optional assets (§7.3 Stage 1 allows non-essential assets to lazy-load).
- Dependencies are an untyped empty object with no required/optional split or version/hash constraints (§7.1 Dependency Graph), and conflicts are implicit.
- Provenance lacks an explicit trust/signature status declaration (§7.1 Provenance & Integrity includes signature/trust status).
- No profiles (§7.4): the package declares no named profile/parameter snapshot, and the server records no effective profile (Stage 3 requires recording effective PackageRef + profile + parameter snapshot + fallback state).
- Single-entry only: §7.4 expects named sub-entries (e.g. Theme entry distinct from the shell document); the shipped design's real CSS palette is not captured as a Theme entry asset.

## Design decisions for this slice

1. Manifest schema v1 completion (still `mainspace.native-resource-package/1`, stricter): entries gain `required` (bool) and `tags` (sorted unique semantic labels); dependencies become `{required:{}, optional:{}}` with package-id → constraint-string validation (required non-empty fails closed as unresolvable in this runtime; optional recorded); conflicts become an explicit package-id list (non-empty fails closed); new top-level `profiles` (each: profile_id, entry_id, parameters object with typed scalar values only) plus `default_profile`; new `trust` object `{status, signature}` (signature must be null in this slice — signed packages are a future slice, declared honestly as `unsigned-development`).
2. Resolver verifies **all required entries** (hash/size/UTF-8 for text entries) at resolve time and lazily verifies an optional entry only when it is the pinned selection — matching Stage 1 critical-vs-lazy semantics. Resolution also validates the default profile exists and references a real entry, and returns the effective `profile_id` for server diagnostics.
3. Builder gains a real second entry: `theme` (`assets/theme.json`, required) whose tokens are extracted from the actual shipped CSS (palette roles, font stack, radii) — the token snapshot of the shipped design, integrity-protected like the document. Entries become `system-ui` (required, tags shell/default-ui) and `theme` (required, tags theme/tokens).
4. Server records the effective profile in `ui_package_status` (`packaged:<ref> profile:<id>`); Traditional fallback status remains error-type-only. The checked-in default package is rebuilt under the completed schema and re-verified byte-identical to `ui/index.html` for the document entry.
5. Deterministic-resolution rule (§7.2) is already enforced (pinned ref mismatch fails; no silent same-name fallback inside the resolver) and gains a test for the nonexistent-package Traditional fallback at HTTP level.

## Acceptance matrix to execute

- Builder/resolver: round-trip with both entries; theme tamper rejected (required entry); optional-entry laziness (tampered optional entry still resolves the required document, fails only when pinned); dependency shapes (required non-empty rejected, optional recorded); trust/profile/tags/required schema strictness; ref string round-trip unchanged.
- HTTP: packaged serving still byte-identical; nonexistent package dir falls back to Traditional with `traditional:UiPackageNotFoundError` status.
- Placeholder audit: `尚未實作` remains zero in both `ui/index.html` and the packaged asset; package asset remains byte-identical to the source document after rebuild.

## Explicit exclusions

- Signed packages, dependency resolution against other packages, parameter consumption by the renderer (profiles declare the snapshot; the shipped design has no tunable parameters yet), multi-package composition, CAS-backed delivery. These remain future W4.19/W4.17 slices and are not claimed.
