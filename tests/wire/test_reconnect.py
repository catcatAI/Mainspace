"""Wire guest 重連測試（跨程序生命週期，第一卷二十 §4）。

驗證：
- 同一 host 反覆 disconnect/reconnect 仍能呼叫 gate（無殘留協定狀態）。
- host 重啟後 guest.reconnect() 以 retry 重新連上並可繼續呼叫。
"""

from __future__ import annotations

import socket

from runtime.supervisor import Supervisor
from runtime.contract.gate import GateCall
from runtime.services.fs import (
    GATE_FS, OPEN, CLOSE, FSTAT, F_READ, F_WRITE, F_CREATE,
)
from runtime.wire.guest import WireGuest


def _open(guest: WireGuest, name: bytes) -> int:
    r = guest.call(GateCall(gate_id=GATE_FS, method=OPEN,
                            args=[F_READ | F_WRITE | F_CREATE, 0, 0, 0],
                            payload=name))
    assert r.status == 0, r.status
    return r.handle_out


def test_guest_reconnect_loop(tmp_path):
    sup = Supervisor(tmp_path)
    sup.start()
    try:
        guest = WireGuest(sup.socket_path)
        guest.connect()
        for i in range(20):
            h = _open(guest, f"loop{i}.txt".encode())
            c = guest.call(GateCall(gate_id=GATE_FS, method=CLOSE, args=[h, 0, 0, 0]))
            assert c.status == 0
            guest.close()
            guest.reconnect(retries=20, delay=0.02)
        guest.close()
    finally:
        sup.stop(mode="force")


def test_guest_reconnect_after_host_restart(tmp_path):
    sup = Supervisor(tmp_path)
    sup.start()
    guest = WireGuest(sup.socket_path)
    guest.connect()
    h = _open(guest, b"before.txt")
    guest.call(GateCall(gate_id=GATE_FS, method=CLOSE, args=[h, 0, 0, 0]))

    # 關掉 host（socket 消失），確認「斷線後呼叫」會失敗而不是靜默
    sup.stop(mode="force")
    try:
        guest.call(GateCall(gate_id=GATE_FS, method=FSTAT, args=[h, 0, 0, 0]))
        raised = False
    except (ConnectionError, OSError, RuntimeError):
        raised = True
    assert raised

    # 重新啟動 host（同 root → 同 socket 路徑），guest 重連後可繼續呼叫
    sup2 = Supervisor(tmp_path)
    sup2.start()
    try:
        guest.reconnect(retries=40, delay=0.05)
        h2 = _open(guest, b"after.txt")
        c = guest.call(GateCall(gate_id=GATE_FS, method=CLOSE, args=[h2, 0, 0, 0]))
        assert c.status == 0
        guest.close()
    finally:
        sup2.stop(mode="force")
