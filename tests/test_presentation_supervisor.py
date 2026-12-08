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

# Integration fixtures for P6b.6.4: deterministic in-memory asset workers only.
import hashlib
from runtime.asset_async import AssetAsyncCoordinator, AssetAsyncLimits, AssetWorkProgress
from runtime.asset_decode import AssetDecodeService, DecodeLimits, DecodedImage
from runtime.assets import AssetCatalog, AssetManifest, LicenseProvenance, LicenseStatus
from runtime.color_management import CPUColorTransformer, ColorTransformService
from runtime.presentation import AssetRef
from runtime.presentation_asset_pipeline import FrameAssetStatus, PresentationAssetPreparer
from runtime.resource_priority import PresentationMode, ResourceBudget, ServiceClass

_ASSET_BYTES = b"p6b-frame-lease-fixture"
_ASSET_HASH = hashlib.sha256(_ASSET_BYTES).hexdigest()
_ASSET_LICENSE = LicenseProvenance("CC0", "CC0", LicenseStatus.APPROVED,
    creator="fixture", source_uri="urn:fixture", review_record_id="lease-fixture")


def _asset_manifest(asset_id):
    return AssetManifest(asset_id, "1", _ASSET_HASH, "image/png", len(_ASSET_BYTES),
        _ASSET_LICENSE, width=2, height=1, color_space="srgb", alt_text=asset_id)


def _asset_ref(item):
    return AssetRef(item.asset_id, item.content_hash, item.media_type, item.byte_length,
        item.alt_text, item.width, item.height, color_space=item.color_space,
        license_id=item.license.license_id, version=item.version)


class _LeaseDecoder:
    limits = DecodeLimits()
    def decode(self, request, limits):
        raise AssertionError("synchronous decode is forbidden")


class _LeaseWorker:
    def __init__(self):
        self.cancelled = []
    def start(self, item, limits):
        return item.asset_id
    def step(self, token, budget_bytes):
        return AssetWorkProgress(1, complete=True,
            decoded_image=DecodedImage(2, 1, bytes((255, 0, 0, 255, 0, 255, 0, 255))))
    def cancel(self, token):
        self.cancelled.append(token)


def _lease_budget():
    return ResourceBudget({ServiceClass.OS_CRITICAL: 36,
        ServiceClass.PRESENTATION_CONTROL: 15, ServiceClass.PRESENTATION_QUALITY: 9,
        ServiceClass.APP_INTERACTIVE: 30, ServiceClass.APP_BACKGROUND: 10},
        PresentationMode.FULL, 3, True, True, 4)


def _lease_supervisor(items, *, limits=None):
    worker = _LeaseWorker()
    coordinator = AssetAsyncCoordinator(worker, AssetDecodeService(_LeaseDecoder()),
        limits=limits)
    preparer = PresentationAssetPreparer(AssetCatalog(tuple(items)), coordinator,
        ColorTransformService(CPUColorTransformer()))
    return PresentationSupervisor(asset_preparer=preparer), preparer, coordinator


def _asset_frame(item, generation):
    return SceneFrame("desktop", generation, (DrawCommand("wallpaper",
        Rect(0, 0, 20, 10), 0, 1.0, _asset_ref(item)),))


def test_candidate_pending_keeps_last_good_and_both_frame_leases_until_commit():
    item = _asset_manifest("shared")
    supervisor, preparer, coordinator = _lease_supervisor((item,))
    assert supervisor.submit_prepared_frame("shell", _asset_frame(item, 1), now=1).status is SubmitStatus.ACCEPTED
    preparer.pump(_lease_budget())
    supervisor.poll_prepared_frames()
    supervisor.present_pending()
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 1
    assert coordinator.lease_count == 1

    assert supervisor.submit_prepared_frame("shell", _asset_frame(item, 2), now=2).status is SubmitStatus.ACCEPTED
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 1
    assert coordinator.lease_count == 2
    assert supervisor.active_prepared_frame("shell").frame.generation == 1
    assert supervisor.pending_prepared_frame("shell").frame.generation == 2
    supervisor.present_pending()  # PENDING candidates are not promotable.
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 1
    assert coordinator.lease_count == 2

    preparer.pump(_lease_budget())
    assert supervisor.poll_prepared_frames()["shell"].value == "ready"
    supervisor.present_pending()
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 2
    assert coordinator.lease_count == 1  # old lease released only after replacement commit
    assert supervisor.active_prepared_frame("shell").frame.generation == 2
    assert supervisor.pending_prepared_frame("shell") is None


def test_candidate_coalescing_releases_only_superseded_candidate_not_active_frame():
    item = _asset_manifest("shared")
    supervisor, preparer, coordinator = _lease_supervisor((item,))
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 1), now=1)
    preparer.pump(_lease_budget()); supervisor.poll_prepared_frames(); supervisor.present_pending()
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 2), now=2)
    assert coordinator.lease_count == 2
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 3), now=3)
    assert coordinator.lease_count == 2  # active + newest candidate; generation 2 was released
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 1


def test_backpressured_candidate_does_not_replace_or_release_active_frame():
    first, second = _asset_manifest("first"), _asset_manifest("second")
    supervisor, preparer, coordinator = _lease_supervisor((first, second), limits=AssetAsyncLimits(
        max_pending_jobs=1, max_retained_jobs=1, max_inflight=1))
    supervisor.submit_prepared_frame("shell", _asset_frame(first, 1), now=1)
    preparer.pump(_lease_budget()); supervisor.poll_prepared_frames(); supervisor.present_pending()
    assert coordinator.lease_count == 1
    result = supervisor.submit_prepared_frame("shell", _asset_frame(second, 2), now=2)
    assert result.status is SubmitStatus.REJECTED_QUEUE
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 1
    assert supervisor.snapshot().pending_count == 0
    assert coordinator.lease_count == 1


def test_stale_or_failed_app_releases_pending_candidate_but_retains_active_lease():
    item = _asset_manifest("shared")
    supervisor, preparer, coordinator = _lease_supervisor((item,))
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 1), now=1)
    preparer.pump(_lease_budget()); supervisor.poll_prepared_frames(); supervisor.present_pending()
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 2), now=2)
    assert coordinator.lease_count == 2
    supervisor.mark_failed("shell")
    assert coordinator.lease_count == 1
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 1
    supervisor.close_application("shell")
    assert coordinator.lease_count == 0
    assert coordinator.scene_generation_count == 0


def test_explicit_asset_fallback_is_preserved_in_presented_app_state():
    item = _asset_manifest("expected")
    supervisor, _, coordinator = _lease_supervisor((item,))
    bad = _asset_ref(item)
    bad = AssetRef(bad.asset_id, "0" * 64, bad.media_type, bad.byte_length,
        bad.alt_text, bad.width, bad.height, color_space=bad.color_space,
        license_id=bad.license_id, version=bad.version)
    frame_with_bad_asset = SceneFrame("desktop", 1, (DrawCommand("wallpaper",
        Rect(0, 0, 20, 10), 0, 1.0, bad),))
    result = supervisor.submit_prepared_frame("shell", frame_with_bad_asset, now=1)
    assert result.status is SubmitStatus.REJECTED_PREPARATION
    state = supervisor.snapshot().applications["shell"]
    assert state.last_known_good is None
    assert state.status is AppVisualStatus.FAILED
    assert len(state.asset_fallbacks) == 1
    assert state.asset_fallbacks[0].error_code == "AssetIntegrityError"
    assert coordinator.lease_count == 0


def test_plain_frame_submission_releases_superseded_pending_candidate_only():
    item = _asset_manifest("shared")
    supervisor, _, coordinator = _lease_supervisor((item,))
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 1), now=1)
    assert coordinator.lease_count == 1
    supervisor.submit_frame("shell", frame("desktop", 2), now=2)
    assert coordinator.lease_count == 0
    supervisor.present_pending()
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 2


def test_static_policy_releases_candidate_but_keeps_active_frame_lease():
    item = _asset_manifest("shared")
    supervisor, preparer, coordinator = _lease_supervisor((item,))
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 1), now=1)
    preparer.pump(_lease_budget()); supervisor.poll_prepared_frames(); supervisor.present_pending()
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 2), now=2)
    assert coordinator.lease_count == 2
    critical = ResourcePriorityArbiter().evaluate(PressureMetrics(memory=0.99), now=3)
    supervisor.set_policy(critical)
    assert coordinator.lease_count == 1
    assert supervisor.snapshot().pending_count == 0
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 1


def test_asset_free_replacement_releases_old_active_frame_scope():
    item = _asset_manifest("shared")
    supervisor, preparer, coordinator = _lease_supervisor((item,))
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 1), now=1)
    preparer.pump(_lease_budget()); supervisor.poll_prepared_frames(); supervisor.present_pending()
    assert coordinator.scene_generation_count == 1
    empty = SceneFrame("desktop", 2, ())
    supervisor.submit_prepared_frame("shell", empty, now=2)
    supervisor.present_pending()
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 2
    assert coordinator.lease_count == 0
    assert coordinator.scene_generation_count == 0


def test_failed_asset_candidate_keeps_existing_last_good_and_reports_failure():
    item = _asset_manifest("expected")
    supervisor, preparer, coordinator = _lease_supervisor((item,))
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 1), now=1)
    preparer.pump(_lease_budget()); supervisor.poll_prepared_frames(); supervisor.present_pending()
    bad = _asset_ref(item)
    bad = AssetRef(bad.asset_id, "0" * 64, bad.media_type, bad.byte_length,
        bad.alt_text, bad.width, bad.height, color_space=bad.color_space,
        license_id=bad.license_id, version=bad.version)
    bad_frame = SceneFrame("desktop", 2, (DrawCommand("wallpaper",
        Rect(0, 0, 20, 10), 0, 1.0, bad),))
    result = supervisor.submit_prepared_frame("shell", bad_frame, now=2)
    assert result.status is SubmitStatus.REJECTED_PREPARATION
    state = supervisor.snapshot().applications["shell"]
    assert state.last_known_good.generation == 1
    assert state.asset_fallbacks[0].error_code == "AssetIntegrityError"
    assert coordinator.lease_count == 1



def test_async_asset_failure_after_admission_keeps_last_good_and_releases_candidate():
    first, second = _asset_manifest("first"), _asset_manifest("second")
    worker = _LeaseWorker()
    coordinator = AssetAsyncCoordinator(worker, AssetDecodeService(_LeaseDecoder()),
        limits=AssetAsyncLimits(max_pending_jobs=2, max_retained_jobs=4, max_inflight=2))
    preparer = PresentationAssetPreparer(AssetCatalog((first, second)), coordinator,
        ColorTransformService(CPUColorTransformer()))
    supervisor = PresentationSupervisor(asset_preparer=preparer)
    supervisor.submit_prepared_frame("shell", _asset_frame(first, 1), now=1)
    preparer.pump(_lease_budget()); supervisor.poll_prepared_frames(); supervisor.present_pending()
    worker.step = lambda token, budget_bytes: AssetWorkProgress(
        1, complete=True, error_code="FAKE_DECODE_FAILURE", error_message="fixture failure")
    supervisor.submit_prepared_frame("shell", _asset_frame(second, 2), now=2)
    assert coordinator.lease_count == 2
    preparer.pump(_lease_budget())
    statuses = supervisor.poll_prepared_frames()
    assert statuses["shell"].value == "ready_with_fallback"
    state = supervisor.snapshot().applications["shell"]
    assert state.last_known_good.generation == 1
    assert state.asset_fallbacks[0].error_code == "FAKE_DECODE_FAILURE"
    assert supervisor.pending_prepared_frame("shell") is None
    assert coordinator.lease_count == 1


def test_long_running_frame_replacement_keeps_all_resource_counters_bounded():
    item = _asset_manifest("shared")
    supervisor, preparer, coordinator = _lease_supervisor((item,))

    # Exceed the coordinator's default 1,024 scene-generation-slot limit.
    # A correct frame-scoped handoff retains only the active scope plus at
    # most one candidate scope, then forgets the retired scope after commit.
    for generation in range(1, 1201):
        result = supervisor.submit_prepared_frame(
            "shell", _asset_frame(item, generation), now=generation)
        assert result.status in {SubmitStatus.ACCEPTED, SubmitStatus.COALESCED}
        assert coordinator.lease_count <= 2
        assert coordinator.scene_generation_count <= 2
        assert coordinator.retained_job_count <= 1

        preparer.pump(_lease_budget())
        status = supervisor.poll_prepared_frames()["shell"]
        assert status is FrameAssetStatus.READY
        snapshot = supervisor.present_pending()
        assert snapshot.applications["shell"].last_known_good.generation == generation
        assert coordinator.lease_count == 1
        assert coordinator.scene_generation_count == 1
        assert coordinator.retained_job_count == 1
        assert coordinator.queued_count == 0
        assert coordinator.inflight_count == 0
        assert coordinator.reserved_encoded_bytes == 0
        assert coordinator.reserved_decoded_bytes == 8

    active = supervisor.active_prepared_frame("shell")
    assert active is not None and active.frame.generation == 1200
    from runtime.rasterizer import SoftwareRasterizer
    surface = SoftwareRasterizer().render_scene(
        20, 10, active.frame, prepared_assets=active.assets)
    assert surface.width == 20 and surface.height == 10
    assert len(surface.pixels) == 20 * 10 * 4
    assert surface.pixel_at(0, 0)[0] > surface.pixel_at(0, 0)[1]
    assert surface.pixel_at(19, 9)[1] > surface.pixel_at(19, 9)[0]

    assert supervisor.close_application("shell") is True
    assert coordinator.snapshot() == {
        "queued_jobs": 0, "inflight_jobs": 0, "retained_jobs": 0,
        "leases": 0, "reserved_encoded_bytes": 0,
        "reserved_decoded_bytes": 0, "scene_generation_slots": 0,
    }
    # Repeated close/release is idempotent and does not underflow counters.
    assert supervisor.close_application("shell") is False
    assert coordinator.snapshot()["leases"] == 0


def test_two_applications_share_one_asset_job_but_own_independent_frame_leases():
    item = _asset_manifest("shared")
    supervisor, preparer, coordinator = _lease_supervisor((item,))
    assert supervisor.submit_prepared_frame("app-a", _asset_frame(item, 1), now=1).status is SubmitStatus.ACCEPTED
    assert supervisor.submit_prepared_frame("app-b", _asset_frame(item, 1), now=2).status is SubmitStatus.ACCEPTED
    assert coordinator.retained_job_count == 1
    assert coordinator.lease_count == 2
    assert coordinator.scene_generation_count == 2

    preparer.pump(_lease_budget())
    assert set(supervisor.poll_prepared_frames().values()) == {FrameAssetStatus.READY}
    supervisor.present_pending()
    assert coordinator.retained_job_count == 1
    assert coordinator.lease_count == 2
    assert coordinator.scene_generation_count == 2

    assert supervisor.close_application("app-a") is True
    assert coordinator.retained_job_count == 1
    assert coordinator.lease_count == 1
    assert coordinator.scene_generation_count == 1
    assert supervisor.active_prepared_frame("app-b") is not None

    assert supervisor.close_application("app-b") is True
    assert coordinator.snapshot()["retained_jobs"] == 0
    assert coordinator.snapshot()["leases"] == 0
    assert coordinator.snapshot()["scene_generation_slots"] == 0


def test_thousand_candidate_coalesces_cancel_only_superseded_leases():
    item = _asset_manifest("shared")
    supervisor, preparer, coordinator = _lease_supervisor((item,))
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 1), now=1)
    preparer.pump(_lease_budget()); supervisor.poll_prepared_frames(); supervisor.present_pending()

    for generation in range(2, 1002):
        result = supervisor.submit_prepared_frame(
            "shell", _asset_frame(item, generation), now=generation)
        assert result.status is (SubmitStatus.ACCEPTED if generation == 2 else SubmitStatus.COALESCED)
        assert supervisor.snapshot().applications["shell"].last_known_good.generation == 1
        assert supervisor.pending_prepared_frame("shell").frame.generation == generation
        assert coordinator.lease_count == 2
        assert coordinator.scene_generation_count == 2
        assert coordinator.retained_job_count == 1

    preparer.pump(_lease_budget())
    assert supervisor.poll_prepared_frames()["shell"] is FrameAssetStatus.READY
    supervisor.present_pending()
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 1001
    assert coordinator.lease_count == 1
    assert coordinator.scene_generation_count == 1
    assert coordinator.retained_job_count == 1
    supervisor.close_application("shell")
    assert coordinator.snapshot()["leases"] == 0
    assert coordinator.snapshot()["scene_generation_slots"] == 0
    assert coordinator.snapshot()["retained_jobs"] == 0


def test_coalescing_cancels_superseded_running_candidate_without_touching_active_job():
    active, obsolete, newest = (
        _asset_manifest("active"), _asset_manifest("obsolete"),
        _asset_manifest("newest"),
    )
    supervisor, preparer, coordinator = _lease_supervisor((active, obsolete, newest))
    worker = coordinator.worker
    supervisor.submit_prepared_frame("shell", _asset_frame(active, 1), now=1)
    preparer.pump(_lease_budget()); supervisor.poll_prepared_frames(); supervisor.present_pending()

    worker.step = lambda token, budget_bytes: AssetWorkProgress(0)
    supervisor.submit_prepared_frame("shell", _asset_frame(obsolete, 2), now=2)
    preparer.pump(_lease_budget())
    assert coordinator.inflight_count == 1
    assert coordinator.lease_count == 2

    result = supervisor.submit_prepared_frame("shell", _asset_frame(newest, 3), now=3)
    assert result.status is SubmitStatus.COALESCED
    assert worker.cancelled == ["obsolete"]
    assert coordinator.inflight_count == 0
    assert coordinator.queued_count == 1
    assert coordinator.lease_count == 2
    assert coordinator.retained_job_count == 2
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 1

    worker.step = lambda token, budget_bytes: AssetWorkProgress(
        1, complete=True,
        decoded_image=DecodedImage(2, 1, bytes((255, 0, 0, 255, 0, 255, 0, 255))))
    preparer.pump(_lease_budget())
    assert supervisor.poll_prepared_frames()["shell"] is FrameAssetStatus.READY
    supervisor.present_pending()
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 3
    assert coordinator.lease_count == 1
    assert coordinator.retained_job_count == 1
    supervisor.close_application("shell")
    assert coordinator.snapshot()["leases"] == 0
    assert coordinator.snapshot()["retained_jobs"] == 0
    assert coordinator.snapshot()["scene_generation_slots"] == 0


def test_partial_candidate_admission_rolls_back_its_shared_asset_lease_atomically():
    active, unavailable = _asset_manifest("active"), _asset_manifest("unavailable")
    supervisor, preparer, coordinator = _lease_supervisor(
        (active, unavailable),
        limits=AssetAsyncLimits(max_pending_jobs=1, max_retained_jobs=1, max_inflight=1),
    )
    supervisor.submit_prepared_frame("shell", _asset_frame(active, 1), now=1)
    preparer.pump(_lease_budget()); supervisor.poll_prepared_frames(); supervisor.present_pending()
    assert coordinator.lease_count == 1

    partial = SceneFrame("desktop", 2, (
        DrawCommand("shared", Rect(0, 0, 10, 10), 0, 1.0, _asset_ref(active)),
        DrawCommand("new", Rect(10, 0, 10, 10), 1, 1.0, _asset_ref(unavailable)),
    ))
    result = supervisor.submit_prepared_frame("shell", partial, now=2)
    assert result.status is SubmitStatus.REJECTED_QUEUE
    assert supervisor.snapshot().applications["shell"].last_known_good.generation == 1
    assert supervisor.snapshot().pending_count == 0
    assert supervisor.pending_prepared_frame("shell") is None
    # The temporary coalesced lease on the active asset was rolled back.
    assert coordinator.lease_count == 1
    assert coordinator.retained_job_count == 1
    assert coordinator.scene_generation_count == 1


def test_close_invalidates_inflight_begin_callback_and_late_lease_is_released():
    from threading import Event, Thread

    item = _asset_manifest("inflight-begin")
    supervisor, preparer, coordinator = _lease_supervisor((item,))
    entered, resume = Event(), Event()
    original_begin = preparer.begin_frame

    def blocked_begin(*args, **kwargs):
        entered.set()
        assert resume.wait(2)
        supervisor.set_system_message("begin callback ran outside Gate")
        return original_begin(*args, **kwargs)

    preparer.begin_frame = blocked_begin
    result = []
    thread = Thread(target=lambda: result.append(
        supervisor.submit_prepared_frame("shell", _asset_frame(item, 1), now=1)))
    thread.start()
    assert entered.wait(2)
    assert supervisor.close_application("shell") is True
    resume.set()
    thread.join(2)
    assert not thread.is_alive()
    assert result[0].status is SubmitStatus.REJECTED_STALE
    assert supervisor.pending_prepared_frame("shell") is None
    assert coordinator.lease_count == 0


def test_close_invalidates_inflight_poll_and_late_result_cannot_resurrect_candidate():
    from threading import Event, Thread

    item = _asset_manifest("inflight-poll")
    supervisor, preparer, coordinator = _lease_supervisor((item,))
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 1), now=1)
    entered, resume = Event(), Event()
    original_poll = preparer.poll_frame

    def blocked_poll(candidate):
        entered.set()
        assert resume.wait(2)
        supervisor.set_system_message("poll callback ran outside Gate")
        return original_poll(candidate)

    preparer.poll_frame = blocked_poll
    thread = Thread(target=supervisor.poll_prepared_frames)
    thread.start()
    assert entered.wait(2)
    assert supervisor.close_application("shell") is True
    # The poll callback still owns this lease; close invalidates it but must not retire it yet.
    assert coordinator.lease_count == 1
    resume.set()
    thread.join(2)
    assert not thread.is_alive()
    assert supervisor.pending_prepared_frame("shell") is None
    assert supervisor.snapshot().pending_count == 0
    assert coordinator.lease_count == 0



def test_failed_new_preparation_restores_previous_pending_frame_and_lease():
    item = _asset_manifest("rollback-previous")
    supervisor, preparer, coordinator = _lease_supervisor((item,))
    first = _asset_frame(item, 1)
    assert supervisor.submit_prepared_frame("shell", first, now=1).status is SubmitStatus.ACCEPTED
    preparer.pump(_lease_budget())
    supervisor.poll_prepared_frames()
    previous_lease = supervisor.pending_prepared_frame("shell")
    assert previous_lease is not None and previous_lease.frame.generation == 1

    def fail_begin(*args, **kwargs):
        raise RuntimeError("synthetic begin failure")

    preparer.begin_frame = fail_begin
    with pytest.raises(RuntimeError, match="synthetic begin failure"):
        supervisor.submit_prepared_frame("shell", _asset_frame(item, 2), now=2)
    assert supervisor.snapshot().pending_count == 1
    assert supervisor.pending_prepared_frame("shell") is previous_lease
    assert previous_lease.frame.generation == 1
    assert coordinator.lease_count == 1



def test_close_releases_asset_lease_after_gate_and_state_lock_are_released():
    item = _asset_manifest("release-outside-locks")
    supervisor, preparer, coordinator = _lease_supervisor((item,))
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 1), now=1)
    original_release = preparer.release_frame
    callback_calls = []

    def reentrant_release(candidate):
        # Re-entering a Presentation mutation would fail if the shared Gate were held.
        supervisor.set_system_message("release callback ran outside Gate")
        callback_calls.append(candidate.frame.generation)
        return original_release(candidate)

    preparer.release_frame = reentrant_release
    assert supervisor.close_application("shell") is True
    assert callback_calls == [1]
    assert supervisor.snapshot().shell.message == "release callback ran outside Gate"
    assert coordinator.lease_count == 0


def test_static_policy_invalidates_inflight_poll_without_early_lease_release():
    from threading import Event, Thread

    item = _asset_manifest("policy-inflight-poll")
    supervisor, preparer, coordinator = _lease_supervisor((item,))
    supervisor.submit_prepared_frame("shell", _asset_frame(item, 1), now=1)
    entered, resume = Event(), Event()
    original_poll = preparer.poll_frame

    def blocked_poll(candidate):
        entered.set()
        assert resume.wait(2)
        return original_poll(candidate)

    preparer.poll_frame = blocked_poll
    thread = Thread(target=supervisor.poll_prepared_frames)
    thread.start()
    assert entered.wait(2)
    critical = ResourcePriorityArbiter().evaluate(PressureMetrics(memory=0.99), now=1)
    supervisor.set_policy(critical)
    assert coordinator.lease_count == 1
    resume.set()
    thread.join(2)
    assert not thread.is_alive()
    assert coordinator.lease_count == 0
    assert supervisor.pending_prepared_frame("shell") is None
    assert supervisor.snapshot().pending_count == 0
