from dataclasses import replace
import hashlib

import pytest

from runtime.demo_bundled_apps import BUILTIN_DEMO_APPS, ENGINEERING_CALCULATOR_BUNDLE
from runtime.demo_contracts import DEMO_APP_DESCRIPTOR_SCHEMA
from runtime.demo_host import (
    DemoHostError, DemoHostStartupError, DemoHostState, MainspaceDemoHost,
)
from runtime.graph.application_supervisor import GraphApplicationSupervisor
from runtime.cas import CASStore
from runtime.graph.registry import ApplicationRegistry


class FakeRuntime:
    def __init__(self, root):
        self.root = root
        self.state = type("State", (), {"value": "READY"})()
        self.started = False
        self.stopped = False
    def start(self, mode="software"):
        self.started = True
        return {"ok": True, "state": "READY"}
    def stop(self, mode="drain", reason=""):
        self.stopped = True
        return {"ok": True, "clean": True}


def make_host(root):
    return MainspaceDemoHost(
        root,
        runtime_factory=FakeRuntime,
        graph_supervisor_factory=GraphApplicationSupervisor,
        bundled_apps=BUILTIN_DEMO_APPS,
    )


def test_builtin_calculator_registers_immutable_descriptor_v2_and_runs_graph(tmp_path):
    host = make_host(tmp_path / "demo")
    host.start()
    try:
        assert host.state is DemoHostState.READY
        assert len(host.list_applications()) == 1
        descriptor = host.list_applications()[0]
        assert descriptor.schema_version == DEMO_APP_DESCRIPTOR_SCHEMA
        assert descriptor.entry_node_id
        assert descriptor.factory_key == ENGINEERING_CALCULATOR_BUNDLE.factory_key
        assert descriptor.capabilities == ()

        instance_id = host.launch_app(descriptor.application_id, descriptor.version)
        # A live GraphRuntime lease and the Registry pin both retain source blobs.
        host._cas_store.gc()
        result = host.invoke_app(instance_id, "calculate", {
            "formula": "mechanics.force", "args": [12, 9.81],
        })
        assert result["result"] == pytest.approx(117.72)
        assert result["formula"] == "mechanics.force"
        assert result["node_id"]
        assert result["content_hash"]
        assert result["plan_hash"]

        converted = host.invoke_app(instance_id, "calculate", {
            "formula": "units.convert", "args": [2500, "mm", "m"],
        })
        assert converted["result"] == pytest.approx(2.5)
        host.stop_app(instance_id)
    finally:
        result = host.close()
        assert result.clean


def test_calculator_dispatcher_rejects_unknown_formula_bad_types_and_nonfinite_inputs(tmp_path):
    host = make_host(tmp_path / "demo")
    host.start()
    try:
        descriptor = host.list_applications()[0]
        invalid_payloads = (
            {"formula": "__import__", "args": []},
            {"formula": "mechanics.force", "args": [float("nan"), 1]},
            {"formula": "mechanics.force", "args": [True, 1]},
        )
        for payload in invalid_payloads:
            instance_id = host.launch_app(descriptor.application_id, descriptor.version)
            with pytest.raises(ValueError):
                host.invoke_app(instance_id, "calculate", payload)
    finally:
        assert host.close().clean


def test_persistent_registry_and_cas_survive_host_restart_and_gc(tmp_path):
    root = tmp_path / "demo"
    first = make_host(root)
    first.start()
    descriptor = first.list_applications()[0]
    store = first._cas_store
    build = first._bundle_records[(descriptor.application_id, descriptor.version)][1].factory_data
    artifact_digests = {
        hashlib.sha256(blob).hexdigest()
        for blob, _implementation in build.artifacts.values()
    }
    artifact_digests.add(descriptor.artifact_digest)
    before_revision = first.application_registry.list()["revision"]
    gc_result = store.gc()
    assert isinstance(gc_result, dict)
    for digest in artifact_digests:
        assert store.get_bounded(digest, 1 << 20) is not None
    assert first.close().clean

    second = make_host(root)
    second.start()
    try:
        again = second.list_applications()[0]
        assert again.descriptor_fingerprint == descriptor.descriptor_fingerprint
        assert second.application_registry.list()["revision"] == before_revision
        instance_id = second.launch_app(again.application_id, again.version)
        result = second.invoke_app(instance_id, "calculate", {
            "formula": "electrical.power", "args": [12, 2],
        })
        assert result["result"] == pytest.approx(24.0)
        second.stop_app(instance_id)
    finally:
        assert second.close().clean


def test_registered_calculator_does_not_delete_persistent_cas_on_app_close(tmp_path):
    host = make_host(tmp_path / "demo")
    host.start()
    descriptor = host.list_applications()[0]
    store = host._cas_store
    build = host._bundle_records[(descriptor.application_id, descriptor.version)][1].factory_data
    digests = [hashlib.sha256(blob).hexdigest()
               for blob, _implementation in build.artifacts.values()]
    digests.append(descriptor.artifact_digest)
    instance_id = host.launch_app(descriptor.application_id, descriptor.version)
    host.stop_app(instance_id)
    for digest in digests:
        assert store.get_bounded(digest, 1 << 20) is not None
    assert host.close().clean


def test_static_builtin_bundle_table_is_closed_and_calculator_has_no_workspace_access():
    assert BUILTIN_DEMO_APPS == (ENGINEERING_CALCULATOR_BUNDLE,)
    assert ENGINEERING_CALCULATOR_BUNDLE.capabilities == ()
    assert ENGINEERING_CALCULATOR_BUNDLE.workspace_namespace == "user"


def test_same_version_cannot_silently_replace_bundle_artifact_manifest(tmp_path):
    root = tmp_path / "demo"
    first = make_host(root)
    first.start()
    original = first.list_applications()[0]
    assert first.close().clean

    def changed_graph_builder(cas):
        from examples.engineering_calculator.app import build_calculator_graph
        from runtime.demo_host import DemoAppGraphBuild
        changed = build_calculator_graph(cas, artifact_manifest=b'{"format":"changed-bundle"}')
        return DemoAppGraphBuild(
            graph=changed.graph, root_node_id=changed.root_node_id,
            entry_node_id=changed.entry_node_id,
            artifact_digest=changed.artifact_digest, factory_data=changed,
        )

    changed_bundle = replace(
        ENGINEERING_CALCULATOR_BUNDLE,
        graph_builder=changed_graph_builder,
    )
    second = MainspaceDemoHost(
        root,
        runtime_factory=FakeRuntime,
        graph_supervisor_factory=GraphApplicationSupervisor,
        bundled_apps=(changed_bundle,),
    )
    with pytest.raises(DemoHostStartupError):
        second.start()
    assert second.state is DemoHostState.FAILED
    assert second.close().clean is False

    persistent_store = CASStore(root / "application-store")
    persistent_registry = ApplicationRegistry(
        persistent_store, pointer_path=root / "application-store" / "applications.json"
    )
    registered = persistent_registry.get(original.application_id, original.version)
    assert registered["catalog_hash"] == original.catalog_hash
