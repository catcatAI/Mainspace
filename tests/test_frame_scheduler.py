import pytest

from runtime.frame_scheduler import (
    FrameDeadlineScheduler,
    FrameSchedulingError,
    FrameWork,
    LockContention,
    WorkClass,
    analyze_lock_contention,
)


def work(work_id, kind, *, app="app", submitted=0, deadline=10, cost=2, generation=1):
    return FrameWork(work_id, app, kind, submitted, deadline, cost, generation)


def test_os_and_presentation_work_precede_application_frames():
    scheduler = FrameDeadlineScheduler()
    scheduler.submit(work("background", WorkClass.APP_BACKGROUND, app="worker"))
    scheduler.submit(work("frame", WorkClass.APP_INTERACTIVE, app="editor"))
    scheduler.submit(work("display", WorkClass.PRESENTATION_CONTROL))
    scheduler.submit(work("kernel", WorkClass.OS_CRITICAL))
    result = scheduler.dispatch(now=1, budget=6)
    assert result.executed == ("kernel", "display", "frame")
    assert result.deferred == ("background",)
    assert result.queue_depth == 1


def test_deadline_expired_work_is_dropped_without_touching_other_work():
    scheduler = FrameDeadlineScheduler()
    scheduler.submit(work("expired", WorkClass.PRESENTATION_CONTROL, deadline=1))
    scheduler.submit(work("valid", WorkClass.PRESENTATION_CONTROL, deadline=5))
    result = scheduler.dispatch(now=1, budget=2)
    assert result.expired == ("expired",)
    assert result.executed == ("valid",)


def test_work_that_cannot_finish_before_deadline_is_marked_missed():
    scheduler = FrameDeadlineScheduler()
    scheduler.submit(work("late", WorkClass.PRESENTATION_CONTROL, deadline=2, cost=2))
    result = scheduler.dispatch(now=1, budget=10)
    assert result.deadline_missed == ("late",)
    assert result.queue_depth == 0


def test_insufficient_budget_defers_work_without_losing_it():
    scheduler = FrameDeadlineScheduler()
    scheduler.submit(work("display", WorkClass.PRESENTATION_CONTROL, cost=3, deadline=10))
    result = scheduler.dispatch(now=1, budget=1)
    assert result.deferred == ("display",)
    assert result.queue_depth == 1
    next_result = scheduler.dispatch(now=2, budget=3)
    assert next_result.executed == ("display",)


def test_newer_app_frame_coalesces_older_pending_frame():
    scheduler = FrameDeadlineScheduler()
    scheduler.submit(work("frame-1", WorkClass.APP_INTERACTIVE, generation=1))
    scheduler.submit(work("frame-2", WorkClass.APP_INTERACTIVE, generation=2))
    assert scheduler.queue_depth == 1
    result = scheduler.dispatch(now=1, budget=2)
    assert result.executed == ("frame-2",)


def test_stale_app_frame_generation_is_rejected():
    scheduler = FrameDeadlineScheduler()
    scheduler.submit(work("frame-2", WorkClass.APP_INTERACTIVE, generation=2))
    with pytest.raises(FrameSchedulingError, match="stale"):
        scheduler.submit(work("frame-1", WorkClass.APP_INTERACTIVE, generation=1))


def test_queue_bound_is_enforced_without_losing_existing_frame():
    scheduler = FrameDeadlineScheduler(max_queue=1)
    scheduler.submit(work("a", WorkClass.PRESENTATION_CONTROL))
    with pytest.raises(FrameSchedulingError, match="full"):
        scheduler.submit(work("b", WorkClass.PRESENTATION_CONTROL, app="b"))
    assert scheduler.queue_depth == 1


def test_replacement_at_capacity_is_atomic_and_keeps_newest_frame():
    scheduler = FrameDeadlineScheduler(max_queue=1)
    scheduler.submit(work("old", WorkClass.APP_INTERACTIVE, generation=1))
    scheduler.submit(work("new", WorkClass.APP_INTERACTIVE, generation=2))
    assert scheduler.queue_depth == 1
    assert scheduler.dispatch(now=1, budget=2).executed == ("new",)


def test_priority_inheritance_removes_synthetic_priority_inversion():
    contention = LockContention(
        "scene-state", WorkClass.APP_BACKGROUND,
        WorkClass.PRESENTATION_CONTROL, 0.5, 1.0,
    )
    result = analyze_lock_contention(contention, priority_inheritance=True)
    assert result.priority_inheritance_applied is True
    assert result.inversion_present is False
    assert result.effective_owner_class is WorkClass.PRESENTATION_CONTROL
    assert result.bounded_blocking_cost == 0.5


def test_without_priority_inheritance_inversion_is_visible_and_bounded():
    contention = LockContention(
        "scene-state", WorkClass.APP_BACKGROUND,
        WorkClass.OS_CRITICAL, 0.75, 1.0,
    )
    result = analyze_lock_contention(contention, priority_inheritance=False)
    assert result.inversion_present is True
    assert result.effective_owner_class is WorkClass.APP_BACKGROUND
    assert result.bounded_blocking_cost == 0.75


def test_lock_critical_section_cannot_exceed_declared_bound():
    with pytest.raises(FrameSchedulingError, match="exceeds"):
        LockContention(
            "unbounded", WorkClass.APP_BACKGROUND,
            WorkClass.PRESENTATION_CONTROL, 2.0, 1.0,
        )


def test_invalid_dispatch_time_and_budget_are_rejected():
    scheduler = FrameDeadlineScheduler()
    with pytest.raises(FrameSchedulingError):
        scheduler.dispatch(now=float("nan"), budget=1)
    with pytest.raises(FrameSchedulingError):
        scheduler.dispatch(now=0, budget=-1)


def test_class_budget_prevents_lower_priority_work_from_using_reserved_capacity():
    scheduler = FrameDeadlineScheduler()
    scheduler.submit(work("kernel", WorkClass.OS_CRITICAL, cost=2))
    scheduler.submit(work("display", WorkClass.PRESENTATION_CONTROL, cost=3))
    scheduler.submit(work("app", WorkClass.APP_INTERACTIVE, cost=5))
    result = scheduler.dispatch(
        now=1, budget=10,
        class_budgets={
            WorkClass.OS_CRITICAL: 2,
            WorkClass.PRESENTATION_CONTROL: 3,
            WorkClass.APP_INTERACTIVE: 0,
            WorkClass.APP_BACKGROUND: 0,
        },
    )
    assert result.executed == ("kernel", "display")
    assert result.deferred == ("app",)
    assert result.queue_depth == 1
