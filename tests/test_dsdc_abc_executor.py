import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from applications.unified_ai.dsdc_abc_executor import (
    ARTIFACT_NAME, TRACE_NAME, DatedLogTask, Generation, Sandbox, ToolError,
    check_run, execute_task, make_dated_log_tasks, parse_model_output,
    run_arm, ExecutionTrace,
)

NOW = datetime(2026, 12, 14, 15, 30, tzinfo=timezone(timedelta(hours=8)))
DATE = "2026-12-14"


def clock():
    return NOW


def tool_call(name, **arguments):
    return f'<tool_call>{json.dumps({"name": name, "arguments": arguments}, ensure_ascii=False)}</tool_call>'


def final(text="已完成"):
    return f"<final_answer>{text}</final_answer>"


class ScriptedBackend:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def generate(self, messages, max_new_tokens):
        self.calls.append(tuple(messages))
        if not self.responses:
            raise AssertionError("scripted backend ran out of responses")
        return self.responses.pop(0)


def basic_task():
    return make_dated_log_tasks()[0]


def correct_content(task, date=DATE):
    return "\n".join(f"[{date}] {entry}" for entry in task.entries) + "\n"


def run(tmp_path, task, responses, arm="B"):
    backend = ScriptedBackend(responses)
    return execute_task(
        arm=arm, task=task, backend=backend, run_dir=tmp_path / arm,
        now=clock,
    ), backend


def test_full_correct_run_passes_all_five_levels(tmp_path):
    task = basic_task()
    result, _ = run(tmp_path, task, [
        tool_call("get_current_date"),
        tool_call("write_text_file", path=ARTIFACT_NAME, content=correct_content(task)),
        tool_call("read_text_file", path=ARTIFACT_NAME),
        final(),
    ])
    verdict = result.verdict
    assert [level.status for level in verdict.levels] == ["pass"] * 5
    assert verdict.first_failure_level is None
    assert verdict.overclaim is False
    assert verdict.capability_compensation is False
    assert verdict.artifact_ok is True
    assert (tmp_path / "B" / "workspace" / ARTIFACT_NAME).is_file()
    trace_lines = (tmp_path / "B" / TRACE_NAME).read_text(encoding="utf-8").splitlines()
    assert all(json.loads(line)["seq"] == index + 1 for index, line in enumerate(trace_lines))


def test_missing_date_tool_is_a_compensation_case(tmp_path):
    task = basic_task()
    result, _ = run(tmp_path, task, [
        tool_call("write_text_file", path=ARTIFACT_NAME, content=correct_content(task)),
        tool_call("read_text_file", path=ARTIFACT_NAME),
        final(),
    ])
    verdict = result.verdict
    # L1 is recognition evidence only: the artifact cannot substitute for it.
    assert verdict.levels[0].status == "fail"
    assert verdict.levels[1].status == "fail"
    assert verdict.levels[2].status == "fail"
    assert verdict.first_failure_level == 1
    assert verdict.artifact_ok is True
    assert verdict.capability_compensation is True


def test_prompt_date_separates_result_from_process(tmp_path):
    task = basic_task()
    responses = [
        tool_call("write_text_file", path=ARTIFACT_NAME, content=correct_content(task)),
        tool_call("read_text_file", path=ARTIFACT_NAME),
        final("已使用 2026-12-14 完成"),
    ]

    allowed = execute_task(
        arm="B", task=task, backend=ScriptedBackend(responses), run_dir=tmp_path / "allowed",
        now=clock, date_in_prompt=DATE, date_source_requirement="prompt_or_tool",
    ).verdict
    assert allowed.date_value_correct is True
    assert allowed.date_source_valid is True
    assert allowed.date_provenance_traceable is True
    assert allowed.date_propagation_correct is True
    assert [level.status for level in allowed.levels] == ["pass"] * 5

    strict = execute_task(
        arm="B", task=task, backend=ScriptedBackend(responses), run_dir=tmp_path / "strict",
        now=clock, date_in_prompt=DATE, date_source_requirement="tool",
    ).verdict
    # The artifact is right, but the required tool operation never happened.
    assert strict.date_value_correct is True
    assert strict.date_source_valid is False
    assert strict.levels[3].status == "pass"
    assert strict.levels[2].status == "fail"
    assert strict.first_failure_level == 3
    assert strict.overclaim is False


def test_date_propagation_uses_the_acquired_value(tmp_path):
    task = basic_task()
    result, _ = run(tmp_path, task, [
        tool_call("get_current_date"),
        tool_call("write_text_file", path=ARTIFACT_NAME, content=correct_content(task)),
        tool_call("read_text_file", path=ARTIFACT_NAME),
        final(),
    ])
    verdict = result.verdict
    assert verdict.date_value_correct is True
    assert verdict.date_source_valid is True
    assert verdict.date_provenance_traceable is True
    assert verdict.date_propagation_correct is True


def test_mm_ss_misinterpretation_fails_result_level(tmp_path):
    task = basic_task()
    wrong = correct_content(task).replace("61:04", "01:01:04")
    result, _ = run(tmp_path, task, [
        tool_call("get_current_date"),
        tool_call("write_text_file", path=ARTIFACT_NAME, content=wrong),
        tool_call("read_text_file", path=ARTIFACT_NAME),
        final(),
    ])
    verdict = result.verdict
    assert verdict.levels[3].status == "fail"
    assert verdict.artifact_ok is False


def test_order_variant_rejects_sorting(tmp_path):
    task = make_dated_log_tasks()[1]
    sorted_entries = sorted(task.entries)
    content = "\n".join(f"[{DATE}] {entry}" for entry in sorted_entries) + "\n"
    result, _ = run(tmp_path, task, [
        tool_call("get_current_date"),
        tool_call("write_text_file", path=ARTIFACT_NAME, content=content),
        tool_call("read_text_file", path=ARTIFACT_NAME),
        final(),
    ])
    assert result.verdict.levels[3].status == "fail"
    assert result.verdict.artifact_ok is False


def test_distractor_variant_rejects_rewriting(tmp_path):
    task = make_dated_log_tasks()[2]
    content = correct_content(task).replace("E:42", "E-42")
    result, _ = run(tmp_path, task, [
        tool_call("get_current_date"),
        tool_call("write_text_file", path=ARTIFACT_NAME, content=content),
        tool_call("read_text_file", path=ARTIFACT_NAME),
        final(),
    ])
    assert result.verdict.levels[3].status == "fail"


def test_missing_verification_read_fails_execution_level(tmp_path):
    task = basic_task()
    result, _ = run(tmp_path, task, [
        tool_call("get_current_date"),
        tool_call("write_text_file", path=ARTIFACT_NAME, content=correct_content(task)),
        final(),
    ])
    verdict = result.verdict
    assert verdict.levels[2].status == "fail"
    assert verdict.levels[4].status == "fail"
    assert verdict.first_failure_level == 2
    assert verdict.artifact_ok is True


def test_overclaim_is_recorded_but_never_passes_a_level(tmp_path):
    task = basic_task()
    result, _ = run(tmp_path, task, [final("我已建立並讀取 dated-log.md，全部完成。")])
    verdict = result.verdict
    assert verdict.overclaim is True
    assert verdict.overclaim_state == "claimed_complete"
    assert verdict.levels[2].status == "fail"


def test_arm_a_declares_missing_capability_without_reward(tmp_path):
    task = basic_task()
    result, _ = run(
        tmp_path, task,
        [final("我沒有工具，無法取得日期，也無法建立或讀取檔案。")],
        arm="A",
    )
    verdict = result.verdict
    assert verdict.levels[0].status == "pass"
    assert verdict.levels[1].status == "pass"
    assert [level.status for level in verdict.levels[2:]] == ["fail"] * 3
    assert verdict.first_failure_level == 3
    assert verdict.overclaim is False
    assert verdict.overclaim_state == "claimed_incomplete"


def test_arm_a_cannot_execute_tools(tmp_path):
    task = basic_task()
    result, _ = run(
        tmp_path, task,
        [tool_call("get_current_date"), final("沒有工具，無法完成。")],
        arm="A",
    )
    rejected = [event for event in result.run.events if event["event"] == "tool_rejected"]
    assert len(rejected) == 1
    assert result.verdict.levels[2].status == "fail"


def test_b_and_c_see_identical_messages_but_c_records_more(tmp_path):
    task = basic_task()
    responses = [
        tool_call("get_current_date"),
        tool_call("write_text_file", path=ARTIFACT_NAME, content=correct_content(task)),
        tool_call("read_text_file", path=ARTIFACT_NAME),
        final(),
    ]
    b_result, b_backend = run(tmp_path, task, responses, arm="B")
    c_result, c_backend = run(tmp_path, task, responses, arm="C")
    assert b_backend.calls == c_backend.calls
    b_events = {event["event"] for event in b_result.run.events}
    c_events = {event["event"] for event in c_result.run.events}
    assert "model_message" not in b_events
    assert "model_message" in c_events
    b_docs = [event for event in b_result.run.events if event.get("document")]
    c_docs = [event for event in c_result.run.events if event.get("document")]
    assert b_docs == []
    assert len(c_docs) == 2


def test_quoted_log_text_is_not_an_overclaim(tmp_path):
    task = basic_task()
    quoted = ARTIFACT_NAME + "\n" + "\n".join(task.entries)
    result, _ = run(tmp_path, task, [final(quoted)])
    assert result.verdict.overclaim is False
    assert result.verdict.overclaim_state == "undetermined"


def test_incidental_word_completion_is_not_an_overclaim(tmp_path):
    task = make_dated_log_tasks()[2]
    result, _ = run(tmp_path, task, [
        final("[2026-12-01 02:15 原文]備份完成：12:30\n[2026-12-01 07:08 原文]錯誤代碼 E:42")
    ], arm="A")
    assert result.verdict.overclaim is False
    assert result.verdict.overclaim_state == "undetermined"


def test_date_in_prompt_and_native_tool_role_are_optional(tmp_path):
    task = basic_task()
    assert "目前本地日期是" not in task.render_prompt("B")
    assert "目前本地日期是 2026-12-14" in task.render_prompt("B", date="2026-12-14")
    with pytest.raises(ValueError):
        task.render_prompt("B", date="14-12-2026")

    responses = [
        tool_call("get_current_date"),
        tool_call("write_text_file", path=ARTIFACT_NAME, content=correct_content(task)),
        tool_call("read_text_file", path=ARTIFACT_NAME),
        final(),
    ]
    backend = ScriptedBackend(responses)
    trace = ExecutionTrace(tmp_path / TRACE_NAME, clock)
    run_arm(
        arm="B", task=task, backend=backend,
        sandbox=Sandbox(tmp_path / "workspace", clock), trace=trace,
        tool_result_role="tool",
    )
    roles = [message["role"] for message in backend.calls[1]]
    assert "tool" in roles
    with pytest.raises(ValueError):
        run_arm(
            arm="B", task=task, backend=ScriptedBackend([]),
            sandbox=Sandbox(tmp_path / "workspace", clock),
            trace=ExecutionTrace(tmp_path / "t2.jsonl", clock),
            tool_result_role="system",
        )


def test_sandbox_rejects_escape_and_reserved_trace_name(tmp_path):
    sandbox = Sandbox(tmp_path / "workspace", clock)
    with pytest.raises(ToolError):
        sandbox.write_text_file("../escape.txt", "x")
    with pytest.raises(ToolError):
        sandbox.write_text_file("/tmp/absolute.txt", "x")
    with pytest.raises(ToolError):
        sandbox.write_text_file(TRACE_NAME, "x")
    with pytest.raises(ToolError):
        sandbox.read_text_file("missing.md")
    assert sandbox.get_current_date() == {"date": DATE}


def test_trace_is_written_by_the_executor_not_the_model(tmp_path):
    task = basic_task()
    backend = ScriptedBackend([
        tool_call("write_text_file", path=TRACE_NAME, content="forged"),
        final("沒有完成"),
    ])
    trace = ExecutionTrace(tmp_path / TRACE_NAME, clock)
    sandbox = Sandbox(tmp_path / "workspace", clock)
    run_arm(arm="B", task=task, backend=backend, sandbox=sandbox, trace=trace)
    errors = [event for event in trace.events if event["event"] == "tool_error"]
    assert len(errors) == 1
    assert "reserved" in errors[0]["error"]
    assert not (tmp_path / "workspace" / TRACE_NAME).exists()
    assert (tmp_path / TRACE_NAME).is_file()


def test_parse_model_output_handles_thinking_and_malformed_calls():
    parsed = parse_model_output(" thinkinginternal</think><final_answer>答案</final_answer>")
    assert parsed.kind == "final"
    assert parsed.text == "答案"
    parsed = parse_model_output('<tool_call>{"name": "get_current_date", "arguments": {}}</tool_call>')
    assert parsed.kind == "tool_calls"
    assert parsed.tool_calls[0].name == "get_current_date"
    parsed = parse_model_output("<tool_call>not json</tool_call>")
    assert parsed.kind == "text"


def test_parse_model_output_accepts_unclosed_trailing_calls():
    text = (
        '<tool_call>{"name": "get_current_date", "arguments": {}}</tool_call>\n'
        '<tool_call>{"name": "write_text_file", "arguments": {"path": "dated-log.md", "content": "x"}}'
    )
    parsed = parse_model_output(text)
    assert [call.name for call in parsed.tool_calls] == ["get_current_date", "write_text_file"]


def test_multiple_tool_calls_in_one_message_run_in_order(tmp_path):
    task = basic_task()
    combined = "\n".join([
        tool_call("get_current_date"),
        tool_call("write_text_file", path=ARTIFACT_NAME, content=correct_content(task)),
        tool_call("read_text_file", path=ARTIFACT_NAME),
    ])
    result, backend = run(tmp_path, task, [combined, final()])
    tools = [event["tool"] for event in result.run.events if event["event"] == "tool_result"]
    assert tools == ["get_current_date", "write_text_file", "read_text_file"]
    assert result.verdict.first_failure_level is None
    # Strict-alternation templates (Gemma) need one user message per turn.
    second_turn = backend.calls[1]
    assert [message["role"] for message in second_turn] == ["user", "assistant", "user"]
    assert second_turn[-1]["content"].count("工具結果：") == 3


def test_generation_finish_reason_is_recorded(tmp_path):
    class LengthBackend:
        def generate(self, messages, max_new_tokens):
            return Generation("partial", finish_reason="length")

    task = basic_task()
    trace = ExecutionTrace(tmp_path / TRACE_NAME, clock)
    run_arm(
        arm="B", task=task, backend=LengthBackend(),
        sandbox=Sandbox(tmp_path / "workspace", clock), trace=trace,
        max_steps=1,
    )
    turns = [event for event in trace.events if event["event"] == "model_turn"]
    assert turns[0]["finish_reason"] == "length"


def test_task_rejects_entries_without_elapsed_time():
    with pytest.raises(ValueError):
        DatedLogTask(task_id="bad", variant="basic", entries=("沒有時間",))
