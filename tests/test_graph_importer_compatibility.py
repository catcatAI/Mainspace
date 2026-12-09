"""Pure import/export and production-importer compatibility gate for W1.13-B1."""
from __future__ import annotations

import ast
import importlib
import pickle
from pathlib import Path
from typing import get_type_hints


EXPORTS = {
    "runtime.graph": [
        "NodeKind", "Relation", "GraphError", "MissingNodeError",
        "DependencyCycleError", "VersionConflictError", "CapabilityError",
        "GraphNode", "GraphEdge", "GraphSnapshot", "ApplicationGraph",
        "DeferredDependency", "ExecutionPlan", "NodeHandle", "GraphRuntime",
        "GraphRootLease", "GraphMetadataProvider", "DEFAULT_MAX_ARTIFACT_BYTES",
    ],
    "runtime.graph_store": ["CASGraphCatalog"],
    "runtime.graph.catalog": ["CASGraphCatalog"],
    "runtime.graph.registry": ["ApplicationRegistry", "ApplicationRegistryError"],
    "runtime.cas": ["CASStore", "CASRootLease", "sha256", "CHUNK_SIZE"],
    "runtime.application_registry": ["ApplicationRegistry", "ApplicationRegistryError"],
    "runtime.graph_supervisor": [
        "InstanceState", "SupervisorError", "InstanceNotFoundError",
        "InstanceUnavailableError", "GraphApplicationSupervisor",
    ],
    "runtime.graph_codec": ["canonical_json"],
    "runtime.storage_contracts": ["BoundedBlobReader"],
}

# Production importers only. Tests are intentionally excluded: their imports
# are listed in the W1.13-B1 audit record and do not constitute boot wiring.
INTERNAL_COMPATIBILITY_IMPORTS = {
    # In-repository private consumers that must be retained by a facade or
    # deliberately migrated in the same reviewed extraction change.
    "runtime.graph": ["RESOLUTION_RELATIONS"],
    "runtime.graph_store": [
        "_canonical_bytes", "_edge_to_dict", "_node_from_dict", "_node_to_dict",
        "_shard_key", "_valid_node_id", "_validate_catalog_root", "_validate_shard",
    ],
    "runtime.application_registry": ["_serialize_snapshot"],
    "runtime.cas": ["MAX_MANIFEST_BYTES", "validate_chunk_manifest_v0"],
    "runtime.cli": ["_restore_state"],
}


PRODUCTION_IMPORTERS = {
    "runtime.graph": {
        "examples/engineering_calculator/app.py",
        "examples/demo_file_apps.py",
        "runtime/assets.py",
        "runtime/graph/catalog.py",
        "runtime/graph/registry.py",
    },
    "runtime.graph_store": set(),
    "runtime.graph.catalog": {
        "runtime/graph_store.py", "runtime/graph/registry.py", "runtime/demo_host.py",
    },
    "runtime.graph.registry": {
        "runtime/application_registry.py", "runtime/demo_host.py",
    },
    "runtime.graph.application_supervisor": {
        "runtime/demo_host.py",
        "runtime/graph_supervisor.py",
        "runtime/app_lifecycle_adapter.py",
        "runtime/spatial_integration_harness.py",
    },
    "runtime.cas": {
        "runtime/demo_host.py",
        "examples/engineering_calculator/app.py",
        "runtime/cli.py",
        "runtime/graph/catalog.py",
        "runtime/graph/registry.py",
    },
    "runtime.application_registry": set(),
    "runtime.graph_supervisor": set(),
    "runtime.graph_codec": {
        "runtime/graph/model.py",
        "runtime/graph/catalog.py",
        "runtime/graph/registry.py",
    },
    "runtime.storage_contracts": {"runtime/graph/runtime.py"},
    "runtime.supervisor": {"runtime/cli.py", "runtime/demo_host.py"},
    "runtime.cli": {"runtime/__main__.py"},
    "runtime.graph.model": {
        "runtime/graph/__init__.py", "runtime/graph/application_graph.py",
        "runtime/graph/plan.py", "runtime/graph/resolver.py", "runtime/graph/runtime.py",
    },
    "runtime.graph.plan": {
        "runtime/graph/__init__.py", "runtime/graph/application_graph.py",
        "runtime/graph/resolver.py", "runtime/graph/runtime.py",
    },
    "runtime.graph.runtime": {"runtime/graph/__init__.py"},
    "runtime.graph.application_graph": {
        "runtime/graph/__init__.py", "runtime/graph/plan.py", "runtime/graph/runtime.py",
    },
    "runtime.graph.resolver": {
        "runtime/graph/__init__.py", "runtime/graph/application_graph.py",
    },
}


def _module_importers(module_name: str) -> set[str]:
    root = Path(__file__).resolve().parents[1]
    production_roots = ("runtime", "applications", "ui", "examples")
    files = [
        path
        for area in production_roots
        for path in (root / area).rglob("*.py")
        if "__pycache__" not in path.parts
    ]
    found: set[str] = set()
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                if any(alias.name == module_name for alias in node.names):
                    found.add(path.relative_to(root).as_posix())
            elif isinstance(node, ast.ImportFrom):
                relative_path = path.relative_to(root)
                package_parts = relative_path.parent.parts
                if node.level == 0:
                    imported_module = node.module or ""
                    imported_modules = [imported_module] if imported_module else []
                else:
                    base_parts = package_parts[: len(package_parts) - node.level + 1]
                    if node.module:
                        imported_modules = [".".join((*base_parts, *node.module.split(".")))]
                    else:
                        imported_modules = [".".join((*base_parts, alias.name)) for alias in node.names]
                if module_name in imported_modules:
                    found.add(relative_path.as_posix())
    return found


def test_graph_boundary_modules_keep_explicit_export_manifests():
    graph = importlib.import_module("runtime.graph")
    model = importlib.import_module("runtime.graph.model")
    plan_module = importlib.import_module("runtime.graph.plan")
    runtime_module = importlib.import_module("runtime.graph.runtime")
    application_graph_module = importlib.import_module("runtime.graph.application_graph")
    resolver_module = importlib.import_module("runtime.graph.resolver")
    catalog_module = importlib.import_module("runtime.graph.catalog")
    legacy_catalog_module = importlib.import_module("runtime.graph_store")
    registry_module = importlib.import_module("runtime.graph.registry")
    legacy_registry_module = importlib.import_module("runtime.application_registry")
    application_supervisor_module = importlib.import_module("runtime.graph.application_supervisor")
    legacy_graph_supervisor_module = importlib.import_module("runtime.graph_supervisor")
    graph_package = Path(graph.__file__).resolve()
    assert graph.__package__ == "runtime.graph"
    assert graph_package.name == "__init__.py"
    assert graph_package.parent.name == "graph"
    assert not (graph_package.parents[1] / "graph.py").exists()
    assert not (graph_package.parent / "_legacy_impl.py").exists()
    assert graph.RESOLUTION_RELATIONS is not None
    assert model.GraphNode is graph.GraphNode
    assert model.GraphEdge is graph.GraphEdge
    assert model.GraphSnapshot is graph.GraphSnapshot
    assert model.GraphMetadataProvider is graph.GraphMetadataProvider
    assert plan_module.ExecutionPlan is graph.ExecutionPlan
    assert runtime_module.GraphRuntime is graph.GraphRuntime
    assert runtime_module.NodeHandle is graph.NodeHandle
    assert application_graph_module.ApplicationGraph is graph.ApplicationGraph
    assert callable(resolver_module.resolve_snapshot)
    assert catalog_module.CASGraphCatalog is legacy_catalog_module.CASGraphCatalog
    assert legacy_catalog_module.CASGraphCatalog.__module__ == "runtime.graph_store"
    assert legacy_catalog_module._canonical_bytes is catalog_module._canonical_bytes
    assert legacy_catalog_module.GraphNode is graph.GraphNode
    assert get_type_hints(legacy_catalog_module.CASGraphCatalog.publish)
    assert registry_module.ApplicationRegistry is legacy_registry_module.ApplicationRegistry
    assert registry_module.ApplicationRegistryError is legacy_registry_module.ApplicationRegistryError
    assert legacy_registry_module.ApplicationRegistry.__module__ == "runtime.application_registry"
    assert legacy_registry_module.ApplicationRegistryError.__module__ == "runtime.application_registry"
    assert legacy_registry_module._serialize_snapshot is registry_module._serialize_snapshot
    assert application_supervisor_module.GraphApplicationSupervisor is legacy_graph_supervisor_module.GraphApplicationSupervisor
    assert application_supervisor_module.InstanceState is legacy_graph_supervisor_module.InstanceState
    assert legacy_graph_supervisor_module.GraphApplicationSupervisor.__module__ == "runtime.graph_supervisor"
    assert graph.ApplicationGraph.__module__ == "runtime.graph"
    assert get_type_hints(graph.ApplicationGraph.resolve)
    assert get_type_hints(graph.GraphRuntime.bind_lazy)
    assert get_type_hints(graph.GraphRuntime.call)

    for module_name, expected in EXPORTS.items():
        module = importlib.import_module(module_name)
        assert module.__all__ == expected
        for symbol in expected:
            assert getattr(module, symbol) is not None


def test_legacy_import_paths_and_os_graph_supervisor_separation_remain_stable():
    graph = importlib.import_module("runtime.graph")
    graph_store = importlib.import_module("runtime.graph_store")
    cas = importlib.import_module("runtime.cas")
    registry = importlib.import_module("runtime.application_registry")
    graph_supervisor = importlib.import_module("runtime.graph_supervisor")
    os_supervisor = importlib.import_module("runtime.supervisor")
    cli = importlib.import_module("runtime.cli")
    module_entry = importlib.import_module("runtime.__main__")

    assert graph.GraphRuntime is not None
    # Preserve the historical qualified class path for introspection/pickling
    # when runtime.graph becomes a package facade.
    assert graph.GraphNode.__module__ == "runtime.graph"
    assert graph.GraphRuntime.__module__ == "runtime.graph"
    assert graph.NodeHandle.__module__ == "runtime.graph"
    assert graph.ExecutionPlan.__module__ == "runtime.graph"
    node = graph.GraphNode.create(graph.NodeKind.APPLICATION, "pickle.golden", "1.0")
    assert pickle.loads(pickle.dumps(node)) == node
    assert graph_store.CASGraphCatalog is not None
    assert cas.CASStore is not None
    assert registry.ApplicationRegistry is not None
    assert graph_supervisor.GraphApplicationSupervisor is not None
    assert cli.Supervisor is os_supervisor.Supervisor
    assert os_supervisor.Supervisor is not graph_supervisor.GraphApplicationSupervisor
    assert module_entry.main is cli.main


def test_graph_boundary_production_importer_inventory_is_explicit():
    for module_name, expected in PRODUCTION_IMPORTERS.items():
        assert _module_importers(module_name) == expected


def test_in_repository_private_import_dependencies_are_explicit():
    for module_name, symbols in INTERNAL_COMPATIBILITY_IMPORTS.items():
        module = importlib.import_module(module_name)
        for symbol in symbols:
            assert getattr(module, symbol) is not None
