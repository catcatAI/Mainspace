from dataclasses import FrozenInstanceError

import pytest

from applications.unified_ai.contracts import (
    ChangeAction, ContractError, LearningEvent, LearningTarget, StateChange,
    StateDatum, StateDelta, StateSnapshot, UnifiedAIState,
)

T0 = "2026-12-05T10:00:00+08:00"
T1 = "2026-12-05T10:01:00+08:00"


def datum(value, source="sensor.alpha"):
    return StateDatum(value, source, T0, confidence=0.9)


def test_state_container_is_immutable_and_namespaced():
    state = UnifiedAIState("angela-state")
    delta = StateDelta("angela-state", 0, (
        StateChange("physiology.energy", ChangeAction.SET, datum(0.7)),
        StateChange("cognition.focus", ChangeAction.SET, datum(0.8)),
    ), T1)
    updated = state.apply(delta)
    assert state.revision == 0
    assert updated.revision == 1
    assert updated.values["physiology.energy"].value == 0.7
    with pytest.raises(TypeError):
        updated.values["physiology.energy"] = datum(0.1)
    with pytest.raises(FrozenInstanceError):
        updated.revision = 4


def test_delta_uses_compare_and_swap_revision_and_container_identity():
    state = UnifiedAIState("state-a")
    stale = StateDelta("state-a", 1, (
        StateChange("cognition.focus", ChangeAction.SET, datum(0.4)),
    ), T1)
    with pytest.raises(ContractError, match="stale delta"):
        state.apply(stale)
    wrong_state = StateDelta("state-b", 0, (
        StateChange("cognition.focus", ChangeAction.SET, datum(0.4)),
    ), T1)
    with pytest.raises(ContractError, match="different state"):
        state.apply(wrong_state)


def test_delete_change_and_noop_delete_are_deterministic():
    state = UnifiedAIState("state-a", values={"cognition.focus": datum(0.6)})
    delta = StateDelta("state-a", 0, (
        StateChange("cognition.focus", ChangeAction.DELETE),
    ), T1)
    updated = state.apply(delta)
    assert "cognition.focus" not in updated.values
    assert updated.revision == 1


def test_snapshot_round_trip_and_hash_are_stable():
    state = UnifiedAIState("state-a", values={"cognition.focus": datum(0.6)})
    snapshot = StateSnapshot(state)
    restored = StateSnapshot.from_bytes(snapshot.to_bytes())
    assert restored.state == state
    assert restored.content_hash == snapshot.content_hash
    assert len(snapshot.content_hash) == 64


def test_unknown_is_absence_not_a_fabricated_default_value():
    state = UnifiedAIState("state-a")
    assert "physiology.energy" not in state.values


def test_rejects_invalid_paths_timestamps_and_nonfinite_values():
    with pytest.raises(ContractError, match="dotted lowercase"):
        StateChange("Energy", ChangeAction.DELETE)
    with pytest.raises(ContractError, match="timezone"):
        StateDatum(0.2, "test", "2026-12-05T10:00:00")
    with pytest.raises(ContractError, match="finite"):
        StateDatum(float("nan"), "test", T0)


def test_learning_event_separates_parameter_learning_from_memory_write():
    parameter_event = LearningEvent(
        "event-1", LearningTarget.MODEL_PARAMETER, "snn.weights.v1",
        "hebbian_update", T1, after_hash="a" * 64,
    )
    memory_event = LearningEvent(
        "event-2", LearningTarget.MEMORY_RECORD, "fact-123",
        "record_insert", T1,
    )
    assert parameter_event.target != memory_event.target
    assert parameter_event.to_dict()["target"] == "model_parameter"
    assert memory_event.to_dict()["target"] == "memory_record"


def test_delta_rejects_duplicate_paths_and_invalid_confidence():
    change = StateChange("cognition.focus", ChangeAction.SET, datum(0.4))
    with pytest.raises(ContractError, match="more than once"):
        StateDelta("state-a", 0, (change, change), T1)
    with pytest.raises(ContractError, match="confidence"):
        StateDatum(0.4, "test", T0, confidence=1.2)
