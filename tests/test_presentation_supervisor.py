import pytest

from runtime.presentation import Rect
from runtime.resource_priority import (
    PressureMetrics,
    ResourcePriorityArbiter,
)
from runtime.scene import DrawCommand, SceneFrame
from runtime.presentation_supervisor import (
    AppVisualStatus,
    PresentationSupervisor,
    PresentationSupervisorError,
    SubmitStatus,
)


def frame(scene_id, generation, x=0):
    return SceneFrame(
        scene_id,
        generation,
        (DrawCommand("root", Rect(x, 0, 100, 80), 0, 1.0, None),),
    )


def test_presented_frame_becomes_last_known_good_and_system_shell_is_independent():
    supervisor = PresentationSupervisor()
    result = supervisor.submit_frame("editor", frame("editor", 1), now=1)
    assert result.status is SubmitStatus.ACCEPTED
    snapshot = supervisor.present_pending()
    assert snapshot.applications["editor"].last_known_good.generation == 1
    assert snapshot.shell.visible is True
    supervisor.set_system_message("System is servicing a critical task")
    snapshot = supervisor.snapshot()
    assert snapshot.shell.message == "System is servicing a critical task"
    assert snapshot.applications["editor"].last_known_good.generation == 1


def test_newer_pending_frame_coalesces_older_frame_per_application():
    supervisor = PresentationSupervisor(max_pending_frames=2)
    assert supervisor.submit_frame("editor", frame("editor", 1), now=1).status is SubmitStatus.ACCEPTED
    assert supervisor.submit_frame("editor", frame("editor", 2), now=2).status is SubmitStatus.COALESCED
    snapshot = supervisor.present_pending()
    assert snapshot.applications["editor"].last_known_good.generation == 2
    assert snapshot.coalesced_count == 1


def test_queue_is_bounded_across_applications():
    supervisor = PresentationSupervisor(max_pending_frames=1)
    assert supervisor.submit_frame("a", frame("a", 1), now=1).status is SubmitStatus.ACCEPTED
    result = supervisor.submit_frame("b", frame("b", 1), now=2)
    assert result.status is SubmitStatus.REJECTED_QUEUE
    assert supervisor.snapshot().pending_count == 1


def test_stalled_app_keeps_last_good_frame_and_gets_bounded_fallback():
    supervisor = PresentationSupervisor()
    supervisor.submit_frame("editor", frame("editor", 1, x=10), now=1)
    supervisor.present_pending()
    snapshot = supervisor.mark_stalled("editor")
    app = snapshot.applications["editor"]
    assert app.status is AppVisualStatus.STALLED
    assert app.last_known_good.generation == 1
    assert app.fallback.application_id == "editor"
    assert app.fallback.bounds == Rect(10, 0, 100, 80)
    assert snapshot.shell.visible is True


def test_failed_app_keeps_frame_and_can_resume():
    supervisor = PresentationSupervisor()
    supervisor.submit_frame("editor", frame("editor", 4), now=1)
    supervisor.present_pending()
    failed = supervisor.mark_failed("editor")
    assert failed.applications["editor"].status is AppVisualStatus.FAILED
    assert failed.applications["editor"].last_known_good.generation == 4
    resumed = supervisor.resume_app("editor")
    assert resumed.applications["editor"].status is AppVisualStatus.RUNNING
    assert resumed.applications["editor"].fallback is None
    assert resumed.applications["editor"].last_known_good.generation == 4


def test_os_critical_policy_freezes_app_frames_but_keeps_shell_and_last_good():
    supervisor = PresentationSupervisor()
    supervisor.submit_frame("editor", frame("editor", 1), now=1)
    supervisor.present_pending()
    critical = ResourcePriorityArbiter().evaluate(
        PressureMetrics(memory=0.99), now=1
    )
    supervisor.set_policy(critical)
    result = supervisor.submit_frame("editor", frame("editor", 2), now=2)
    snapshot = supervisor.snapshot()
    assert result.status is SubmitStatus.REJECTED_POLICY
    assert snapshot.applications["editor"].last_known_good.generation == 1
    assert snapshot.shell.visible is True
    assert snapshot.shell.presentation_mode.value == "static"


def test_policy_reduces_queue_limit_and_recovery_reopens_updates():
    supervisor = PresentationSupervisor(max_pending_frames=4)
    constrained = ResourcePriorityArbiter().evaluate(
        PressureMetrics(memory=0.80), now=1
    )
    supervisor.set_policy(constrained)
    assert supervisor.submit_frame("a", frame("a", 1), now=1).status is SubmitStatus.ACCEPTED
    assert supervisor.submit_frame("b", frame("b", 1), now=2).status is SubmitStatus.ACCEPTED
    assert supervisor.submit_frame("c", frame("c", 1), now=3).status is SubmitStatus.REJECTED_QUEUE
    supervisor.present_pending()
    recovered = ResourcePriorityArbiter().evaluate(PressureMetrics(), now=2)
    supervisor.set_policy(recovered)
    assert supervisor.submit_frame("c", frame("c", 1), now=4).status is SubmitStatus.ACCEPTED


def test_stale_generation_and_non_monotonic_submission_are_rejected():
    supervisor = PresentationSupervisor()
    supervisor.submit_frame("editor", frame("editor", 2), now=2)
    supervisor.present_pending()
    stale = supervisor.submit_frame("editor", frame("editor", 2), now=3)
    assert stale.status is SubmitStatus.REJECTED_STALE
    with pytest.raises(PresentationSupervisorError, match="monotonic"):
        supervisor.submit_frame("editor", frame("editor", 3), now=1)


def test_frame_command_and_application_budgets_are_bounded():
    supervisor = PresentationSupervisor(max_frame_commands=1, max_apps=1)
    too_large = SceneFrame("editor", 1, (
        DrawCommand("a", Rect(0, 0, 1, 1), 0, 1.0, None),
        DrawCommand("b", Rect(1, 0, 1, 1), 1, 1.0, None),
    ))
    with pytest.raises(PresentationSupervisorError, match="command budget"):
        supervisor.submit_frame("editor", too_large, now=1)
    supervisor.submit_frame("editor", frame("editor", 1), now=2)
    supervisor.present_pending()
    assert supervisor.submit_frame("another", frame("another", 1), now=3).status is SubmitStatus.REJECTED_QUEUE


def test_snapshot_mapping_is_immutable():
    supervisor = PresentationSupervisor()
    supervisor.submit_frame("editor", frame("editor", 1), now=1)
    snapshot = supervisor.present_pending()
    with pytest.raises(TypeError):
        snapshot.applications["new"] = snapshot.applications["editor"]


def test_stall_requires_a_retained_frame_and_rejects_empty_message():
    supervisor = PresentationSupervisor()
    with pytest.raises(PresentationSupervisorError, match="no presented frame"):
        supervisor.mark_stalled("missing")
    supervisor.submit_frame("editor", frame("editor", 1), now=1)
    supervisor.present_pending()
    with pytest.raises(PresentationSupervisorError, match="non-empty"):
        supervisor.mark_failed("editor", message=" ")


def test_static_policy_discards_pending_app_frames_without_clearing_visible_state():
    supervisor = PresentationSupervisor()
    supervisor.submit_frame("editor", frame("editor", 1), now=1)
    supervisor.present_pending()
    supervisor.submit_frame("editor", frame("editor", 2), now=2)
    critical = ResourcePriorityArbiter().evaluate(PressureMetrics(memory=0.99), now=1)
    supervisor.set_policy(critical)
    snapshot = supervisor.snapshot()
    assert snapshot.pending_count == 0
    assert snapshot.applications["editor"].last_known_good.generation == 1
    assert snapshot.rejected_count == 1


def test_application_limit_counts_pending_as_well_as_presented_apps():
    supervisor = PresentationSupervisor(max_apps=1, max_pending_frames=4)
    assert supervisor.submit_frame("one", frame("one", 1), now=1).status is SubmitStatus.ACCEPTED
    assert supervisor.submit_frame("two", frame("two", 1), now=2).status is SubmitStatus.REJECTED_QUEUE
