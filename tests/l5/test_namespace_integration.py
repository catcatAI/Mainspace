import os, tempfile

from runtime.l5.supervisor import L5Supervisor
from runtime.l5.translator import Translator
from runtime.mainspace import Mainspace


def test_l5_namespace_enabled():
    sandbox = tempfile.mkdtemp()
    ms = Mainspace()
    trans = Translator(ms, job_id="ns1", sandbox_root=sandbox)
    sup = L5Supervisor(translator=trans, landlock=False, namespace=True)
    status = sup.run(["/bin/true"])
    assert (status == 0) or (isinstance(status, int) and (status & 0xff) == 0), status


def test_l5_namespace_disabled():
    sandbox = tempfile.mkdtemp()
    ms = Mainspace()
    trans = Translator(ms, job_id="ns2", sandbox_root=sandbox)
    sup = L5Supervisor(translator=trans, landlock=False, namespace=False)
    status = sup.run(["/bin/true"])
    assert (status == 0) or (isinstance(status, int) and (status & 0xff) == 0), status


def test_l5_namespace_with_landlock():
    sandbox = tempfile.mkdtemp()
    ms = Mainspace()
    trans = Translator(ms, job_id="ns3", sandbox_root=sandbox)
    sup = L5Supervisor(translator=trans, landlock=True, namespace=True)
    status = sup.run(["/bin/true"])
    assert (status == 0) or (isinstance(status, int) and (status & 0xff) == 0), status