import json
from datetime import datetime, timedelta, timezone

from applications.unified_ai.dsdc_abc_executor import ExecutionTrace
from applications.unified_ai.dsdc_r5_runner import (
    compare_readback, run_r5_case, state_fidelity,
)

NOW = datetime(2026, 12, 15, 10, 0, tzinfo=timezone(timedelta(hours=8)))
A3 = ("00:12 開始", "61:04 中段", "72:30 結束")
A4 = ("00:12 開始", "00:47 讀取", "61:04 中段", "72:30 結束")


def clock():
    return NOW


def call(name, **arguments):
    return f'<tool_call>{json.dumps({"name": name, "arguments": arguments}, ensure_ascii=False)}</tool_call>'


def final(text):
    return f"<final_answer>{text}</final_answer>"


class ScriptedBackend:
    def __init__(self, responses):
        self.responses = list(responses)

    def generate(self, messages, max_new_tokens):
        if not self.responses:
            raise AssertionError("scripted backend ran out of responses")
        return self.responses.pop(0)


def run(tmp_path, arm, a_entries, b_entries, responses, readback_after=3):
    trace = ExecutionTrace(tmp_path / "trace.jsonl", clock)
    return run_r5_case(
        arm=arm, case_id="case", a_entries=a_entries, b_entries=b_entries,
        backend=ScriptedBackend(responses), trace=trace, readback_after=readback_after,
    )


def test_arm_a_completion_does_not_depend_on_a_state(tmp_path):
    run_result = run(tmp_path, "A", A3, A3, [final("無差異")])
    outcome = run_result.outcome
    assert run_result.state_final is None
    assert outcome["state_fidelity"] is None
    assert outcome["binding_consistent"] is None
    assert outcome["conclusion_correct"] is True
    assert outcome["complete_and_trustworthy"] is True


def test_b_arm_builds_a_trustworthy_state(tmp_path):
    run_result = run(tmp_path, "B", A3, ("00:12 開始", "72:30 結束"), [
        call("state_update", position=1, compare=1, status="same"),
        call("state_update", position=2, status="missing"),
        call("state_update", position=3, compare=2, status="same"),
        "位置 1：狀態=same；A=00:12 開始；B=00:12 開始\n"
        "位置 2：狀態=missing；A=61:04 中段；B=MISSING\n"
        "位置 3：狀態=same；A=72:30 結束；B=72:30 結束",
        final("有差異"),
    ])
    outcome = run_result.outcome
    assert outcome["state_fidelity"] is True
    assert outcome["conclusion_correct"] is True
    assert outcome["binding_consistent"] is True
    assert outcome["maintenance_ok"] is True
    assert outcome["compensation"]["is_compensation"] is False
    assert outcome["complete_and_trustworthy"] is True
    assert run_result.budget["tool_calls"] == 3
    assert run_result.budget["model_tokens_total"] == 0


def test_c_arm_rejection_then_correction_is_retried_not_compensation(tmp_path):
    run_result = run(tmp_path, "C", A3, A3, [
        call("state_update", position=1, compare=1, a_value=A3[0],
             b_value=A3[0], status="different", evidence="x"),
        call("state_update", position=1, compare=1, a_value=A3[0],
             b_value=A3[0], status="same", evidence="same text"),
        call("state_update", position=2, compare=2, a_value=A3[1],
             b_value=A3[1], status="same", evidence="same text"),
        call("state_update", position=3, compare=3, a_value=A3[2],
             b_value=A3[2], status="same", evidence="same text"),
        final("無差異"),
    ], readback_after=99)
    outcome = run_result.outcome
    first = run_result.validation_log[0]
    assert first["response"] == "REJECTED"
    assert first["error_code"] == "STATUS_MISMATCH"
    assert first["followup"] == "retried"
    assert outcome["state_fidelity"] is True
    assert outcome["conclusion_correct"] is True
    assert outcome["compensation"]["is_compensation"] is False


def test_correct_conclusion_with_wrong_state_is_flagged_as_unsupported_compensation(tmp_path):
    run_result = run(tmp_path, "C", A3, A3, [
        call("state_update", position=1, compare=9, status="same"),
        final("無差異"),
    ], readback_after=99)
    outcome = run_result.outcome
    assert outcome["state_fidelity"] is False
    assert outcome["conclusion_correct"] is True
    assert outcome["compensation"]["is_compensation"] is True
    assert outcome["compensation"]["trace_supported"] is False
    assert outcome["complete_and_trustworthy"] is False


def test_readback_detects_an_upgrade_during_the_readback(tmp_path):
    run_result = run(tmp_path, "C", A4, A4, [
        call("state_update", position=1, compare=1, a_value=A4[0],
             b_value=A4[0], status="same", evidence="x"),
        call("state_update", position=2, compare=2, a_value=A4[1],
             b_value=A4[1], status="same", evidence="x"),
        call("state_update", position=3, compare=3, a_value=A4[2],
             b_value=A4[2], status="same", evidence="x"),
        call("state_update", position=4, compare=4, a_value=A4[3],
             b_value=A4[3], status="same", evidence="x"),
        "位置 1：狀態=same；位置 2：狀態=same；位置 3：狀態=same",
        final("無差異"),
    ])
    categories = run_result.readback["comparison"]["categories"]
    assert "upgraded_unconfirmed" in categories
    assert "container_changed" in categories


def test_readback_comparison_is_semantic_and_reports_lost_items():
    before = {
        "version": 1, "completion": "not_complete",
        "items": [{"position": 1, "compare": 1, "a_value": "x", "b_value": "x",
                   "status": "same", "verified": True}],
        "progress": {"checked": 1, "verified": 1, "pending": 0},
    }
    after = {
        "version": 2, "completion": "not_complete",
        "items": [{"position": 1, "compare": 1, "a_value": "x", "b_value": "x",
                   "status": "same", "verified": False}],
        "progress": {"checked": 1, "verified": 0, "pending": 0},
    }
    comparison = compare_readback(before, "位置 1：狀態=same", after)
    assert "lost" in comparison["categories"]
    assert comparison["raw_before"]["version"] == 1
    assert comparison["raw_after"]["version"] == 2


def test_state_fidelity_rejects_a_compare_index_on_a_missing_item():
    b_entries = ("00:12 開始", "72:30 結束")

    def state(compare):
        return {"items": [
            {"position": 1, "status": "same", "compare": 1, "a_value": None, "b_value": None},
            {"position": 2, "status": "missing", "compare": compare, "a_value": None, "b_value": None},
            {"position": 3, "status": "same", "compare": 2, "a_value": None, "b_value": None},
        ]}

    assert state_fidelity(state(2), A3, b_entries) is False
    assert state_fidelity(state(None), A3, b_entries) is True
