"""Real Unix-socket pathname ownership checks; run only in the disposable B0 VM."""

from __future__ import annotations

import os
import socket
import stat

from runtime.mainspace import Mainspace
from runtime.wire.host import WireHost
from runtime.wire.identity import SameUidPeerIdentityPolicy


def test_wire_host_refuses_existing_socket_without_mutating_it(tmp_path):
    path = tmp_path / "already-owned.sock"
    owner = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    owner.bind(str(path))
    try:
        before = os.lstat(path)
        mainspace = Mainspace()
        host = WireHost(mainspace, str(path), identity_policy=SameUidPeerIdentityPolicy(mainspace))
        try:
            host.start()
        except FileExistsError:
            pass
        else:
            raise AssertionError("WireHost replaced a pre-existing socket path")
        after = os.lstat(path)
        assert stat.S_ISSOCK(after.st_mode)
        assert (after.st_dev, after.st_ino) == (before.st_dev, before.st_ino)
    finally:
        owner.close()


def test_wire_host_refuses_existing_regular_file_without_mutating_it(tmp_path):
    path = tmp_path / "not-a-socket"
    path.write_bytes(b"preserve-existing-owner")
    mainspace = Mainspace()
    host = WireHost(mainspace, str(path), identity_policy=SameUidPeerIdentityPolicy(mainspace))
    try:
        host.start()
    except FileExistsError:
        pass
    else:
        raise AssertionError("WireHost replaced a pre-existing regular file")
    assert path.read_bytes() == b"preserve-existing-owner"


def test_wire_host_stop_removes_its_owned_socket_path(tmp_path):
    path = tmp_path / "owned.sock"
    mainspace = Mainspace()
    host = WireHost(mainspace, str(path), identity_policy=SameUidPeerIdentityPolicy(mainspace))
    host.start()
    owned = os.lstat(path)
    assert stat.S_ISSOCK(owned.st_mode)
    host.stop()
    assert not path.exists()


def test_wire_host_stop_preserves_replacement_path(tmp_path):
    path = tmp_path / "replace-me.sock"
    mainspace = Mainspace()
    host = WireHost(mainspace, str(path), identity_policy=SameUidPeerIdentityPolicy(mainspace))
    host.start()
    owned = os.lstat(path)
    path.unlink()
    path.write_bytes(b"replacement-owner")
    replacement = os.lstat(path)
    assert (replacement.st_dev, replacement.st_ino) != (owned.st_dev, owned.st_ino)
    host.stop()
    assert path.read_bytes() == b"replacement-owner"
