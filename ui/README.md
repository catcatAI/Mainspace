# Mainspace — Local Runnable Software Demo

**Status:** W7.10-D0–D5 ACCEPTED — local-first software pilot.

The first Demo runs as local user-space software. The browser page is a temporary presentation adapter, not the final native Shell/compositor. The core runtime and all three bundled application workflows do not require cloud services or Internet access.

## Start

From the repository root, run:

    PYTHONPATH=. python3 ui/server.py --root .runtime-state/demo --port 8765

Open:

    http://127.0.0.1:8765/

Or use the prefix installer (adds the credential-vault packages and a `mainspace-demo` launcher):

    scripts/install-demo.sh
    ~/.mainspace/bin/mainspace-demo

Manage that install with `scripts/install-demo.sh status|update|rollback|uninstall --prefix DIR`. `update` keeps the previous launcher for `rollback`. `uninstall` keeps the Demo data root unless you add `--purge-data`. The installer is a local prefix install, not an OS package or an automatic updater.

The server binds only to 127.0.0.1. Non-loopback bind addresses are rejected. The process owns one MainspaceDemoHost for its entire lifetime and handles requests sequentially. Close the Demo from the page or press Ctrl+C in the terminal.

## Included applications

- Engineering Calculator — Graph-native force, pressure, electrical, chemistry and unit-conversion formulas with node/plan provenance.
- Text Editor — UTF-8 plain text create/open/save/count; browser buffer is debounced to Workspace after about 1.2 seconds.
- File Manager — browse/read/create/write/rename/delete within the shared Demo Workspace; directories must be empty to delete.

Text Editor and File Manager share the same user Workspace through separate capabilities. Neither app receives the raw Workspace owner, host path or directory FD.

## Checkpoint and recovery

- Autosave enabled by default, 30-minute interval; UI allows 10–60 whole minutes.
- Important document/workspace commits publish a checkpoint immediately.
- Manual checkpoint and enable/disable/interval controls are available in the UI.
- Startup verifies the latest checkpoint against the exact Workspace content manifest. A changed Workspace is reported and is never rolled back.
- Checkpoint publication/read-back is local-process only. It is not proven power-loss durable, cross-process safe or system-wide crash recovery. App instances are not resurrected; documents are retained in Workspace.

## Data layout

All Demo state is below the configured root:
- runtime/ — Runtime Supervisor state;
- application-store/ — CAS and ApplicationRegistry;
- workspace/ — bounded user files;
- checkpoints/ — local checkpoint generations, latest/previous pointers and autosave settings.

The workspace is a dedicated private directory. It does not scan the repository or the user's home directory. Back up or copy files out through an explicit future export workflow; do not edit internal runtime/CAS/checkpoint files manually.

## Security and scope

- Static first-party bundle allowlist only; no third-party package loader, arbitrary shell, arbitrary host paths, upload-and-run, LAN listener or remote administration.
- Apps run in-process under the current OS user. Capability facades are Mainspace API boundaries, not hostile-code OS sandboxes.
- Workspace rejects traversal, symlinks, special files and unbounded reads/writes.
- No cloud, arbitrary external AI/API dependency, third-party binary compatibility, or hardware backend.
- The Demo is not a hardware-booted replacement OS, Alpha release or general Windows/Linux application compatibility layer.

## HTTP boundary and shutdown

The adapter uses one single-threaded HTTPServer on loopback. Mutating requests require exact Host, same-origin Origin, a per-server CSRF token, application/json, bounded Content-Length and exact route fields. It sends restrictive CSP and security headers. It exposes no shell or arbitrary host-path endpoint.

The UI's shutdown action asks the server loop to exit. The server publishes a final local checkpoint, closes Graph application instances, closes DemoWorkspace and drains Runtime Supervisor in that order. If shutdown is not clean, the terminal reports failure; do not assume a clean restart.

## Acceptance evidence

See ../records/W7_10_D5_LOCAL_DEMO_INTEGRATION_ACCEPTANCE_2026-12-09.md for host/runtime identity, app artifact/catalog/plan hashes, real Runtime/Host first-launch and restart smoke, test results and limitations.

## Account, onboarding and Settings

The UI begins with local registration or login based on the installation account state. Private app/workspace/checkpoint surfaces remain hidden until the authenticated session is resolved. Logout returns the UI to a locked public shell. OS Settings shows profile/pair information, provider metadata and the data-disclosure consent controls. Provider API-key entry is enabled only when the server reports a live-round-trip-verified OS vault (Linux Secret Service); other platforms stay disabled and fail closed. Areas without an owner (general consent policy, app permissions, full storage preferences) are stated as not implemented and are not shown as switches. The whole UI, including app panels and status messages, switches between Traditional Chinese and English. Run `scripts/acceptance-demo-a.sh` for the fixed Demo A acceptance (focused tests + browser E2E).
