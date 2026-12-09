# W7.10-D6.9 UI Completion (Localization + Accessibility Hardening + Launcher) — Source Readiness

- Date: 2026-12-09
- Status: SOURCE REVIEW COMPLETE; IMPLEMENTATION ALLOWLIST FROZEN (companion record)
- User direction this session: the UI is not finished — complete it within the Demo scope.
- Predecessors: Demo A accepted bounded; D6.8 write-back accepted bounded; bounded Demo C audit found localization/installer missing and one unlabeled control (fixed).

## Exact source findings

- `ui/index.html` is a single self-contained page: 128 unique static text strings (zh-Hant) plus ~128 script lines containing zh-Hant literals, concentrated in auth/settings/provider/consent/legacy/checkpoint flows; editor/file-manager internal messages are a separate later block. No i18n mechanism, language toggle, skip link, or focus-visible styling exists; two `<h1>` elements are present (auth title and app title); `<html lang="zh-Hant">` is hardcoded.
- CSP (`script-src 'nonce-…'`) blocks string-eval approaches; translation must be plain dictionary application over DOM text nodes and `t()` fragment wrapping in JS — no eval, no external assets.
- There is no installer/launcher: launch is `python3 ui/server.py` (stdlib-only server) and credential save silently stays disabled unless the interpreter has keyring installed — the exact failure the user hit. A launcher that provisions a venv with the declared dependencies removes that trap.
- Browser write-back (invoke → proposal → confirm) is verified at owner/HTTP level with fake transport, but a real browser turn against a credentialled server cannot be driven by the agent (it holds no user password). The E2E harness can still verify the write-back controls' presence/state and, with an in-process fake-transport server, the full browser write-back flow.

## Design decisions for this slice

1. Localization: a zh-Hant/English toggle (always-visible select, persisted in `localStorage["mainspace-lang"]`, sets `<html lang>`) translating all static text nodes/placeholders via an exact-match dictionary walker and wrapping dynamic message literals in auth/settings/provider/consent/legacy/checkpoint flows with `t(fragment)`. Editor/file-manager/workspace internal dynamic messages remain zh-Hant in English mode — recorded as a bounded limitation, not hidden. Default remains zh-Hant so existing E2E selectors/behaviour are unchanged.
2. Accessibility hardening: skip-to-content link, single h1 semantics (app title demoted to h2), `:focus-visible` outline, `prefers-reduced-motion` reset, and the previously fixed editor aria-label retained; verified by DOM assertions in E2E (unlabeled-input count and language attributes).
3. Browser write-back verification: extend the manual E2E script with an in-process server scenario (fake vault simulating the verified backend + fake transport) driving the real UI through save-key → grant (read+write) → invoke → confirm-write → file readable in editor, plus a language-toggle step in the clean scenario.
4. Launcher/installer: `scripts/install-demo.sh` provisions a venv under a prefix (default `~/.mainspace`, overridable) with the declared dependencies and installs a `mainspace-demo` launcher that execs the venv python on `ui/server.py` with a configurable data root/port. Verified by running the installer into a temp prefix and smoke-launching via the generated launcher. This is a local demo installer, not an OS package; signed installers remain out of scope.
5. Out of scope: full spatial-desktop shell runtime, screen-reader certification, OS packaging/signing, translating editor/file-manager internal messages (documented limitation above).

## Acceptance matrix to execute

- Localization: toggle en → static chrome translated and `<html lang="en">`, back to zh-Hant restores; preference persists across reload (localStorage); default (no stored pref) remains zh-Hant.
- Accessibility: unlabeled-input DOM check = 0 in logged-in settings state; skip link present and targets main; focus-visible/reduced-motion CSS present; single h1.
- Write-back browser flow (in-process fake server): save key → grant read+write → invoke → proposal visible → confirm write → file readable in editor with exact fake text; confirm disabled before proposal.
- Installer: `bash -n` clean; fresh-prefix install succeeds; generated launcher serves bootstrap 200 on a temp root/port and exits cleanly on SIGINT.
- Regressions: existing selected suite + full E2E still pass.
