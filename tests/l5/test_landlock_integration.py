import os, tempfile
from runtime.l5.supervisor import L5Supervisor
from runtime.l5.translator import Translator
from runtime.mainspace import Mainspace


def test_l5_landlock_enabled_true():
    sandbox = tempfile.mkdtemp()
    ms = Mainspace()
    trans = Translator(ms, job_id="ll", sandbox_root=sandbox)
    sup = L5Supervisor(translator=trans, landlock=True)
    status = sup.run(["/bin/true"])
    # exit status 0
    assert (status == 0) or (isinstance(status, int) and (status & 0xff) == 0), status


def test_l5_landlock_disabled():
    sandbox = tempfile.mkdtemp()
    ms = Mainspace()
    trans = Translator(ms, job_id="ll2", sandbox_root=sandbox)
    sup = L5Supervisor(translator=trans, landlock=False)
    status = sup.run(["/bin/true"])
    assert (status == 0) or (isinstance(status, int) and (status & 0xff) == 0), status


def test_l5_landlock_failure_stops_child(monkeypatch):
    from runtime.l5 import landlock

    monkeypatch.setattr(
        landlock,
        "apply_sandbox",
        lambda **kwargs: {"ok": False, "available": True, "reason": "injected failure"},
    )
    sandbox = tempfile.mkdtemp()
    ms = Mainspace()
    trans = Translator(ms, job_id="ll-fail", sandbox_root=sandbox)
    sup = L5Supervisor(translator=trans, landlock=True)
    status = sup.run(["/bin/true"])
    assert os.waitstatus_to_exitcode(status) == 125


def test_l5_landlock_dict_policy():
    sandbox = tempfile.mkdtemp()
    ms = Mainspace()
    trans = Translator(ms, job_id="ll3", sandbox_root=sandbox)
    sup = L5Supervisor(translator=trans, landlock={"allowed_read": ["/usr", "/lib", "/bin", "/tmp", "/proc", "/dev", "/etc"],
                                                   "allowed_write": ["/tmp"]})
    status = sup.run(["/bin/true"])
    assert (status == 0) or (isinstance(status, int) and (status & 0xff) == 0), status
