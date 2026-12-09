"""Closed static table of all first-party applications in the local Demo."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from runtime.demo_contracts import DemoAppCapability, DemoFactoryKey
from runtime.demo_host import DemoAppBundleDefinition
from runtime.demo_bundled_apps import ENGINEERING_CALCULATOR_BUNDLE
from examples.demo_file_apps import (
    build_text_editor_graph, build_file_manager_graph,
    create_text_editor, create_file_manager,
    text_editor_dispatcher, file_manager_dispatcher,
)


def _build_manifested(cas, app_name, interface, app_id):
    source_files = (
        ("examples/demo_file_apps.py", Path(__file__).parents[1].joinpath("examples", "demo_file_apps.py").read_bytes()),
        ("runtime/demo_bundled_apps_v2.py", Path(__file__).read_bytes()),
    )
    manifest = [{"path": name, "sha256": hashlib.sha256(data).hexdigest()}
                for name, data in source_files]
    payload = json.dumps({"format": "mainspace.bundle-manifest/1", "files": manifest},
                         ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
    digest = cas.put_blob(payload)
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError("CAS returned an unexpected bundle manifest digest")
    if app_name == "text-editor":
        return build_text_editor_graph(cas, digest)
    return build_file_manager_graph(cas, digest)


_TEXT_CAPS = tuple(sorted((
    DemoAppCapability.WORKSPACE_CREATE, DemoAppCapability.WORKSPACE_LIST,
    DemoAppCapability.WORKSPACE_READ, DemoAppCapability.WORKSPACE_WRITE,
), key=lambda item: item.value))
_FILE_CAPS = tuple(sorted((
    DemoAppCapability.WORKSPACE_CREATE, DemoAppCapability.WORKSPACE_DELETE,
    DemoAppCapability.WORKSPACE_LIST, DemoAppCapability.WORKSPACE_READ,
    DemoAppCapability.WORKSPACE_RENAME, DemoAppCapability.WORKSPACE_WRITE,
), key=lambda item: item.value))

TEXT_EDITOR_BUNDLE = DemoAppBundleDefinition(
    application_id="org.mainspace.text-editor", version="1.0.0",
    factory_key=DemoFactoryKey.TEXT_EDITOR_V1, entry_interface="text-editor/entry-v1",
    capabilities=_TEXT_CAPS, workspace_namespace="user",
    data_schema_version="text-document/1", title_key="app.text-editor.title",
    icon_key="app.text-editor.icon", category="productivity",
    graph_builder=lambda cas: _build_manifested(cas, "text-editor", "text-editor/entry-v1", "org.mainspace.text-editor"),
    factory=create_text_editor, dispatcher=text_editor_dispatcher,
)
FILE_MANAGER_BUNDLE = DemoAppBundleDefinition(
    application_id="org.mainspace.file-manager", version="1.0.0",
    factory_key=DemoFactoryKey.FILE_MANAGER_V1, entry_interface="file-manager/entry-v1",
    capabilities=_FILE_CAPS, workspace_namespace="user",
    data_schema_version="workspace-entry/1", title_key="app.file-manager.title",
    icon_key="app.file-manager.icon", category="utility",
    graph_builder=lambda cas: _build_manifested(cas, "file-manager", "file-manager/entry-v1", "org.mainspace.file-manager"),
    factory=create_file_manager, dispatcher=file_manager_dispatcher,
)

BUILTIN_DEMO_APPS = (ENGINEERING_CALCULATOR_BUNDLE, TEXT_EDITOR_BUNDLE, FILE_MANAGER_BUNDLE)
__all__ = ["BUILTIN_DEMO_APPS", "TEXT_EDITOR_BUNDLE", "FILE_MANAGER_BUNDLE"]
