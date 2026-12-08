import hashlib
from dataclasses import FrozenInstanceError

import pytest

from runtime.asset_async import (
    AssetAsyncCoordinator, AssetAsyncError, AssetAsyncLimits, AssetAsyncStaleError,
    AssetLoadStatus, AssetWorkProgress,
)
from runtime.asset_decode import (
    AssetDecodeService, DecodeLimits, DecodedImage,
)
from runtime.assets import (
    AssetBudgetExceeded, AssetIntegrityError, AssetManifest,
    LicenseProvenance, LicenseStatus,
)
from runtime.resource_priority import PresentationMode, ResourceBudget, ServiceClass


PAYLOAD = b"fake-png-bytes"
DIGEST = hashlib.sha256(PAYLOAD).hexdigest()
LICENSE = LicenseProvenance(
    "CC0", "CC0", LicenseStatus.APPROVED, creator="fixture",
    source_uri="urn:fixture", review_record_id="review:fixture",
)


def manifest(asset_id="asset", *, alt_text="A fixture image", width=2, height=1):
    return AssetManifest(asset_id, "1", DIGEST, "image/png", len(PAYLOAD), LICENSE,
                         width=width, height=height, alt_text=alt_text)


def budget(kib=4):
    return ResourceBudget(
        {ServiceClass.OS_CRITICAL: 36, ServiceClass.PRESENTATION_CONTROL: 15,
         ServiceClass.PRESENTATION_QUALITY: 9, ServiceClass.APP_INTERACTIVE: 30,
         ServiceClass.APP_BACKGROUND: 10},
        PresentationMode.FULL, 3, True, True, kib,
    )


class FakeDecoder:
    def __init__(self, limits=None):
        self.limits = limits or DecodeLimits()

    def decode(self, request, limits):
        return DecodedImage(2, 1, bytes(8))


class FakeWorker:
    def __init__(self, results=None, *, start_error=None):
        self.results = list(results or [])
        self.start_error = start_error
        self.started = []
        self.steps = []
        self.cancelled = []
        self._next = 1

    def start(self, item, limits):
        if self.start_error:
            raise self.start_error
        token = self._next
        self._next += 1
        self.started.append((token, item, limits))
        return token

    def step(self, token, budget_bytes):
        self.steps.append((token, budget_bytes))
        if self.results:
            result = self.results.pop(0)
            return result(token, budget_bytes) if callable(result) else result
        return AssetWorkProgress(0, complete=True, decoded_image=DecodedImage(2, 1, bytes(8)))

    def cancel(self, token):
        self.cancelled.append(token)


def coordinator(worker=None, *, limits=None, decoder_limits=None):
    worker = worker or FakeWorker()
    decoder = AssetDecodeService(FakeDecoder(decoder_limits))
    return AssetAsyncCoordinator(worker, decoder, limits=limits), worker


def submit(c, item=None, *, scene="scene", generation=1, consumer="consumer"):
    return c.submit(item or manifest(), scene_id=scene,
                    scene_generation=generation, consumer_id=consumer)


def test_submit_coalesces_identical_manifest_and_reserves_once():
    c, _ = coordinator()
    a = submit(c)
    b = submit(c, scene="scene-2", consumer="consumer-2")
    assert a.key == b.key
    assert a.request_id != b.request_id
    assert c.queued_count == 1
    assert c.lease_count == 2
    assert c.reserved_encoded_bytes == len(PAYLOAD)
    assert c.reserved_decoded_bytes == 8


def test_same_key_with_different_manifest_metadata_is_rejected():
    c, _ = coordinator()
    submit(c)
    with pytest.raises(AssetIntegrityError, match="rebound"):
        submit(c, manifest(alt_text="different alt text"), consumer="second")
    assert c.lease_count == 1
    assert c.queued_count == 1


def test_capacity_backpressure_happens_before_job_publication():
    c, _ = coordinator(limits=AssetAsyncLimits(
        max_pending_jobs=1, max_retained_jobs=1, max_inflight=1,
        max_leases_per_asset=1, max_total_encoded_bytes=100,
        max_total_decoded_bytes=100,
    ))
    submit(c, manifest("one"))
    with pytest.raises(AssetBudgetExceeded, match="pending asset job"):
        submit(c, manifest("two"))
    assert c.retained_job_count == 1
    assert c.queued_count == 1
    assert c.lease_count == 1


def test_encoded_and_decoded_reservations_are_preflighted():
    c, _ = coordinator(limits=AssetAsyncLimits(
        max_pending_jobs=2, max_retained_jobs=2, max_inflight=1,
        max_total_encoded_bytes=4, max_total_decoded_bytes=7,
    ))
    with pytest.raises(AssetBudgetExceeded, match="encoded"):
        submit(c)
    assert c.retained_job_count == 0
    c, _ = coordinator(limits=AssetAsyncLimits(
        max_pending_jobs=2, max_retained_jobs=2, max_inflight=1,
        max_total_encoded_bytes=100, max_total_decoded_bytes=7,
    ))
    with pytest.raises(AssetBudgetExceeded, match="decoded"):
        submit(c)
    assert c.retained_job_count == 0


def test_lease_limit_is_enforced_without_duplicate_reservation():
    c, _ = coordinator(limits=AssetAsyncLimits(max_leases_per_asset=1))
    submit(c)
    with pytest.raises(AssetBudgetExceeded, match="lease count"):
        submit(c, consumer="second")
    assert c.lease_count == 1


def test_releasing_one_shared_lease_does_not_cancel_work():
    c, worker = coordinator()
    a = submit(c)
    b = submit(c, scene="scene-2")
    assert c.release(a)
    assert worker.cancelled == []
    assert c.poll(a).status is AssetLoadStatus.CANCELLED
    assert c.poll(b).status is AssetLoadStatus.PENDING
    assert c.lease_count == 1


def test_final_lease_release_cancels_running_worker_and_releases_all_reservations():
    worker = FakeWorker([lambda token, cap: AssetWorkProgress(0)])
    c, worker = coordinator(worker)
    handle = submit(c)
    c.pump(budget())
    assert c.inflight_count == 1
    assert c.release(handle)
    assert worker.cancelled == [1]
    assert c.snapshot() == {
        "queued_jobs": 0, "inflight_jobs": 0, "retained_jobs": 0,
        "leases": 0, "reserved_encoded_bytes": 0, "reserved_decoded_bytes": 0,
        "scene_generation_slots": 1,
    }


def test_final_queued_lease_release_retires_without_starting_worker():
    c, worker = coordinator()
    handle = submit(c)
    assert c.release(handle)
    c.pump(budget())
    assert worker.started == []
    assert c.retained_job_count == 0


def test_generation_advance_releases_old_scene_leases_and_fences_poll():
    c, _ = coordinator()
    old = submit(c, generation=1)
    assert c.advance_scene_generation("scene", 2) == 1
    outcome = c.poll(old)
    assert outcome.status is AssetLoadStatus.STALE
    assert outcome.fallback.error_code == "STALE"
    assert c.lease_count == 0


def test_older_generation_request_is_rejected():
    c, _ = coordinator()
    submit(c, generation=3)
    with pytest.raises(AssetAsyncStaleError):
        submit(c, generation=2, consumer="old")


def test_generation_advance_keeps_shared_job_for_other_scene():
    c, worker = coordinator()
    stale = submit(c, scene="scene-a", generation=1)
    current = submit(c, scene="scene-b", generation=1)
    c.advance_scene_generation("scene-a", 2)
    assert c.poll(stale).status is AssetLoadStatus.STALE
    assert c.poll(current).status is AssetLoadStatus.PENDING
    c.pump(budget())
    assert c.poll(current).status is AssetLoadStatus.READY
    assert worker.cancelled == []


def test_zero_budget_does_not_start_or_step_worker():
    c, worker = coordinator()
    submit(c)
    report = c.pump(budget(0))
    assert report.started_jobs == report.worker_steps == 0
    assert worker.started == worker.steps == []
    assert c.queued_count == 1


def test_worker_step_receives_minimum_of_tick_and_per_step_budgets():
    worker = FakeWorker([lambda token, cap: AssetWorkProgress(cap)])
    c, _ = coordinator(worker, limits=AssetAsyncLimits(max_step_bytes=1024))
    submit(c)
    c.pump(budget(1))
    assert worker.steps == [(1, 1024)]


def test_worker_overconsumption_fails_closed_and_releases_reservations():
    worker = FakeWorker([lambda token, cap: AssetWorkProgress(cap + 1)])
    c, _ = coordinator(worker, limits=AssetAsyncLimits(max_step_bytes=1024))
    handle = submit(c)
    c.pump(budget(1))
    outcome = c.poll(handle)
    assert outcome.status is AssetLoadStatus.FAILED
    assert outcome.error_code == "WORKER_STEP_FAILED"
    assert outcome.fallback.preserve_bounds and outcome.fallback.preserve_semantics
    assert outcome.fallback.alt_text == "A fixture image"
    assert c.reserved_encoded_bytes == c.reserved_decoded_bytes == 0


def test_worker_start_failure_is_observable_and_fallback_preserves_alt_text():
    c, _ = coordinator(FakeWorker(start_error=RuntimeError("start failed")))
    handle = submit(c)
    report = c.pump(budget())
    outcome = c.poll(handle)
    assert report.failed_jobs == 1
    assert outcome.status is AssetLoadStatus.FAILED
    assert outcome.fallback.alt_text == "A fixture image"
    assert "start failed" in outcome.fallback.reason


def test_worker_reported_failure_releases_capacity_and_keeps_failure_until_release():
    worker = FakeWorker([AssetWorkProgress(5, complete=True, error_code="BAD_DATA",
                                           error_message="bad payload")])
    c, _ = coordinator(worker)
    handle = submit(c)
    c.pump(budget())
    outcome = c.poll(handle)
    assert outcome.status is AssetLoadStatus.FAILED
    assert outcome.error_code == "BAD_DATA"
    assert outcome.fallback.reason == "bad payload"
    assert c.retained_job_count == 1
    assert c.reserved_encoded_bytes == c.reserved_decoded_bytes == 0
    c.release(handle)
    assert c.retained_job_count == 0


def test_invalid_worker_progress_type_fails_closed():
    c, _ = coordinator(FakeWorker([lambda token, cap: object()]))
    handle = submit(c)
    c.pump(budget())
    assert c.poll(handle).status is AssetLoadStatus.FAILED


def test_valid_completion_is_published_only_after_decoder_validation():
    c, _ = coordinator()
    handle = submit(c)
    report = c.pump(budget())
    outcome = c.poll(handle)
    assert report.completed_jobs == 1
    assert c.pump(budget()).completed_jobs == 0
    assert outcome.status is AssetLoadStatus.READY
    assert outcome.decoded_image.width == 2
    assert outcome.fallback is None
    assert c.reserved_encoded_bytes == 0
    assert c.reserved_decoded_bytes == 8


def test_invalid_decoded_completion_never_becomes_ready():
    worker = FakeWorker([AssetWorkProgress(
        8, complete=True, decoded_image=DecodedImage(1, 1, bytes(4)),
    )])
    c, _ = coordinator(worker)
    handle = submit(c)
    c.pump(budget())
    outcome = c.poll(handle)
    assert outcome.status is AssetLoadStatus.FAILED
    assert outcome.error_code == "AssetIntegrityError"


def test_shared_job_is_ready_for_each_live_lease_but_not_stale_lease():
    c, _ = coordinator()
    stale = submit(c, scene="scene-a")
    current = submit(c, scene="scene-b")
    c.advance_scene_generation("scene-a", 2)
    c.pump(budget())
    assert c.poll(stale).status is AssetLoadStatus.STALE
    assert c.poll(current).status is AssetLoadStatus.READY


def test_ready_payload_and_metadata_are_retained_only_while_leased():
    c, _ = coordinator()
    handle = submit(c)
    c.pump(budget())
    assert c.reserved_decoded_bytes == 8
    c.release(handle)
    assert c.reserved_decoded_bytes == 0
    assert c.retained_job_count == 0


def test_pump_step_count_is_bounded_per_tick():
    worker = FakeWorker([lambda token, cap: AssetWorkProgress(0) for _ in range(4)])
    c, _ = coordinator(worker, limits=AssetAsyncLimits(max_steps_per_tick=1))
    handles = [submit(c, manifest(f"asset-{i}")) for i in range(4)]
    report = c.pump(budget())
    assert report.worker_steps == 1
    assert len(worker.steps) == 1
    assert sum(c.poll(h).status is AssetLoadStatus.PENDING for h in handles) == 4


def test_running_jobs_are_visited_in_rotating_order_across_ticks():
    worker = FakeWorker([lambda token, cap: AssetWorkProgress(0) for _ in range(4)])
    c, _ = coordinator(worker, limits=AssetAsyncLimits(max_steps_per_tick=2))
    for i in range(3):
        submit(c, manifest(f"asset-{i}"))
    c.pump(budget())
    first_tick = [token for token, _ in worker.steps]
    c.pump(budget())
    second_tick = [token for token, _ in worker.steps[2:]]
    assert first_tick == [1, 2]
    assert second_tick == [3, 1]


def test_terminal_failure_can_be_retried_after_all_old_leases_release():
    worker = FakeWorker([AssetWorkProgress(0, complete=True, error_code="NOPE"),
                         lambda token, cap: AssetWorkProgress(0, complete=True,
                             decoded_image=DecodedImage(2, 1, bytes(8)))])
    c, _ = coordinator(worker)
    first = submit(c)
    c.pump(budget())
    assert c.poll(first).status is AssetLoadStatus.FAILED
    c.release(first)
    second = submit(c)
    c.pump(budget())
    assert c.poll(second).status is AssetLoadStatus.READY


def test_handle_and_outcome_are_immutable():
    c, _ = coordinator()
    handle = submit(c)
    with pytest.raises(FrozenInstanceError):
        handle.scene_generation = 99
    outcome = c.poll(handle)
    with pytest.raises(FrozenInstanceError):
        outcome.status = AssetLoadStatus.READY


def test_scene_generation_registry_is_bounded_and_explicitly_releasable():
    worker = FakeWorker()
    queue, worker = coordinator(worker, limits=AssetAsyncLimits(
        max_scene_generations=1,
    ))
    handle = queue.submit(manifest(), scene_id="scene-a", scene_generation=1,
                          consumer_id="asset")
    with pytest.raises(AssetBudgetExceeded, match="scene generation registry"):
        queue.submit(manifest("other"), scene_id="scene-b", scene_generation=1,
                     consumer_id="asset")
    with pytest.raises(AssetAsyncError, match="leases remain"):
        queue.forget_scene("scene-a")
    assert queue.release(handle)
    assert queue.forget_scene("scene-a")
    assert queue.scene_generation_count == 0
    queue.submit(manifest("other"), scene_id="scene-b", scene_generation=1,
                 consumer_id="asset")


def test_failed_admission_does_not_consume_new_scene_generation_slot():
    c, _ = coordinator(limits=AssetAsyncLimits(
        max_pending_jobs=1, max_retained_jobs=1, max_inflight=1,
        max_scene_generations=4,
    ))
    submit(c, manifest("first"), scene="scene-a")
    with pytest.raises(AssetBudgetExceeded, match="pending asset job"):
        submit(c, manifest("second"), scene="scene-b")
    assert c.scene_generation_count == 1
    assert c.lease_count == 1


def test_failed_admission_for_existing_scene_does_not_advance_generation_or_release_old_lease():
    c, _ = coordinator(limits=AssetAsyncLimits(
        max_pending_jobs=1, max_retained_jobs=1, max_inflight=1,
        max_scene_generations=4,
    ))
    old = submit(c, manifest("first"), scene="scene-a", generation=1)
    with pytest.raises(AssetBudgetExceeded, match="pending asset job"):
        submit(c, manifest("second"), scene="scene-a", generation=2)
    assert c.poll(old).status is AssetLoadStatus.PENDING
    assert c.lease_count == 1
    assert c.scene_generation_count == 1


def test_new_generation_same_asset_keeps_coalesced_job_alive_after_old_lease_fence():
    c, worker = coordinator()
    old = submit(c, manifest("same"), scene="scene-a", generation=1)
    new = submit(c, manifest("same"), scene="scene-a", generation=2,
                 consumer="new-frame")
    assert c.poll(old).status is AssetLoadStatus.STALE
    assert c.poll(new).status is AssetLoadStatus.PENDING
    assert c.lease_count == 1
    assert c.retained_job_count == 1
    c.pump(budget())
    assert c.poll(new).status is AssetLoadStatus.READY
    assert len(worker.started) == 1


def test_worker_callback_serializes_concurrent_submit_and_snapshot_reads():
    import threading
    import time

    entered = threading.Event()
    release_worker = threading.Event()
    class BlockingWorker(FakeWorker):
        def step(self, token, budget_bytes):
            entered.set()
            assert release_worker.wait(1)
            return AssetWorkProgress(0)

    c, _ = coordinator(BlockingWorker())
    submit(c)
    pump_thread = threading.Thread(target=lambda: c.pump(budget()))
    pump_thread.start()
    assert entered.wait(1)
    submitted = threading.Event()
    second = manifest("second")
    submit_thread = threading.Thread(target=lambda: (c.submit(
        second, scene_id="scene-2", scene_generation=1, consumer_id="consumer"),
        submitted.set()))
    submit_thread.start()
    time.sleep(0.02)
    assert not submitted.is_set()
    release_worker.set()
    pump_thread.join(1)
    submit_thread.join(1)
    assert submitted.is_set()
    assert c.snapshot()["retained_jobs"] == 2
