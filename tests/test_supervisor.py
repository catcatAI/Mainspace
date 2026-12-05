from dataclasses import dataclass

import pytest

from runtime.graph import ApplicationGraph, GraphNode, GraphRuntime, NodeKind, Relation
from runtime.graph_supervisor import (
    GraphApplicationSupervisor, InstanceUnavailableError, SupervisorError,
)


def _shared_plan_pair():
    graph = ApplicationGraph()
    app_a = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "app-a", "1"))
    app_b = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "app-b", "1"))
    library = graph.add_node(GraphNode.create(NodeKind.LIBRARY, "shared.math", "1"))
    graph.connect(app_a, library, Relation.REQUIRES)
    graph.connect(app_b, library, Relation.REQUIRES)
    return graph.resolve(app_a.node_id), graph.resolve(app_b.node_id), library


@dataclass
class _App:
    plan: object
    runtime: GraphRuntime
    closed: bool = False

    def close(self):
        if not self.closed:
            self.closed = True
            self.runtime.close()


def _factory(plan, multiplier):
    def create():
        app = _App(plan, GraphRuntime(plan))
        node_id = next(
            node_id for node_id, node in plan.node_index.items()
            if node.kind == NodeKind.LIBRARY
        )
        app.runtime.bind(node_id, lambda value: value * multiplier)
        app.operation_node = node_id
        return app
    return create


def _dispatch(app, operation, *args, **kwargs):
    if operation != "calculate":
        raise ValueError(f"unknown operation: {operation}")
    return app.runtime.call(app.runtime.handle(app.operation_node), *args, **kwargs)


def test_supervisor_runs_independent_instances_over_shared_immutable_library():
    plan_a, plan_b, library = _shared_plan_pair()
    supervisor = GraphApplicationSupervisor(max_instances=2)
    a = supervisor.start("app-a", _factory(plan_a, 2), _dispatch)
    b = supervisor.start("app-b", _factory(plan_b, 3), _dispatch)

    assert supervisor.invoke(a, "calculate", 7) == 14
    assert supervisor.invoke(b, "calculate", 7) == 21
    snapshot = supervisor.snapshot()
    assert snapshot["running"] == 2
    records = {item["instance_id"]: item for item in snapshot["instances"]}
    assert records[a]["plan_hash"] == plan_a.plan_hash
    assert records[b]["plan_hash"] == plan_b.plan_hash
    assert records[a]["loaded_node_count"] == 1
    assert records[b]["loaded_node_count"] == 1
    assert plan_a.node(library.node_id) == plan_b.node(library.node_id)

    supervisor.stop(a)
    assert supervisor.invoke(b, "calculate", 8) == 24
    assert supervisor.snapshot()["running"] == 1
    supervisor.close_all()
    assert supervisor.snapshot()["closed"] is True
    assert supervisor.snapshot()["running"] == 0


def test_failure_isolated_to_one_instance_and_releases_its_runtime():
    plan_a, plan_b, _ = _shared_plan_pair()
    supervisor = GraphApplicationSupervisor()
    a = supervisor.start("bad-app", _factory(plan_a, 2), _dispatch)
    b = supervisor.start("healthy-app", _factory(plan_b, 3), _dispatch)

    with pytest.raises(ValueError, match="unknown operation"):
        supervisor.invoke(a, "explode")
    with pytest.raises(InstanceUnavailableError, match="failed"):
        supervisor.invoke(a, "calculate", 1)
    assert supervisor.invoke(b, "calculate", 9) == 27

    states = {item["instance_id"]: item for item in supervisor.snapshot()["instances"]}
    assert states[a]["state"] == "failed"
    assert "unknown operation" in states[a]["error"]
    assert states[b]["state"] == "running"
    assert supervisor.snapshot()["failed"] == 1
    supervisor.close_all()


def test_stop_is_idempotent_and_releases_application_once():
    plan_a, _, _ = _shared_plan_pair()
    supervisor = GraphApplicationSupervisor()
    instance_id = supervisor.start("app", _factory(plan_a, 2), _dispatch)
    app = supervisor._instances[instance_id].application

    supervisor.stop(instance_id)
    supervisor.stop(instance_id)
    assert app.closed
    assert supervisor.snapshot()["instances"][0]["state"] == "stopped"
    with pytest.raises(InstanceUnavailableError):
        supervisor.invoke(instance_id, "calculate", 2)


def test_instance_limit_and_supervisor_closed_state():
    plan_a, plan_b, _ = _shared_plan_pair()
    supervisor = GraphApplicationSupervisor(max_instances=1)
    supervisor.start("first", _factory(plan_a, 2), _dispatch)
    with pytest.raises(SupervisorError, match="maximum"):
        supervisor.start("second", _factory(plan_b, 3), _dispatch)
    supervisor.close_all()
    with pytest.raises(SupervisorError, match="closed"):
        supervisor.start("third", _factory(plan_b, 3), _dispatch)


def test_factory_failure_is_recorded_without_corrupting_other_instances():
    plan_a, plan_b, _ = _shared_plan_pair()
    supervisor = GraphApplicationSupervisor()
    healthy = supervisor.start("healthy", _factory(plan_a, 2), _dispatch)

    def broken_factory():
        raise RuntimeError("factory failed")

    with pytest.raises(RuntimeError, match="factory failed"):
        supervisor.start("broken", broken_factory, _dispatch)
    assert supervisor.invoke(healthy, "calculate", 5) == 10
    snapshot = supervisor.snapshot()
    assert snapshot["running"] == 1
    assert snapshot["failed"] == 1
    supervisor.close_all()


def test_supervisor_manages_real_calculators_with_shared_node_identity():
    from examples.engineering_calculator.app import build_calculator

    supervisor = GraphApplicationSupervisor(max_instances=2)
    dispatch = lambda app, operation, *args: app.calculate(operation, *args)
    first = supervisor.start("engineering-calculator", build_calculator, dispatch)
    second = supervisor.start("engineering-calculator", build_calculator, dispatch)
    first_app = supervisor._instances[first].application
    second_app = supervisor._instances[second].application

    assert first_app.runtime is not second_app.runtime
    assert first_app.plan.plan_hash == second_app.plan.plan_hash
    assert first_app.nodes["mechanics.force"].node_id == second_app.nodes["mechanics.force"].node_id
    assert supervisor.invoke(first, "mechanics.force", 2, 9.81) == pytest.approx(19.62)
    assert supervisor.invoke(second, "mechanics.force", 3, 9.81) == pytest.approx(29.43)
    assert supervisor.snapshot()["running"] == 2

    supervisor.stop(first)
    assert supervisor.invoke(second, "mechanics.force", 4, 9.81) == pytest.approx(39.24)
    supervisor.close_all()


def test_stop_waits_for_inflight_application_invocation():
    import threading
    import time

    plan_a, _, _ = _shared_plan_pair()
    entered = threading.Event()
    release = threading.Event()
    supervisor = GraphApplicationSupervisor()
    instance_id = supervisor.start("blocking-app", _factory(plan_a, 2), _dispatch)
    app = supervisor._instances[instance_id].application

    def blocking_dispatch(application, operation, *args, **kwargs):
        entered.set()
        assert release.wait(timeout=2)
        return _dispatch(application, operation, *args, **kwargs)

    supervisor._instances[instance_id].dispatcher = blocking_dispatch
    caller = threading.Thread(
        target=lambda: supervisor.invoke(instance_id, "calculate", 5), daemon=True
    )
    caller.start()
    assert entered.wait(timeout=1)

    stopper = threading.Thread(target=lambda: supervisor.stop(instance_id), daemon=True)
    stopper.start()
    deadline = time.monotonic() + 1
    while time.monotonic() < deadline:
        if supervisor.snapshot()["instances"][0]["state"] == "stopping":
            break
        time.sleep(0.005)
    assert supervisor.snapshot()["instances"][0]["state"] == "stopping"
    assert not app.closed

    release.set()
    caller.join(timeout=1)
    stopper.join(timeout=1)
    assert not caller.is_alive()
    assert not stopper.is_alive()
    assert app.closed
    assert supervisor.snapshot()["instances"][0]["state"] == "stopped"


def test_close_all_waits_for_starting_factory_and_prevents_late_running_instance():
    import threading
    import time

    plan_a, _, _ = _shared_plan_pair()
    entered = threading.Event()
    release = threading.Event()
    supervisor = GraphApplicationSupervisor()
    created = []

    def slow_factory():
        entered.set()
        assert release.wait(timeout=2)
        app = _App(plan_a, GraphRuntime(plan_a))
        created.append(app)
        return app

    start_errors = []
    def start_slow():
        try:
            supervisor.start("slow", slow_factory, _dispatch)
        except SupervisorError as exc:
            start_errors.append(exc)

    starter = threading.Thread(target=start_slow, daemon=True)
    starter.start()
    assert entered.wait(timeout=1)

    closed = threading.Event()
    closer = threading.Thread(
        target=lambda: (supervisor.close_all(), closed.set()), daemon=True
    )
    closer.start()
    time.sleep(0.03)
    assert not closed.is_set()

    release.set()
    starter.join(timeout=1)
    closer.join(timeout=1)
    assert not starter.is_alive()
    assert not closer.is_alive()
    assert closed.is_set()
    assert created[0].closed
    assert len(start_errors) == 1
    assert "closed while application was starting" in str(start_errors[0])
    assert supervisor.snapshot()["running"] == 0
    assert supervisor.snapshot()["instances"][0]["state"] == "stopped"
