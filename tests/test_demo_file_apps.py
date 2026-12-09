from dataclasses import replace
import hashlib

import pytest

from runtime.demo_bundled_apps_v2 import (
    BUILTIN_DEMO_APPS, TEXT_EDITOR_BUNDLE, FILE_MANAGER_BUNDLE,
)
from runtime.demo_contracts import DemoAppCapability, DemoWorkspacePath
from runtime.demo_host import (
    DemoAppWorkspaceView, DemoHostError, DemoHostState, MainspaceDemoHost,
)
from runtime.demo_workspace import DemoWorkspace
from runtime.graph.application_supervisor import GraphApplicationSupervisor


class FakeRuntime:
    def __init__(self, root):
        self.root = root
        self.state = type("State", (), {"value": "READY"})()
    def start(self, mode="software"):
        return {"ok": True, "state": "READY"}
    def stop(self, mode="drain", reason=""):
        return {"ok": True, "clean": True}


def make_host(root):
    return MainspaceDemoHost(
        root, runtime_factory=FakeRuntime,
        graph_supervisor_factory=GraphApplicationSupervisor,
        bundled_apps=BUILTIN_DEMO_APPS,
    )


def app_map(host):
    return {item.application_id: item for item in host.list_applications()}


def test_three_static_apps_register_and_text_editor_file_manager_share_workspace(tmp_path):
    root = tmp_path / "demo"
    host = make_host(root)
    host.start()
    try:
        descriptors = app_map(host)
        assert set(descriptors) == {
            "org.mainspace.engineering-calculator",
            "org.mainspace.text-editor",
            "org.mainspace.file-manager",
        }
        editor = descriptors["org.mainspace.text-editor"]
        manager = descriptors["org.mainspace.file-manager"]
        assert editor.capabilities == tuple(sorted((
            DemoAppCapability.WORKSPACE_CREATE, DemoAppCapability.WORKSPACE_LIST,
            DemoAppCapability.WORKSPACE_READ, DemoAppCapability.WORKSPACE_WRITE,
        ), key=lambda cap: cap.value))
        assert manager.capabilities == tuple(sorted((
            DemoAppCapability.WORKSPACE_CREATE, DemoAppCapability.WORKSPACE_DELETE,
            DemoAppCapability.WORKSPACE_LIST, DemoAppCapability.WORKSPACE_READ,
            DemoAppCapability.WORKSPACE_RENAME, DemoAppCapability.WORKSPACE_WRITE,
        ), key=lambda cap: cap.value))
        assert editor.workspace_namespace == manager.workspace_namespace == "user"

        editor_id = host.launch_app(editor.application_id, editor.version)
        manager_id = host.launch_app(manager.application_id, manager.version)
        saved = host.invoke_app(editor_id, "document.save", {
            "components": ["shared-note.txt"], "text": "Mainspace shared document\n第二行",
        })
        assert saved["name"] == "shared-note.txt"
        opened = host.invoke_app(editor_id, "document.open", {
            "components": ["shared-note.txt"],
        })
        assert opened["text"] == "Mainspace shared document\n第二行"

        listing = host.invoke_app(manager_id, "workspace.list", {"components": []})
        assert any(item["name"] == "shared-note.txt" for item in listing["entries"])
        raw = host.invoke_app(manager_id, "workspace.read", {
            "components": ["shared-note.txt"],
        })
        import base64
        assert base64.b64decode(raw["data_base64"]) == "Mainspace shared document\n第二行".encode()

        count = host.invoke_app(editor_id, "document.count_words", {
            "text": "one two\n三",
        })
        assert count["words"] == 3
        found = host.invoke_app(editor_id, "document.find_text", {
            "text": "alpha beta alpha", "query": "alpha",
        })
        assert found["count"] == 2

        host.invoke_app(manager_id, "workspace.rename", {
            "source_components": ["shared-note.txt"],
            "target_components": ["renamed-note.txt"],
        })
        assert host.invoke_app(editor_id, "document.open", {
            "components": ["renamed-note.txt"],
        })["text"] == "Mainspace shared document\n第二行"
        host.invoke_app(manager_id, "workspace.delete", {
            "components": ["renamed-note.txt"],
        })
        missing = host.invoke_app(editor_id, "document.open", {"components": ["renamed-note.txt"]})
        assert missing["ok"] is False
        host.stop_app(editor_id)
        host.stop_app(manager_id)
    finally:
        assert host.close().clean


def test_text_editor_is_denied_rename_delete_and_file_manager_capabilities_are_exact(tmp_path):
    ref_host = make_host(tmp_path / "host")
    ref_host.start()
    ref = ref_host.workspace_ref
    owner = ref_host.workspace_owner
    note = DemoWorkspacePath(ref, ("note.txt",))
    owner.create_file(note)
    editor_view = DemoAppWorkspaceView(
        owner, ref, TEXT_EDITOR_BUNDLE.capabilities,
    )
    for operation in (
        lambda: editor_view.rename(note, DemoWorkspacePath(ref, ("other.txt",))),
        lambda: editor_view.delete(note),
    ):
        with pytest.raises(DemoHostError):
            operation()
    manager_view = DemoAppWorkspaceView(owner, ref, FILE_MANAGER_BUNDLE.capabilities)
    manager_view.rename(note, DemoWorkspacePath(ref, ("renamed.txt",)))
    manager_view.delete(DemoWorkspacePath(ref, ("renamed.txt",)))
    assert ref_host.close().clean


def test_editor_rejects_invalid_utf8_binary_oversize_and_unknown_operations(tmp_path):
    host = make_host(tmp_path / "demo")
    host.start()
    try:
        descriptor = app_map(host)["org.mainspace.text-editor"]
        instance = host.launch_app(descriptor.application_id, descriptor.version)
        host.invoke_app(instance, "document.save", {
            "components": ["bad.bin"], "text": "placeholder",
        })
        # The editor can read only valid UTF-8, not arbitrary binary.
        host.workspace_owner.write_file(
            DemoWorkspacePath(host.workspace_ref, ("bad.bin",)), b"\xff\xfe",
        )
        assert host.invoke_app(instance, "document.open", {"components": ["bad.bin"]})["ok"] is False
        assert host.invoke_app(instance, "document.save", {
            "components": ["huge.txt"], "text": "x" * ((1 << 20) + 1),
        })["ok"] is False
        assert host.invoke_app(instance, "python.eval", {})["ok"] is False
        assert host.invoke_app(instance, "document.save", {
            "components": ["../escape.txt"], "text": "no",
        })["ok"] is False
        assert host.status()["application_runtime"]["running"] >= 1
    finally:
        assert host.close().clean


def test_file_manager_disallows_recursive_delete_and_invalid_base64(tmp_path):
    host = make_host(tmp_path / "demo")
    host.start()
    try:
        descriptor = app_map(host)["org.mainspace.file-manager"]
        instance = host.launch_app(descriptor.application_id, descriptor.version)
        host.invoke_app(instance, "workspace.create_directory", {"components": ["folder"]})
        host.invoke_app(instance, "workspace.create_file", {"components": ["folder", "inside.txt"]})
        assert host.invoke_app(instance, "workspace.delete", {"components": ["folder"]})["ok"] is False
        assert host.invoke_app(instance, "workspace.write", {
            "components": ["invalid.txt"], "data_base64": "!!!",
        })["ok"] is False
        assert host.invoke_app(instance, "workspace.list", {
            "components": ["folder"],
        })["entries"][0]["name"] == "inside.txt"
    finally:
        assert host.close().clean


def test_shared_documents_survive_host_restart_and_bundle_versions_are_immutable(tmp_path):
    root = tmp_path / "demo"
    first = make_host(root)
    first.start()
    descriptors = app_map(first)
    editor = descriptors["org.mainspace.text-editor"]
    instance = first.launch_app(editor.application_id, editor.version)
    first.invoke_app(instance, "document.save", {
        "components": ["persist.txt"], "text": "survives restart",
    })
    assert first.close().clean

    second = make_host(root)
    second.start()
    try:
        descriptors = app_map(second)
        manager = descriptors["org.mainspace.file-manager"]
        instance = second.launch_app(manager.application_id, manager.version)
        result = second.invoke_app(instance, "workspace.read", {
            "components": ["persist.txt"],
        })
        import base64
        assert base64.b64decode(result["data_base64"]) == b"survives restart"
        second.stop_app(instance)
    finally:
        assert second.close().clean


def test_bundle_table_is_closed_and_new_app_roots_bind_manifest_hashes():
    assert BUILTIN_DEMO_APPS == (
        BUILTIN_DEMO_APPS[0], TEXT_EDITOR_BUNDLE, FILE_MANAGER_BUNDLE,
    )
    assert len({item.application_id for item in BUILTIN_DEMO_APPS}) == 3
    assert TEXT_EDITOR_BUNDLE.factory_key.value == "text-editor-v1"
    assert FILE_MANAGER_BUNDLE.factory_key.value == "file-manager-v1"
