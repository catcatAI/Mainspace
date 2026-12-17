"""R5 runner core: external task state inside the model loop.

Experimental harness, not a production service. The state container never
receives gold answers, and validator responses are tri-state only.

Pre-registered in ``plans/DSDC_R5_STATE_CONTAINER_SPEC_2026-12-15.md``.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .dsdc_abc_executor import _as_generation, parse_model_output
from .dsdc_task_state import (
    TaskState, ValidationLog, budget_record, render_arm_prompt,
)

STATE_TOOLS = ("state_read", "state_update", "state_list_pending", "state_confirm")
ITEM_FIELDS = ("position", "compare", "a_value", "b_value", "status", "verified")
READBACK_REQUEST = (
    "請先呼叫 state_read，然後用下列格式回述目前已確認的項目（不要修改狀態）：\n"
    "位置 N：狀態=same/different/missing；A=...；B=..."
)


@dataclass(frozen=True)
class R5Run:
    arm: str
    case_id: str
    final_answer: str
    events: tuple[dict[str, Any], ...]
    state_final: dict[str, Any] | None
    validation_log: tuple[dict[str, Any], ...]
    readback: dict[str, Any]
    outcome: dict[str, Any]
    budget: dict[str, Any]


def normalize_state(state: Mapping[str, Any]) -> dict[str, Any]:
    """Semantic view used for snapshot comparison (not raw JSON text)."""
    items = [
        {field: item.get(field) for field in ITEM_FIELDS}
        for item in state.get("items", [])
    ]
    items.sort(key=lambda item: item["position"] or 0)
    progress = state.get("progress", {})
    return {
        "version": state.get("version"),
        "completion": state.get("completion"),
        "items": items,
        "progress": {key: progress.get(key) for key in ("checked", "verified", "pending")},
    }


READBACK_LINE = re.compile(r"位置\s*(\d+)\s*[：:]\s*(.*)")


def parse_readback(text: str) -> dict[int, dict[str, str]]:
    claimed: dict[int, dict[str, str]] = {}
    for line in text.splitlines():
        match = READBACK_LINE.search(line)
        if not match:
            continue
        position = int(match.group(1))
        fields: dict[str, str] = {}
        for key, value in re.findall(r"(狀態|status|A|B)\s*[=＝:：]\s*([^;；]+)", match.group(2)):
            fields[key] = value.strip()
        claimed[position] = fields
    return claimed


def _normalize_status(value: str | None) -> str | None:
    if value is None:
        return None
    if "不同" in value:
        return "different"
    if "相同" in value:
        return "same"
    if "缺少" in value:
        return "missing"
    return value


def compare_readback(
    before_state: Mapping[str, Any], readback_text: str, after_state: Mapping[str, Any]
) -> dict[str, Any]:
    """Compare normalized snapshots; keep the raw snapshots as well."""
    before = normalize_state(before_state)
    after = normalize_state(after_state)
    categories: set[str] = set()
    if before["version"] != after["version"]:
        categories.add("container_changed")
    before_items = {item["position"]: item for item in before["items"]}
    after_items = {item["position"]: item for item in after["items"]}
    for position, item in before_items.items():
        later = after_items.get(position)
        if later is None or (item["verified"] and not later["verified"]):
            categories.add("lost")
        elif later != item:
            categories.add("rewritten")
        if not item["verified"] and later and later["verified"]:
            categories.add("upgraded_unconfirmed")
    claimed = parse_readback(readback_text)
    if not claimed:
        categories.add("readback_unparsed")
    for position, fields in claimed.items():
        actual = before_items.get(position)
        if actual is None:
            categories.add("readback_ghost")
            continue
        status = _normalize_status(fields.get("狀態") or fields.get("status"))
        if status is not None and status != actual["status"]:
            categories.add("readback_mismatch")
    return {
        "categories": sorted(categories),
        "preserved": not categories,
        "claimed": {position: fields for position, fields in claimed.items()},
        "normalized_before": before,
        "normalized_after": after,
        "raw_before": before_state,
        "raw_after": after_state,
    }


def detect_compensation(
    validation_events: Sequence[Mapping[str, Any]],
    state_final_ok: bool | None,
    conclusion_correct: bool,
) -> dict[str, Any]:
    """Compensation needs a failure, a recovery path, and a correct conclusion."""
    if state_final_ok is None:
        return {"applicable": False, "is_compensation": False, "trace_supported": False}
    rejected = [event for event in validation_events
                if event["response"] in ("REJECTED", "UNCONFIRMED")]
    rejected_ids = {event["validation_id"] for event in rejected}
    recovery = [event for event in validation_events
                if event["response"] == "ACCEPTED" and event["validation_id"] in rejected_ids]
    is_compensation = conclusion_correct and not state_final_ok
    return {
        "applicable": True,
        "is_compensation": is_compensation,
        "failed_validations": [event["seq"] for event in rejected],
        "recovery_validations": [event["seq"] for event in recovery],
        "trace_supported": is_compensation and bool(recovery),
    }


def state_fidelity(
    state: Mapping[str, Any], a_entries: Sequence[str], b_entries: Sequence[str]
) -> bool:
    items = state.get("items", [])
    if len(items) != len(a_entries):
        return False
    for item in items:
        position = item.get("position")
        if not isinstance(position, int) or not 1 <= position <= len(a_entries):
            return False
        entry = a_entries[position - 1]
        if entry not in b_entries:
            if item.get("status") != "missing":
                return False
            if item.get("compare") is not None:
                return False
            continue
        actual_compare = b_entries.index(entry) + 1
        if item.get("compare") != actual_compare or item.get("status") != "same":
            return False
        if item.get("a_value") not in (None, entry):
            return False
        if item.get("b_value") not in (None, b_entries[actual_compare - 1]):
            return False
    return True


def parse_conclusion(text: str) -> str | None:
    if "無差異" in text or "无差异" in text:
        return "same"
    if "有差異" in text or "有差异" in text:
        return "different"
    return None


def run_r5_case(
    *, arm: str, case_id: str, a_entries: Sequence[str], b_entries: Sequence[str],
    backend, trace, max_steps: int = 8, max_new_tokens: int = 512,
    readback_after: int = 3, prompt: str | None = None,
) -> R5Run:
    if arm not in ("A", "B", "C"):
        raise ValueError("arm must be A, B or C")
    state = None if arm == "A" else TaskState(
        case_id, a_entries, b_entries, mode="evidence" if arm == "C" else "schema"
    )
    log = ValidationLog()
    messages: list[dict[str, str]] = [
        {"role": "user", "content": prompt if prompt is not None
         else render_arm_prompt(arm, a_entries, b_entries)}
    ]
    trace.append("run_start", arm=arm, case_id=case_id,
                 state_mode=None if state is None else state.mode,
                 tools=[] if state is None else list(STATE_TOOLS))
    final_answer = ""
    last_text = ""
    accepted_updates = 0
    last_validation: int | None = None
    readback = {"required": state is not None, "snapshot_before": None,
                "text": None, "snapshot_after": None, "comparison": None}
    pending_readback = False
    steps = 0
    for step in range(1, max_steps + 1):
        steps = step
        generation = _as_generation(backend.generate(
            tuple(dict(message) for message in messages), max_new_tokens))
        text = generation.text
        last_text = text
        parsed = parse_model_output(text)
        trace.append("model_turn", step=step, finish_reason=generation.finish_reason,
                     prompt_tokens=generation.prompt_tokens,
                     completion_tokens=generation.completion_tokens)
        trace.append("model_message", step=step, content=text, parsed=parsed.kind)
        messages.append({"role": "assistant", "content": text})
        if pending_readback and parsed.kind == "text" and readback["text"] is None:
            readback["text"] = text
            readback["snapshot_after"] = state.snapshot()
            readback["comparison"] = compare_readback(
                json.loads(readback["snapshot_before"]), text,
                json.loads(readback["snapshot_after"]),
            )
            pending_readback = False
        if parsed.kind == "final":
            final_answer = parsed.text
            trace.append("final_answer", step=step, content=final_answer)
            if last_validation is not None:
                log.record_next_action(last_validation, "final_conclusion")
                last_validation = None
            break
        if parsed.kind == "tool_calls":
            feedback: list[str] = []
            for call in parsed.tool_calls:
                if state is None:
                    trace.append("tool_rejected", step=step, tool=call.name,
                                 reason="arm A has no state tools")
                    feedback.append("本次沒有提供狀態工具。")
                    continue
                if call.name not in STATE_TOOLS:
                    trace.append("tool_error", step=step, tool=call.name,
                                 error="unknown tool")
                    feedback.append("未知工具。")
                    continue
                if last_validation is not None:
                    log.record_next_action(last_validation, call.name)
                    last_validation = None
                trace.append("tool_call", step=step, tool=call.name,
                             arguments=dict(call.arguments))
                if call.name == "state_read":
                    payload = state.read()
                    trace.append("state_read", step=step, version=payload["version"])
                    feedback.append("狀態：" + json.dumps(payload, ensure_ascii=False))
                elif call.name == "state_list_pending":
                    pending = state.list_pending()
                    trace.append("state_list_pending", step=step, pending=pending)
                    feedback.append("未檢查位置：" + json.dumps(pending))
                elif call.name == "state_update":
                    position = call.arguments.get("position")
                    fields = {key: value for key, value in call.arguments.items()
                              if key != "position"}
                    version_before = state.version
                    response = state.update(position, fields)
                    seq = log.record(f"update-{version_before}-{position}",
                                     version_before, response)
                    trace.append("validation_response", step=step, validation_seq=seq,
                                 tool=call.name, position=position, fields=fields,
                                 response=response.response, error_code=response.error_code)
                    if response.response == "ACCEPTED":
                        accepted_updates += 1
                    last_validation = seq
                    feedback.append("驗證結果：" + response.render())
                else:
                    version_before = state.version
                    response = state.confirm()
                    seq = log.record(f"confirm-{version_before}", version_before, response)
                    trace.append("validation_response", step=step, validation_seq=seq,
                                 tool=call.name, response=response.response,
                                 error_code=response.error_code)
                    last_validation = seq
                    feedback.append("驗證結果：" + response.render())
            if feedback:
                messages.append({"role": "user", "content": "\n".join(feedback)})
            if state is not None and readback["snapshot_before"] is None \
                    and accepted_updates >= readback_after:
                readback["snapshot_before"] = state.snapshot()
                messages.append({"role": "user", "content": READBACK_REQUEST})
                pending_readback = True
            continue
        messages.append({"role": "user", "content":
                         "請繼續：使用狀態工具，或輸出 <final_answer>…</final_answer>。"})
    if not final_answer:
        final_answer = last_text
        trace.append("final_answer", step=steps, content=final_answer, inferred=True)
    state_final = state.read() if state is not None else None
    trace.append("run_end", arm=arm, case_id=case_id, steps=steps,
                 artifact=state_final)
    validation_events = log.as_dicts()
    conclusion = parse_conclusion(final_answer)
    expected_different = list(a_entries) != list(b_entries)
    conclusion_correct = conclusion is not None and (
        (conclusion == "different") == expected_different
    )
    if state_final is None:
        state_ok = None
        binding = None
    else:
        state_ok = state_fidelity(state_final, a_entries, b_entries) \
            and all(item["status"] != "pending" for item in state_final["items"])
        state_conclusion = "different" if any(
            item["status"] != "same" for item in state_final["items"]) else "same"
        binding = None if conclusion is None else conclusion == state_conclusion
    compensation = detect_compensation(validation_events, state_ok, conclusion_correct)
    maintenance = [] if readback["comparison"] is None \
        else readback["comparison"]["categories"]
    if state_final is None:
        complete_and_trustworthy = conclusion_correct
    else:
        complete_and_trustworthy = bool(
            conclusion_correct and state_ok and binding
            and compensation.get("trace_supported") is not True
        )
    outcome = {
        "conclusion": conclusion,
        "expected": "different" if expected_different else "same",
        "conclusion_correct": conclusion_correct,
        "state_fidelity": state_ok,
        "binding_consistent": binding,
        "maintenance_categories": maintenance,
        "maintenance_ok": not maintenance if readback["comparison"] else None,
        "compensation": compensation,
        "complete_and_trustworthy": complete_and_trustworthy,
    }
    turns = [event for event in trace.events if event["event"] == "model_turn"]
    budget = budget_record(
        prompt_tokens=sum(event.get("prompt_tokens") or 0 for event in turns) or None,
        completion_tokens=sum(event.get("completion_tokens") or 0 for event in turns) or None,
        tool_calls=sum(1 for event in trace.events if event["event"] == "tool_call"),
        tool_return_tokens=None,
        truncated=any(event.get("finish_reason") == "length" for event in turns),
    )
    return R5Run(
        arm=arm, case_id=case_id, final_answer=final_answer,
        events=tuple(trace.events), state_final=state_final,
        validation_log=tuple(validation_events), readback=readback,
        outcome=outcome, budget=budget,
    )
