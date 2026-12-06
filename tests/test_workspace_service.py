"""Explicit pure in-memory tests for the W4.11-D3B1 Workspace owner."""
from dataclasses import FrozenInstanceError

import pytest

from runtime.spatial_contracts import WorkspaceRef
from runtime.workspace_service import (
    WorkspaceCapabilityId, WorkspaceDecision, WorkspaceDecisionKind,
    WorkspaceError, WorkspaceMutationStatus, WorkspaceRequestRef,
    WorkspaceSelectionAckOutcome, WorkspaceService, WorkspaceServiceLimits,
    WorkspaceSnapshot,
)


OWNER = "workspace-service"
POLICY = "workspace-policy"
_SEQUENCE = 0


def make_service(*, max_workspaces=8, max_receipts=32, max_requesters=8):
    return WorkspaceService(
        owner_id=OWNER, policy_owner=POLICY,
        initial_workspace_id="workspace-1", initial_display_name="Desktop 1",
        limits=WorkspaceServiceLimits(max_workspaces=max_workspaces,
                                      max_receipts=max_receipts,
                                      max_requesters=max_requesters),
    )


def request(action, name="1", *, source_owner="window-manager",
            source_generation=1, target_generation=1, fingerprint=None,
            idempotency_key=None):
    global _SEQUENCE
    _SEQUENCE += 1
    return WorkspaceRequestRef(
        f"request-{action}-{name}", source_owner, OWNER,
        idempotency_key or f"idem-{action}-{name}",
        fingerprint or f"fingerprint-{action}-{name}",
        target_generation, "workspace-model/1", source_generation, _SEQUENCE,
    )


_CAPABILITIES = {
    "create": WorkspaceCapabilityId.CREATE,
    "select": WorkspaceCapabilityId.SELECT,
    "reorder": WorkspaceCapabilityId.REORDER,
}


def decision(req, action, subject_id, *, subject_generation=1,
             issuer_generation=1, outcome=WorkspaceDecisionKind.ALLOW):
    return WorkspaceDecision(
        issuer_owner=POLICY,
        issuer_generation=issuer_generation,
        decision_id=f"decision:{req.request_id}",
        request_id=req.request_id,
        request_fingerprint=req.fingerprint,
        requester_owner=req.source_owner,
        requester_generation=req.source_generation,
        capability_id=_CAPABILITIES[action],
        subject_owner=OWNER,
        subject_id=subject_id,
        subject_generation=subject_generation,
        outcome=outcome,
        reason_code="test-decision",
    )


def create_workspace(service, workspace_id, *, label=None, name=None):
    req = request("create", name or workspace_id)
    result = service.create_workspace(
        req, decision(req, "create", workspace_id), workspace_id,
        label or f"Workspace {workspace_id}",
    )
    return req, result


def test_initial_snapshot_has_one_active_workspace():
    service = make_service()
    snapshot = service.snapshot()
    assert snapshot.owner_id == OWNER
    assert snapshot.revision == 0
    assert len(snapshot.records) == 1
    assert snapshot.active_workspace == snapshot.records[0].ref
    assert snapshot.workspaces == (snapshot.active_workspace,)


def test_create_workspace_appends_without_changing_active_selection():
    service = make_service()
    before = service.snapshot()
    _, result = create_workspace(service, "workspace-2")
    assert result.status == WorkspaceMutationStatus.ACCEPTED
    assert result.snapshot.active_workspace == before.active_workspace
    assert result.snapshot.workspaces[-1].workspace_id == "workspace-2"
    assert len(result.snapshot.records) == 2


def test_create_workspace_uses_stable_identity_not_display_label():
    service = make_service()
    _, first = create_workspace(service, "workspace-alpha", label="Studio")
    _, second = create_workspace(service, "workspace-beta", label="Studio")
    assert first.workspace_ref != second.workspace_ref
    assert first.snapshot.records[-1].display_name == second.snapshot.records[-1].display_name


def test_workspace_id_cannot_be_reused():
    service = make_service()
    create_workspace(service, "workspace-2")
    before = service.snapshot()
    _, result = create_workspace(service, "workspace-2", name="duplicate-id")
    assert result.status == WorkspaceMutationStatus.REJECTED
    assert service.snapshot() == before


def test_workspace_capacity_backpressure_precedes_publication():
    service = make_service(max_workspaces=1)
    before = service.snapshot()
    _, result = create_workspace(service, "workspace-2")
    assert result.status == WorkspaceMutationStatus.REJECTED
    assert service.snapshot() == before


def test_select_workspace_returns_revision_fenced_acknowledgement():
    service = make_service()
    _, created = create_workspace(service, "workspace-2")
    target = created.workspace_ref
    req = request("select", "workspace-2")
    result = service.select_workspace(req, decision(req, "select", target.workspace_id), target)
    assert result.status == WorkspaceMutationStatus.ACCEPTED
    assert result.snapshot.active_workspace == target
    assert result.selection_ack.target == target
    assert result.selection_ack.owner_id == OWNER
    assert result.selection_ack.source_revision == result.snapshot.revision
    assert result.selection_ack.outcome == WorkspaceSelectionAckOutcome.ACCEPTED


def test_select_stale_or_foreign_workspace_fails_without_mutation():
    service = make_service()
    stale = WorkspaceRef(OWNER, "workspace-missing", 1)
    req = request("select", "stale")
    before = service.snapshot()
    result = service.select_workspace(req, decision(req, "select", stale.workspace_id), stale)
    assert result.status == WorkspaceMutationStatus.REJECTED
    assert service.snapshot() == before


def test_reorder_workspace_before_stable_reference():
    service = make_service()
    _, second = create_workspace(service, "workspace-2")
    _, third = create_workspace(service, "workspace-3")
    req = request("reorder", "third-before-second")
    result = service.reorder_workspace(
        req, decision(req, "reorder", third.workspace_ref.workspace_id),
        third.workspace_ref, second.workspace_ref,
    )
    assert result.status == WorkspaceMutationStatus.ACCEPTED
    assert result.snapshot.workspaces == (
        result.snapshot.workspaces[0], third.workspace_ref, second.workspace_ref,
    )


def test_reorder_workspace_to_end_when_before_ref_is_none():
    service = make_service()
    _, second = create_workspace(service, "workspace-2")
    _, third = create_workspace(service, "workspace-3")
    req = request("reorder", "second-to-end")
    result = service.reorder_workspace(
        req, decision(req, "reorder", second.workspace_ref.workspace_id),
        second.workspace_ref, None,
    )
    assert result.snapshot.workspaces[-1] == second.workspace_ref
    assert result.snapshot.active_workspace == result.snapshot.workspaces[0]


def test_reorder_rejects_stale_before_reference_and_self_reference():
    service = make_service()
    _, second = create_workspace(service, "workspace-2")
    before = service.snapshot()
    req = request("reorder", "stale-before")
    stale = WorkspaceRef(OWNER, "missing", 1)
    result = service.reorder_workspace(
        req, decision(req, "reorder", second.workspace_ref.workspace_id),
        second.workspace_ref, stale,
    )
    assert result.status == WorkspaceMutationStatus.REJECTED
    assert service.snapshot() == before
    req2 = request("reorder", "self-before")
    result2 = service.reorder_workspace(
        req2, decision(req2, "reorder", second.workspace_ref.workspace_id),
        second.workspace_ref, second.workspace_ref,
    )
    assert result2.status == WorkspaceMutationStatus.REJECTED


def test_denied_and_deferred_decisions_fail_closed():
    service = make_service()
    before = service.snapshot()
    req = request("create", "denied")
    denied = decision(req, "create", "workspace-denied", outcome=WorkspaceDecisionKind.DENY)
    result = service.create_workspace(req, denied, "workspace-denied", "Denied")
    assert result.status == WorkspaceMutationStatus.REJECTED
    assert service.snapshot() == before
    req2 = request("create", "deferred")
    deferred = decision(req2, "create", "workspace-deferred", outcome=WorkspaceDecisionKind.DEFER)
    result2 = service.create_workspace(req2, deferred, "workspace-deferred", "Deferred")
    assert result2.status == WorkspaceMutationStatus.REJECTED
    assert service.snapshot() == before


def test_decision_must_bind_exact_request_fingerprint():
    service = make_service()
    req = request("create", "fingerprint")
    grant = decision(req, "create", "workspace-fingerprint")
    changed = WorkspaceRequestRef(
        req.request_id, req.source_owner, req.target_owner, req.idempotency_key,
        "changed-fingerprint", req.target_generation, req.contract_version,
        req.source_generation, req.request_sequence,
    )
    before = service.snapshot()
    result = service.create_workspace(changed, grant, "workspace-fingerprint", "Label")
    assert result.status == WorkspaceMutationStatus.REJECTED
    assert service.snapshot() == before


def test_capability_id_mismatch_fails_closed():
    service = make_service()
    req = request("create", "wrong-capability")
    wrong = decision(req, "select", "workspace-wrong")
    result = service.create_workspace(req, wrong, "workspace-wrong", "Wrong")
    assert result.status == WorkspaceMutationStatus.REJECTED


def test_duplicate_create_request_is_idempotent():
    service = make_service()
    req = request("create", "duplicate-replay")
    grant = decision(req, "create", "workspace-replay")
    first = service.create_workspace(req, grant, "workspace-replay", "Replay")
    revision = service.snapshot().revision
    second = service.create_workspace(req, grant, "workspace-replay", "Replay")
    assert first.status == WorkspaceMutationStatus.ACCEPTED
    assert second.status == WorkspaceMutationStatus.DUPLICATE
    assert second.workspace_ref == first.workspace_ref
    assert service.snapshot().revision == revision
    assert len(service.snapshot().records) == 2


def test_idempotency_key_reuse_with_different_fingerprint_is_rejected():
    service = make_service()
    first_req = request("create", "idempotency-first", idempotency_key="shared-key")
    first = service.create_workspace(first_req, decision(first_req, "create", "workspace-idem"),
                                     "workspace-idem", "Idem")
    changed_req = request("create", "idempotency-second", idempotency_key="shared-key",
                          fingerprint="different-fingerprint")
    changed = service.create_workspace(changed_req, decision(changed_req, "create", "workspace-idem"),
                                       "workspace-idem", "Idem")
    assert first.status == WorkspaceMutationStatus.ACCEPTED
    assert changed.status == WorkspaceMutationStatus.REJECTED


def test_request_sequence_replay_after_receipt_eviction_is_rejected():
    service = make_service(max_receipts=1)
    first_req = request("create", "sequence-first")
    first = service.create_workspace(first_req, decision(first_req, "create", "workspace-seq-1"),
                                     "workspace-seq-1", "One")
    second_req = request("select", "sequence-second")
    second = service.select_workspace(second_req,
                                      decision(second_req, "select", first.workspace_ref.workspace_id),
                                      first.workspace_ref)
    assert second.status == WorkspaceMutationStatus.ACCEPTED
    replay = service.create_workspace(first_req,
                                      decision(first_req, "create", "workspace-seq-1"),
                                      "workspace-seq-1", "One")
    assert replay.status == WorkspaceMutationStatus.REJECTED
    assert "sequence is stale" in replay.reason


def test_source_owner_generation_replacement_fences_old_epoch():
    service = make_service()
    old_req = request("create", "old-source", source_generation=1)
    old = service.create_workspace(old_req, decision(old_req, "create", "workspace-old"),
                                   "workspace-old", "Old")
    new_req = request("select", "new-source", source_generation=2)
    new = service.select_workspace(new_req,
                                   decision(new_req, "select", old.workspace_ref.workspace_id),
                                   old.workspace_ref)
    stale_req = request("reorder", "stale-source", source_generation=1)
    stale = service.reorder_workspace(stale_req,
                                      decision(stale_req, "reorder", old.workspace_ref.workspace_id),
                                      old.workspace_ref, None)
    assert new.status == WorkspaceMutationStatus.ACCEPTED
    assert stale.status == WorkspaceMutationStatus.REJECTED
    assert "source generation is stale" in stale.reason


def test_requester_cursor_capacity_backpressures_new_requester():
    service = make_service(max_requesters=1)
    first_req = request("create", "requester-one")
    first = service.create_workspace(first_req, decision(first_req, "create", "workspace-one"),
                                     "workspace-one", "One")
    second_req = request("create", "requester-two", source_owner="other-client")
    second = service.create_workspace(second_req,
                                      decision(second_req, "create", "workspace-two"),
                                      "workspace-two", "Two")
    assert first.status == WorkspaceMutationStatus.ACCEPTED
    assert second.status == WorkspaceMutationStatus.REJECTED
    assert "requester cursor capacity" in second.reason


def test_workspace_owner_generation_fences_old_target_requests():
    service = make_service()
    service.update_owner_generation(source_owner=OWNER, generation=2)
    old_req = request("create", "old-target", target_generation=1)
    old = service.create_workspace(old_req, decision(old_req, "create", "workspace-old-target"),
                                   "workspace-old-target", "Old")
    new_req = request("create", "new-target", target_generation=2)
    new = service.create_workspace(new_req, decision(new_req, "create", "workspace-new-target"),
                                   "workspace-new-target", "New")
    assert old.status == WorkspaceMutationStatus.REJECTED
    assert new.status == WorkspaceMutationStatus.ACCEPTED
    assert new.snapshot.owner_generation == 2


def test_policy_generation_revocation_fences_old_decision():
    service = make_service()
    req = request("create", "policy-revoked")
    old_decision = decision(req, "create", "workspace-policy-revoked")
    service.update_policy_generation(source_owner=POLICY, generation=2)
    before = service.snapshot()
    result = service.create_workspace(req, old_decision,
                                      "workspace-policy-revoked", "Revoked")
    assert result.status == WorkspaceMutationStatus.REJECTED
    assert service.snapshot() == before


def test_owner_generation_update_rejects_foreign_or_nonmonotonic_source():
    service = make_service()
    with pytest.raises(WorkspaceError):
        service.update_owner_generation(source_owner="foreign", generation=2)
    with pytest.raises(WorkspaceError):
        service.update_owner_generation(source_owner=OWNER, generation=1)


def test_policy_generation_update_rejects_foreign_or_nonmonotonic_source():
    service = make_service()
    with pytest.raises(WorkspaceError):
        service.update_policy_generation(source_owner="foreign", generation=2)
    with pytest.raises(WorkspaceError):
        service.update_policy_generation(source_owner=POLICY, generation=1)


def test_display_name_uses_bounded_utf8_bytes_not_character_count():
    service = make_service()
    too_long = "界" * 43  # 129 UTF-8 bytes
    req = request("create", "long-label")
    with pytest.raises(WorkspaceError):
        service.create_workspace(req, decision(req, "create", "workspace-long-label"),
                                 "workspace-long-label", too_long)


def test_snapshot_is_frozen_and_keeps_active_reference_valid_after_reorder():
    service = make_service()
    _, created = create_workspace(service, "workspace-2")
    active = service.snapshot().active_workspace
    req = request("reorder", "reorder-active")
    result = service.reorder_workspace(req, decision(req, "reorder", active.workspace_id),
                                       active, None)
    assert result.snapshot.active_workspace == active
    with pytest.raises(FrozenInstanceError):
        result.snapshot.revision = 99


def test_workspace_record_label_is_not_identity_and_has_no_path_field():
    service = make_service()
    record = service.snapshot().records[0]
    assert record.ref.workspace_id == "workspace-1"
    assert record.display_name == "Desktop 1"
    assert not hasattr(record, "path")


def test_close_delete_and_window_membership_are_not_owned_by_initial_service():
    service = make_service()
    assert not hasattr(service, "close_workspace")
    assert not hasattr(service, "delete_workspace")
    assert not hasattr(service.snapshot(), "windows")


def test_workspace_snapshot_rejects_duplicate_workspace_ids_even_with_new_generation():
    first = WorkspaceRef(OWNER, "same-id", 1)
    second = WorkspaceRef(OWNER, "same-id", 2)
    with pytest.raises(WorkspaceError):
        WorkspaceSnapshot(OWNER, 1, 1,
                          (service_record(first), service_record(second)), first)


def service_record(ref):
    from runtime.workspace_service import WorkspaceRecord
    return WorkspaceRecord(ref, "Duplicate")


def test_select_rejects_stale_generation_for_same_workspace_id():
    service = make_service()
    stale = WorkspaceRef(OWNER, "workspace-1", 2)
    req = request("select", "stale-generation")
    before = service.snapshot()
    result = service.select_workspace(req, decision(req, "select", stale.workspace_id,
                                                    subject_generation=stale.generation), stale)
    assert result.status == WorkspaceMutationStatus.REJECTED
    assert service.snapshot() == before


def test_initial_workspace_label_obeys_configured_label_limit():
    with pytest.raises(WorkspaceError):
        WorkspaceService(owner_id=OWNER, policy_owner=POLICY,
                         initial_display_name="Too long",
                         limits=WorkspaceServiceLimits(max_label_bytes=4))


def test_workspace_service_lock_is_reentrant_for_snapshot_reads():
    service = make_service()
    with service._lock:
        assert service.snapshot().active_workspace == service._state.active_workspace


def test_selecting_already_active_workspace_is_a_revisioned_selection_event():
    service = make_service()
    active = service.snapshot().active_workspace
    before = service.snapshot()
    req = request("select", "already-active")
    result = service.select_workspace(req, decision(req, "select", active.workspace_id), active)
    assert result.status == WorkspaceMutationStatus.ACCEPTED
    assert result.snapshot.active_workspace == active
    assert result.snapshot.revision == before.revision + 1
    assert result.selection_ack.source_revision == result.snapshot.revision


def test_reordering_to_existing_position_is_noop_without_revision_advance():
    service = make_service()
    _, second = create_workspace(service, "workspace-2")
    before = service.snapshot()
    req = request("reorder", "second-to-end-again")
    result = service.reorder_workspace(
        req, decision(req, "reorder", second.workspace_ref.workspace_id),
        second.workspace_ref, None,
    )
    assert result.status == WorkspaceMutationStatus.ACCEPTED
    assert result.snapshot == before


def test_exact_request_replay_returns_receipt_after_policy_generation_advances():
    service = make_service()
    req = request("create", "replay-after-revocation")
    grant = decision(req, "create", "workspace-replay-after-revocation")
    first = service.create_workspace(req, grant, "workspace-replay-after-revocation", "Replay")
    service.update_policy_generation(source_owner=POLICY, generation=2)
    replay = service.create_workspace(req, grant, "workspace-replay-after-revocation", "Replay")
    assert first.status == WorkspaceMutationStatus.ACCEPTED
    assert replay.status == WorkspaceMutationStatus.DUPLICATE
    assert replay.workspace_ref == first.workspace_ref


def test_malformed_request_decision_and_workspace_refs_fail_closed():
    service = make_service()
    before = service.snapshot()
    assert service.select_workspace(None, None, None).status == WorkspaceMutationStatus.REJECTED
    assert service.reorder_workspace(None, None, None, "not-a-ref").status == WorkspaceMutationStatus.REJECTED
    assert service.snapshot() == before


def test_workspace_snapshot_requires_tuple_of_records_and_valid_active_ref():
    from runtime.workspace_service import WorkspaceRecord

    service = make_service()
    snapshot = service.snapshot()
    with pytest.raises(WorkspaceError):
        WorkspaceSnapshot(OWNER, 1, 0, list(snapshot.records), snapshot.active_workspace)
    with pytest.raises(WorkspaceError):
        WorkspaceSnapshot(OWNER, 1, 0, ("not-a-record",), snapshot.active_workspace)
    with pytest.raises(WorkspaceError):
        WorkspaceSnapshot(OWNER, 1, 0, snapshot.records, "not-a-ref")
    foreign_ref = WorkspaceRef("foreign", "workspace", 1)
    foreign_record = WorkspaceRecord(foreign_ref, "Foreign")
    with pytest.raises(WorkspaceError):
        WorkspaceSnapshot(OWNER, 1, 0, (foreign_record,), foreign_ref)


def test_workspace_selection_ack_rejects_foreign_target_owner():
    from runtime.workspace_service import WorkspaceSelectionAck

    with pytest.raises(WorkspaceError):
        WorkspaceSelectionAck(
            OWNER, 1, WorkspaceRef("foreign", "workspace", 1), 1,
            WorkspaceSelectionAckOutcome.ACCEPTED, "bad owner",
        )
