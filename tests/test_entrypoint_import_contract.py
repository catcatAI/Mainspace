"""Pure import-surface checks for the legacy runtime entrypoints."""

import tomllib
from pathlib import Path


def test_python_module_and_console_script_keep_the_legacy_cli_target():
    import runtime.__main__ as module_entry
    import runtime.cli as cli

    assert module_entry.main is cli.main
    project = tomllib.loads(
        (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(
            encoding="utf-8"
        )
    )
    assert project["project"]["scripts"]["ms-runtime"] == "runtime.cli:main"


def test_os_and_graph_supervisors_keep_distinct_public_import_paths():
    from runtime.supervisor import Supervisor
    from runtime.graph_supervisor import GraphApplicationSupervisor

    import runtime.supervisor as os_supervisor_module
    import runtime.graph_supervisor as graph_supervisor_module

    assert os_supervisor_module.Supervisor is Supervisor
    assert graph_supervisor_module.GraphApplicationSupervisor is GraphApplicationSupervisor
    assert Supervisor is not GraphApplicationSupervisor
