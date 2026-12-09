#!/usr/bin/env bash
# Mainspace Demo A — fixed acceptance script (W7.10-D6.16).
#
# Runs the release acceptance checks that Demo A requires, in this order:
#   1. host prerequisite check (Python version)
#   2. shipped UI package integrity and byte-identity with ui/index.html
#   3. selected focused regression suites
#   4. automated browser E2E over a clean temporary state root
#   5. crash recovery: SIGKILL the server, then restart on the same root
#
# Usage:
#   scripts/acceptance-demo-a.sh              # full run (needs the E2E driver)
#   scripts/acceptance-demo-a.sh --no-e2e     # regression only
#
# Environment:
#   MAINSPACE_E2E_PYTHONPATH  extra PYTHONPATH that contains the Playwright package
#                             (example: a `pip install --target` directory)
#
# The script never touches .runtime-state/demo or any existing account data.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

RUN_E2E=1
for argument in "$@"; do
  case "$argument" in
    --no-e2e) RUN_E2E=0 ;;
    -h|--help) grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown argument: $argument" >&2; exit 2 ;;
  esac
done

pass() { printf 'PASS  %s\n' "$1"; }
fail() { printf 'FAIL  %s\n' "$1" >&2; exit 1; }

echo "Demo A acceptance start"
echo "repo:  $REPO_ROOT"
echo "host:  $(uname -sr) $(uname -m) python $(python3 -V 2>&1 | awk '{print $2}')"
echo "date:  $(date -Is)"
echo

echo "[1/5] host prerequisites"
command -v python3 >/dev/null 2>&1 || fail "python3 not found"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
  || fail "Python >= 3.11 is required"
[ -f ui/server.py ] || fail "ui/server.py is missing"
[ -f ui-package/manifest.json ] || fail "ui-package/manifest.json is missing"
pass "python >= 3.11 and demo entry points present"
echo

echo "[2/5] shipped UI package"
PYTHONPATH=. python3 runtime/ui_resource_package.py verify --package-dir ui-package >/dev/null \
  || fail "ui-package does not validate against its manifest"
cmp -s ui/index.html ui-package/assets/index.html \
  || fail "ui-package asset differs from ui/index.html (rebuild the package)"
python3 - <<'PY' || fail "extracted UI script failed node --check"
import pathlib, re, shutil, subprocess, sys
html = pathlib.Path("ui/index.html").read_text(encoding="utf-8")
match = re.search(r'<script nonce="__CSP_NONCE__">(.*)</script>', html, re.S)
if not match:
    sys.exit(1)
script = pathlib.Path("/tmp/mainspace-acceptance-ui.js")
script.write_text(match.group(1), encoding="utf-8")
node = shutil.which("node")
sys.exit(subprocess.call([node, "--check", str(script)]) if node else 0)
PY
pass "package manifest verified and byte-identical to ui/index.html"
echo

echo "[3/5] focused regression"
PYTHONPATH=. python3 -m pytest -q \
  tests/test_demo_server.py \
  tests/test_supervisor_lock_process.py \
  tests/test_journal.py \
  tests/test_demo_host.py \
  tests/test_demo_workspace.py \
  tests/test_demo_checkpoint.py \
  tests/test_demo_contracts.py \
  tests/test_demo_file_apps.py \
  tests/test_demo_bundled_apps.py \
  tests/test_ui_resource_package.py \
  tests/test_local_identity.py \
  tests/test_legacy_workspace_import.py \
  tests/test_secret_store.py \
  tests/test_provider_connections.py \
  tests/test_provider_consent.py \
  tests/test_install_demo_script.py \
  || fail "focused regression failed"
pass "focused regression"
echo

if [ "$RUN_E2E" -eq 0 ]; then
  echo "[4/5] browser E2E skipped by --no-e2e"
  echo "[5/5] crash recovery skipped by --no-e2e"
  echo
  echo "Demo A acceptance: PARTIAL (E2E and crash recovery not executed)"
  exit 0
fi

echo "[4/5] browser E2E (clean temporary state root)"
E2E_PATH="${MAINSPACE_E2E_PYTHONPATH:-}"
if [ -n "$E2E_PATH" ]; then
  export PYTHONPATH="$E2E_PATH${PYTHONPATH:+:$PYTHONPATH}"
fi
python3 -c 'import playwright' 2>/dev/null \
  || fail "Playwright not importable; set MAINSPACE_E2E_PYTHONPATH to its install directory"
python3 tests/demo_browser_e2e.py || fail "browser E2E failed"
pass "browser E2E"
echo

echo "[5/5] crash recovery (SIGKILL, then restart on the same root)"
python3 scripts/crash-recovery-check.py || fail "crash recovery check failed"
pass "crash recovery"
echo

echo "Demo A acceptance: PASS (regression + browser E2E + crash recovery)"
