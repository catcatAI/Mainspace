"""First-party Graph applications backed by the shared Demo workspace."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from runtime.demo_host import DemoAppGraphBuild
from runtime.demo_workspace import DemoWorkspaceError
from runtime.graph import ApplicationGraph, GraphNode, GraphRuntime, NodeKind, Relation

MAX_TEXT_BYTES = 1 << 20
MAX_PATH_COMPONENTS = 64
MAX_SEARCH_BYTES = 4096


@dataclass(frozen=True, slots=True)
class FileAppGraphBundle:
    graph: ApplicationGraph
    root_node_id: str
    entry_node_id: str
    artifact_digest: str


def _build_graph(cas, app_name: str, interface: str, app_id: str, manifest_digest: str | None = None) -> FileAppGraphBundle:
    graph = ApplicationGraph()
    if manifest_digest is None:
        source = Path(__file__).read_bytes()
        manifest = [{"path": "examples/demo_file_apps.py", "sha256": hashlib.sha256(source).hexdigest()}]
        payload = json.dumps({"format": "mainspace.bundle-manifest/1", "files": manifest},
                             ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
        manifest_digest = cas.put_blob(payload)
    root = graph.add_node(GraphNode.create(
        NodeKind.APPLICATION, app_name, "1.0.0", content_hash=manifest_digest,
        trust="manifest", metadata={"artifact_digest": manifest_digest, "application_id": app_id},
    ))
    entry = graph.add_node(GraphNode.create(
        NodeKind.EXECUTABLE, f"{app_name}.entry", "1.0.0", trust="trusted",
        metadata={"interface": interface},
    ))
    graph.connect(root, entry, Relation.REQUIRES, constraint="1.0.0")
    return FileAppGraphBundle(graph, root.node_id, entry.node_id, manifest_digest)


def _runtime(plan, bundle: FileAppGraphBundle, app_name: str) -> GraphRuntime:
    if plan.root_id != bundle.root_node_id or bundle.entry_node_id not in plan.node_index:
        raise ValueError("Registry plan does not match bundled app graph")
    runtime = GraphRuntime(plan)
    try:
        runtime.bind(bundle.entry_node_id, lambda: {
            "status": "ready", "application": app_name, "version": "1.0.0",
        })
        return runtime
    except BaseException:
        runtime.close()
        raise


@dataclass
class TextEditor:
    context: Any
    plan: Any
    runtime: GraphRuntime
    entry_node_id: str
    def start(self):
        return self.runtime.call(self.runtime.handle(self.entry_node_id))
    def close(self):
        self.runtime.close()


@dataclass
class FileManager:
    context: Any
    plan: Any
    runtime: GraphRuntime
    entry_node_id: str
    def start(self):
        return self.runtime.call(self.runtime.handle(self.entry_node_id))
    def close(self):
        self.runtime.close()


def build_text_editor_graph(cas, manifest_digest=None) -> DemoAppGraphBuild:
    built = _build_graph(cas, "text-editor", "text-editor/entry-v1",
                         "org.mainspace.text-editor", manifest_digest)
    return DemoAppGraphBuild(built.graph, built.root_node_id, built.entry_node_id,
                             built.artifact_digest, built)


def build_file_manager_graph(cas, manifest_digest=None) -> DemoAppGraphBuild:
    built = _build_graph(cas, "file-manager", "file-manager/entry-v1",
                         "org.mainspace.file-manager", manifest_digest)
    return DemoAppGraphBuild(built.graph, built.root_node_id, built.entry_node_id,
                             built.artifact_digest, built)


def create_text_editor(context, catalog, plan, cas, build):
    return TextEditor(context, plan, _runtime(plan, build.factory_data, "text-editor"),
                      build.entry_node_id)


def create_file_manager(context, catalog, plan, cas, build):
    return FileManager(context, plan, _runtime(plan, build.factory_data, "file-manager"),
                       build.entry_node_id)


def _workspace(context):
    if context.workspace is None:
        raise ValueError("app workspace capability view is unavailable")
    return context.workspace


def _path(workspace, payload, field="components"):
    components = payload[field]
    if (not isinstance(components, list) or len(components) > MAX_PATH_COMPONENTS
            or any(not isinstance(item, str) for item in components)):
        raise ValueError("components must be a bounded array of strings")
    return workspace.path(tuple(components))


def _text(value, label="text") -> bytes:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    try:
        encoded = value.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise ValueError(f"{label} must be valid UTF-8") from exc
    if len(encoded) > MAX_TEXT_BYTES:
        raise ValueError(f"{label} exceeds the 1 MiB text limit")
    return encoded


def _text_editor_dispatcher_impl(app: TextEditor, operation: str, payload: dict):
    if not isinstance(payload, dict):
        raise ValueError("Text Editor payload must be an object")
    workspace = _workspace(app.context)
    if operation == "start":
        if payload:
            raise ValueError("start payload must be empty")
        return app.start()
    if operation == "document.new":
        if set(payload) != {"components"}:
            raise ValueError("document.new requires components")
        item = workspace.create_file(_path(workspace, payload))
        return {"name": item.name, "kind": item.kind.value, "size_bytes": item.size_bytes}
    if operation == "document.open":
        if set(payload) != {"components"}:
            raise ValueError("document.open requires components")
        data = workspace.read_file(_path(workspace, payload))
        if len(data) > MAX_TEXT_BYTES:
            raise ValueError("document exceeds the 1 MiB editor limit")
        try:
            text = data.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ValueError("document is not valid UTF-8 text") from exc
        return {"text": text, "size_bytes": len(data)}
    if operation == "document.save":
        if set(payload) != {"components", "text"}:
            raise ValueError("document.save requires components and text")
        item = workspace.write_file(_path(workspace, payload), _text(payload["text"]))
        return {"name": item.name, "size_bytes": item.size_bytes, "modified_at_ns": item.modified_at_ns}
    if operation == "document.count_words":
        if set(payload) != {"text"}:
            raise ValueError("document.count_words requires text")
        text = _text(payload["text"]).decode("utf-8")
        return {"words": len(text.split()), "characters": len(text), "bytes": len(text.encode("utf-8"))}
    if operation == "document.find_text":
        if set(payload) != {"text", "query"}:
            raise ValueError("document.find_text requires text and query")
        text = _text(payload["text"]).decode("utf-8")
        query = _text(payload["query"], "query")
        if len(query) > MAX_SEARCH_BYTES:
            raise ValueError("query exceeds 4096 bytes")
        positions = []
        if query:
            raw, needle, offset = text.encode("utf-8"), query, 0
            while len(positions) < 100:
                found = raw.find(needle, offset)
                if found < 0:
                    break
                positions.append(found)
                offset = found + len(needle)
        return {"matches_utf8_byte_offsets": positions, "count": len(positions)}
    raise ValueError("unsupported Text Editor operation")


def _file_manager_dispatcher_impl(app: FileManager, operation: str, payload: dict):
    if not isinstance(payload, dict):
        raise ValueError("File Manager payload must be an object")
    workspace = _workspace(app.context)
    if operation == "start":
        if payload:
            raise ValueError("start payload must be empty")
        return app.start()
    if operation == "workspace.list":
        if set(payload) != {"components"}:
            raise ValueError("workspace.list requires components")
        entries = workspace.list_directory(_path(workspace, payload))
        return {"entries": [
            {"name": item.name, "kind": item.kind.value, "size_bytes": item.size_bytes,
             "modified_at_ns": item.modified_at_ns} for item in entries
        ]}
    if operation == "workspace.stat":
        if set(payload) != {"components"}:
            raise ValueError("workspace.stat requires components")
        item = workspace.stat(_path(workspace, payload))
        return {"name": item.name, "kind": item.kind.value, "size_bytes": item.size_bytes,
                "modified_at_ns": item.modified_at_ns}
    if operation == "workspace.read":
        if set(payload) != {"components"}:
            raise ValueError("workspace.read requires components")
        data = workspace.read_file(_path(workspace, payload))
        return {"data_base64": base64.b64encode(data).decode("ascii"), "size_bytes": len(data)}
    if operation == "workspace.create_file":
        if set(payload) != {"components"}:
            raise ValueError("workspace.create_file requires components")
        item = workspace.create_file(_path(workspace, payload))
        return {"name": item.name, "kind": item.kind.value}
    if operation == "workspace.create_directory":
        if set(payload) != {"components"}:
            raise ValueError("workspace.create_directory requires components")
        item = workspace.create_directory(_path(workspace, payload))
        return {"name": item.name, "kind": item.kind.value}
    if operation == "workspace.write":
        if set(payload) != {"components", "data_base64"} or not isinstance(payload["data_base64"], str):
            raise ValueError("workspace.write requires components and data_base64")
        try:
            data = base64.b64decode(payload["data_base64"], validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("invalid base64 data") from exc
        if len(data) > MAX_TEXT_BYTES:
            raise ValueError("write exceeds 1 MiB limit")
        item = workspace.write_file(_path(workspace, payload), data)
        return {"name": item.name, "size_bytes": item.size_bytes}
    if operation == "workspace.rename":
        if set(payload) != {"source_components", "target_components"}:
            raise ValueError("workspace.rename requires source_components and target_components")
        item = workspace.rename(_path(workspace, payload, "source_components"),
                                _path(workspace, payload, "target_components"))
        return {"name": item.name, "kind": item.kind.value}
    if operation == "workspace.delete":
        if set(payload) != {"components"}:
            raise ValueError("workspace.delete requires components")
        workspace.delete(_path(workspace, payload))
        return {"deleted": True}
    raise ValueError("unsupported File Manager operation")


def text_editor_dispatcher(app: TextEditor, operation: str, payload: dict):
    try:
        return _text_editor_dispatcher_impl(app, operation, payload)
    except (ValueError, DemoWorkspaceError) as exc:
        # User mistakes and normal workspace conflicts do not kill the app instance.
        return {"ok": False, "error": str(exc)[:256]}


def file_manager_dispatcher(app: FileManager, operation: str, payload: dict):
    try:
        return _file_manager_dispatcher_impl(app, operation, payload)
    except (ValueError, DemoWorkspaceError) as exc:
        return {"ok": False, "error": str(exc)[:256]}
