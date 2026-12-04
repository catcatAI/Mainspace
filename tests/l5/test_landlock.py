import os, subprocess, sys, tempfile
from runtime.l5.landlock import (landlock_available, create_ruleset, add_path_rule,
                                landlock_status, READ_ONLY, READ_WRITE, apply_sandbox)


def test_landlock_available():
    # kernel has CONFIG_SECURITY_LANDLOCK=y; syscall should exist
    assert landlock_available() is True


def test_landlock_status():
    s = landlock_status()
    assert s["available"] is True
    assert "syscalls" in s


def test_create_ruleset():
    rfd = create_ruleset(READ_ONLY)
    assert rfd >= 0
    os.close(rfd)


def test_add_path_rule():
    rfd = create_ruleset(READ_WRITE)
    d = tempfile.mkdtemp()
    add_path_rule(rfd, d, READ_ONLY)
    os.close(rfd)


def test_apply_sandbox_reports_missing_rule():
    result = apply_sandbox(allowed_read=["/definitely/not/a/real/path"])
    assert result["ok"] is False
    assert result["available"] is True
    assert result["failed_rules"][0]["path"] == "/definitely/not/a/real/path"
    assert result["failed_rules"][0]["access"] == "read"


def test_apply_sandbox_subprocess():
    # Run a child that applies landlock allowing only /tmp read, then tries /etc/passwd.
    code = '''
import sys, os
sys.path.insert(0, %r)
from runtime.l5.landlock import apply_sandbox
r = apply_sandbox(allowed_read=["/tmp", "/usr", "/lib", "/lib64", "/etc", "/proc", "/dev"],
                  allowed_write=["/tmp"])
print("APPLY", r)
# try reading a file under /etc (allowed)
try:
    open("/etc/hostname").read()
    print("READ_ETC_OK")
except Exception as e:
    print("READ_ETC_FAIL", e)
# try writing outside allowed (should fail)
try:
    open("/opt/landlock_test_write", "w").write("x")
    print("WRITE_OPT_OK")
except Exception as e:
    print("WRITE_OPT_FAIL", type(e).__name__)
''' % os.getcwd()
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    out = p.stdout + p.stderr
    assert "APPLY {'ok': True" in out or 'APPLY {"ok": True' in out, out
    assert "READ_ETC_OK" in out, out
    assert "WRITE_OPT_FAIL" in out, out
