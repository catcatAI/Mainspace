from concurrent.futures import ThreadPoolExecutor

from runtime.contract.gate import GateCall
from runtime.mainspace import Mainspace
from runtime.resmgr import ResMgr
from runtime.services.mem import (
    MemService, ResMgrMemoryAccountingPort, GATE_MEM, ALLOC,
)


def test_concurrent_mem_allocations_and_finalization_keep_both_ledgers_consistent(tmp_path):
    resmgr = ResMgr(tmp_path / "resmgr", raw_capacity_bytes=1_000_000)
    ms = Mainspace()
    mem = MemService(max_total_bytes=4096,
                     accounting=ResMgrMemoryAccountingPort(resmgr))
    ms.register_service(GATE_MEM, mem.make_handler(ms))
    job = ms.create_job("parallel-memory")

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(
            lambda _: ms.gate(GateCall(gate_id=GATE_MEM, method=ALLOC,
                                       args=[64, 0, 0, 0]), job),
            range(64),
        ))

    assert all(r.ok for r in results)
    assert mem.used == 4096
    assert resmgr.regenerable_bytes() == 4096
    assert resmgr.verify_conservation()

    handles = [r.handle_out for r in results]
    with ThreadPoolExecutor(max_workers=16) as pool:
        closed = list(pool.map(lambda h: ms.close_handle(h, job).ok, handles))

    assert all(closed)
    assert mem.used == 0
    assert mem.slots == {}
    assert resmgr.regenerable_bytes() == 0
    assert resmgr.verify_conservation()
    assert ms.objects == {}
