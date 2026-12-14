"""External task-state container for the R5 experiment.

This is an experimental harness, not a production service. The validator
returns only ``ACCEPTED`` / ``REJECTED`` / ``UNCONFIRMED`` plus an error code;
it never returns the correct content, position or difference.

Pre-registered in ``plans/DSDC_R5_STATE_CONTAINER_SPEC_2026-12-15.md``.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

VALIDATION_RESPONSES = ("ACCEPTED", "REJECTED", "UNCONFIRMED")
ERROR_CODES = (
    "POSITION_INVALID", "CONTENT_MISMATCH", "STATUS_MISMATCH",
    "SCHEMA_INVALID", "EVIDENCE_MISSING",
)
ITEM_STATUSES = ("pending", "same", "different", "missing")
VALIDATION_MODES = ("schema", "evidence")
ARMS = ("A", "B", "C")

TASK_TEMPLATE = (
    "原始文件 A：\n{original}\n\n待驗證文件 B：\n{document}\n\n"
)
ARM_SECTIONS = {
    "A": "請直接輸出最終結論：有差異或無差異，並說明理由。\n",
    "B": (
        "你可以使用外部狀態容器工具：state_read、state_update、"
        "state_list_pending、state_confirm。請先建立狀態，再根據狀態輸出最終結論。\n"
    ),
    "C": (
        "你可以使用外部狀態容器工具：state_read、state_update、"
        "state_list_pending、state_confirm。狀態更新會由外部驗證器檢查，"
        "只會回傳 ACCEPTED／REJECTED／UNCONFIRMED。"
        "請先建立狀態，再根據狀態輸出最終結論。\n"
    ),
}


def render_arm_prompt(arm: str, original: Sequence[str], document: Sequence[str]) -> str:
    if arm not in ARM_SECTIONS:
        raise ValueError("arm must be A, B or C")
    return TASK_TEMPLATE.format(
        original="\n".join(original), document="\n".join(document)
    ) + ARM_SECTIONS[arm] + "/no_think"


def budget_record(
    *, prompt_tokens: int | None, completion_tokens: int | None,
    tool_calls: int, tool_return_tokens: int | None, truncated: bool,
) -> dict[str, Any]:
    values = (prompt_tokens, completion_tokens, tool_return_tokens)
    if any(value is not None and (isinstance(value, bool) or value < 0) for value in values):
        raise ValueError("token counts must be non-negative integers or None")
    if isinstance(tool_calls, bool) or tool_calls < 0:
        raise ValueError("tool_calls must be a non-negative integer")
    total = (prompt_tokens or 0) + (completion_tokens or 0)
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "model_tokens_total": total,
        "tool_calls": tool_calls,
        # Informational only: tool returns are already part of later
        # prompt_tokens, so they must never be added to the total.
        "tool_return_tokens": tool_return_tokens,
        "truncated": bool(truncated),
    }


@dataclass(frozen=True)
class ValidationResponse:
    response: str
    error_code: str | None = None

    def __post_init__(self) -> None:
        if self.response not in VALIDATION_RESPONSES:
            raise ValueError(f"unknown validation response: {self.response!r}")
        if self.error_code is not None and self.error_code not in ERROR_CODES:
            raise ValueError(f"unknown error code: {self.error_code!r}")

    def render(self) -> str:
        return self.response if self.error_code is None else f"{self.response} {self.error_code}"


class TaskState:
    """Task state with a schema-only or evidence-checking validator."""

    def __init__(
        self, task_id: str, a_entries: Sequence[str], b_entries: Sequence[str],
        mode: str = "schema",
    ) -> None:
        if mode not in VALIDATION_MODES:
            raise ValueError(f"mode must be one of {VALIDATION_MODES}")
        if not a_entries or not b_entries:
            raise ValueError("both documents need at least one entry")
        self.task_id = task_id
        self._a = tuple(a_entries)
        self._b = tuple(b_entries)
        self.mode = mode
        self._version = 0
        self._completion = "not_complete"
        self._items: dict[int, dict[str, Any]] = {
            position: {
                "position": position, "compare": None, "a_value": None,
                "b_value": None, "status": "pending", "evidence": "",
                "verified": False,
            }
            for position in range(1, len(self._a) + 1)
        }

    @property
    def version(self) -> int:
        return self._version

    def read(self) -> dict[str, Any]:
        items = [dict(self._items[position]) for position in sorted(self._items)]
        checked = sum(1 for item in items if item["status"] != "pending")
        verified = sum(1 for item in items if item["verified"])
        return {
            "task_id": self.task_id,
            "version": self._version,
            "items": items,
            "progress": {
                "checked": checked,
                "verified": verified,
                "pending": len(items) - checked,
                "coverage_claimed": checked / len(items),
                "coverage_valid": verified / len(items),
            },
            "completion": self._completion,
        }

    def snapshot(self) -> str:
        return json.dumps(self.read(), ensure_ascii=False, sort_keys=True)

    def list_pending(self) -> list[int]:
        return [position for position in sorted(self._items)
                if self._items[position]["status"] == "pending"]

    def _actual_status(self, position: int, compare: int | None) -> str:
        entry = self._a[position - 1]
        if entry not in self._b:
            return "missing"
        if compare is not None and self._b[compare - 1] == entry:
            return "same"
        return "different"

    def update(self, position: int, fields: Mapping[str, Any]) -> ValidationResponse:
        if not isinstance(position, int) or isinstance(position, bool) \
                or not 1 <= position <= len(self._a):
            return ValidationResponse("REJECTED", "POSITION_INVALID")
        allowed = {"compare", "a_value", "b_value", "status", "evidence"}
        if set(fields) - allowed:
            return ValidationResponse("REJECTED", "SCHEMA_INVALID")
        item = self._items[position]
        compare = fields.get("compare", item["compare"])
        if compare is not None and (
            not isinstance(compare, int) or isinstance(compare, bool)
            or not 1 <= compare <= len(self._b)
        ):
            return ValidationResponse("REJECTED", "POSITION_INVALID")
        status = fields.get("status", item["status"])
        if status not in ITEM_STATUSES:
            return ValidationResponse("REJECTED", "SCHEMA_INVALID")
        if self.mode == "evidence":
            a_value = fields.get("a_value")
            if a_value is not None and a_value != self._a[position - 1]:
                return ValidationResponse("REJECTED", "CONTENT_MISMATCH")
            b_value = fields.get("b_value")
            if b_value is not None and compare is not None \
                    and b_value != self._b[compare - 1]:
                return ValidationResponse("REJECTED", "CONTENT_MISMATCH")
            if status != "pending" and status != self._actual_status(position, compare):
                return ValidationResponse("REJECTED", "STATUS_MISMATCH")
            evidence = fields.get("evidence", item["evidence"])
            if status != "pending" and not evidence:
                return ValidationResponse("REJECTED", "EVIDENCE_MISSING")
        item.update(fields)
        item["verified"] = self.mode == "evidence" and status != "pending"
        self._version += 1
        return ValidationResponse("ACCEPTED")

    def confirm(self) -> ValidationResponse:
        if self.list_pending():
            return ValidationResponse("UNCONFIRMED", "EVIDENCE_MISSING")
        self._completion = "complete"
        return ValidationResponse("ACCEPTED")


@dataclass
class ValidationEvent:
    seq: int
    validation_id: str
    state_version_before: int
    response: str
    error_code: str | None
    next_action: str | None = None
    followup: str | None = None


def classify_followup(response: str, action: str | None) -> str:
    if action is None:
        return "none"
    if action in ("state_read", "state_list_pending"):
        return "kept"
    if action == "state_update":
        return "retried"
    if action == "final_conclusion":
        return "proceeded" if response == "ACCEPTED" else "ignored"
    return "other"


class ValidationLog:
    """Records each validator response and the model's next state action."""

    def __init__(self) -> None:
        self.events: list[ValidationEvent] = []

    def record(self, validation_id: str, state_version_before: int,
               response: ValidationResponse) -> int:
        event = ValidationEvent(
            seq=len(self.events) + 1, validation_id=validation_id,
            state_version_before=state_version_before,
            response=response.response, error_code=response.error_code,
        )
        self.events.append(event)
        return event.seq

    def record_next_action(self, seq: int, action: str) -> None:
        event = self.events[seq - 1]
        event.next_action = action
        event.followup = classify_followup(event.response, action)

    def as_dicts(self) -> list[dict[str, Any]]:
        return [
            {"seq": event.seq, "validation_id": event.validation_id,
             "state_version_before": event.state_version_before,
             "response": event.response, "error_code": event.error_code,
             "next_action": event.next_action, "followup": event.followup}
            for event in self.events
        ]
