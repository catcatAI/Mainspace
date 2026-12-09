"""Runtime lock ownership: exclusivity, and recovery after a killed owner.

The lock is a kernel file lock (flock), not file existence, so a crash or a
power cut cannot block the next start. These tests run the competing owner in
a real child process, because the safety property is cross-process.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from runtime.supervisor import Supervisor

_ROOT = Path(__file__).resolve().parents[1]


def _child(command: str, root: Path) -> subprocess.Popen[str]:
    script = (
        "from pathlib import Path; "
        "from runtime.supervisor import Supervisor; "
        "import sys, time; "
        f"s=Supervisor(Path(sys.argv[1])); "
        f"{command}"
    )
    return subprocess.Popen(
        [sys.executable, "-c", script, str(root)],
        cwd=_ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _child_lock_attempt(root: Path) -> subprocess.CompletedProcess[str]:
    child = _child(
        "ok=s._acquire_lock(); "
        "print('ACQUIRED' if ok else 'BUSY', flush=True); "
        "sys.exit(0 if (not ok or s._release_lock()) else 3)",
        root,
    )
    out, err = child.communicate(timeout=15)
    return subprocess.CompletedProcess(child.args, child.returncode, out, err)


def _wait_for_line(child: subprocess.Popen[str], expected: str, timeout: float = 15.0) -> str:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        line = child.stdout.readline() if child.stdout is not None else ""
        if expected in line:
            return line.strip()
        if child.poll() is not None:
            break
        time.sleep(0.02)
    raise AssertionError(f"child did not print {expected!r}")


def test_runtime_lock_is_exclusive_across_processes_and_owner_releases_it(tmp_path):
    owner = Supervisor(tmp_path)
    assert owner._acquire_lock() is True
    lock_path = owner.paths["lock"]
    metadata = os.stat(lock_path, follow_symlinks=False)
    assert metadata.st_mode & 0o077 == 0
    record = json.loads(lock_path.read_text(encoding="utf-8"))
    assert record["pid"] == os.getpid()
    assert record["root"] == str(tmp_path)
    assert record["schema"] == "mainspace.runtime.lock/1"

    competing = _child_lock_attempt(tmp_path)
    assert competing.returncode == 0, competing.stderr
    assert competing.stdout.strip() == "BUSY"
    assert lock_path.exists()

    assert owner._release_lock() is True
    successor = _child_lock_attempt(tmp_path)
    assert successor.returncode == 0, successor.stderr
    assert successor.stdout.strip() == "ACQUIRED"
    assert not lock_path.exists()


def test_second_generation_in_the_same_process_is_refused_while_locked(tmp_path):
    first = Supervisor(tmp_path)
    assert first._acquire_lock() is True
    second = Supervisor(tmp_path)
    assert second._acquire_lock() is False
    assert first._release_lock() is True
    assert second._acquire_lock() is True
    assert second._release_lock() is True


def test_killed_owner_does_not_block_the_successor_and_recovery_is_recorded(tmp_path):
    """Power-cut stand-in: SIGKILL the owner, then start on the same root."""
    child = _child(
        "ok=s._acquire_lock(); "
        "print('ACQUIRED' if ok else 'BUSY', flush=True); "
        "time.sleep(60)",
        tmp_path,
    )
    try:
        assert _wait_for_line(child, "ACQUIRED") == "ACQUIRED"
        lock_path = tmp_path / "runtime.lock"
        killed_pid = json.loads(lock_path.read_text(encoding="utf-8"))["pid"]
        # A live owner still blocks a newcomer.
        assert Supervisor(tmp_path)._acquire_lock() is False
        child.send_signal(signal.SIGKILL)
        child.wait(timeout=15)
        assert lock_path.exists(), "a crash leaves the record behind, not a blocker"

        successor = Supervisor(tmp_path)
        started = successor.start(mode="software")
        assert started["ok"] is True, started
        assert successor._lock_recovery is not None
        assert successor._lock_recovery["previous_pid"] == killed_pid
        assert successor._lock_recovery["reclaimed"] is True
        events = (tmp_path / "events.jsonl").read_text(encoding="utf-8")
        assert "runtime.lock_reclaimed" in events
        stopped = successor.stop(mode="drain")
        assert stopped["clean"] is True, stopped
        assert not lock_path.exists()
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=15)


def test_unreadable_lock_record_is_replaced_instead_of_blocking(tmp_path):
    """A torn write from a power cut must not wedge the runtime."""
    lock_path = tmp_path / "runtime.lock"
    lock_path.write_bytes(b"\x00\x00torn")
    supervisor = Supervisor(tmp_path)
    assert supervisor._acquire_lock() is True
    assert supervisor._lock_recovery is None
    record = json.loads(lock_path.read_text(encoding="utf-8"))
    assert record["pid"] == os.getpid()
    assert supervisor._release_lock() is True
    assert not lock_path.exists()
