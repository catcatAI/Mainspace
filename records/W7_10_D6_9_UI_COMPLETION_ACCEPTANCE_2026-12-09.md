# W7.10-D6.9 UI Completion: Localization, Accessibility, Launcher — Acceptance

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)** — zh-Hant/English toggle covers all static chrome and the main dynamic flows; accessibility hardening landed; prefix installer smoke-verified. Editor/file-manager internal dynamic messages remain zh-Hant in English mode (documented limitation below).
- Source review + allowlist: `records/W7_10_D6_9_UI_COMPLETION_SOURCE_READINESS_2026-12-09.md`, `records/W7_10_D6_9_IMPLEMENTATION_ALLOWLIST_2026-12-09.md`

## Implemented

- Language toggle (always-visible select, persisted only as the non-sensitive `mainspace-lang` localStorage key, sets `<html lang>`): exact-match dictionary walker translates all static text nodes/placeholders bidirectionally (212-entry dictionary, collision-free reverse map verified in Node), and `t()` fragment wrapping covers auth, settings, provider, consent, invoke/write-back, legacy-import, checkpoint, status and shutdown messages. Default remains zh-Hant.
- Accessibility: skip-to-content link targeting `<main id="main-content">`, single-h1 semantics (app title demoted to h2), `:focus-visible` outline, `prefers-reduced-motion` reset, and the previously fixed editor `aria-label`.
- `scripts/install-demo.sh`: prefix-based installer (no venv/ensurepip requirement on this host) that pip-installs the declared vault dependencies into a private target dir and generates a `mainspace-demo` launcher (data root/port overridable by env/args). Re-running is idempotent.

## Evidence

```
bash -n scripts/install-demo.sh  # clean
MAINSPACE_DEMO_PREFIX=/tmp/opencode/install-test2 scripts/install-demo.sh  # installs into prefix target
/tmp/opencode/install-test2/bin/mainspace-demo (temp root/port) -> bootstrap 200, clean SIGINT exit 0
node --check on extracted inline script: passed
```

Browser E2E language step passes (en chrome + `lang="en"`, back to zh-Hant). Installer smoke is operator evidence, not part of the pytest suite.

## Limitations

- Editor/file-manager/workspace internal dynamic messages (file prompts, save confirmations inside those panels) remain zh-Hant in English mode; server error codes are language-neutral tokens by design.
- Language preference is per-browser localStorage only (no account-synced preference).
- The installer is a local prefix installer, not an OS package/signing/update system; Demo C packaging remains future work.
