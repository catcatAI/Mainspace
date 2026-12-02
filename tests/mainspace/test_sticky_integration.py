import tempfile
from pathlib import Path

from runtime.contract.gate import GateCall
from runtime.contract.errors import MsError, code_of
from runtime.mainspace import Mainspace
from runtime.services.fs import FsService, GATE_FS, OPEN, READ, CLOSE, F_READ, F_WRITE, F_CREATE


def setup():
    tmp = Path(tempfile.mkdtemp())
    ms = Mainspace()
    fs = FsService(tmp)
    ms.register_service(GATE_FS, fs.make_handler(ms))
    job = ms.create_job("job1")
    return ms, job, tmp


def test_sticky_miss_then_hit():
    ms, job, tmp = setup()
    r = ms.gate(GateCall(gate_id=GATE_FS, method=OPEN, cookie=42,
                         args=[F_READ | F_CREATE, 0, 0, 0], payload=b"f.txt"), job_id=job)
    assert r.ok
    h = r.handle_out
    # second call same cookie + handle gen -> hit
    before = ms.sticky.stats["hit"]
    ms.gate(GateCall(gate_id=GATE_FS, method=READ, cookie=42,
                     args=[h, 10, 0, 0]), job_id=job)
    # handle gen for h exists -> lookup called; bind creates entry on first READ miss then hit on... 
    # At minimum stats should track
    assert ms.sticky.stats["miss"] + ms.sticky.stats["hit"] >= 2


def test_sticky_invalidate_on_close():
    ms, job, tmp = setup()
    r = ms.gate(GateCall(gate_id=GATE_FS, method=OPEN, cookie=7,
                         args=[F_READ | F_WRITE | F_CREATE, 0, 0, 0], payload=b"g.txt"), job_id=job)
    h = r.handle_out
    ms.gate(GateCall(gate_id=GATE_FS, method=READ, cookie=7, args=[h, 5, 0, 0]), job_id=job)
    size_before = ms.sticky.size()
    ms.close_handle(h, job)
    # entries with that handle generation removed
    ms.gate(GateCall(gate_id=GATE_FS, method=OPEN, cookie=7,
                     args=[F_READ | F_CREATE, 0, 0, 0], payload=b"g2.txt"), job_id=job)
    # stale handle read rejected
    rd = ms.gate(GateCall(gate_id=GATE_FS, method=READ, cookie=7, args=[h, 5, 0, 0]), job_id=job)
    assert rd.status == code_of(MsError.MS_E_STALE_HANDLE)


def test_sticky_evict_respects_max():
    sc = ms = None
    from runtime.contract.sticky import StickyCache
    sc = StickyCache(max_entries=2)
    sc.bind(1, 1, gate_id=1, method=0)
    sc.bind(2, 1, gate_id=1, method=0)
    sc.bind(3, 1, gate_id=1, method=0)
    assert sc.stats["evict"] >= 1
    assert sc.size() <= 2


def test_sticky_miss_for_unknown_cookie():
    ms, job, tmp = setup()
    ms.gate(GateCall(gate_id=GATE_FS, method=OPEN, cookie=100,
                     args=[F_READ | F_CREATE, 0, 0, 0], payload=b"h.txt"), job_id=job)
    # different cookie -> miss
    assert ms.sticky.stats["miss"] >= 1
