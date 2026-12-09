# W7.10-D6.11 Default UI Paths — Implementation Allowlist

Status: FROZEN BEFORE RUNTIME CHANGES — 2026-12-09
Source review: records/W7_10_D6_11_DEFAULT_UI_PATHS_SOURCE_READINESS_2026-12-09.md

Allowed:
- NEW `runtime/ui_resource_package.py` — package manifest builder/resolver, PackageRef, strict validation, `build`/`verify` CLI.
- NEW `ui-package/` — generated default package (manifest.json + assets/index.html built from current ui/index.html by the builder CLI).
- `ui/server.py` — UI package resolution wiring (constructor `ui_package_dir`, `--ui-package` CLI arg with env/repo-default selection), packaged serving for `/` and `/index.html`, traditional fallback. No route/gate/schema changes.
- `ui/index.html` — remove notice-only placeholder cards; privacy card becomes live consent summary; appearance card becomes real language/keyboard controls. No handler/ID removals except the deleted cards' static markup.
- NEW `tests/test_ui_resource_package.py` — builder/resolver strictness and tamper/compatibility tests.
- `tests/test_demo_server.py` — packaged-vs-traditional serving tests and placeholder-absence UI assertions.
- `tests/demo_browser_e2e.py` — settings-truthfulness step updated to the real-card content.
- D6.11 acceptance record, architecture section, master plan, PROJECT_STATUS, gap matrix, release definition notes, README indexes.

Forbidden:
- Serving unverified/tampered package content; silently mixing packaged and traditional assets; remote package fetching; signing/trust claims; any placeholder/notice-only UI remaining in the shipped page; commit/push.

Acceptance follows the source-readiness matrix. Any file beyond this list requires a revised allowlist before editing.
