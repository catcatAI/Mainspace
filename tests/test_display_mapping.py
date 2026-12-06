"""Explicit pure in-memory tests for W4.11-D3C1 DisplayMapping provider."""
from dataclasses import FrozenInstanceError, replace

import pytest

from runtime.spatial_contracts import DisplayMappingRef, LogicalRect
from runtime.display_mapping import (
    DisplayMappingDescriptor, DisplayMappingError, DisplayMappingLimits,
    DisplayMappingOperation, DisplayMappingProvider, DisplayMappingRequestRef,
    DisplayMappingStatus, DisplaySafeInsets, display_mapping_fingerprint,
)


OWNER = "display-mapping-provider"
SOURCE = "os-display-capability-source"
_SEQUENCE = 0


def make_provider(*, max_displays=4, max_receipts=16, max_sources=4):
    return DisplayMappingProvider(
        owner_id=OWNER, trusted_source_owner=SOURCE,
        limits=DisplayMappingLimits(max_displays=max_displays,
                                    max_receipts=max_receipts,
                                    max_sources=max_sources),
    )


def descriptor(display_id="display-1", *, space_id="logical-space-1",
               width=1920.0, height=1080.0, scale=(1, 1), rotation=0,
               insets=None):
    return DisplayMappingDescriptor(
        display_id, space_id, width, height, scale[0], scale[1], rotation,
        insets or DisplaySafeInsets(),
    )


def request(operation, display_id, desc=None, *, name=None, source_generation=1,
            source_revision=1, target_generation=1, sequence=None,
            source_owner=SOURCE, fingerprint=None, idempotency_key=None):
    global _SEQUENCE
    _SEQUENCE += 1
    seq = _SEQUENCE if sequence is None else sequence
    return DisplayMappingRequestRef(
        request_id=f"request-{name or _SEQUENCE}",
        source_owner=source_owner,
        source_generation=source_generation,
        source_revision=source_revision,
        target_owner=OWNER,
        target_generation=target_generation,
        request_sequence=seq,
        idempotency_key=idempotency_key or f"idem-{name or _SEQUENCE}",
        fingerprint=fingerprint or display_mapping_fingerprint(operation, display_id, desc),
        operation=operation,
        display_id=display_id,
    )


def publish(provider, desc, **kwargs):
    req = request(DisplayMappingOperation.PUBLISH, desc.display_id, desc, **kwargs)
    return req, provider.publish(req, desc)


def invalidate(provider, display_id="display-1", **kwargs):
    req = request(DisplayMappingOperation.INVALIDATE, display_id, **kwargs)
    return req, provider.invalidate(req)


def test_empty_provider_has_immutable_empty_snapshot():
    provider = make_provider()
    state = provider.snapshot()
    assert state.owner_id == OWNER
    assert state.revision == 0
    assert state.snapshots == ()
    assert provider.get_mapping("display-1") is None
    with pytest.raises(FrozenInstanceError):
        state.revision = 4


def test_publish_creates_shared_mapping_ref_and_logical_rects():
    provider = make_provider()
    desc = descriptor()
    _, result = publish(provider, desc)
    mapping = result.snapshot
    assert result.status == DisplayMappingStatus.ACCEPTED
    assert type(mapping.ref) is DisplayMappingRef
    assert mapping.ref == DisplayMappingRef(OWNER, "display-1", 1)
    assert type(mapping.viewport) is LogicalRect
    assert mapping.viewport == LogicalRect("logical-space-1", 0, 0, 1920, 1080, mapping.ref)
    assert mapping.safe_area == mapping.viewport
    assert mapping.available is True
    assert mapping.owner_generation == 1
    assert mapping.revision == 1


def test_safe_insets_derive_available_logical_bounds():
    provider = make_provider()
    desc = descriptor(insets=DisplaySafeInsets(top=24, right=10, bottom=30, left=20))
    _, result = publish(provider, desc)
    assert result.snapshot.safe_area == LogicalRect(
        "logical-space-1", 20, 24, 1890, 1026, result.snapshot.ref
    )


def test_scale_and_rotation_are_explicit_not_inferred():
    provider = make_provider()
    desc = descriptor(scale=(3, 2), rotation=90)
    _, result = publish(provider, desc)
    assert result.snapshot.descriptor.scale_numerator == 3
    assert result.snapshot.descriptor.scale_denominator == 2
    assert result.snapshot.descriptor.rotation == 90
    assert not hasattr(result.snapshot.descriptor, "dpi")
    assert not hasattr(result.snapshot.descriptor, "pixel_width")


def test_identical_publish_is_duplicate_without_generation_or_revision_change():
    provider = make_provider()
    desc = descriptor()
    publish(provider, desc)
    _, result = publish(provider, desc)
    assert result.status == DisplayMappingStatus.DUPLICATE
    assert result.provider_revision == 1
    assert result.snapshot.ref.generation == 1
    assert provider.snapshot().revision == 1


def test_changed_descriptor_advances_mapping_generation_and_revision():
    provider = make_provider()
    _, first = publish(provider, descriptor())
    _, second = publish(provider, descriptor(width=1600))
    assert second.status == DisplayMappingStatus.ACCEPTED
    assert second.snapshot.ref.generation == first.snapshot.ref.generation + 1
    assert second.provider_revision == first.provider_revision + 1


def test_invalidation_advances_generation_and_fences_old_ref():
    provider = make_provider()
    _, published = publish(provider, descriptor())
    _, result = invalidate(provider)
    assert result.status == DisplayMappingStatus.ACCEPTED
    assert result.snapshot.available is False
    assert result.snapshot.ref.generation == published.snapshot.ref.generation + 1
    assert result.snapshot.revision == 2
    assert result.snapshot.viewport.mapping == result.snapshot.ref


def test_republish_after_invalidation_advances_generation_again():
    provider = make_provider()
    publish(provider, descriptor())
    invalidate(provider)
    _, result = publish(provider, descriptor())
    assert result.snapshot.available is True
    assert result.snapshot.ref.generation == 3
    assert result.provider_revision == 3


def test_invalidate_unknown_display_rejects_without_mutation():
    provider = make_provider()
    before = provider.snapshot()
    _, result = invalidate(provider, "missing")
    assert result.status == DisplayMappingStatus.REJECTED
    assert provider.snapshot() == before


def test_repeated_invalidation_is_duplicate():
    provider = make_provider()
    publish(provider, descriptor())
    invalidate(provider)
    _, result = invalidate(provider)
    assert result.status == DisplayMappingStatus.DUPLICATE
    assert result.provider_revision == 2


def test_multiple_displays_have_independent_generations():
    provider = make_provider()
    _, first = publish(provider, descriptor("display-1"))
    _, second = publish(provider, descriptor("display-2"))
    _, changed = publish(provider, descriptor("display-1", width=1600))
    assert first.snapshot.ref.generation == 1
    assert second.snapshot.ref.generation == 1
    assert changed.snapshot.ref.generation == 2
    assert provider.snapshot().revision == 3


def test_display_capacity_counts_unavailable_tombstones():
    provider = make_provider(max_displays=1)
    publish(provider, descriptor("display-1"))
    invalidate(provider, "display-1")
    before = provider.snapshot()
    _, result = publish(provider, descriptor("display-2"))
    assert result.status == DisplayMappingStatus.REJECTED
    assert provider.snapshot() == before


def test_publish_rejects_mismatched_request_and_descriptor_display_ids():
    provider = make_provider()
    desc = descriptor("display-1")
    req = replace(request(DisplayMappingOperation.PUBLISH, "display-1", desc),
                  display_id="display-2")
    before = provider.snapshot()
    result = provider.publish(req, desc)
    assert result.status == DisplayMappingStatus.REJECTED
    assert provider.snapshot() == before


def test_foreign_source_rejected():
    provider = make_provider()
    desc = descriptor()
    req = request(DisplayMappingOperation.PUBLISH, desc.display_id, desc,
                  source_owner="untrusted-app")
    before = provider.snapshot()
    result = provider.publish(req, desc)
    assert result.status == DisplayMappingStatus.REJECTED
    assert provider.snapshot() == before


def test_stale_source_generation_rejected():
    provider = make_provider()
    desc = descriptor()
    req = request(DisplayMappingOperation.PUBLISH, desc.display_id, desc,
                  source_generation=2)
    assert provider.publish(req, desc).status == DisplayMappingStatus.REJECTED


def test_stale_target_generation_rejected():
    provider = make_provider()
    desc = descriptor()
    req = request(DisplayMappingOperation.PUBLISH, desc.display_id, desc,
                  target_generation=2)
    assert provider.publish(req, desc).status == DisplayMappingStatus.REJECTED


def test_unsupported_contract_version_rejected():
    provider = make_provider()
    desc = descriptor()
    req = replace(request(DisplayMappingOperation.PUBLISH, desc.display_id, desc),
                  contract_version="display-mapping/2")
    assert provider.publish(req, desc).status == DisplayMappingStatus.REJECTED


def test_wrong_operation_rejected():
    provider = make_provider()
    desc = descriptor()
    req = request(DisplayMappingOperation.INVALIDATE, desc.display_id)
    before = provider.snapshot()
    result = provider.publish(req, desc)
    assert result.status == DisplayMappingStatus.REJECTED
    assert provider.snapshot() == before


def test_fingerprint_mismatch_rejected():
    provider = make_provider()
    desc = descriptor()
    req = request(DisplayMappingOperation.PUBLISH, desc.display_id, desc,
                  fingerprint="forged-fingerprint")
    before = provider.snapshot()
    result = provider.publish(req, desc)
    assert result.status == DisplayMappingStatus.REJECTED
    assert provider.snapshot() == before


def test_payload_change_requires_matching_fingerprint():
    provider = make_provider()
    desc = descriptor()
    req = request(DisplayMappingOperation.PUBLISH, desc.display_id, desc)
    changed = descriptor(width=1600)
    before = provider.snapshot()
    result = provider.publish(req, changed)
    assert result.status == DisplayMappingStatus.REJECTED
    assert provider.snapshot() == before


def test_exact_idempotency_retry_returns_original_receipt():
    provider = make_provider()
    desc = descriptor()
    req = request(DisplayMappingOperation.PUBLISH, desc.display_id, desc)
    first = provider.publish(req, desc)
    second = provider.publish(req, desc)
    assert first.status == DisplayMappingStatus.ACCEPTED
    assert second.status == DisplayMappingStatus.DUPLICATE
    assert second.snapshot == first.snapshot
    assert provider.snapshot().revision == 1


def test_idempotency_key_reuse_with_different_request_identity_rejects():
    provider = make_provider()
    desc = descriptor()
    req = request(DisplayMappingOperation.PUBLISH, desc.display_id, desc,
                  idempotency_key="shared-key")
    provider.publish(req, desc)
    altered = replace(req, request_id="different-request")
    result = provider.publish(altered, desc)
    assert result.status == DisplayMappingStatus.REJECTED
    assert provider.snapshot().revision == 1


def test_request_sequence_replay_rejected():
    provider = make_provider()
    desc = descriptor()
    req = request(DisplayMappingOperation.PUBLISH, desc.display_id, desc, sequence=5)
    provider.publish(req, desc)
    replay = replace(req, request_id="replay", idempotency_key="new-key")
    assert provider.publish(replay, desc).status == DisplayMappingStatus.REJECTED


def test_lower_request_sequence_rejected():
    provider = make_provider()
    first = descriptor("display-1")
    req1 = request(DisplayMappingOperation.PUBLISH, first.display_id, first, sequence=9)
    provider.publish(req1, first)
    second = descriptor("display-2")
    req2 = request(DisplayMappingOperation.PUBLISH, second.display_id, second, sequence=8)
    assert provider.publish(req2, second).status == DisplayMappingStatus.REJECTED




def test_stale_source_snapshot_revision_rejected():
    provider = make_provider()
    first = descriptor("display-1")
    req1 = request(DisplayMappingOperation.PUBLISH, first.display_id, first,
                   sequence=1, source_revision=12)
    provider.publish(req1, first)
    second = descriptor("display-2")
    req2 = request(DisplayMappingOperation.PUBLISH, second.display_id, second,
                   sequence=2, source_revision=11)
    before = provider.snapshot()
    result = provider.publish(req2, second)
    assert result.status == DisplayMappingStatus.REJECTED
    assert provider.snapshot() == before


def test_same_source_snapshot_revision_can_authorize_distinct_sequenced_requests():
    provider = make_provider()
    first = descriptor("display-1")
    req1 = request(DisplayMappingOperation.PUBLISH, first.display_id, first,
                   sequence=1, source_revision=7)
    assert provider.publish(req1, first).status == DisplayMappingStatus.ACCEPTED
    second = descriptor("display-2")
    req2 = request(DisplayMappingOperation.PUBLISH, second.display_id, second,
                   sequence=2, source_revision=7)
    assert provider.publish(req2, second).status == DisplayMappingStatus.ACCEPTED


def test_receipt_eviction_does_not_remove_replay_cursor():
    provider = make_provider(max_receipts=1)
    first = descriptor("display-1")
    req1 = request(DisplayMappingOperation.PUBLISH, first.display_id, first, sequence=1)
    provider.publish(req1, first)
    second = descriptor("display-2")
    req2 = request(DisplayMappingOperation.PUBLISH, second.display_id, second, sequence=2)
    provider.publish(req2, second)
    replay = replace(req1, request_id="replayed", idempotency_key="replay-key")
    assert provider.publish(replay, first).status == DisplayMappingStatus.REJECTED


def test_receipt_capacity_is_bounded():
    provider = make_provider(max_receipts=2)
    for index in range(3):
        desc = descriptor(f"display-{index}")
        publish(provider, desc)
    assert len(provider.snapshot().receipts) == 2


def test_owner_generation_update_is_monotonic_and_revisions_snapshots():
    provider = make_provider()
    publish(provider, descriptor())
    state = provider.update_owner_generation(source_owner=OWNER, generation=2)
    assert state.owner_generation == 2
    assert state.revision == 2
    assert state.snapshots[0].owner_generation == 2
    assert state.snapshots[0].revision == 2
    with pytest.raises(DisplayMappingError):
        provider.update_owner_generation(source_owner=OWNER, generation=2)


def test_foreign_owner_generation_update_rejected():
    provider = make_provider()
    with pytest.raises(DisplayMappingError):
        provider.update_owner_generation(source_owner="other", generation=2)


def test_trusted_source_generation_update_fences_old_requests():
    provider = make_provider()
    desc = descriptor()
    old = request(DisplayMappingOperation.PUBLISH, desc.display_id, desc, sequence=1)
    provider.update_trusted_source_generation(source_owner=SOURCE, generation=2)
    assert provider.publish(old, desc).status == DisplayMappingStatus.REJECTED
    fresh = request(DisplayMappingOperation.PUBLISH, desc.display_id, desc,
                    source_generation=2, sequence=1)
    assert provider.publish(fresh, desc).status == DisplayMappingStatus.ACCEPTED


@pytest.mark.parametrize("inset_values", [
    {"top": -1}, {"left": float("inf")}, {"right": float("nan")},
])
def test_invalid_safe_insets_rejected(inset_values):
    with pytest.raises(DisplayMappingError):
        descriptor(insets=DisplaySafeInsets(**inset_values))


@pytest.mark.parametrize("width,height", [(0, 10), (-1, 10), (float("inf"), 10),
                                           (10, float("nan")), (1_000_000_001, 10)])
def test_invalid_viewport_extent_rejected(width, height):
    with pytest.raises(DisplayMappingError):
        descriptor(width=width, height=height)


@pytest.mark.parametrize("scale", [(0, 1), (1, 0), (-1, 1), (1, 65537)])
def test_invalid_scale_rejected(scale):
    with pytest.raises(DisplayMappingError):
        descriptor(scale=scale)


@pytest.mark.parametrize("rotation", [-90, 45, 360, True])
def test_invalid_rotation_rejected(rotation):
    with pytest.raises(DisplayMappingError):
        descriptor(rotation=rotation)


def test_safe_insets_must_leave_positive_available_bounds():
    with pytest.raises(DisplayMappingError):
        descriptor(width=100, insets=DisplaySafeInsets(left=50, right=50))


def test_invalid_inset_type_rejected():
    with pytest.raises(DisplayMappingError):
        descriptor(insets=(1, 2, 3, 4))


def test_descriptor_and_snapshot_are_immutable():
    provider = make_provider()
    _, result = publish(provider, descriptor())
    with pytest.raises(FrozenInstanceError):
        result.snapshot.available = False
    with pytest.raises(FrozenInstanceError):
        result.snapshot.descriptor.rotation = 90


def test_wrong_shared_mapping_ref_owner_is_not_constructible_from_provider():
    provider = make_provider()
    _, result = publish(provider, descriptor())
    assert result.snapshot.ref.owner_id == OWNER
    assert result.snapshot.viewport.mapping == result.snapshot.ref
    assert result.snapshot.safe_area.mapping == result.snapshot.ref


def test_non_mapping_request_rejected_without_exception():
    provider = make_provider()
    result = provider.publish(None, descriptor())
    assert result.status == DisplayMappingStatus.REJECTED
    assert provider.snapshot().revision == 0


def test_logical_units_are_not_physical_pixel_fields():
    desc = descriptor(width=1440, height=900, scale=(2, 1))
    assert desc.viewport_width == 1440
    assert desc.viewport_height == 900
    assert not any("pixel" in field for field in desc.__dataclass_fields__)
