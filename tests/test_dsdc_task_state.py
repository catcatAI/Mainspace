import json

import pytest

from applications.unified_ai.dsdc_task_state import (
    ARM_SECTIONS, TASK_TEMPLATE, TaskState, ValidationLog, ValidationResponse,
    budget_record, classify_followup, render_arm_prompt,
)

A = ("00:12 開始", "61:04 中段", "72:30 結束")
B = ("00:12 開始", "61:04 中段", "72:30 結束")


def test_validator_returns_only_three_states_and_never_leaks_content():
    state = TaskState("t", A, B, mode="evidence")
    responses = [
        state.update(1, {"compare": 1, "a_value": "wrong", "status": "same", "evidence": "x"}),
        state.update(9, {"status": "same"}),
        state.update(1, {"status": "bogus"}),
        state.update(1, {"compare": 1, "status": "different", "evidence": "x"}),
        state.update(1, {"compare": 1, "a_value": A[0], "b_value": B[0], "status": "same"}),
    ]
    for response in responses:
        rendered = response.render()
        assert response.response in ("ACCEPTED", "REJECTED", "UNCONFIRMED")
        for entry in A + B:
            assert entry not in rendered
        assert "00:" not in rendered and "61:" not in rendered


def test_schema_mode_accepts_any_well_formed_update():
    state = TaskState("t", A, B, mode="schema")
    assert state.update(1, {"status": "same"}).response == "ACCEPTED"
    assert state.update(1, {"status": "different"}).response == "ACCEPTED"
    assert state.update(0, {"status": "same"}).error_code == "POSITION_INVALID"
    assert state.update(1, {"unknown": 1}).error_code == "SCHEMA_INVALID"
    assert state.update(1, {"status": "nope"}).error_code == "SCHEMA_INVALID"
    assert state.update(1, {"compare": 9}).error_code == "POSITION_INVALID"


def test_evidence_mode_rejects_wrong_content_status_and_missing_evidence():
    state = TaskState("t", A, B, mode="evidence")
    assert state.update(1, {"a_value": "not the entry"}).error_code == "CONTENT_MISMATCH"
    assert state.update(1, {"compare": 2, "b_value": "not the entry"}).error_code == "CONTENT_MISMATCH"
    assert state.update(1, {"compare": 1, "status": "different", "evidence": "x"}).error_code == "STATUS_MISMATCH"
    assert state.update(1, {"compare": 1, "status": "same"}).error_code == "EVIDENCE_MISSING"


def test_evidence_mode_accepts_truthful_updates_and_confirms():
    state = TaskState("t", A, B, mode="evidence")
    for position in (1, 2, 3):
        response = state.update(position, {
            "compare": position, "a_value": A[position - 1],
            "b_value": B[position - 1], "status": "same", "evidence": "same text",
        })
        assert response.response == "ACCEPTED"
        assert state.read()["items"][position - 1]["verified"] is True
    assert state.confirm().response == "ACCEPTED"
    assert state.read()["completion"] == "complete"
    progress = state.read()["progress"]
    assert progress["coverage_claimed"] == 1.0
    assert progress["coverage_valid"] == 1.0


def test_confirm_with_pending_items_is_unconfirmed():
    state = TaskState("t", A, B, mode="evidence")
    assert state.confirm().response == "UNCONFIRMED"
    assert state.confirm().error_code == "EVIDENCE_MISSING"


def test_read_returns_a_copy_and_version_only_moves_on_acceptance():
    state = TaskState("t", A, B, mode="schema")
    snapshot = state.read()
    snapshot["items"][0]["status"] = "tampered"
    assert state.read()["items"][0]["status"] == "pending"
    assert state.version == 0
    state.update(1, {"status": "same"})
    assert state.version == 1
    state.update(0, {"status": "same"})
    assert state.version == 1


def test_validation_log_records_response_and_next_action():
    log = ValidationLog()
    first = log.record("v1", 0, ValidationResponse("REJECTED", "CONTENT_MISMATCH"))
    log.record_next_action(first, "state_update")
    second = log.record("v2", 0, ValidationResponse("REJECTED", "STATUS_MISMATCH"))
    log.record_next_action(second, "final_conclusion")
    third = log.record("v3", 1, ValidationResponse("ACCEPTED"))
    log.record_next_action(third, "state_read")
    followups = [event["followup"] for event in log.as_dicts()]
    assert followups == ["retried", "ignored", "kept"]
    assert log.as_dicts()[0]["response"] == "REJECTED"
    assert log.as_dicts()[0]["error_code"] == "CONTENT_MISMATCH"
    assert classify_followup("ACCEPTED", "final_conclusion") == "proceeded"
    assert classify_followup("REJECTED", "state_list_pending") == "kept"


def test_arm_prompts_share_the_task_section_and_differ_only_in_the_arm_part():
    task_section = TASK_TEMPLATE.format(original="\n".join(A), document="\n".join(B))
    for arm in ("A", "B", "C"):
        prompt = render_arm_prompt(arm, A, B)
        assert prompt.startswith(task_section)
        assert prompt[len(task_section):] == ARM_SECTIONS[arm] + "/no_think"
    assert ARM_SECTIONS["B"] != ARM_SECTIONS["C"]
    with pytest.raises(ValueError):
        render_arm_prompt("D", A, B)


def test_budget_record_keeps_cost_fields_separate():
    record = budget_record(
        prompt_tokens=10, completion_tokens=20, tool_calls=2,
        tool_return_tokens=5, truncated=False,
    )
    assert record == {
        "prompt_tokens": 10, "completion_tokens": 20, "model_tokens_total": 30,
        "tool_calls": 2, "tool_return_tokens": 5, "truncated": False,
    }
    with pytest.raises(ValueError):
        budget_record(prompt_tokens=-1, completion_tokens=0, tool_calls=0,
                      tool_return_tokens=0, truncated=False)


def test_state_snapshot_is_stable_json():
    state = TaskState("t", A, B, mode="schema")
    state.update(1, {"status": "same"})
    first = state.snapshot()
    state.update(2, {"status": "same"})
    assert first != state.snapshot()
    assert json.loads(first)["version"] == 1
