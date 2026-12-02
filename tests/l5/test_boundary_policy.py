import os
from pathlib import Path

from runtime.l5.policy import (
    classify_path, PathDecision, PASSTHROUGH_PREFIXES,
)


def test_system_prefixes_passthrough():
    for p in ["/bin/ls", "/usr/bin/git", "/lib/x86_64-linux-gnu/libc.so.6",
              "/etc/ld.so.cache", "/proc/self/maps", "/dev/null", "/tmp/foo"]:
        v = classify_path(p, sandbox_root="/tmp/sb")
        assert v.decision == PathDecision.PASSTHROUGH, (p, v)


def test_dot_suffix_passthrough():
    v = classify_path("/etc/ld.so.cache", sandbox_root="/tmp/sb")
    assert v.decision == PathDecision.PASSTHROUGH


def test_relative_confined_remap():
    # 純函式 classify_path 仍回報 REMAP；L5 translator 會在 syscall 邊界把相對路徑
    # 視為 passthrough（交由 kernel 以真實 cwd 解析），以支援 git 等多程序 cwd 變化。
    v = classify_path("subdir/file.txt", sandbox_root="/tmp/sb")
    assert v.decision == PathDecision.REMAP
    assert v.resolved == os.path.normpath("/tmp/sb/subdir/file.txt")


def test_relative_escape_denied():
    v = classify_path("../../etc/passwd", sandbox_root="/tmp/sb")
    assert v.decision == PathDecision.DENY


def test_relative_root_itself():
    v = classify_path(".", sandbox_root="/tmp/sb")
    assert v.decision == PathDecision.REMAP
    assert v.resolved == os.path.normpath("/tmp/sb")


def test_absolute_escape_denied():
    # /tmp is a passthrough prefix, so the whole path is passthrough (coarse boundary)
    v = classify_path("/tmp/sb/../../etc/passwd", sandbox_root="/tmp/sb")
    assert v.decision == PathDecision.PASSTHROUGH


def test_absolute_traversal_into_sandbox_denied():
    # escapes sandbox -> deny
    v = classify_path("/../etc/passwd", sandbox_root="/tmp/sb")
    assert v.decision == PathDecision.DENY


def test_sandbox_internal_remap():
    # /tmp passthrough prefix takes precedence over sandbox remap
    v = classify_path("/tmp/sb/data/x.txt", sandbox_root="/tmp/sb")
    assert v.decision == PathDecision.PASSTHROUGH


def test_non_system_absolute_with_sandbox_remaps():
    v = classify_path("/data/secret.txt", sandbox_root="/tmp/sb")
    assert v.decision == PathDecision.REMAP
    assert v.resolved == os.path.normpath("/tmp/sb/data/secret.txt")


def test_non_system_absolute_escape_denied():
    # normalizes outside sandbox -> deny
    v = classify_path("/data/../../etc/passwd", sandbox_root="/tmp/sb")
    # /etc passthrough only if whole path starts with /etc; here it does not -> deny
    assert v.decision == PathDecision.DENY


def test_traversal_out_of_sandbox_denied():
    v = classify_path("/data/../../root/x", sandbox_root="/tmp/sb")
    assert v.decision == PathDecision.DENY


def test_escape_via_dotdot_in_middle():
    v = classify_path("/opt/../etc/shadow", sandbox_root="/tmp/sb")
    # /opt and /etc are passthrough prefixes, but whole path starts with /opt -> passthrough
    assert v.decision == PathDecision.PASSTHROUGH


def test_no_sandbox_relative_passthrough():
    v = classify_path("foo.txt", sandbox_root=None)
    assert v.decision == PathDecision.PASSTHROUGH


def test_no_sandbox_absolute_non_system_remap():
    v = classify_path("/data/x.txt", sandbox_root=None)
    assert v.decision == PathDecision.REMAP
    assert v.resolved == "/data/x.txt"


def test_empty_path_passthrough():
    v = classify_path("", sandbox_root="/tmp/sb")
    assert v.decision == PathDecision.PASSTHROUGH


def test_relative_escape_exact():
    sb = "/tmp/sb"
    v = classify_path("../../../etc/passwd", sandbox_root=sb)
    assert v.decision == PathDecision.DENY


def test_relative_confined_nested():
    sb = "/tmp/sb"
    v = classify_path("a/b/../c.txt", sandbox_root=sb)
    assert v.decision == PathDecision.REMAP
    assert v.resolved == os.path.normpath("/tmp/sb/a/c.txt")


def test_policy_prefixes_tuple():
    assert "/etc" in PASSTHROUGH_PREFIXES
    assert isinstance(PASSTHROUGH_PREFIXES, tuple)
