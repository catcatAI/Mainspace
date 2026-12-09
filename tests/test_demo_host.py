import threading

import pytest

from runtime.demo_contracts import (
    DEMO_WORKSPACE_REF_SCHEMA, DemoAppCapability, DemoFactoryKey,
    DemoWorkspacePath, DemoWorkspaceRef,
)
from runtime.demo_host import (
    DemoAppBundleDefinition, DemoAppGraphBuild, DemoAppWorkspaceView,
    DemoHostError, DemoHostNotReadyError, DemoHostStartupError, DemoHostState,
    MainspaceDemoHost,
)
from runtime.demo_workspace import DemoWorkspace
from runtime.graph.registry import ApplicationRegistryError


class FakeRuntime:
    def __init__(self, root, events, *, start_result=None, state="READY", stop_result=None):
        self.root = root
        self.events = events
        self.state = type("State", (), {"value": state})()
        self.start_result = start_result or {"ok": True, "state": state}
        self.stop_result = stop_result or {"ok": True, "clean": True}
    def start(self, mode="software"):
        self.events.append(("runtime.start", mode))
        return self.start_result
    def stop(self, mode="drain", reason=""):
        self.events.append(("runtime.stop", mode, reason))
        return self.stop_result


class FakeGraphSupervisor:
    def __init__(self, events, *, fail=False, **kwargs):
        self.events = events
        self.fail = fail
        self.kwargs = kwargs
        self.launches = []
    def close_all(self):
        self.events.append(("graph.close_all",))
        if self.fail:
            raise RuntimeError("close failure")
    def snapshot(self):
        return {"instance_count": len(self.launches), "execution_mode": "in-process"}


class FakeCAS:
    def __init__(self, root, events):
        self.root = root
        self.events = events
        self.events.append(("cas.create", root))


class FakeRegistry:
    def __init__(self, store, pointer, events):
        self.store = store
        self.pointer = pointer
        self.events = events
        self.events.append(("registry.create", pointer))
    def get(self, app_id, version=None):
        raise ApplicationRegistryError("not registered")
    def list(self):
        return {"revision": 4}


class FakeWorkspace:
    def __init__(self, root, ref, events, *, fail=False):
        self.root = root
        self.ref = ref
        self.events = events
        self.events.append(("workspace.create", root))
        if fail:
            raise RuntimeError("workspace init failure")
    def close(self):
        self.events.append(("workspace.close",))


def dependencies(events, *, runtime_state="READY", runtime_result=None,
                 workspace_fail=False, graph_fail=False):
    return dict(
        runtime_factory=lambda root: FakeRuntime(
            root, events, state=runtime_state,
            start_result=runtime_result or {"ok": True, "state": runtime_state},
        ),
        graph_supervisor_factory=lambda **kw: FakeGraphSupervisor(
            events, fail=graph_fail, **kw
        ),
        cas_store_factory=lambda root: FakeCAS(root, events),
        registry_factory=lambda store, pointer: FakeRegistry(store, pointer, events),
        workspace_factory=lambda root, ref: FakeWorkspace(
            root, ref, events, fail=workspace_fail
        ),
    )


def test_host_start_is_process_lifetime_and_idempotent(tmp_path):
    events = []
    host = MainspaceDemoHost(tmp_path / "demo", **dependencies(events))
    first = host.start()
    second = host.start()
    assert host.state is DemoHostState.READY
    assert first["runtime_state"] == second["runtime_state"] == "READY"
    assert [event[0] for event in events].count("runtime.start") == 1
    assert host.status()["workspace_namespace"] == "user"


def test_host_creates_private_root_and_separate_owner_paths(tmp_path):
    events = []
    root = tmp_path / "demo"
    host = MainspaceDemoHost(root, **dependencies(events))
    host.start()
    assert root.stat().st_mode & 0o077 == 0
    assert host.paths.runtime_root != host.paths.workspace_root
    assert host.paths.application_store_root != host.paths.runtime_root
    assert host.paths.registry_pointer.parent == host.paths.application_store_root
    host.close()


def test_host_rejects_symlink_root_component(tmp_path):
    actual = tmp_path / "actual"
    actual.mkdir()
    link = tmp_path / "linked"
    link.symlink_to(actual, target_is_directory=True)
    events = []
    host = MainspaceDemoHost(link / "demo", **dependencies(events))
    with pytest.raises(DemoHostStartupError):
        host.start()
    assert not events


def test_start_failure_unwinds_only_owners_already_created(tmp_path):
    events = []
    host = MainspaceDemoHost(
        tmp_path / "demo",
        **dependencies(events, workspace_fail=True),
    )
    with pytest.raises(DemoHostStartupError):
        host.start()
    names = [event[0] for event in events]
    assert names.index("runtime.start") < names.index("cas.create")
    assert names.index("registry.create") < names.index("workspace.create")
    assert names.index("runtime.stop") > names.index("workspace.create")
    assert "graph.close_all" not in names
    assert host.state is DemoHostState.FAILED


def test_degraded_runtime_is_rejected_and_drained(tmp_path):
    events = []
    host = MainspaceDemoHost(
        tmp_path / "demo",
        **dependencies(events, runtime_state="DEGRADED"),
    )
    with pytest.raises(DemoHostStartupError):
        host.start()
    assert ("runtime.stop", "drain", "demo-host-cleanup") in events


def test_runtime_start_rejection_does_not_construct_downstream_owners(tmp_path):
    events = []
    host = MainspaceDemoHost(
        tmp_path / "demo",
        **dependencies(events, runtime_state="OFFLINE",
                       runtime_result={"ok": False, "state": "OFFLINE"}),
    )
    with pytest.raises(DemoHostStartupError):
        host.start()
    assert [event[0] for event in events] == ["runtime.start"]


def test_close_order_is_graph_then_workspace_then_runtime(tmp_path):
    events = []
    host = MainspaceDemoHost(tmp_path / "demo", **dependencies(events))
    host.start()
    result = host.close()
    names = [event[0] for event in events]
    assert names.index("graph.close_all") < names.index("workspace.close")
    assert names.index("workspace.close") < names.index("runtime.stop")
    assert result.clean and result.final_state is DemoHostState.STOPPED
    assert host.close().clean


def test_close_failure_is_sticky_and_never_becomes_false_clean_on_retry(tmp_path):
    events = []
    host = MainspaceDemoHost(
        tmp_path / "demo",
        **dependencies(events, graph_fail=True),
    )
    host.start()
    result = host.close()
    names = [event[0] for event in events]
    assert names.index("graph.close_all") < names.index("workspace.close")
    assert names.index("workspace.close") < names.index("runtime.stop")
    assert not result.clean
    assert result.final_state is DemoHostState.FAILED
    assert any("close_all" in item for item in result.errors)
    second = host.close()
    assert not second.clean
    assert second.final_state is DemoHostState.FAILED
    assert any("close_all" in item for item in second.errors)


def test_host_commands_are_affine_to_the_single_owner_thread(tmp_path):
    events = []
    host = MainspaceDemoHost(tmp_path / "demo", **dependencies(events))
    host.start()
    failures = []
    thread = threading.Thread(target=lambda: _capture_failure(host.status, failures))
    thread.start()
    thread.join(1)
    assert len(failures) == 1
    assert isinstance(failures[0], DemoHostError)
    host.close()


def _capture_failure(callback, failures):
    try:
        callback()
    except Exception as exc:
        failures.append(exc)


def test_unknown_app_version_fails_closed(tmp_path):
    events = []
    host = MainspaceDemoHost(tmp_path / "demo", **dependencies(events))
    host.start()
    with pytest.raises(DemoHostError):
        host.launch_app("org.mainspace.not-registered")
    host.close()


def test_operations_before_ready_are_rejected(tmp_path):
    host = MainspaceDemoHost(tmp_path / "demo")
    with pytest.raises(DemoHostNotReadyError):
        host.list_applications()
    result = host.close()
    assert result.clean and result.final_state is DemoHostState.STOPPED


def test_app_instance_limit_is_demo_bounded():
    with pytest.raises(ValueError):
        MainspaceDemoHost("/tmp/demo", max_active_apps=4)


def test_bundle_definition_requires_static_factory_key_and_callable_contracts():
    bundle = DemoAppBundleDefinition(
        application_id="org.mainspace.sample",
        version="1.0.0",
        factory_key=DemoFactoryKey.ENGINEERING_CALCULATOR_V1,
        entry_interface="mainspace.app-interface/1",
        capabilities=(),
        workspace_namespace="user",
        data_schema_version="sample-data/1",
        title_key="app.sample.title",
        icon_key="app.sample.icon",
        category="utility",
        graph_builder=lambda store: None,
        factory=lambda context, catalog, plan, store, build: object(),
        dispatcher=lambda app, operation, payload: None,
    )
    assert bundle.factory_key is DemoFactoryKey.ENGINEERING_CALCULATOR_V1
    with pytest.raises(ValueError):
        DemoAppBundleDefinition(
            application_id="org.mainspace.sample", version="1",
            factory_key="dynamic:import", entry_interface="iface",
            capabilities=(), workspace_namespace="user",
            data_schema_version="v1", title_key="title", icon_key="icon",
            category="utility", graph_builder=lambda store: None,
            factory=lambda *args: None, dispatcher=lambda *args: None,
        )


def test_graph_build_rejects_invalid_artifact_digest():
    with pytest.raises(ValueError):
        DemoAppGraphBuild(object(), "root", "entry", "not-a-digest", None)


def test_workspace_view_enforces_each_capability_and_exact_workspace(tmp_path):
    ref = DemoWorkspaceRef(DEMO_WORKSPACE_REF_SCHEMA, "demo-host", "user", 1)
    owner = DemoWorkspace(tmp_path / "workspace", ref)
    view = DemoAppWorkspaceView(
        owner, ref, (
            DemoAppCapability.WORKSPACE_CREATE,
            DemoAppCapability.WORKSPACE_LIST,
            DemoAppCapability.WORKSPACE_READ,
            DemoAppCapability.WORKSPACE_WRITE,
        )
    )
    note = DemoWorkspacePath(ref, ("note.txt",))
    view.create_file(note)
    view.write_file(note, b"hello")
    assert view.read_file(note) == b"hello"
    assert view.list_directory(DemoWorkspacePath(ref, ()))[0].name == "note.txt"
    with pytest.raises(DemoHostError):
        view.delete(note)
    other_ref = DemoWorkspaceRef(DEMO_WORKSPACE_REF_SCHEMA, "demo-host", "other", 1)
    with pytest.raises(DemoHostError):
        view.read_file(DemoWorkspacePath(other_ref, ("note.txt",)))
    owner.close()


def test_workspace_view_rename_and_delete_require_separate_capabilities(tmp_path):
    ref = DemoWorkspaceRef(DEMO_WORKSPACE_REF_SCHEMA, "demo-host", "user", 1)
    owner = DemoWorkspace(tmp_path / "workspace", ref)
    note = DemoWorkspacePath(ref, ("note.txt",))
    owner.create_file(note)
    view = DemoAppWorkspaceView(owner, ref, (DemoAppCapability.WORKSPACE_RENAME,))
    with pytest.raises(DemoHostError):
        view.delete(note)
    with pytest.raises(DemoHostError):
        view.write_file(note, b"not allowed")
    owner.close()


def test_profile_identity_derives_private_workspace_and_graph_owner(tmp_path):
    events = []
    root = tmp_path / "demo"
    host = MainspaceDemoHost(
        root,
        profile_id="profile_test_123",
        profile_generation=7,
        **dependencies(events),
    )
    host.start()
    assert host.workspace_ref.owner_id == "mainspace-profile_test_123"
    assert host.workspace_ref.namespace_id == "user"
    assert host.workspace_ref.generation == 7
    assert host.paths.workspace_root == (
        root / "profiles" / "profile_test_123" / "7" / "workspace"
    )
    assert host.graph_application_supervisor.kwargs["owner_id"] == "mainspace-profile_test_123"
    assert host.graph_application_supervisor.kwargs["owner_generation"] == 7
    host.close()


def test_profile_identity_requires_owner_issued_shape_and_generation(tmp_path):
    events = []
    with pytest.raises(ValueError):
        MainspaceDemoHost(
            tmp_path / "bad", profile_id="../escape", profile_generation=1,
            **dependencies(events),
        )
    with pytest.raises(ValueError):
        MainspaceDemoHost(
            tmp_path / "bad", profile_id="profile_test", profile_generation=0,
            **dependencies(events),
        )
    with pytest.raises(ValueError):
        MainspaceDemoHost(
            tmp_path / "bad", profile_id="profile_../escape", profile_generation=1,
            **dependencies(events),
        )


def test_distinct_profiles_never_share_workspace_or_graph_owner(tmp_path):
    events_a, events_b = [], []
    root = tmp_path / "demo"
    first = MainspaceDemoHost(
        root, profile_id="profile_alpha", profile_generation=1,
        **dependencies(events_a),
    )
    second = MainspaceDemoHost(
        root, profile_id="profile_beta", profile_generation=1,
        **dependencies(events_b),
    )
    first.start()
    second.start()
    assert first.paths.workspace_root != second.paths.workspace_root
    assert first.workspace_ref.owner_id != second.workspace_ref.owner_id
    assert first.graph_application_supervisor.kwargs["owner_id"] != (
        second.graph_application_supervisor.kwargs["owner_id"]
    )
    assert first.paths.workspace_root.is_relative_to(root)
    assert second.paths.workspace_root.is_relative_to(root)
    second.close()
    first.close()
