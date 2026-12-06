import hashlib

import pytest

from runtime.asset_async import (
    AssetAsyncCoordinator, AssetAsyncLimits, AssetLoadStatus, AssetWorkProgress,
)
from runtime.asset_decode import AssetDecodeService, DecodeLimits, DecodedImage
from runtime.assets import (
    AssetCatalog, AssetManifest, LicenseProvenance, LicenseStatus,
)
from runtime.color_management import (
    AlphaMode, ColorSpaceId, ColorTransformService, CPUColorTransformer,
)
from runtime.presentation import AssetRef, Rect
from runtime.presentation_asset_pipeline import (
    FrameAssetStatus, PresentationAssetLimits, PresentationAssetPipelineError,
    PresentationAssetPreparer,
)
from runtime.resource_priority import PresentationMode, ResourceBudget, ServiceClass
from runtime.scene import DrawCommand, SceneFrame


PAYLOAD = b"fake-image-payload"
DIGEST = hashlib.sha256(PAYLOAD).hexdigest()
LICENSE = LicenseProvenance(
    "CC0", "CC0", LicenseStatus.APPROVED, creator="fixture",
    source_uri="urn:fixture", review_record_id="review:fixture",
)


def manifest(asset_id="wallpaper", version="1", *, color_space="srgb", alt_text="wallpaper"):
    return AssetManifest(
        asset_id, version, DIGEST, "image/png", len(PAYLOAD), LICENSE,
        width=2, height=1, color_space=color_space, alt_text=alt_text,
    )


def ref(item, **overrides):
    values = dict(
        asset_id=item.asset_id, content_hash=item.content_hash,
        media_type=item.media_type, byte_length=item.byte_length,
        alt_text=item.alt_text, width=item.width, height=item.height,
        color_space=item.color_space, license_id=item.license.license_id,
        version=item.version,
    )
    values.update(overrides)
    return AssetRef(**values)


class FakeDecoder:
    limits = DecodeLimits()

    def decode(self, request, limits):
        raise AssertionError("async coordinator must not call synchronous decoder")


class FakeWorker:
    def __init__(self, image=None):
        self.image = image or DecodedImage(2, 1, bytes((255, 0, 0, 255, 0, 255, 0, 128)))
        self.started = []
        self.steps = []
        self.cancelled = []
        self.next_token = 1

    def start(self, item, limits):
        token = self.next_token
        self.next_token += 1
        self.started.append((token, item))
        return token

    def step(self, token, budget_bytes):
        self.steps.append((token, budget_bytes))
        return AssetWorkProgress(1, complete=True, decoded_image=self.image)

    def cancel(self, token):
        self.cancelled.append(token)


def budget(kib=4):
    return ResourceBudget(
        {ServiceClass.OS_CRITICAL: 36, ServiceClass.PRESENTATION_CONTROL: 15,
         ServiceClass.PRESENTATION_QUALITY: 9, ServiceClass.APP_INTERACTIVE: 30,
         ServiceClass.APP_BACKGROUND: 10},
        PresentationMode.FULL, 3, True, True, kib,
    )


def preparer(items, *, worker=None, limits=None, pipeline_limits=None):
    worker = worker or FakeWorker()
    decoder = AssetDecodeService(FakeDecoder())
    coordinator = AssetAsyncCoordinator(worker, decoder, limits=limits)
    value = PresentationAssetPreparer(
        AssetCatalog(tuple(items)), coordinator,
        ColorTransformService(CPUColorTransformer()), limits=pipeline_limits,
    )
    return value, coordinator, worker


def frame(item_ref, *, generation=1, scene_id="desktop", node_id="wallpaper"):
    return SceneFrame(scene_id, generation, (
        DrawCommand(node_id, Rect(0, 0, 20, 10), 0, 1.0, item_ref),
    ))


def test_begin_frame_resolves_exact_asset_ref_and_admits_one_async_lease():
    item = manifest()
    pipeline, coordinator, worker = preparer((item,))
    prepared = pipeline.begin_frame("shell", frame(ref(item)))
    assert prepared.status is FrameAssetStatus.PENDING
    assert tuple(prepared.handles) == ("wallpaper",)
    assert prepared.pending_nodes == ("wallpaper",)
    assert coordinator.lease_count == 1
    assert coordinator.queued_count == 1
    assert worker.started == []


def test_asset_ref_without_version_resolves_only_when_hash_match_is_unique():
    item = manifest()
    pipeline, _, _ = preparer((item,))
    legacy_ref = ref(item, version=None)
    prepared = pipeline.begin_frame("shell", frame(legacy_ref))
    assert prepared.status is FrameAssetStatus.PENDING


def test_asset_ref_without_version_is_rejected_when_hash_maps_to_multiple_versions():
    first = manifest(version="1")
    second = manifest(version="2")
    pipeline, coordinator, _ = preparer((first, second))
    prepared = pipeline.begin_frame("shell", frame(ref(first, version=None)))
    assert prepared.status is FrameAssetStatus.READY_WITH_FALLBACK
    assert prepared.fallbacks["wallpaper"].error_code == "AssetIntegrityError"
    assert coordinator.lease_count == 0


@pytest.mark.parametrize("override", [
    {"content_hash": "0" * 64},
    {"media_type": "image/jpeg"},
    {"byte_length": len(PAYLOAD) + 1},
    {"width": 3, "height": 1},
    {"color_space": "display-p3"},
    {"license_id": "MIT"},
    {"version": "missing"},
])
def test_asset_ref_claim_mismatch_fails_closed_before_async_admission(override):
    item = manifest()
    pipeline, coordinator, worker = preparer((item,))
    prepared = pipeline.begin_frame("shell", frame(ref(item, **override)))
    assert prepared.status is FrameAssetStatus.READY_WITH_FALLBACK
    assert prepared.fallbacks["wallpaper"].preserve_bounds
    assert prepared.fallbacks["wallpaper"].preserve_semantics
    assert coordinator.lease_count == 0
    assert worker.started == []


def test_frame_generation_must_be_positive_when_assets_are_present():
    item = manifest()
    pipeline, _, _ = preparer((item,))
    with pytest.raises(PresentationAssetPipelineError, match="positive generation"):
        pipeline.begin_frame("shell", frame(ref(item), generation=0))


def test_zero_budget_keeps_asset_pending_and_never_starts_worker():
    item = manifest()
    pipeline, coordinator, worker = preparer((item,))
    prepared = pipeline.begin_frame("shell", frame(ref(item)))
    report = pipeline.pump(budget(0))
    assert report.started_jobs == report.worker_steps == 0
    assert pipeline.poll_frame(prepared).status is FrameAssetStatus.PENDING
    assert worker.started == worker.steps == []
    assert coordinator.queued_count == 1


def test_ready_asset_is_color_converted_to_linear_srgb_premultiplied_working_space():
    item = manifest()
    pipeline, coordinator, _ = preparer((item,))
    prepared = pipeline.begin_frame("shell", frame(ref(item)))
    pipeline.pump(budget())
    ready = pipeline.poll_frame(prepared)
    assert ready.status is FrameAssetStatus.READY
    pixels = ready.assets["wallpaper"].pixels
    assert pixels.color_space is ColorSpaceId.LINEAR_SRGB
    assert pixels.alpha_mode is AlphaMode.PREMULTIPLIED
    assert pixels.rgba8[:4] == bytes((255, 0, 0, 255))
    assert pixels.rgba8[7] == 128
    assert ready.pending_nodes == ()
    assert coordinator.lease_count == 1


def test_unknown_decoded_color_space_becomes_explicit_fallback_not_guessed():
    item = manifest(color_space="mystery-space")
    worker = FakeWorker(DecodedImage(
        2, 1, bytes(8), source_color_space="mystery-space",
    ))
    pipeline, _, _ = preparer((item,), worker=worker)
    prepared = pipeline.begin_frame("shell", frame(ref(item)))
    pipeline.pump(budget())
    ready = pipeline.poll_frame(prepared)
    assert ready.status is FrameAssetStatus.READY_WITH_FALLBACK
    assert ready.fallbacks["wallpaper"].error_code == "ColorTransformError"
    assert ready.fallbacks["wallpaper"].alt_text == "wallpaper"


def test_manifest_source_color_space_mismatch_fails_before_color_transform():
    item = manifest(color_space="display-p3")
    worker = FakeWorker(DecodedImage(2, 1, bytes(8), source_color_space="srgb"))
    pipeline, _, _ = preparer((item,), worker=worker)
    prepared = pipeline.begin_frame("shell", frame(ref(item)))
    pipeline.pump(budget())
    ready = pipeline.poll_frame(prepared)
    assert ready.status is FrameAssetStatus.READY_WITH_FALLBACK
    assert ready.fallbacks["wallpaper"].error_code == "AssetIntegrityError"


def test_stale_generation_cannot_publish_prepared_pixels():
    item = manifest()
    pipeline, coordinator, _ = preparer((item,))
    old = pipeline.begin_frame("shell", frame(ref(item), generation=1))
    new = pipeline.begin_frame("shell", frame(ref(item), generation=2))
    assert old.status is FrameAssetStatus.PENDING
    assert new.status is FrameAssetStatus.PENDING
    assert pipeline.poll_frame(old).status is FrameAssetStatus.STALE
    assert coordinator.poll(next(iter(old.handles.values()))).status is AssetLoadStatus.STALE


def test_release_frame_releases_only_its_owned_handles():
    item = manifest()
    pipeline, coordinator, _ = preparer((item,))
    prepared = pipeline.begin_frame("shell", frame(ref(item)))
    assert pipeline.release_frame(prepared) == 1
    assert coordinator.lease_count == 0
    assert pipeline.release_frame(prepared) == 0


def test_duplicate_frame_asset_node_ids_are_rejected_before_lease_publication():
    item = manifest()
    pipeline, coordinator, _ = preparer((item,))
    command = DrawCommand("same", Rect(0, 0, 1, 1), 0, 1.0, ref(item))
    duplicate = SceneFrame("desktop", 1, (command, command))
    with pytest.raises(PresentationAssetPipelineError, match="node IDs must be unique"):
        pipeline.begin_frame("shell", duplicate)
    assert coordinator.lease_count == 0


def test_frame_prepared_pixel_budget_fails_excess_assets_to_explicit_fallback():
    first = manifest("first")
    second = manifest("second")
    pipeline, coordinator, worker = preparer(
        (first, second),
        pipeline_limits=PresentationAssetLimits(
            max_assets_per_frame=4, max_prepared_bytes_per_frame=8,
        ),
    )
    scene = SceneFrame("desktop", 1, (
        DrawCommand("first", Rect(0, 0, 2, 1), 0, 1.0, ref(first)),
        DrawCommand("second", Rect(2, 0, 2, 1), 1, 1.0, ref(second)),
    ))
    prepared = pipeline.begin_frame("shell", scene)
    assert prepared.status is FrameAssetStatus.PENDING
    assert tuple(prepared.handles) == ("first",)
    assert prepared.fallbacks["second"].error_code == "AssetBudgetExceeded"
    assert coordinator.lease_count == 1
    pipeline.pump(budget())
    ready = pipeline.poll_frame(prepared)
    assert ready.status is FrameAssetStatus.READY_WITH_FALLBACK
    assert len(ready.assets) == 1


def test_frame_asset_count_budget_rejects_before_any_lease_or_generation_change():
    first = manifest("first")
    second = manifest("second")
    pipeline, coordinator, worker = preparer(
        (first, second),
        pipeline_limits=PresentationAssetLimits(max_assets_per_frame=1),
    )
    scene = SceneFrame("desktop", 1, (
        DrawCommand("first", Rect(0, 0, 2, 1), 0, 1.0, ref(first)),
        DrawCommand("second", Rect(2, 0, 2, 1), 1, 1.0, ref(second)),
    ))
    with pytest.raises(PresentationAssetPipelineError, match="asset count"):
        pipeline.begin_frame("shell", scene)
    assert coordinator.lease_count == 0
    assert coordinator.scene_generation_count == 0
    assert worker.started == []


def test_unknown_dimension_manifest_uses_decoder_maximum_for_frame_preflight():
    item = AssetManifest(
        "unknown-size", "1", DIGEST, "image/png", len(PAYLOAD), LICENSE,
        color_space="srgb",
    )
    pipeline, coordinator, _ = preparer(
        (item,), pipeline_limits=PresentationAssetLimits(
            max_assets_per_frame=4, max_prepared_bytes_per_frame=8,
        ),
    )
    prepared = pipeline.begin_frame("shell", frame(ref(item, width=None, height=None)))
    assert prepared.status is FrameAssetStatus.READY_WITH_FALLBACK
    assert prepared.fallbacks["wallpaper"].error_code == "AssetBudgetExceeded"
    assert coordinator.lease_count == 0


def test_all_fallback_new_generation_stales_prior_asset_work():
    item = manifest()
    pipeline, coordinator, _ = preparer((item,))
    old = pipeline.begin_frame("shell", frame(ref(item), generation=1))
    bad_ref = ref(item, content_hash="0" * 64)
    fallback_frame = pipeline.begin_frame("shell", frame(bad_ref, generation=2))
    assert fallback_frame.status is FrameAssetStatus.READY_WITH_FALLBACK
    assert pipeline.poll_frame(old).status is FrameAssetStatus.STALE
    assert coordinator.lease_count == 0


def test_asset_free_new_generation_fences_older_asset_jobs():
    item = manifest()
    pipeline, coordinator, _ = preparer((item,))
    old = pipeline.begin_frame("shell", frame(ref(item), generation=1))
    empty_frame = SceneFrame("desktop", 2, ())
    prepared = pipeline.begin_frame("shell", empty_frame)
    assert prepared.status is FrameAssetStatus.READY
    assert pipeline.poll_frame(old).status is FrameAssetStatus.STALE
    assert coordinator.lease_count == 0


def test_coordinator_capacity_backpressure_does_not_stale_last_admitted_frame():
    first = manifest("first")
    second = manifest("second")
    pipeline, coordinator, _ = preparer(
        (first, second),
        limits=AssetAsyncLimits(max_pending_jobs=1, max_retained_jobs=1, max_inflight=1),
    )
    old = pipeline.begin_frame("shell", frame(ref(first), generation=1))
    blocked = pipeline.begin_frame("shell", frame(ref(second), generation=2))
    assert blocked.status is FrameAssetStatus.BACKPRESSURED
    assert coordinator.lease_count == 1
    assert coordinator.scene_generation_count == 1
    assert pipeline.poll_frame(old).status is FrameAssetStatus.PENDING
    assert pipeline.poll_frame(blocked) is blocked

    pipeline.release_frame(old)
    retried = pipeline.begin_frame("shell", frame(ref(second), generation=2))
    assert retried.status is FrameAssetStatus.PENDING
    assert pipeline.poll_frame(old).status is FrameAssetStatus.STALE


def test_partial_frame_admission_keeps_successful_assets_and_marks_capacity_fallback():
    first = manifest("first")
    second = manifest("second")
    pipeline, coordinator, _ = preparer(
        (first, second),
        limits=AssetAsyncLimits(max_pending_jobs=1, max_retained_jobs=2, max_inflight=1),
    )
    scene = SceneFrame("desktop", 1, (
        DrawCommand("first", Rect(0, 0, 2, 1), 0, 1.0, ref(first)),
        DrawCommand("second", Rect(2, 0, 2, 1), 1, 1.0, ref(second)),
    ))
    prepared = pipeline.begin_frame("shell", scene)
    assert prepared.status is FrameAssetStatus.PENDING
    assert tuple(prepared.handles) == ("first",)
    assert prepared.fallbacks["second"].error_code == "AssetAsyncCapacityError"
    assert coordinator.lease_count == 1
    pipeline.pump(budget())
    ready = pipeline.poll_frame(prepared)
    assert ready.status is FrameAssetStatus.READY_WITH_FALLBACK
    assert tuple(ready.assets) == ("first",)
    assert tuple(ready.fallbacks) == ("second",)
