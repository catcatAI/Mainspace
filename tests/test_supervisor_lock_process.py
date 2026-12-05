"""Cross-process runtime lock ownership checks; run only in the disposable B0 VM."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from runtime.supervisor import Supervisor


def _child_lock_attempt(root: Path) -> subprocess.CompletedProcess[str]:
    script = (
        "from pathlib import Path; "
        "from runtime.supervisor import Supervisor; "
        "import sys; "
        "s=Supervisor(Path(sys.argv[1])); "
        "ok=s._acquire_lock(); "
        "print('ACQUIRED' if ok else 'BUSY', flush=True); "
        "sys.exit(0 if (not ok or s._release_lock()) else 3)"
    )
    return subprocess.run(
        [sys.executable, "-c", script, str(root)],
        cwd=Path(__file__).resolve().parents[1],
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )


def test_runtime_lock_is_exclusive_across_processes_and_owner_releases_it(tmp_path):
    owner = Supervisor(tmp_path)
    assert owner._acquire_lock() is True
    lock_path = owner.paths["lock"]
    metadata = os.stat(lock_path, follow_symlinks=False)
    assert metadata.st_mode & 0o077 == 0
    assert lock_path.read_text(encoding="utf-8") == str(os.getpid())

    competing = _child_lock_attempt(tmp_path)
    assert competing.returncode == 0, competing.stderr
    assert competing.stdout.strip() == "BUSY"
    assert lock_path.exists()

    assert owner._release_lock() is True
    successor = _child_lock_attempt(tmp_path)
    assert successor.returncode == 0, successor.stderr
    assert successor.stdout.strip() == "ACQUIRED"
    assert not lock_path.exists()


def test_runtime_lock_does_not_steal_preexisting_stale_path(tmp_path):
    lock_path = tmp_path / "runtime.lock"
    lock_path.write_text("dead-owner-pid", encoding="utf-8")
    supervisor = Supervisor(tmp_path)
    assert supervisor._acquire_lock() is False
    assert lock_path.read_text(encoding="utf-8") == "dead-owner-pid"
