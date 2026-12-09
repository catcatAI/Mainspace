"""Static first-party application bundle table for the local Demo.

Only reviewed, pre-imported Python factories are exposed here. This is not a
dynamic package loader and never imports code from CAS.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from examples.engineering_calculator import app as calculator_app
from examples.engineering_calculator import modules as calculator_modules
from runtime.demo_contracts import DemoFactoryKey
from runtime.demo_host import DemoAppBundleDefinition, DemoAppGraphBuild
from examples.engineering_calculator.app import (
    build_calculator_graph, calculator_dispatcher, create_registered_calculator,
)


def _build_engineering_calculator(cas) -> DemoAppGraphBuild:
    source_files = (
        ("examples/engineering_calculator/app.py", Path(calculator_app.__file__).read_bytes()),
        ("examples/engineering_calculator/modules.py", Path(calculator_modules.__file__).read_bytes()),
        ("runtime/demo_bundled_apps.py", Path(__file__).read_bytes()),
    )
    manifest = [
        {"path": name, "sha256": hashlib.sha256(data).hexdigest()}
        for name, data in source_files
    ]
    manifest_bytes = json.dumps(
        {"format": "mainspace.bundle-manifest/1", "files": manifest},
        ensure_ascii=True, sort_keys=True, separators=(",", ":"),
    ).encode("ascii")
    built = build_calculator_graph(cas, artifact_manifest=manifest_bytes)
    return DemoAppGraphBuild(
        graph=built.graph,
        root_node_id=built.root_node_id,
        entry_node_id=built.entry_node_id,
        artifact_digest=built.artifact_digest,
        factory_data=built,
    )


def _engineering_calculator_factory(context, catalog, plan, cas, build):
    return create_registered_calculator(context, catalog, plan, cas, build.factory_data)


ENGINEERING_CALCULATOR_BUNDLE = DemoAppBundleDefinition(
    application_id="org.mainspace.engineering-calculator",
    version="1.0.0",
    factory_key=DemoFactoryKey.ENGINEERING_CALCULATOR_V1,
    entry_interface="engineering-calculator/entry-v1",
    capabilities=(),
    workspace_namespace="user",
    data_schema_version="calculator-state/1",
    title_key="app.engineering-calculator.title",
    icon_key="app.engineering-calculator.icon",
    category="utility",
    graph_builder=_build_engineering_calculator,
    factory=_engineering_calculator_factory,
    dispatcher=calculator_dispatcher,
)

BUILTIN_DEMO_APPS = (ENGINEERING_CALCULATOR_BUNDLE,)


__all__ = ["ENGINEERING_CALCULATOR_BUNDLE", "BUILTIN_DEMO_APPS"]
