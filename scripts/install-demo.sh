#!/usr/bin/env bash
# Mainspace local Demo installer (prefix-based, reversible).
#
# Installs the declared credential-vault dependencies into a private
# target directory under the chosen prefix (no system/Python changes and
# no venv/ensurepip requirement), then writes a `mainspace-demo` launcher
# that runs the stdlib server with those packages on PYTHONPATH.
#
# Usage:
#   scripts/install-demo.sh [install] [--prefix DIR] [--port N] [--root DIR]
#   scripts/install-demo.sh update   [--prefix DIR] [--port N] [--root DIR]
#   scripts/install-demo.sh rollback [--prefix DIR]
#   scripts/install-demo.sh uninstall [--prefix DIR] [--purge-data]
#   scripts/install-demo.sh status   [--prefix DIR]
# Env overrides: MAINSPACE_DEMO_PREFIX, MAINSPACE_DEMO_ROOT, MAINSPACE_DEMO_PORT
#
# `update` keeps the previous launcher and manifest so `rollback` can restore
# them. `uninstall` removes the launcher and installed dependencies but keeps
# the Demo data root unless --purge-data is given. Nothing outside the prefix
# (and the data root for --purge-data) is removed.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PREFIX="${MAINSPACE_DEMO_PREFIX:-$HOME/.mainspace}"
PORT="${MAINSPACE_DEMO_PORT:-8765}"
DATA_ROOT="${MAINSPACE_DEMO_ROOT:-$HOME/.mainspace-demo}"
ACTION="install"
PURGE_DATA=0
# Test seam: override the dependency installer (default: python3 -m pip).
PIP_CMD="${MAINSPACE_DEMO_PIP_CMD:-python3 -m pip}"

while [ $# -gt 0 ]; do
  case "$1" in
    install|update|rollback|uninstall|status) ACTION="$1"; shift ;;
    --prefix) PREFIX="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --root) DATA_ROOT="$2"; shift 2 ;;
    --purge-data) PURGE_DATA=1; shift ;;
    --help|-h) grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

case "$PORT" in
  *[!0-9]*|'') echo "port must be numeric: $PORT" >&2; exit 2 ;;
esac
case "$PREFIX" in
  ""|"/") echo "refusing to use an empty or root prefix: '$PREFIX'" >&2; exit 2 ;;
esac

PYLIB="$PREFIX/pylib"
BIN_DIR="$PREFIX/bin"
STATE_DIR="$PREFIX/share"
LAUNCHER="$BIN_DIR/mainspace-demo"
PREVIOUS="$BIN_DIR/mainspace-demo.previous"
MANIFEST="$STATE_DIR/install.json"
PREVIOUS_MANIFEST="$STATE_DIR/install.previous.json"

revision() {
  git -C "$REPO_ROOT" rev-parse --short HEAD 2>/dev/null || echo "unknown"
}

write_launcher() {
  local target="$1"
  cat > "$target" <<EOF
#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="$PYLIB\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 "$REPO_ROOT/ui/server.py" --root "\${MAINSPACE_DEMO_ROOT:-$DATA_ROOT}" --port "\${MAINSPACE_DEMO_PORT:-$PORT}" "\$@"
EOF
  chmod +x "$target"
}

write_manifest() {
  local target="$1" previous_generation="${2:-}"
  local now
  now="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  cat > "$target" <<EOF
{
  "format": "mainspace.demo-install/1",
  "revision": "$(revision)",
  "installed_at": "$now",
  "prefix": "$PREFIX",
  "launcher": "$LAUNCHER",
  "pylib": "$PYLIB",
  "data_root": "$DATA_ROOT",
  "port": $PORT,
  "previous_generation": "$previous_generation"
}
EOF
}

install_deps() {
  echo "Installing credential-vault dependencies into $PYLIB"
  # shellcheck disable=SC2086
  $PIP_CMD install --quiet --target "$PYLIB" \
    "keyring>=25.7,<26" \
    "SecretStorage>=3.3,<4; sys_platform == 'linux'"
}

do_install() {
  local updating="$1"
  command -v python3 >/dev/null 2>&1 || { echo "python3 not found" >&2; exit 1; }
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
    || { echo "Python >= 3.11 is required" >&2; exit 1; }
  mkdir -p "$PYLIB" "$BIN_DIR" "$STATE_DIR"
  if [ -f "$LAUNCHER" ] || [ -f "$MANIFEST" ]; then
    cp -p "$LAUNCHER" "$PREVIOUS" 2>/dev/null || true
    cp -p "$MANIFEST" "$PREVIOUS_MANIFEST" 2>/dev/null || true
  fi
  install_deps
  write_launcher "$LAUNCHER"
  write_manifest "$MANIFEST" "$( [ -f "$PREVIOUS" ] || [ -f "$PREVIOUS_MANIFEST" ] && echo previous || echo "" )"
  echo "Installed launcher: $LAUNCHER"
  echo "Revision:           $(revision)"
  echo "Data root: $DATA_ROOT (override with MAINSPACE_DEMO_ROOT)"
  echo "Run it with: $LAUNCHER"
  echo "Then open:   http://127.0.0.1:$PORT/"
  if [ "$updating" = "1" ]; then
    echo "Rollback with: $0 rollback --prefix \"$PREFIX\""
  fi
}

do_rollback() {
  [ -f "$PREVIOUS" ] || { echo "no previous launcher to roll back to" >&2; exit 1; }
  cp -p "$PREVIOUS" "$LAUNCHER"
  if [ -f "$PREVIOUS_MANIFEST" ]; then
    cp -p "$PREVIOUS_MANIFEST" "$MANIFEST"
  fi
  rm -f "$PREVIOUS" "$PREVIOUS_MANIFEST"
  echo "Rolled back launcher: $LAUNCHER"
  echo "Revision:             $(revision)"
  echo "Data root unchanged:  $DATA_ROOT"
}

do_uninstall() {
  rm -rf "$PYLIB"
  rm -f "$LAUNCHER" "$PREVIOUS" "$MANIFEST" "$PREVIOUS_MANIFEST"
  rmdir "$BIN_DIR" "$STATE_DIR" 2>/dev/null || true
  echo "Removed launcher and installed dependencies under: $PREFIX"
  if [ "$PURGE_DATA" = "1" ]; then
    local root
    root="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$DATA_ROOT")"
    case "$root" in
      ""|"/"|"$HOME"|"$REPO_ROOT")
        echo "refusing to purge unsafe data root: $root" >&2; exit 1 ;;
    esac
    rm -rf "$root"
    echo "Removed Demo data root: $root"
  else
    echo "Demo data kept (remove with --purge-data): $DATA_ROOT"
  fi
  rmdir "$PREFIX" 2>/dev/null || true
}

do_status() {
  if [ -f "$MANIFEST" ]; then
    echo "Installed: yes"
    sed 's/^/  /' "$MANIFEST"
    [ -f "$PREVIOUS" ] && echo "Rollback available: yes" || echo "Rollback available: no"
  else
    echo "Installed: no ($MANIFEST not found)"
  fi
}

case "$ACTION" in
  install) do_install 0 ;;
  update) do_install 1 ;;
  rollback) do_rollback ;;
  uninstall) do_uninstall ;;
  status) do_status ;;
esac
