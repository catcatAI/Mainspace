import pytest

from runtime.frame_scheduler import FrameWork, WorkClass
from runtime.presentation import Rect
from runtime.presentation_supervisor import FrameSubmission
from runtime.resource_budget import (
    ResourceCapacity, ResourceDemand, ResourceDimension as D, ResourceOwner as O,
)
from runtime.resource_decision import (
    DecisionPipelineError, DomainMetric, MetricsSnapshot,
    ResourceDecisionPipeline, SyntheticMetricsProvider, TraceEventKind,
    replay, replay_report,
)
from runtime.resource_priority import PressureMetrics, PressureState
from runtime.scene import DrawCommand, SceneFrame


def snapshot(sequence=1, timestamp=1.0, *, metrics=None, capacities=(), demands=(), domains=()):
    return MetricsSnapshot(
        sequence, timestamp, metrics or PressureMetrics(),
        tuple(capacities), tuple(demands), tuple(domains),
    )


def frame(generation):
    return SceneFrame(
        "desktop", generation,
        (DrawCommand("root", Rect(0, 0, 80, 60), 0, 1.0, None),),
    )


def test_pipeline_uses_one_snapshot_for_policy_allocation_and_presentation():
    cap = ResourceCapacity(D.STORAGE_BANDWIDTH, "disk0", 100)
    demands = (
        ResourceDemand(O.OS_CRITICAL, "journal", D.STORAGE_BANDWIDTH, "disk0", 20, 40),
        ResourceDemand(O.APP_BACKGROUND, "indexer", D.STORAGE_BANDWIDTH, "disk0", 0, 100),
    )
    pipeline = ResourceDecisionPipeline()
    result = pipeline.process(
        snapshot(4, 12.0, capacities=(cap,), demands=demands,
                 domains=(DomainMetric("storage_bandwidth", "disk0", .4),)),
        frame_submissions=(FrameSubmission("editor", frame(1), 12.0),),
        frame_work=(FrameWork("os-tick", "kernel", WorkClass.OS_CRITICAL, 12, 20, 1),),
        scheduler_budget=2,
    )
    assert result.failed is False
    assert result.snapshot_sequence == 4
    assert result.resource_plan.allocation_for("journal", D.STORAGE_BANDWIDTH, "disk0").allocated >= 20
    assert result.presentation.applications["editor"].last_known_good.generation == 1
    assert result.dispatch.executed == ("os-tick",)
    assert {event.snapshot_sequence for event in pipeline.trace.events} == {4}


def test_infeasible_resource_reservations_fail_closed_and_suppress_dispatch():
    pipeline = ResourceDecisionPipeline()
    result = pipeline.process(snapshot(
        capacities=(ResourceCapacity(D.STORAGE_BANDWIDTH, "disk0", 10),),
        demands=(
            ResourceDemand(O.OS_CRITICAL, "os", D.STORAGE_BANDWIDTH, "disk0", 8, 8),
            ResourceDemand(O.PRESENTATION_CONTROL, "ui", D.STORAGE_BANDWIDTH, "disk0", 8, 8),
        ),
    ), frame_work=(
        FrameWork("kernel", "kernel", WorkClass.OS_CRITICAL, 0, 10, 1),
    ), scheduler_budget=10)
    assert result.failed is True
    assert result.resource_plan is None
    assert result.dispatch is None
    assert pipeline.scheduler.queue_depth == 0
    assert pipeline.trace.events[-1].kind is TraceEventKind.FAILURE
    assert pipeline.trace.events[-1].fields["dispatch_suppressed"] is True


def test_os_critical_policy_preserves_existing_last_known_good_frame():
    pipeline = ResourceDecisionPipeline()
    first = pipeline.process(
        snapshot(1, 1.0),
        frame_submissions=(FrameSubmission("editor", frame(1), 1.0),),
    )
    assert first.presentation.applications["editor"].last_known_good.generation == 1
    critical = pipeline.process(snapshot(
        2, 2.0, metrics=PressureMetrics(storage_queue=.99)))
    assert critical.policy.state is PressureState.OS_CRITICAL
    assert critical.presentation.shell.presentation_mode.value == "static"
    assert critical.presentation.applications["editor"].last_known_good.generation == 1


def test_replay_produces_identical_policy_and_trace_payloads():
    provider = SyntheticMetricsProvider((
        snapshot(10, 1.0),
        snapshot(11, 2.0, metrics=PressureMetrics(memory_bandwidth=.8)),
    ))
    first = replay(provider)
    second = replay(provider)
    assert [(r.policy.state, r.failed) for r in first] == [
        (r.policy.state, r.failed) for r in second]
    assert len(first) == len(second) == 2


def test_trace_is_bounded_and_counts_oldest_event_drops():
    pipeline = ResourceDecisionPipeline(max_trace_events=4)
    pipeline.process(snapshot(1, 1.0))
    assert len(pipeline.trace.events) == 4
    assert pipeline.trace.dropped_events == 0
    pipeline.process(snapshot(2, 2.0))
    assert len(pipeline.trace.events) == 4
    assert pipeline.trace.dropped_events == 4
    assert all(event.snapshot_sequence == 2 for event in pipeline.trace.events)


def test_snapshot_sequence_and_timestamp_must_be_monotonic():
    pipeline = ResourceDecisionPipeline()
    pipeline.process(snapshot(2, 2.0))
    with pytest.raises(DecisionPipelineError, match="sequence"):
        pipeline.process(snapshot(2, 3.0))
    with pytest.raises(DecisionPipelineError, match="timestamp"):
        pipeline.process(snapshot(3, 1.0))


def test_provider_rejects_non_monotonic_or_oversized_replay():
    with pytest.raises(DecisionPipelineError, match="monotonic"):
        SyntheticMetricsProvider((snapshot(2, 2), snapshot(1, 3)))
    with pytest.raises(DecisionPipelineError, match="limit"):
        SyntheticMetricsProvider((snapshot(1), snapshot(2)), max_snapshots=1)


def test_domain_metrics_are_validated_and_unique():
    with pytest.raises(DecisionPipelineError, match="duplicate"):
        snapshot(domains=(
            DomainMetric("storage", "disk0", .2),
            DomainMetric("storage", "disk0", .3),
        ))
    with pytest.raises(DecisionPipelineError, match="between"):
        DomainMetric("storage", "disk0", 1.1)


def test_trace_records_every_resource_allocation_and_throttle_reason():
    pipeline = ResourceDecisionPipeline()
    result = pipeline.process(snapshot(
        capacities=(ResourceCapacity(D.STORAGE_BANDWIDTH, "disk0", 50),),
        demands=(
            ResourceDemand(O.OS_CRITICAL, "os", D.STORAGE_BANDWIDTH, "disk0", 30, 30),
            ResourceDemand(O.APP_BACKGROUND, "backup", D.STORAGE_BANDWIDTH, "disk0", 0, 50),
        ),
    ))
    allocations = [event for event in pipeline.trace.events
                   if event.kind is TraceEventKind.ALLOCATION]
    assert len(allocations) == 2
    backup = next(event for event in allocations
                  if event.fields["consumer_id"] == "backup")
    assert backup.fields["allocated"] == 20
    assert backup.fields["throttled"] is True


def test_replay_report_exposes_stable_versioned_decision_stream():
    provider = SyntheticMetricsProvider((snapshot(1, 1.0), snapshot(2, 2.0)))
    first = replay_report(provider)
    second = replay_report(provider)
    assert first.events == second.events
    assert first.dropped_events == second.dropped_events == 0
    assert all(event.schema_version == 1 for event in first.events)
    assert [event.event_sequence for event in first.events] == list(range(len(first.events)))


def test_cpu_time_allocation_caps_synthetic_frame_dispatch_budget():
    pipeline = ResourceDecisionPipeline()
    result = pipeline.process(
        snapshot(
            capacities=(ResourceCapacity(D.CPU_TIME, "cpu-pool0", 10),),
            demands=(
                ResourceDemand(O.OS_CRITICAL, "kernel", D.CPU_TIME, "cpu-pool0", 2, 2),
                ResourceDemand(O.PRESENTATION_CONTROL, "compositor", D.CPU_TIME, "cpu-pool0", 3, 3),
                ResourceDemand(O.APP_INTERACTIVE, "editor", D.CPU_TIME, "cpu-pool0", 0, 5),
            ),
        ),
        frame_work=(
            FrameWork("kernel", "kernel", WorkClass.OS_CRITICAL, 0, 10, 2),
            FrameWork("display", "desktop", WorkClass.PRESENTATION_CONTROL, 0, 10, 3),
            FrameWork("app", "editor", WorkClass.APP_INTERACTIVE, 0, 10, 6),
        ),
        scheduler_budget=100,
    )
    assert result.dispatch.executed == ("kernel", "display")
    assert result.dispatch.deferred == ("app",)
    event = next(e for e in pipeline.trace.events if e.kind is TraceEventKind.SCHEDULER)
    assert event.fields["requested_budget"] == 100
    assert event.fields["effective_budget"] == 10
    assert dict(event.fields["class_budgets"])["app_interactive"] == 5.0


def test_single_saturated_contention_domain_escalates_without_averaging():
    pipeline = ResourceDecisionPipeline()
    result = pipeline.process(snapshot(
        metrics=PressureMetrics(),
        domains=(
            DomainMetric("storage_bandwidth", "disk0", .99),
            DomainMetric("storage_bandwidth", "disk1", .05),
        ),
    ))
    assert result.policy.state is PressureState.OS_CRITICAL
    priority_event = next(e for e in pipeline.trace.events
                          if e.kind is TraceEventKind.PRIORITY)
    assert ("storage_bandwidth", .99) in priority_event.fields["domain_pressure"]


def test_storage_tail_latency_domain_metric_participates_in_pressure():
    pipeline = ResourceDecisionPipeline()
    result = pipeline.process(snapshot(
        domains=(DomainMetric("storage_latency", "disk0", .1,
                              tail_latency_pressure=.99),),
    ))
    assert result.policy.state is PressureState.OS_CRITICAL
