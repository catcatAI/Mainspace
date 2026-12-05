"""Replayable synthetic resource-decision pipeline.

This is a deterministic in-memory model. It never reads host metrics or invokes
OS scheduling, cgroups, filesystems, devices, compositors, or network APIs.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from enum import Enum
import math
from types import MappingProxyType
from typing import Iterable, Mapping

from runtime.frame_scheduler import (
    DispatchResult, FrameDeadlineScheduler, FrameWork, WorkClass,
)
from runtime.presentation_supervisor import (
    FrameSubmission, PresentationSnapshot, PresentationSupervisor,
)
from runtime.resource_budget import (
    ResourceBudgetArbiter, ResourceBudgetError, ResourceBudgetPlan,
    ResourceCapacity, ResourceDemand, ResourceDimension, ResourceOwner,
)
from runtime.resource_priority import (
    PolicyDecision, PressureMetrics, ResourcePriorityArbiter,
)


TRACE_SCHEMA_VERSION = 1
MAX_DOMAIN_METRICS = 128
MAX_CAPACITIES = 256
MAX_DEMANDS = 1024
MAX_FRAME_INPUTS = 256
MAX_TRACE_EVENTS = 2048


class DecisionPipelineError(ValueError):
    pass


class TraceEventKind(str, Enum):
    SNAPSHOT = "snapshot"
    PRIORITY = "priority"
    ALLOCATION = "allocation"
    FRAME_SUBMISSION = "frame_submission"
    PRESENTATION = "presentation"
    SCHEDULER = "scheduler"
    FAILURE = "failure"


@dataclass(frozen=True)
class DomainMetric:
    dimension: str
    domain_id: str
    utilization: float
    queue_pressure: float = 0.0
    tail_latency_pressure: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.dimension, str) or not self.dimension.strip():
            raise DecisionPipelineError("domain metric dimension is required")
        if not isinstance(self.domain_id, str) or not self.domain_id.strip():
            raise DecisionPipelineError("domain metric domain_id is required")
        for name in ("utilization", "queue_pressure", "tail_latency_pressure"):
            value = getattr(self, name)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or not 0 <= value <= 1):
                raise DecisionPipelineError(f"{name} must be between 0 and 1")


@dataclass(frozen=True)
class MetricsSnapshot:
    sequence: int
    timestamp: float
    metrics: PressureMetrics
    capacities: tuple[ResourceCapacity, ...]
    demands: tuple[ResourceDemand, ...]
    domain_metrics: tuple[DomainMetric, ...] = ()

    def __post_init__(self) -> None:
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 0:
            raise DecisionPipelineError("sequence must be a non-negative integer")
        if (isinstance(self.timestamp, bool) or not isinstance(self.timestamp, (int, float))
                or not math.isfinite(self.timestamp) or self.timestamp < 0):
            raise DecisionPipelineError("timestamp must be finite and non-negative")
        if not isinstance(self.metrics, PressureMetrics):
            raise DecisionPipelineError("metrics must be PressureMetrics")
        if (not isinstance(self.capacities, tuple) or len(self.capacities) > MAX_CAPACITIES
                or not isinstance(self.demands, tuple) or len(self.demands) > MAX_DEMANDS):
            raise DecisionPipelineError("capacities/demands must be bounded tuples")
        if not isinstance(self.domain_metrics, tuple) or len(self.domain_metrics) > MAX_DOMAIN_METRICS:
            raise DecisionPipelineError("domain_metrics must be a bounded tuple")
        if any(not isinstance(item, ResourceCapacity) for item in self.capacities):
            raise DecisionPipelineError("invalid capacity entry")
        if any(not isinstance(item, ResourceDemand) for item in self.demands):
            raise DecisionPipelineError("invalid demand entry")
        if any(not isinstance(item, DomainMetric) for item in self.domain_metrics):
            raise DecisionPipelineError("invalid domain metric entry")
        keys = [(item.dimension, item.domain_id) for item in self.domain_metrics]
        if len(keys) != len(set(keys)):
            raise DecisionPipelineError("duplicate contention-domain metric")
        supported = {
            "memory", "run_queue", "io", "storage_bandwidth", "storage_iops",
            "storage_queue", "storage_latency", "memory_bandwidth",
            "network_bandwidth", "cpu_saturation", "compositor_deadline_miss",
        }
        if any(item.dimension not in supported for item in self.domain_metrics):
            raise DecisionPipelineError("unsupported contention-domain metric dimension")


class SyntheticMetricsProvider:
    """Finite replay source; snapshots are immutable and never sampled from host."""

    def __init__(self, snapshots: Iterable[MetricsSnapshot], *, max_snapshots: int = 4096):
        if isinstance(max_snapshots, bool) or not isinstance(max_snapshots, int) or max_snapshots < 1:
            raise DecisionPipelineError("max_snapshots must be positive")
        if not isinstance(snapshots, tuple):
            raise DecisionPipelineError("replay snapshots must be a tuple")
        items = snapshots
        if len(items) > max_snapshots:
            raise DecisionPipelineError("replay snapshot limit exceeded")
        if any(not isinstance(item, MetricsSnapshot) for item in items):
            raise DecisionPipelineError("provider accepts MetricsSnapshot values only")
        for previous, current in zip(items, items[1:]):
            if current.sequence <= previous.sequence or current.timestamp < previous.timestamp:
                raise DecisionPipelineError("replay sequence and timestamps must be monotonic")
        self._snapshots = items

    def __iter__(self):
        return iter(self._snapshots)

    def __len__(self) -> int:
        return len(self._snapshots)


@dataclass(frozen=True)
class DecisionEvent:
    schema_version: int
    event_sequence: int
    snapshot_sequence: int
    timestamp: float
    kind: TraceEventKind
    detail: str
    fields: Mapping[str, object]

    def __post_init__(self) -> None:
        object.__setattr__(self, "fields", MappingProxyType(dict(self.fields)))


@dataclass(frozen=True)
class DecisionResult:
    snapshot_sequence: int
    policy: PolicyDecision
    resource_plan: ResourceBudgetPlan | None
    presentation: PresentationSnapshot
    dispatch: DispatchResult | None
    failed: bool


class DecisionTrace:
    """Bounded event stream; oldest events are dropped and counted on overflow."""

    def __init__(self, *, max_events: int = MAX_TRACE_EVENTS):
        if isinstance(max_events, bool) or not isinstance(max_events, int) or max_events < 1:
            raise DecisionPipelineError("max_events must be positive")
        self.max_events = max_events
        self._events: deque[DecisionEvent] = deque()
        self._next_sequence = 0
        self.dropped_events = 0

    def append(self, snapshot: MetricsSnapshot, kind: TraceEventKind,
               detail: str, **fields: object) -> DecisionEvent:
        if len(self._events) >= self.max_events:
            self._events.popleft()
            self.dropped_events += 1
        event = DecisionEvent(
            TRACE_SCHEMA_VERSION, self._next_sequence, snapshot.sequence,
            float(snapshot.timestamp), kind, detail, fields,
        )
        self._next_sequence += 1
        self._events.append(event)
        return event

    @property
    def events(self) -> tuple[DecisionEvent, ...]:
        return tuple(self._events)


class ResourceDecisionPipeline:
    """Connect priority, resource budgets, presentation retention and frame scheduling."""

    def __init__(self, *, max_trace_events: int = MAX_TRACE_EVENTS,
                 max_frame_queue: int = 256):
        self.priority = ResourcePriorityArbiter()
        self.budget_arbiter = ResourceBudgetArbiter()
        self.presentation = PresentationSupervisor()
        self.scheduler = FrameDeadlineScheduler(max_queue=max_frame_queue)
        self.trace = DecisionTrace(max_events=max_trace_events)
        self._last_sequence: int | None = None
        self._last_timestamp: float | None = None

    def process(self, snapshot: MetricsSnapshot, *,
                frame_submissions: tuple[FrameSubmission, ...] = (),
                frame_work: tuple[FrameWork, ...] = (),
                scheduler_budget: float = 0.0) -> DecisionResult:
        if not isinstance(snapshot, MetricsSnapshot):
            raise DecisionPipelineError("snapshot must be MetricsSnapshot")
        if self._last_sequence is not None and snapshot.sequence <= self._last_sequence:
            raise DecisionPipelineError("snapshot sequence must increase")
        if self._last_timestamp is not None and snapshot.timestamp < self._last_timestamp:
            raise DecisionPipelineError("snapshot timestamp must be monotonic")
        if (not isinstance(frame_submissions, tuple) or len(frame_submissions) > MAX_FRAME_INPUTS
                or not isinstance(frame_work, tuple) or len(frame_work) > MAX_FRAME_INPUTS):
            raise DecisionPipelineError("frame inputs must be bounded tuples")
        if any(not isinstance(item, FrameSubmission) for item in frame_submissions):
            raise DecisionPipelineError("invalid frame submission")
        if any(not isinstance(item, FrameWork) for item in frame_work):
            raise DecisionPipelineError("invalid frame work")
        if (isinstance(scheduler_budget, bool) or not isinstance(scheduler_budget, (int, float))
                or not math.isfinite(scheduler_budget) or scheduler_budget < 0):
            raise DecisionPipelineError("scheduler_budget must be finite and non-negative")

        self._last_sequence = snapshot.sequence
        self._last_timestamp = float(snapshot.timestamp)
        self.trace.append(
            snapshot, TraceEventKind.SNAPSHOT, "immutable synthetic snapshot accepted",
            domain_metric_count=len(snapshot.domain_metrics),
            capacity_count=len(snapshot.capacities), demand_count=len(snapshot.demands),
        )
        # Domain observations are folded into aggregate pressure by maximum,
        # so one saturated shared device cannot be hidden by healthy domains.
        domain_pressure: dict[str, float] = {}
        for item in snapshot.domain_metrics:
            if item.dimension == "storage_latency":
                value = item.tail_latency_pressure
            elif item.dimension == "storage_queue":
                value = max(item.utilization, item.queue_pressure)
            else:
                value = item.utilization
            domain_pressure[item.dimension] = max(
                domain_pressure.get(item.dimension, 0.0), value)
        effective_metrics = replace(
            snapshot.metrics,
            **{name: max(getattr(snapshot.metrics, name), value)
               for name, value in domain_pressure.items()},
        )
        policy = self.priority.evaluate(effective_metrics, now=snapshot.timestamp)
        self.trace.append(
            snapshot, TraceEventKind.PRIORITY, policy.reason,
            state=policy.state.value, changed=policy.changed,
            presentation_mode=policy.budget.presentation_mode.value,
            domain_pressure=tuple(sorted(domain_pressure.items())),
            cpu_shares=tuple((key.value, value) for key, value in policy.budget.cpu_share_pct.items()),
            preserve_last_known_good=policy.budget.preserve_last_known_good,
        )

        try:
            plan = self.budget_arbiter.allocate(snapshot.capacities, snapshot.demands)
        except ResourceBudgetError as exc:
            # Fail closed: retain current visible state and do not dispatch queued work.
            self.presentation.set_policy(policy)
            visible = self.presentation.snapshot()
            self.trace.append(
                snapshot, TraceEventKind.FAILURE, "resource allocation failed; dispatch suppressed",
                error_type=type(exc).__name__, error=str(exc),
                last_known_good_apps=len(visible.applications),
                dispatch_suppressed=True,
            )
            return DecisionResult(snapshot.sequence, policy, None, visible, None, True)

        for allocation in plan.allocations:
            self.trace.append(
                snapshot, TraceEventKind.ALLOCATION,
                "resource demand allocated within contention-domain capacity",
                owner=allocation.owner.value, consumer_id=allocation.consumer_id,
                dimension=allocation.dimension.value, domain_id=allocation.domain_id,
                minimum=allocation.minimum, allocated=allocation.allocated,
                desired=allocation.desired, throttled=allocation.throttled,
            )

        self.presentation.set_policy(policy)
        for submission in frame_submissions:
            result = self.presentation.submit_frame(
                submission.application_id, submission.frame, now=snapshot.timestamp)
            self.trace.append(
                snapshot, TraceEventKind.FRAME_SUBMISSION, result.reason,
                application_id=submission.application_id,
                generation=submission.frame.generation, status=result.status.value,
            )
        visible = self.presentation.present_pending()

        dispatch: DispatchResult | None = None
        for work in frame_work:
            self.scheduler.submit(work)
        cpu_allocated = sum(
            allocation.allocated for allocation in plan.allocations
            if allocation.dimension is ResourceDimension.CPU_TIME
        )
        has_cpu_domain = any(
            capacity.dimension is ResourceDimension.CPU_TIME
            for capacity in snapshot.capacities
        )
        effective_scheduler_budget = (
            min(float(scheduler_budget), float(cpu_allocated))
            if has_cpu_domain else float(scheduler_budget)
        )
        class_budgets = None
        if has_cpu_domain:
            owner_to_work = {
                ResourceOwner.OS_CRITICAL: WorkClass.OS_CRITICAL,
                ResourceOwner.PRESENTATION_CONTROL: WorkClass.PRESENTATION_CONTROL,
                ResourceOwner.APP_INTERACTIVE: WorkClass.APP_INTERACTIVE,
                ResourceOwner.APP_BACKGROUND: WorkClass.APP_BACKGROUND,
            }
            class_budgets = {work_class: 0.0 for work_class in WorkClass}
            for allocation in plan.allocations:
                if allocation.dimension is ResourceDimension.CPU_TIME:
                    work_class = owner_to_work[allocation.owner]
                    class_budgets[work_class] += float(allocation.allocated)
        dispatch = self.scheduler.dispatch(
            now=snapshot.timestamp, budget=effective_scheduler_budget,
            class_budgets=class_budgets)
        self.trace.append(
            snapshot, TraceEventKind.PRESENTATION,
            "system shell and retained application frames reconciled",
            mode=visible.shell.presentation_mode.value,
            app_count=len(visible.applications), pending_count=visible.pending_count,
            coalesced_count=visible.coalesced_count, rejected_count=visible.rejected_count,
            last_known_good_apps=sum(
                state.last_known_good is not None for state in visible.applications.values()),
        )
        self.trace.append(
            snapshot, TraceEventKind.SCHEDULER,
            "bounded priority/deadline dispatch completed",
            executed=dispatch.executed, deferred=dispatch.deferred,
            expired=dispatch.expired, deadline_missed=dispatch.deadline_missed,
            queue_depth=dispatch.queue_depth, consumed_budget=dispatch.consumed_budget,
            requested_budget=float(scheduler_budget), effective_budget=effective_scheduler_budget,
            class_budgets=(tuple((key.value, value) for key, value in class_budgets.items())
                           if class_budgets is not None else None),
        )
        return DecisionResult(snapshot.sequence, policy, plan, visible, dispatch, False)


@dataclass(frozen=True)
class ReplayReport:
    results: tuple[DecisionResult, ...]
    events: tuple[DecisionEvent, ...]
    dropped_events: int


def replay_report(provider: SyntheticMetricsProvider, *,
                  max_trace_events: int = MAX_TRACE_EVENTS) -> ReplayReport:
    if not isinstance(provider, SyntheticMetricsProvider):
        raise DecisionPipelineError("provider must be SyntheticMetricsProvider")
    pipeline = ResourceDecisionPipeline(max_trace_events=max_trace_events)
    results = tuple(pipeline.process(snapshot) for snapshot in provider)
    return ReplayReport(results, pipeline.trace.events, pipeline.trace.dropped_events)


def replay(provider: SyntheticMetricsProvider, *,
           max_trace_events: int = MAX_TRACE_EVENTS) -> tuple[DecisionResult, ...]:
    """Compatibility convenience returning decisions without trace metadata."""
    return replay_report(provider, max_trace_events=max_trace_events).results


__all__ = [
    "TRACE_SCHEMA_VERSION", "MAX_DOMAIN_METRICS", "MAX_CAPACITIES",
    "MAX_DEMANDS", "MAX_FRAME_INPUTS", "MAX_TRACE_EVENTS",
    "DecisionPipelineError", "TraceEventKind", "DomainMetric",
    "MetricsSnapshot", "SyntheticMetricsProvider", "DecisionEvent",
    "DecisionResult", "DecisionTrace", "ResourceDecisionPipeline",
    "ReplayReport", "replay_report", "replay",
]
