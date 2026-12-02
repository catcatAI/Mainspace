from runtime.l4 import kvm_available, kvm_api_version, KVMRunner, kvm_status


def test_kvm_available():
    assert kvm_available() is True


def test_kvm_api_version():
    ver = kvm_api_version()
    assert ver >= 12


def test_kvm_status():
    s = kvm_status()
    assert s["kvm_available"] is True
    assert s["api_version"] >= 12


def test_kvm_run_guest():
    r = KVMRunner().run_guest()
    # Real KVM run: completes without exception; exit_reason reported honestly.
    print("KVM run result:", r)
    assert r.get("ok") is True, r
    assert "exit_reason" in r
