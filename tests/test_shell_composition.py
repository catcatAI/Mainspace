"""Pure in-memory acceptance tests for W4.11-D3F1 Shell Composition owner."""
from dataclasses import replace, FrozenInstanceError

import pytest

from runtime.display_mapping import (
    DisplayMappingDescriptor, DisplayMappingSnapshot, DisplaySafeInsets,
)
from runtime.shell_composition import (
    ShellCompositionCoordinator, ShellCompositionError, ShellCompositionLimits,
    ShellCompositionPolicySnapshot,
)
from runtime.spatial_contracts import (
    AppInstanceRef, AppRuntimeState, DisplayMappingRef, FocusScopeKind,
    FocusScopeSnapshot, FocusTargetKind, FocusTargetRef, LogicalRect,
    ShellCompositionOutcome, WindowLifecycle, WindowRef, WindowVisibility,
    WorkspaceRef,
)
from runtime.window_manager_model import ModelLimits, WindowRecord, create_state

WM = "window-manager"
APP = "app-runtime"
WS_OWNER = "workspace-service"
DISPLAY = "display-mapping"
SHELL = "os-shell"


def mapping_snapshot(*, display_id="display-1", generation=1, owner_generation=1,
                     revision=1, available=True, owner=DISPLAY):
    ref = DisplayMappingRef(owner, display_id, generation)
    descriptor = DisplayMappingDescriptor(display_id, f"space-{display_id}", 1920, 1080, 1, 1, 0,
                                          DisplaySafeInsets())
    viewport = LogicalRect(descriptor.space_id, 0, 0, 1920, 1080, ref)
    return DisplayMappingSnapshot(ref, owner_generation, revision, descriptor, available,
                                  viewport, viewport, "display-source", 1, revision)


def shell_policy(*, catalog_revision=1, policy_revision=1, scope_revision=1,
                 owner_generation=1, scope=None):
    anchor = FocusTargetRef(SHELL, "safe-anchor", 1, FocusTargetKind.SHELL_SURFACE)
    if scope is None:
        scope = FocusScopeSnapshot(
            SHELL, owner_generation, scope_revision, "root", 1, FocusScopeKind.ROOT,
            False, (anchor,), (anchor,), None, anchor,
        )
    return ShellCompositionPolicySnapshot(SHELL, owner_generation, catalog_revision,
                                          policy_revision, scope)


def wm_state(*, records=(), mappings=None, revision=1, active_workspace=True,
             owner_generation=1, display_owner=DISPLAY, window_owner=WM):
    ws = WorkspaceRef(WS_OWNER, "desktop", 1)
    if mappings is None:
        mappings = (DisplayMappingRef(display_owner, "display-1", 1),)
    state = create_state(
        window_owner=window_owner, window_owner_generation=owner_generation,
        app_runtime_owner=APP, workspace_owner=WS_OWNER, display_owner=display_owner,
        policy_owner="cap-policy", focus_owner="focus-policy", shell_owner=SHELL,
        presentation_owner="presentation", workspaces=(ws,), mappings=tuple(mappings),
        active_workspace=ws if active_workspace else None,
        limits=ModelLimits(max_windows=128),
    )
    return replace(state, windows=tuple(records), revision=revision)


def window_record(window_id, mapping, *, generation=1, workspace=None,
                  lifecycle=WindowLifecycle.READY, visibility=WindowVisibility.VISIBLE,
                  app_state=AppRuntimeState.RUNNING, x=0):
    ws = workspace or WorkspaceRef(WS_OWNER, "desktop", 1)
    app = AppInstanceRef(APP, f"app-{window_id}", 1, "test.app", "1")
    ref = WindowRef(WM, window_id, generation)
    return WindowRecord(ref, app, ws,
                        LogicalRect(f"space-{mapping.display_id}", x, 0, 400, 300, mapping),
                        lifecycle, visibility, app_state, 1)


def coordinator(*, limits=ShellCompositionLimits(), policy=None):
    return ShellCompositionCoordinator(policy=policy or shell_policy(), limits=limits)


def make_tx(owner, state, mapping, *, txid="tx-1", seq=1, idem="idem-1"):
    return owner.make_transaction_ref(transaction_id=txid, transaction_sequence=seq,
                                      idempotency_key=idem, wm_state=state,
                                      mapping_snapshot=mapping)


def test_complete_candidate_is_derived_from_full_state_sorted_and_includes_ineligible_windows():
    mapping = mapping_snapshot()
    state = wm_state(records=(
        window_record("z-hidden", mapping.ref, visibility=WindowVisibility.HIDDEN),
        window_record("b-ready", mapping.ref),
        window_record("a-preparing", mapping.ref, lifecycle=WindowLifecycle.PREPARING),
        window_record("other", mapping_snapshot(display_id="display-2").ref),
    ), mappings=(mapping.ref, mapping_snapshot(display_id="display-2").ref))
    owner = coordinator()
    tx = make_tx(owner, state, mapping)
    ack = owner.submit(tx, wm_state=state, mapping_snapshot=mapping)
    assert ack.outcome == ShellCompositionOutcome.COMMITTED
    projections = owner.snapshot().displays[0].projections
    assert [item.target.window_id for item in projections] == ["a-preparing", "b-ready", "z-hidden"]
    assert [item.composition_eligible for item in projections] == [False, True, False]


def test_empty_window_set_is_a_valid_complete_candidate_at_source_revision_zero():
    mapping = mapping_snapshot()
    state = wm_state(records=(), revision=0)
    owner = coordinator()
    tx = make_tx(owner, state, mapping)
    ack = owner.submit(tx, wm_state=state, mapping_snapshot=mapping)
    assert ack.outcome == ShellCompositionOutcome.COMMITTED
    assert owner.snapshot().displays[0].projections == ()


def test_exact_retry_returns_original_revision_without_second_promotion():
    mapping = mapping_snapshot()
    state = wm_state(records=(window_record("one", mapping.ref),))
    owner = coordinator()
    tx = make_tx(owner, state, mapping)
    first = owner.submit(tx, wm_state=state, mapping_snapshot=mapping)
    second = owner.submit(tx, wm_state=state, mapping_snapshot=mapping)
    assert first.outcome == ShellCompositionOutcome.COMMITTED
    assert second.outcome == ShellCompositionOutcome.DUPLICATE
    assert second.composition_revision == first.composition_revision == 1
    assert owner.snapshot().composition_revision == 1


def test_transaction_id_reuse_with_new_valid_fingerprint_is_rejected():
    mapping = mapping_snapshot()
    state = wm_state(records=(window_record("one", mapping.ref),))
    owner = coordinator()
    first = make_tx(owner, state, mapping, txid="reused", seq=1, idem="key-1")
    owner.submit(first, wm_state=state, mapping_snapshot=mapping)
    conflict = make_tx(owner, state, mapping, txid="reused", seq=2, idem="key-2")
    result = owner.submit(conflict, wm_state=state, mapping_snapshot=mapping)
    assert result.outcome == ShellCompositionOutcome.REJECTED
    assert owner.snapshot().composition_revision == 1


def test_idempotency_key_reuse_with_new_valid_fingerprint_is_rejected():
    mapping = mapping_snapshot()
    state = wm_state()
    owner = coordinator()
    first = make_tx(owner, state, mapping, txid="tx-1", seq=1, idem="reused-key")
    owner.submit(first, wm_state=state, mapping_snapshot=mapping)
    conflict = make_tx(owner, state, mapping, txid="tx-2", seq=2, idem="reused-key")
    assert owner.submit(conflict, wm_state=state, mapping_snapshot=mapping).outcome == ShellCompositionOutcome.REJECTED


def test_evicted_receipt_keeps_sequence_high_water_and_never_reexecutes():
    mapping = mapping_snapshot()
    state = wm_state()
    owner = coordinator(limits=ShellCompositionLimits(max_receipts=1))
    first = make_tx(owner, state, mapping, seq=1)
    owner.submit(first, wm_state=state, mapping_snapshot=mapping)
    second = make_tx(owner, state, mapping, txid="tx-2", seq=2, idem="idem-2")
    owner.submit(second, wm_state=state, mapping_snapshot=mapping)
    assert owner.submit(first, wm_state=state, mapping_snapshot=mapping).outcome == ShellCompositionOutcome.STALE
    assert owner.snapshot().composition_revision == 2


def test_sequence_is_global_across_displays_and_gaps_are_allowed():
    first_mapping = mapping_snapshot()
    second_mapping = mapping_snapshot(display_id="display-2")
    state = wm_state(mappings=(first_mapping.ref, second_mapping.ref), revision=1)
    owner = coordinator()
    first = make_tx(owner, state, first_mapping, seq=3)
    second = make_tx(owner, state, second_mapping, txid="tx-2", seq=9, idem="idem-2")
    assert owner.submit(first, wm_state=state, mapping_snapshot=first_mapping).outcome == ShellCompositionOutcome.COMMITTED
    assert owner.submit(second, wm_state=state, mapping_snapshot=second_mapping).outcome == ShellCompositionOutcome.COMMITTED
    assert owner.snapshot().composition_revision == 2
    assert len(owner.snapshot().displays) == 2


def test_same_window_manager_source_revision_can_compose_another_display():
    first_mapping = mapping_snapshot()
    second_mapping = mapping_snapshot(display_id="display-2")
    state = wm_state(mappings=(first_mapping.ref, second_mapping.ref), revision=4)
    owner = coordinator()
    one = make_tx(owner, state, first_mapping, seq=1)
    two = make_tx(owner, state, second_mapping, txid="tx-2", seq=2, idem="idem-2")
    assert owner.submit(one, wm_state=state, mapping_snapshot=first_mapping).outcome == ShellCompositionOutcome.COMMITTED
    assert owner.submit(two, wm_state=state, mapping_snapshot=second_mapping).outcome == ShellCompositionOutcome.COMMITTED


def test_unavailable_exact_mapping_does_not_replace_previous_snapshot():
    available = mapping_snapshot()
    state = wm_state()
    owner = coordinator()
    first = make_tx(owner, state, available)
    owner.submit(first, wm_state=state, mapping_snapshot=available)
    unavailable = mapping_snapshot(available=False)
    tx = make_tx(owner, state, unavailable, txid="tx-2", seq=2, idem="idem-2")
    ack = owner.submit(tx, wm_state=state, mapping_snapshot=unavailable)
    assert ack.outcome == ShellCompositionOutcome.UNAVAILABLE
    assert owner.snapshot().composition_revision == 1


def test_foreign_or_missing_mapping_is_rejected_without_mutation():
    mapping = mapping_snapshot()
    state = wm_state(mappings=())
    owner = coordinator()
    with pytest.raises(ShellCompositionError):
        make_tx(owner, state, mapping)
    assert owner.snapshot() is None


def test_mapping_owner_must_match_window_manager_display_owner():
    mapping = mapping_snapshot(owner="foreign-display-owner")
    state = wm_state(display_owner="foreign-display-owner", mappings=(mapping.ref,))
    state = replace(state, display_owner=DISPLAY)  # malformed adapter snapshot: owner/ref mismatch
    owner = coordinator()
    with pytest.raises(ShellCompositionError):
        make_tx(owner, state, mapping)


def test_transaction_fingerprint_and_source_bindings_are_verified():
    mapping = mapping_snapshot()
    state = wm_state(records=(window_record("one", mapping.ref),))
    owner = coordinator()
    tx = make_tx(owner, state, mapping)
    tampered = replace(tx, fingerprint="f" * 64)
    assert owner.submit(tampered, wm_state=state, mapping_snapshot=mapping).outcome == ShellCompositionOutcome.REJECTED
    wrong_source = replace(tx, source_revision=2)
    assert owner.submit(wrong_source, wm_state=state, mapping_snapshot=mapping).outcome == ShellCompositionOutcome.REJECTED
    assert owner.snapshot() is None


def test_policy_revision_mismatch_is_stale_and_old_snapshot_is_preserved():
    mapping = mapping_snapshot()
    state = wm_state()
    owner = coordinator()
    first = make_tx(owner, state, mapping)
    owner.submit(first, wm_state=state, mapping_snapshot=mapping)
    old = make_tx(owner, state, mapping, txid="tx-2", seq=2, idem="idem-2")
    owner.update_policy(shell_policy(catalog_revision=2, policy_revision=2, scope_revision=2))
    # The transaction was constructed against the prior accepted policy revisions.
    ack = owner.submit(old, wm_state=state, mapping_snapshot=mapping)
    assert ack.outcome == ShellCompositionOutcome.STALE
    assert owner.snapshot().composition_revision == 1


def test_policy_update_requires_monotonic_revisions_and_same_shell_owner_generation():
    owner = coordinator()
    with pytest.raises(ShellCompositionError):
        owner.update_policy(shell_policy(catalog_revision=0))
    with pytest.raises(ShellCompositionError):
        owner.update_policy(shell_policy(owner_generation=2, scope_revision=2))
    changed_scope = replace(shell_policy().focus_scope, scope_id="changed-without-revision")
    with pytest.raises(ShellCompositionError):
        owner.update_policy(shell_policy(scope=changed_scope))


def test_shell_focus_scope_is_published_with_accepted_composition():
    mapping = mapping_snapshot()
    state = wm_state()
    policy = shell_policy()
    owner = coordinator(policy=policy)
    tx = make_tx(owner, state, mapping)
    owner.submit(tx, wm_state=state, mapping_snapshot=mapping)
    assert owner.snapshot().focus_scope == policy.focus_scope


def test_per_display_capacity_fails_closed_without_truncation():
    mapping = mapping_snapshot()
    records = tuple(window_record(f"w-{i:02d}", mapping.ref) for i in range(65))
    state = wm_state(records=records)
    owner = coordinator()
    with pytest.raises(ShellCompositionError):
        make_tx(owner, state, mapping)
    assert owner.snapshot() is None


def test_mapping_owner_generation_and_revision_regression_are_stale():
    mapping = mapping_snapshot(owner_generation=2, revision=5)
    state = wm_state()
    owner = coordinator()
    first = make_tx(owner, state, mapping)
    assert owner.submit(first, wm_state=state, mapping_snapshot=mapping).outcome == ShellCompositionOutcome.COMMITTED
    older = mapping_snapshot(owner_generation=1, revision=99)
    older_state = wm_state(mappings=(older.ref,))
    tx = make_tx(owner, older_state, older, txid="tx-2", seq=2, idem="idem-2")
    assert owner.submit(tx, wm_state=older_state, mapping_snapshot=older).outcome == ShellCompositionOutcome.STALE


def test_mapping_revision_regression_with_same_provider_generation_is_stale():
    first_map = mapping_snapshot(revision=5)
    state = wm_state()
    owner = coordinator()
    first = make_tx(owner, state, first_map)
    owner.submit(first, wm_state=state, mapping_snapshot=first_map)
    older_map = mapping_snapshot(revision=4)
    second = make_tx(owner, state, older_map, txid="tx-2", seq=2, idem="idem-2")
    assert owner.submit(second, wm_state=state, mapping_snapshot=older_map).outcome == ShellCompositionOutcome.STALE


def test_window_manager_source_revision_regression_is_stale():
    mapping = mapping_snapshot()
    owner = coordinator()
    newer_state = wm_state(revision=8)
    first = make_tx(owner, newer_state, mapping)
    owner.submit(first, wm_state=newer_state, mapping_snapshot=mapping)
    older_state = wm_state(revision=7)
    second = make_tx(owner, older_state, mapping, txid="tx-2", seq=2, idem="idem-2")
    assert owner.submit(second, wm_state=older_state, mapping_snapshot=mapping).outcome == ShellCompositionOutcome.STALE


def test_window_manager_generation_may_advance_but_not_regress():
    mapping = mapping_snapshot()
    owner = coordinator()
    first_state = wm_state(owner_generation=2, revision=0)
    first = make_tx(owner, first_state, mapping)
    assert owner.submit(first, wm_state=first_state, mapping_snapshot=mapping).outcome == ShellCompositionOutcome.COMMITTED
    older_state = wm_state(owner_generation=1, revision=9)
    second = make_tx(owner, older_state, mapping, txid="tx-2", seq=2, idem="idem-2")
    assert owner.submit(second, wm_state=older_state, mapping_snapshot=mapping).outcome == ShellCompositionOutcome.STALE


def test_mapping_ref_generation_can_advance_within_provider_generation():
    first_map = mapping_snapshot(generation=1, revision=1)
    state1 = wm_state()
    owner = coordinator()
    tx1 = make_tx(owner, state1, first_map)
    owner.submit(tx1, wm_state=state1, mapping_snapshot=first_map)
    newer_map = mapping_snapshot(generation=2, revision=2)
    state2 = wm_state(mappings=(newer_map.ref,), revision=2)
    tx2 = make_tx(owner, state2, newer_map, txid="tx-2", seq=2, idem="idem-2")
    assert owner.submit(tx2, wm_state=state2, mapping_snapshot=newer_map).outcome == ShellCompositionOutcome.COMMITTED


def test_global_composition_revision_and_previous_display_are_preserved():
    one_map = mapping_snapshot()
    two_map = mapping_snapshot(display_id="display-2")
    state = wm_state(mappings=(one_map.ref, two_map.ref))
    owner = coordinator()
    one = make_tx(owner, state, one_map)
    owner.submit(one, wm_state=state, mapping_snapshot=one_map)
    two = make_tx(owner, state, two_map, txid="tx-2", seq=2, idem="idem-2")
    ack = owner.submit(two, wm_state=state, mapping_snapshot=two_map)
    assert ack.composition_revision == 2
    assert {item.mapping.display_id for item in owner.snapshot().displays} == {"display-1", "display-2"}


def test_display_capacity_returns_backpressure_and_keeps_last_snapshot():
    maps = tuple(mapping_snapshot(display_id=f"d-{i}") for i in range(2))
    state = wm_state(mappings=tuple(item.ref for item in maps))
    owner = coordinator(limits=ShellCompositionLimits(max_displays=1))
    first = make_tx(owner, state, maps[0])
    owner.submit(first, wm_state=state, mapping_snapshot=maps[0])
    second = make_tx(owner, state, maps[1], txid="tx-2", seq=2, idem="idem-2")
    ack = owner.submit(second, wm_state=state, mapping_snapshot=maps[1])
    assert ack.outcome == ShellCompositionOutcome.BACKPRESSURE
    assert owner.snapshot().composition_revision == 1


def test_invalid_owner_inputs_are_rejected_at_construction():
    with pytest.raises(ShellCompositionError):
        ShellCompositionPolicySnapshot("", 1, 1, 1, shell_policy().focus_scope)
    with pytest.raises(ShellCompositionError):
        ShellCompositionLimits(max_receipts=257)


def test_snapshot_is_immutable_and_policy_revision_change_requires_new_commit():
    mapping = mapping_snapshot()
    state = wm_state()
    owner = coordinator()
    tx = make_tx(owner, state, mapping)
    owner.submit(tx, wm_state=state, mapping_snapshot=mapping)
    snap = owner.snapshot()
    with pytest.raises(FrozenInstanceError):
        snap.composition_revision = 9
    owner.update_policy(shell_policy(catalog_revision=2, policy_revision=1, scope_revision=1))
    assert owner.snapshot() == snap


def test_mapping_provider_generation_rotation_resets_mapping_generation_domain_and_old_displays():
    old_map = mapping_snapshot(generation=7, owner_generation=1, revision=9)
    second_map = mapping_snapshot(display_id="display-2", generation=1, owner_generation=1, revision=10)
    state = wm_state(mappings=(old_map.ref, second_map.ref))
    owner = coordinator()
    first = make_tx(owner, state, old_map, seq=1)
    owner.submit(first, wm_state=state, mapping_snapshot=old_map)
    rotated = mapping_snapshot(generation=1, owner_generation=2, revision=1)
    rotated_state = wm_state(mappings=(rotated.ref,), revision=2)
    second = make_tx(owner, rotated_state, rotated, txid="tx-2", seq=2, idem="idem-2")
    ack = owner.submit(second, wm_state=rotated_state, mapping_snapshot=rotated)
    assert ack.outcome == ShellCompositionOutcome.COMMITTED
    assert len(owner.snapshot().displays) == 1
    assert owner.snapshot().displays[0].mapping_owner_generation == 2


def test_window_manager_owner_generation_rotation_clears_previous_generation_displays():
    first_map = mapping_snapshot()
    second_map = mapping_snapshot(display_id="display-2")
    state1 = wm_state(mappings=(first_map.ref, second_map.ref), owner_generation=1)
    owner = coordinator()
    first = make_tx(owner, state1, first_map, seq=1)
    owner.submit(first, wm_state=state1, mapping_snapshot=first_map)
    state2 = wm_state(mappings=(first_map.ref, second_map.ref), owner_generation=2, revision=0)
    second = make_tx(owner, state2, second_map, txid="tx-2", seq=2, idem="idem-2")
    ack = owner.submit(second, wm_state=state2, mapping_snapshot=second_map)
    assert ack.outcome == ShellCompositionOutcome.COMMITTED
    assert len(owner.snapshot().displays) == 1
    assert owner.snapshot().displays[0].window_owner_generation == 2


def test_global_catalog_or_composition_policy_revision_change_restarts_display_set():
    first_map = mapping_snapshot()
    second_map = mapping_snapshot(display_id="display-2")
    state = wm_state(mappings=(first_map.ref, second_map.ref))
    owner = coordinator()
    first = make_tx(owner, state, first_map, seq=1)
    owner.submit(first, wm_state=state, mapping_snapshot=first_map)
    owner.update_policy(shell_policy(catalog_revision=2, policy_revision=2, scope_revision=2))
    second = make_tx(owner, state, second_map, txid="tx-2", seq=2, idem="idem-2")
    ack = owner.submit(second, wm_state=state, mapping_snapshot=second_map)
    assert ack.outcome == ShellCompositionOutcome.COMMITTED
    assert len(owner.snapshot().displays) == 1
    assert owner.snapshot().displays[0].surface_catalog_revision == 2


def test_duplicate_window_identity_in_source_snapshot_is_rejected_atomically():
    mapping = mapping_snapshot()
    record = window_record("same", mapping.ref)
    valid_state = wm_state(records=(record,))
    malformed_state = wm_state(records=(record, record))
    owner = coordinator()
    tx = make_tx(owner, valid_state, mapping)
    ack = owner.submit(tx, wm_state=malformed_state, mapping_snapshot=mapping)
    assert ack.outcome == ShellCompositionOutcome.REJECTED
    assert owner.snapshot() is None


def test_receipt_storage_is_bounded_after_many_successful_transactions():
    mapping = mapping_snapshot()
    state = wm_state()
    owner = coordinator(limits=ShellCompositionLimits(max_receipts=2))
    for sequence in range(1, 5):
        tx = make_tx(owner, state, mapping, txid=f"tx-{sequence}", seq=sequence,
                     idem=f"idem-{sequence}")
        assert owner.submit(tx, wm_state=state, mapping_snapshot=mapping).outcome == ShellCompositionOutcome.COMMITTED
    assert len(owner._receipts) == 2
    assert owner.snapshot().composition_revision == 4
