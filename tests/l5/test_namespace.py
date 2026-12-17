import os, subprocess, sys, tempfile

from runtime.l5.namespace import (namespace_available, namespace_status,
                                 apply_minimal_namespace, CLONE_NEWNS,
                                 CLONE_NEWUSER)


def test_namespace_available():
    assert namespace_available() is True


def test_namespace_status():
    s = namespace_status()
    assert s["available"] is True
    assert "constants" in s
    assert s["constants"]["CLONE_NEWNS"] == CLONE_NEWNS
    assert s["constants"]["CLONE_NEWUSER"] == CLONE_NEWUSER


def test_apply_minimal_namespace_subprocess():
    code = '''
import sys, os
sys.path.insert(0, %r)
from runtime.l5.namespace import apply_minimal_namespace
r = apply_minimal_namespace(sandbox_root="/tmp/ns_sb")
print("APPLY", r)
assert r.get("ok") is True, r
assert r.get("available") is True
''' % os.getcwd()
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    out = p.stdout + p.stderr
    assert "APPLY" in out, out
    if p.returncode != 0 and "uid/gid map setup failed" in out:
        import pytest
        pytest.skip("host forbids writing uid/gid maps from inside a new user namespace")
    assert p.returncode == 0, out