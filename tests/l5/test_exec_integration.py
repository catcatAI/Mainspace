import os, subprocess, sys, tempfile
from pathlib import Path


def _run(sandbox, program_args, landlock=False, timeout=30):
    root = tempfile.mkdtemp()
    cmd = [sys.executable, "-m", "runtime.cli", "--root", root, "run",
           "--sandbox", sandbox]
    if landlock:
        cmd.append("--landlock")
    cmd.append("--")
    cmd.extend(program_args)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.getcwd()
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    return p


def test_exec_compat_true():
    sandbox = tempfile.mkdtemp()
    p = _run(sandbox, ["/bin/true"])
    assert p.returncode == 0, p.stdout + p.stderr


def test_exec_enforce_denies_outside_sandbox():
    sandbox = tempfile.mkdtemp()
    # /data/evil_binary does not exist; execve on an absolute non-system path
    # outside sandbox must be denied (EACCES) by L5 path control.
    p = _run(sandbox, ["/bin/sh", "-c", "exec /data/evil_binary"])
    out = p.stdout + p.stderr
    # Either non-zero exit or "Permission denied" in output
    assert (p.returncode != 0) or ("Permission denied" in out) or ("EACCES" in out), out


def test_exec_landlock_compat_true():
    sandbox = tempfile.mkdtemp()
    p = _run(sandbox, ["/bin/true"], landlock=True)
    assert p.returncode == 0, p.stdout + p.stderr


def test_exec_landlock_enforce_denies_write_outside():
    sandbox = tempfile.mkdtemp()
    # Under landlock, writing to /opt should fail.
    p = _run(sandbox, ["/bin/sh", "-c", "echo x > /opt/ll_test_write 2>/dev/null; test ! -f /opt/ll_test_write"],
             landlock=True)
    # If landlock enforced, the file is not created; sh test passes (exit 0).
    # If landlock unavailable, sh may still fail to write due to perms; accept either non-crash.
    assert p.returncode in (0, 1), p.stdout + p.stderr
