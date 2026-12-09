# W7.10-D6.12 Default UI Package Spec Completion — Acceptance

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)** — the default UI package now matches the W4.19 section 7.1 minimum structure with verified required entries, lazy optional entries, dependency/conflict declarations, trust status, and a named default profile; both delivery paths are exercised by tests and the live server serves the packaged snapshot. Signed packages, dependency resolution against other packages, and parameter consumption remain future slices (declared unsupported, fail-closed — not silently skipped).
- Source review + allowlist: `records/W7_10_D6_12_UI_PACKAGE_SPEC_COMPLETION_SOURCE_READINESS_2026-12-09.md`, `records/W7_10_D6_12_IMPLEMENTATION_ALLOWLIST_2026-12-09.md`
- Trigger: user audit finding that the D6.11 package was a single-entry skeleton relative to sections 7.1-7.4; this slice closes the enumerated gaps instead of re-claiming the skeleton.

## Completed against the section 7.1 minimum structure

- Manifest: identity, design version, schema, name/purpose/author/license, compatibility range, entries, default profile, dependencies `{required, optional}` with constraint validation, conflicts list, provenance (builder + source), and explicit trust status (`unsigned-development`, signature must be null in this runtime).
- Asset index: every entry carries stable id, revision, SHA-256, size, media type, semantic `tags`, and a `required` flag distinguishing critical from lazy-optional assets (Stage 1 semantics).
- Two real entries: `system-ui` (the shipped document) and `theme` (`assets/theme.json`, 17 tokens extracted from the actual shipped CSS palette/typography/radii — a faithful token snapshot, integrity-protected like the document).
- Profiles: `default` profile referencing the document entry with an (honestly empty) parameter snapshot; profiles are validated (unique ids, real entry references, typed scalar parameters with bounded keys/values) and the effective profile is recorded in the server package status.
- Resolver: all-or-nothing verification — every required entry hash/size/decodability verified at resolve; optional entries verified only when pinned (lazy); required dependencies, conflicts, and signatures fail closed as unsupported rather than being ignored; pinned-ref mismatch, unknown entry, traversal paths and schema violations all reject.
- Atomicity/fallback unchanged and re-verified: candidate snapshot loads fully before publishing; any failure keeps Traditional serving (including nonexistent package directory → `traditional:UiPackageNotFoundError`, live-tested at HTTP level).

## Evidence

```
python3 -m pytest -q <selected files incl. tests/test_ui_resource_package.py (14 tests)>
# 181 passed

PYTHONPATH=/tmp/opencode/pw python3 tests/demo_browser_e2e.py
# E2E_ALL_OK (28 steps via main() packaged default path)

python3 -m runtime.ui_resource_package verify --package-dir ui-package  # rc 0
# reference org.mainspace.default-ui@1.0.0#sha256:9785dd92…:system-ui, profile default

Live server restarted onto the completed-schema package; served bytes verified equal to the packaged asset (modulo CSP nonce).
Theme tokens verified against shipped CSS (17 roles incl. color/rendering tokens, font stack, panel radius).
py_compile / node --check / git diff --check: passed; `尚未實作` occurs 0 times in both ui/index.html and the packaged asset.
```

## Limitations (declared, not hidden)

- Required dependencies/conflicts/signed packages are **unsupported and fail closed**; the shipped default package declares none, so its resolution is complete for its declared graph. Resolving multi-package graphs is a future slice.
- Profile parameters are validated and recorded but not yet consumed by a renderer (the shipped design exposes no tunable parameters in this slice; the default profile's snapshot is deliberately empty rather than inventing fake knobs).
- The checked-in package is a snapshot of the current document; edits to `ui/index.html` require a rebuild (`python3 -m runtime.ui_resource_package build …`), after which hash verification fails safe to Traditional until rebuilt — by design, never half-served.
