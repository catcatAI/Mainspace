# W7.10-D6.11 Default UI Paths (Traditional + Native Resource Package) — Acceptance

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)** — both delivery paths are complete and usable with no placeholder UI in the shipped page. Traditional serving is exercised by the pytest constructions; the packaged path is exercised by explicit package tests, the browser E2E subprocess (main() default package selection), and the user's live server (served bytes verified equal to the packaged asset modulo CSP nonce).
- Source review + allowlist: `records/W7_10_D6_11_DEFAULT_UI_PATHS_SOURCE_READINESS_2026-12-09.md`, `records/W7_10_D6_11_IMPLEMENTATION_ALLOWLIST_2026-12-09.md`
- Contract: `plans/MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md` sections 7.1-7.4 (dual-track Traditional ↔ Native Resource Package, staged bootstrap, atomic switch, traditional fallback).

## Implemented

- `runtime/ui_resource_package.py`: strict manifest schema (identity/version/schema/license/compatibility/entries/dependencies/conflicts/provenance), pinned `PackageRef` (identity + version + manifest sha256 + entry), builder CLI (`build`/`verify`), and an all-or-nothing resolver (compatibility intersection, entry path safety, size+SHA-256 integrity, UTF-8 decodability) returning an immutable in-memory snapshot. Deterministic canonical-JSON manifest; duplicate-key rejection.
- Default package shipped in-repo at `ui-package/` (`manifest.json` + `assets/index.html`, built from the current `ui/index.html` by the builder; verified byte-identical to the source at acceptance time).
- Server wiring: `DemoHTTPServer(ui_package_dir=...)` resolves after instance-lock acquisition and before publishing; only a fully verified candidate is stored (`ui_package_status` diagnostic: `packaged:<ref>` or `traditional:<ErrorType>`). `/` and `/index.html` serve the packaged snapshot bytes (CSP nonce still substituted per request) or, on any package failure/absent package, the Traditional repo file. `main()` selects `--ui-package` → `$MAINSPACE_UI_PACKAGE` → repo `ui-package/` when present, printing the active/rejected status; rejection never blocks startup (Stage 4 fallback).
- Placeholder elimination: the notice-only App Permissions and Storage settings cards are removed; the Privacy card is now a live consent summary (real active-count from the consents route + jump-to-provider-consent control); the Appearance card now carries real controls (language toggle button synced with the top select, keyboard/reduced-motion facts that are implemented). Acceptance asserts the string `尚未實作` no longer appears anywhere in `ui/index.html`. (Input `placeholder=` hints and transient loading labels are field hints/loading states, not placeholder screens.)

## Evidence

```
python3 -m pytest -q <selected files incl. tests/test_ui_resource_package.py (11 tests)>
# 178 passed

PYTHONPATH=/tmp/opencode/pw python3 tests/demo_browser_e2e.py
# E2E_ALL_OK (28 steps; subprocess servers run via main() and therefore serve the packaged default UI)

python3 -m runtime.ui_resource_package verify --package-dir ui-package
# rc 0, reference org.mainspace.default-ui@1.0.0#sha256:6b6fabbb…:system-ui

Live server (user root, port 8765): GET / bytes equal packaged asset after nonce normalization.
py_compile / node --check / bash -n (installer) / git diff --check: passed
```

Gate mapping: deterministic build + round-trip resolve (`test_build_and_resolve_round_trip`, `test_build_is_deterministic`); tamper rejection; extra-field/schema strictness; incompatible contract version; unknown entry + traversal path; non-empty dependencies; missing package; pinned-ref mismatch; CLI build/verify (`tests/test_ui_resource_package.py`); packaged serving + tamper fallback + traditional default (`test_packaged_ui_served_and_tamper_falls_back_to_traditional`); placeholder absence + storage-key allowlist (onboarding UI contract test); browser truthfulness step updated to the live consent summary (E2E).

## Limitations

- Single-entry HTML package only; non-empty dependencies/conflicts fail closed (future slices), no signing/trust chain, no remote fetching, no lazy asset sets — this slice completes the *default UI* dual path, not the full W4.19 resource-package ecosystem (profiles/parameters/theme composition remain design-level).
- The checked-in package is a snapshot: if `ui/index.html` changes without rebuilding, hash verification fails and serving falls back to Traditional by design (safe, but the packaged path then serves nothing new until rebuilt — rebuild is one CLI command, documented in the manifest provenance).
- Editor/file-manager internal dynamic messages remain zh-Hant in English mode (from D6.9, unchanged here).
