"""Tests for the prefix-based local Demo installer lifecycle."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "install-demo.sh"


def _stub_pip(tmp_path: Path) -> Path:
    stub = tmp_path / "stub-pip"
    stub.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "target=''\n"
        "while [ $# -gt 0 ]; do\n"
        "  if [ \"$1\" = '--target' ]; then target=\"$2\"; shift 2; else shift; fi\n"
        "done\n"
        "[ -n \"$target\" ] || { echo 'stub pip: missing --target' >&2; exit 1; }\n"
        "mkdir -p \"$target\"\n"
        "printf '%s\\n' 'stub' > \"$target/.stub-installed\"\n"
        "exit 0\n",
        encoding="utf-8",
    )
    stub.chmod(0o755)
    return stub


def _run(tmp_path: Path, *args: str, prefix: Path, root: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["MAINSPACE_DEMO_PREFIX"] = str(prefix)
    env["MAINSPACE_DEMO_ROOT"] = str(root)
    env["MAINSPACE_DEMO_PORT"] = "8799"
    env["MAINSPACE_DEMO_PIP_CMD"] = str(_stub_pip(tmp_path))
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_install_update_rollback_uninstall_and_purge(tmp_path: Path) -> None:
    prefix = tmp_path / "prefix"
    root = tmp_path / "data"
    root.mkdir()
    (root / "keep.txt").write_text("demo data", encoding="utf-8")
    launcher = prefix / "bin" / "mainspace-demo"
    manifest = prefix / "share" / "install.json"

    result = _run(tmp_path, prefix=prefix, root=root)
    assert result.returncode == 0, result.stderr
    assert launcher.is_file() and os.access(launcher, os.X_OK)
    assert (prefix / "pylib" / ".stub-installed").is_file()
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["format"] == "mainspace.demo-install/1"
    assert data["data_root"] == str(root)
    assert launcher.read_text(encoding="utf-8").count("--port") == 1

    result = _run(tmp_path, "update", prefix=prefix, root=root)
    assert result.returncode == 0, result.stderr
    assert (prefix / "bin" / "mainspace-demo.previous").is_file()
    assert (prefix / "share" / "install.previous.json").is_file()

    result = _run(tmp_path, "rollback", prefix=prefix, root=root)
    assert result.returncode == 0, result.stderr
    assert launcher.is_file()
    assert not (prefix / "bin" / "mainspace-demo.previous").exists()
    assert json.loads(manifest.read_text(encoding="utf-8"))["data_root"] == str(root)
    assert "Rollback available: no" in _run(tmp_path, "status", prefix=prefix, root=root).stdout

    result = _run(tmp_path, "uninstall", prefix=prefix, root=root)
    assert result.returncode == 0, result.stderr
    assert not launcher.exists()
    assert not (prefix / "pylib").exists()
    assert (root / "keep.txt").is_file()

    result = _run(tmp_path, "rollback", prefix=prefix, root=root)
    assert result.returncode == 1
    assert "no previous launcher" in result.stderr

    assert _run(tmp_path, prefix=prefix, root=root).returncode == 0
    result = _run(tmp_path, "uninstall", "--purge-data", prefix=prefix, root=root)
    assert result.returncode == 0, result.stderr
    assert not root.exists()


def test_purge_refuses_unsafe_root(tmp_path: Path) -> None:
    prefix = tmp_path / "prefix2"
    result = _run(tmp_path, prefix=prefix, root=tmp_path / "root2")
    assert result.returncode == 0, result.stderr
    env = dict(os.environ)
    env["MAINSPACE_DEMO_PREFIX"] = str(prefix)
    env["MAINSPACE_DEMO_ROOT"] = str(Path.home())
    env["MAINSPACE_DEMO_PIP_CMD"] = str(_stub_pip(tmp_path))
    result = subprocess.run(
        ["bash", str(SCRIPT), "uninstall", "--purge-data"],
        cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 1
    assert "refusing to purge" in result.stderr
    assert Path.home().exists()
