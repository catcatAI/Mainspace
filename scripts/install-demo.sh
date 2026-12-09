#!/usr/bin/env bash
# Mainspace local Demo installer (prefix-based, reversible).
#
# Installs the declared credential-vault dependencies into a private
# target directory under the chosen prefix (no system/Python changes and
# no venv/ensurepip requirement), then writes a `mainspace-demo` launcher
# that runs the stdlib server with those packages on PYTHONPATH.
#
# Usage:
#   scripts/install-demo.sh [--prefix DIR] [--port N] [--root DIR]
# Env overrides: MAINSPACE_DEMO_PREFIX, MAINSPACE_DEMO_ROOT, MAINSPACE_DEMO_PORT
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PREFIX="${MAINSPACE_DEMO_PREFIX:-$HOME/.mainspace}"
PORT="${MAINSPACE_DEMO_PORT:-8765}"
DATA_ROOT="${MAINSPACE_DEMO_ROOT:-$HOME/.mainspace-demo}"

while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) PREFIX="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --root) DATA_ROOT="$2"; shift 2 ;;
    -h|--help) grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

case "$PORT" in
  *[!0-9]*|'') echo "port must be numeric: $PORT" >&2; exit 2 ;;
esac

command -v python3 >/dev/null 2>&1 || { echo "python3 not found" >&2; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
  || { echo "Python >= 3.11 is required" >&2; exit 1; }

PYLIB="$PREFIX/pylib"
mkdir -p "$PYLIB" "$PREFIX/bin"
echo "Installing credential-vault dependencies into $PYLIB"
python3 -m pip install --quiet --target "$PYLIB" \
  "keyring>=25.7,<26" \
  "SecretStorage>=3.3,<4; sys_platform == 'linux'"

LAUNCHER="$PREFIX/bin/mainspace-demo"
cat > "$LAUNCHER" <<EOF
#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="$PYLIB\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 "$REPO_ROOT/ui/server.py" --root "\${MAINSPACE_DEMO_ROOT:-$DATA_ROOT}" --port "\${MAINSPACE_DEMO_PORT:-$PORT}" "\$@"
EOF
chmod +x "$LAUNCHER"

echo "Installed launcher: $LAUNCHER"
echo "Data root: $DATA_ROOT (override with MAINSPACE_DEMO_ROOT)"
echo "Run it with: $LAUNCHER"
echo "Then open:   http://127.0.0.1:$PORT/"
