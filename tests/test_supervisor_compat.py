"""Protect legacy OS Supervisor entrypoints from Graph Supervisor collisions."""


def test_legacy_supervisor_and_cli_imports_remain_available():
    from runtime.supervisor import Supervisor
    import runtime.cli
    import ui.server

    assert Supervisor.__name__ == "Supervisor"
    assert callable(runtime.cli.main)


def test_graph_application_supervisor_has_separate_module_path():
    from runtime.graph_supervisor import GraphApplicationSupervisor

    assert GraphApplicationSupervisor.__name__ == "GraphApplicationSupervisor"


def test_read_only_supervisor_cannot_unlink_another_instances_lock(tmp_path):
    from runtime.supervisor import Supervisor

    owner = Supervisor(tmp_path)
    observer = Supervisor(tmp_path)
    assert owner._acquire_lock() is True
    lock_path = owner.paths["lock"]
    assert lock_path.exists()

    assert observer._release_lock() is False
    assert lock_path.exists()

    assert owner._release_lock() is True
    assert not lock_path.exists()


def test_supervisor_lock_release_checks_file_identity(tmp_path):
    from runtime.supervisor import Supervisor

    supervisor = Supervisor(tmp_path)
    assert supervisor._acquire_lock() is True
    lock_path = supervisor.paths["lock"]
    lock_path.unlink()
    lock_path.write_text("another-owner", encoding="utf-8")

    assert supervisor._release_lock() is False
    assert lock_path.read_text(encoding="utf-8") == "another-owner"
