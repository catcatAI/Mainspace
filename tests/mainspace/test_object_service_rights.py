from concurrent.futures import ThreadPoolExecutor

from runtime.contract.errors import MsError, code_of
from runtime.contract.gate import GateCall
from runtime.contract.handle import RIGHT_READ, RIGHT_WRITE, RIGHT_GRANT, RIGHT_ADMIN
from runtime.mainspace import Mainspace
from runtime.services.objects import (
    GATE_OBJECT, METHOD_OPEN, METHOD_OPEN_WITH_RIGHTS, make_handler,
)


def _setup():
    ms = Mainspace()
    ms.register_service(GATE_OBJECT, make_handler(ms))
    job = ms.create_job("object-rights")
    return ms, job


def _open(ms, job, method, args):
    return ms.gate(
        GateCall(gate_id=GATE_OBJECT, method=method, args=args),
        job_id=job,
    )


def test_legacy_open_is_read_only():
    ms, job = _setup()
    result = _open(ms, job, METHOD_OPEN, [0, 0, 0, 0])
    assert result.ok
    view = ms.handle_tables[job].inspect(result.handle_out)
    assert view.rights == RIGHT_READ


def test_versioned_open_accepts_explicit_least_privilege_rights():
    ms, job = _setup()
    result = _open(
        ms, job, METHOD_OPEN_WITH_RIGHTS,
        [0, 0, RIGHT_READ | RIGHT_WRITE, 0],
    )
    assert result.ok
    view = ms.handle_tables[job].inspect(result.handle_out)
    assert view.rights == RIGHT_READ | RIGHT_WRITE


def test_open_rejects_privileged_or_unknown_rights_without_creating_object():
    ms, job = _setup()
    for rights in (0, RIGHT_GRANT, RIGHT_ADMIN, 1 << 30, RIGHT_READ | RIGHT_GRANT):
        result = _open(ms, job, METHOD_OPEN_WITH_RIGHTS, [0, 0, rights, 0])
        assert result.status == code_of(MsError.MS_E_RIGHTS)
    assert ms.objects == {}
    assert ms.name_index == {}


def test_open_rejects_invalid_type_and_namespace_instead_of_falling_back():
    ms, job = _setup()
    for args in ([999, 0, 0, 0], [0, 999, 0, 0]):
        result = _open(ms, job, METHOD_OPEN, args)
        assert result.status == code_of(MsError.MS_E_NOTSUP)
    assert ms.objects == {}


def test_open_name_generation_is_safe_under_concurrency():
    ms, job = _setup()
    def create(_):
        return _open(ms, job, METHOD_OPEN, [0, 0, 0, 0])
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(create, range(64)))
    assert all(result.ok for result in results)
    assert len(ms.objects) == 64
    assert len(ms.name_index) == 64
    assert len({obj.name for obj in ms.objects.values()}) == 64
