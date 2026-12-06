from dataclasses import FrozenInstanceError

import pytest

from runtime.mainspace import (
    Mainspace, Namespace, ObjectTraits, ObjectType, ObjectView,
)


def _allow_policy():
    class Allow:
        def query(self, *args, **kwargs):
            class Reply:
                decision = "ALLOW"
            return Reply()
    return Allow()


def test_object_publication_detaches_caller_data_and_traits_aliases():
    ms = Mainspace(policy=_allow_policy())
    job = ms.create_job("snapshot-owner")
    traits = ObjectTraits(regenerable=True, durability=3)
    data = {"meta": {"labels": ["alpha", "beta"]}, "slot": 7}

    published = ms.create_object(
        ObjectType.SHM, Namespace.PER_JOB, "snapshot", traits=traits,
        data=data, job_id=job,
    )
    data["meta"]["labels"].append("external-mutation")
    data["slot"] = 99
    traits.regenerable = False
    traits.durability = 0

    current = ms.get_object(published.obj_id)
    assert isinstance(published, ObjectView)
    assert isinstance(current, ObjectView)
    assert current.obj_id == published.obj_id
    assert current.data["slot"] == 7
    assert current.data["meta"]["labels"] == ("alpha", "beta")
    assert current.traits.regenerable is True
    assert current.traits.durability == 3


def test_object_views_and_nested_data_are_immutable_and_detached():
    ms = Mainspace(policy=_allow_policy())
    job = ms.create_job("snapshot-immutable")
    created = ms.create_object(
        ObjectType.FILE, Namespace.PER_JOB, "immutable",
        data={"nested": {"value": 1}, "items": [1, 2]}, job_id=job,
    )
    observed = ms.get_object(created.obj_id)

    with pytest.raises((FrozenInstanceError, AttributeError)):
        observed.name = "changed"
    with pytest.raises(TypeError):
        observed.data["new"] = "value"
    with pytest.raises(TypeError):
        observed.data["nested"]["value"] = 2
    assert observed.data["items"] == (1, 2)

    assert ms.update_object_data(created.obj_id, {"nested": {"value": 3}})
    assert observed.data["nested"]["value"] == 1
    assert ms.get_object(created.obj_id).data["nested"]["value"] == 3


def test_read_object_data_is_immutable_and_update_api_copies_inputs():
    ms = Mainspace(policy=_allow_policy())
    job = ms.create_job("snapshot-data-api")
    created = ms.create_object(
        ObjectType.FILE, Namespace.PER_JOB, "data-api",
        data={"cursor": 0}, job_id=job,
    )
    updates = {"nested": ["owned"]}
    assert ms.update_object_data(created.obj_id, updates)
    updates["nested"].append("external")

    snapshot = ms.read_object_data(created.obj_id)
    assert snapshot["nested"] == ("owned",)
    with pytest.raises(TypeError):
        snapshot["cursor"] = 5
    with pytest.raises(TypeError):
        snapshot["nested"][0] = "changed"

    assert ms.update_object_data(created.obj_id, {"cursor": 12})
    assert snapshot["cursor"] == 0
    assert ms.read_object_data(created.obj_id)["cursor"] == 12
    assert not ms.update_object_data("missing-object", {"cursor": 1})


def test_find_object_returns_immutable_snapshot_not_owner_object():
    ms = Mainspace(policy=_allow_policy())
    job = ms.create_job("snapshot-find")
    created = ms.create_object(
        ObjectType.FILE, Namespace.PER_JOB, "find-me",
        data={"value": "stable"}, job_id=job,
    )
    found = ms.find_object(Namespace.PER_JOB, "find-me", job_id=job)
    assert isinstance(found, ObjectView)
    assert found.obj_id == created.obj_id
    with pytest.raises(TypeError):
        found.data["value"] = "mutated"
    assert ms.get_object(created.obj_id).data["value"] == "stable"


def test_object_publication_rejects_opaque_mutable_payload_values():
    ms = Mainspace(policy=_allow_policy())
    job = ms.create_job("snapshot-reject-opaque")
    class MutablePayload:
        pass
    with pytest.raises(TypeError, match="unsupported mutable/opaque"):
        ms.create_object(
            ObjectType.FILE, Namespace.PER_JOB, "opaque",
            data={"opaque": MutablePayload()}, job_id=job,
        )
    assert ms.find_object(Namespace.PER_JOB, "opaque", job_id=job) is None


def test_fs_service_cursor_updates_use_explicit_object_data_api(monkeypatch):
    import io
    from types import SimpleNamespace

    import runtime.services.fs as fs_module
    from runtime.contract.gate import GateCall
    from runtime.contract.handle import RIGHT_READ, RIGHT_WRITE
    from runtime.mainspace.objects import Intent
    from runtime.services.fs import CLOSE, GATE_FS, READ, SEEK, WRITE, FsService

    storage = {"virtual-file": bytearray(b"abcdef")}

    class MemoryStream:
        def __init__(self, key, mode):
            self.key = key
            self.buffer = io.BytesIO(bytes(storage[key]))
            self.mode = mode
        def __enter__(self):
            return self
        def __exit__(self, *_):
            if "w" in self.mode or "+" in self.mode:
                storage[self.key] = bytearray(self.buffer.getvalue())
            self.buffer.close()
        def seek(self, offset, whence=0):
            return self.buffer.seek(offset, whence)
        def read(self, size=-1):
            return self.buffer.read(size)
        def write(self, payload):
            return self.buffer.write(payload)

    class MemoryPath:
        def __init__(self, key):
            self.key = str(key)
        def is_dir(self):
            return False
        def exists(self):
            return self.key in storage
        def open(self, mode):
            return MemoryStream(self.key, mode)
        def stat(self):
            return SimpleNamespace(st_size=len(storage[self.key]))

    monkeypatch.setattr(fs_module, "Path", MemoryPath)
    service = object.__new__(FsService)
    service.max_read_bytes = 1024
    service.max_write_bytes = 1024
    service.max_file_bytes = 4096
    service.max_dir_entries = 16
    service._lock = __import__("threading").RLock()

    ms = Mainspace(policy=_allow_policy())
    job = ms.create_job("fs-object-snapshot")
    obj = ms.create_object(
        ObjectType.FILE, Namespace.PER_JOB, "virtual-file",
        ObjectTraits(regenerable=False, intent=Intent.DURABLE),
        data={"path": "virtual-file", "pos": 0}, job_id=job,
    )
    handle = ms.grant_handle(obj.obj_id, job, RIGHT_READ | RIGHT_WRITE)
    handler = service.make_handler(ms)
    ms.register_service(
        GATE_FS, handler,
        {READ: (0, RIGHT_READ), WRITE: (0, RIGHT_WRITE), SEEK: (0, 0), CLOSE: (0, 0)},
        {READ: ("PO_HANDLE_USE", "", 0), WRITE: ("PO_HANDLE_USE", "", 0),
         SEEK: ("PO_HANDLE_USE", "", 0), CLOSE: ("PO_HANDLE_CLOSE", "", 0)},
    )

    first = ms.gate(GateCall(gate_id=GATE_FS, method=READ,
                             args=[handle, 2, 0, 0]), job_id=job)
    assert first.ok and first.payload == b"ab"
    assert ms.read_object_data(obj.obj_id)["pos"] == 2

    seek = ms.gate(GateCall(gate_id=GATE_FS, method=SEEK,
                            args=[handle, 1, 0, 0]), job_id=job)
    assert seek.ok and seek.aux == 1
    write = ms.gate(GateCall(gate_id=GATE_FS, method=WRITE,
                             args=[handle, 0, 0, 0], payload=b"Z"), job_id=job)
    assert write.ok
    assert storage["virtual-file"] == bytearray(b"aZcdef")
    assert ms.read_object_data(obj.obj_id)["pos"] == 2
