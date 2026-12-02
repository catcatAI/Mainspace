import os
from runtime.l5.supervisor import L5Supervisor


def test_supervisor_allows_and_logs():
    os.environ.pop("LD_LIBRARY_PATH", None)
    sup = L5Supervisor()
    status = sup.run(["/bin/true"])
    assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0
    # openat should be intercepted at least once
    nrs = [e["nr"] for e in sup.log]
    assert 257 in nrs  # openat
