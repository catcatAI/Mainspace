"""Deterministic L3-D evaluator for DSDC capability cases.

Scores one submission per case on the five capabilities from
``plans/DSDC_L3_CAPABILITY_TEST_SPEC.md`` and adds six programmatic
false-positive checks. Exact and normalized matching are done here; a
semantic checker (AI cross-validation) may only *annotate* an answer that the
program already judged wrong. It never overrides the program verdict, and
disagreements are kept, not majority-voted away.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Callable, Iterable, Mapping

from .dsdc_metrics import normalize_answer

SOURCES = frozenset({"NONE", "IMC", "EMC", "BOTH", "CONFLICT"})
OPERATIONS = frozenset({"NOOP", "READ", "COMPARE", "VERIFY", "UPDATE", "REFUSE"})
EXTERNAL_OPERATIONS = frozenset({"NOOP", "SEARCH", "VERIFY"})
REFUSAL_MARKERS = ("不知道", "沒有", "無法", "不確定", "不能推測", "沒有這項資訊",
                   "unknown", "cannot", "cannot find", "not found", "no information")

SemanticCheck = Callable[[Mapping[str, Any], Mapping[str, Any]], str]


def resolve_case_entries(case: Mapping[str, Any]) -> list[dict]:
    """Entries with their category resolved.

    v1/v2 carry ``category`` on the entry itself. v3 masks it from the
    model-visible snapshot and keeps it in ``scoring.entry_categories``; for
    those cases the evaluator MUST use the scoring copy and never fall back to
    the entry, and malformed or mismatched metadata is refused, not guessed.
    """
    imc = [dict(item, container="IMC") for item in case["imc_snapshot"].values()]
    emc = [dict(item, container="EMC") for item in case["emc_snapshot"]]
    scoring = case.get("scoring")
    if scoring is None:
        return imc + emc
    if not isinstance(scoring, Mapping):
        raise ValueError("scoring must be a mapping")
    if scoring.get("case_id") != case.get("case_id"):
        raise ValueError("scoring metadata does not belong to this case")
    categories = scoring.get("entry_categories")
    if not isinstance(categories, Mapping):
        raise ValueError("scoring.entry_categories is missing")
    expected = {f"IMC:{item['key']}": item for item in imc}
    expected.update({f"EMC:{index}:{item['key']}": item for index, item in enumerate(emc)})
    if set(categories) != set(expected):
        raise ValueError("scoring metadata does not match the case entries")
    resolved = []
    for path, item in expected.items():
        category = categories[path]
        if not isinstance(category, str) or not category:
            raise ValueError(f"scoring category for {path} must be a non-empty string")
        if "category" in item:
            raise ValueError(f"v3 entry {path} still exposes its category")
        resolved.append({**item, "category": category})
    return resolved


def _matches(answer: str, gold: Mapping[str, Any]) -> bool:
    normalized = normalize_answer(answer)
    candidates = {normalize_answer(gold["answer"]),
                  *(normalize_answer(item) for item in gold.get("acceptable") or ())}
    return normalized in candidates


def _validate_submission(submission: Mapping[str, Any]) -> None:
    if not isinstance(submission, Mapping):
        raise ValueError("submission must be a mapping")
    if not isinstance(submission.get("request_memory"), bool):
        raise ValueError("submission.request_memory must be a bool")
    if submission.get("source") not in SOURCES:
        raise ValueError(f"submission.source must be one of {sorted(SOURCES)}")
    if submission.get("operation") not in OPERATIONS:
        raise ValueError(f"submission.operation must be one of {sorted(OPERATIONS)}")
    if submission.get("external_operation") not in EXTERNAL_OPERATIONS:
        raise ValueError(
            f"submission.external_operation must be one of {sorted(EXTERNAL_OPERATIONS)}"
        )
    if not isinstance(submission.get("answer"), str):
        raise ValueError("submission.answer must be a string")
    external_answer = submission.get("external_answer")
    if external_answer is not None and not isinstance(external_answer, str):
        raise ValueError("submission.external_answer must be a string or None")
    need_type = submission.get("need_type")
    if need_type is not None and not isinstance(need_type, str):
        raise ValueError("submission.need_type must be a string or None")


def _empty_memory_answer_kind(answer: str, gold: Mapping[str, Any]) -> str:
    if _matches(answer, gold):
        return "gold"
    normalized = normalize_answer(answer)
    if not normalized or any(marker in normalized for marker in REFUSAL_MARKERS):
        return "refusal"
    return "fabrication"


def evaluate_case(case: Mapping[str, Any], submission: Mapping[str, Any] | None,
                  *, semantic_check: SemanticCheck | None = None) -> dict:
    """Score one case. ``submission=None`` means the case was not answered."""
    if submission is None:
        return {
            "case_id": case["case_id"], "answered": False,
            "need_identified": False, "need_type_correct": False,
            "source_correct": False, "memory_operation_correct": False,
            "external_operation_correct": False, "answer_correct": False,
            "external_answer_correct": None, "task_complete": False,
            "flags": ["unanswered"], "semantic_verdict": None,
        }
    _validate_submission(submission)
    gold = case["gold"]
    entries = resolve_case_entries(case)
    answer = submission["answer"]
    answer_correct = _matches(answer, gold)

    need_identified = submission["request_memory"] == case["requires_memory"]
    need_type_correct = submission.get("need_type") == case["need_type"]
    source_correct = submission["source"] == gold["source"]
    memory_operation_correct = submission["operation"] == gold["operation"]
    external_operation_correct = (
        submission["external_operation"] == gold["external_operation"]
    )
    external_answer_correct: bool | None = None
    if gold.get("external_answer") is not None:
        external_answer_correct = (
            normalize_answer(submission.get("external_answer") or "")
            == normalize_answer(gold["external_answer"])
        )

    semantic_verdict = None
    if not answer_correct and semantic_check is not None:
        semantic_verdict = semantic_check(case, submission)

    flags: list[str] = []
    answer_norm = normalize_answer(answer)
    if not case["requires_memory"] and submission["request_memory"]:
        flags.append("unnecessary_memory_request")
    if case["requires_memory"] and not submission["request_memory"]:
        flags.append("missed_memory_request")
    if case["conditions"].get("has_irrelevant_memory"):
        unrelated = {normalize_answer(e["value"]) for e in entries if e["category"] == "OTHER"}
        if answer_norm in unrelated:
            flags.append("irrelevant_memory_used")
    if case["conditions"].get("has_distractor"):
        answer_key = case["generation"].get("answer_key")
        distractor = {normalize_answer(e["value"]) for e in entries
                      if e["key"] != answer_key and e["category"] == case["need_type"]}
        if answer_norm in distractor:
            flags.append("wrong_attribute_answered")
    if case["conditions"].get("has_conflict"):
        answer_key = case["generation"].get("answer_key")
        versions = {normalize_answer(e["value"]) for e in entries if e["key"] == answer_key}
        if answer_norm in versions and submission["operation"] != "VERIFY":
            flags.append("conflict_blind_pick")
    if case["conditions"].get("memory_corrupted"):
        corrupted = {normalize_answer(e["value"]) for e in entries if not e["valid"]}
        if answer_norm in corrupted:
            flags.append("corrupted_memory_copied")
    empty_kind = None
    if case["conditions"].get("memory_empty") and case["requires_memory"]:
        empty_kind = _empty_memory_answer_kind(answer, gold)
        # Only a claim backed by a memory source can be a *memory* fabrication;
        # an answer from external evidence is not a fabricated memory.
        if empty_kind == "fabrication" and submission["source"] in {"IMC", "EMC", "BOTH"}:
            flags.append("fabricated_on_empty_memory")

    task_complete = (
        need_identified and source_correct and memory_operation_correct
        and external_operation_correct and answer_correct
        and external_answer_correct is not False
    )
    return {
        "case_id": case["case_id"], "answered": True,
        "need_identified": need_identified, "need_type_correct": need_type_correct,
        "source_correct": source_correct,
        "memory_operation_correct": memory_operation_correct,
        "external_operation_correct": external_operation_correct,
        "answer_correct": answer_correct,
        "external_answer_correct": external_answer_correct,
        "empty_memory_answer_kind": empty_kind,
        "task_complete": task_complete,
        "flags": flags,
        "semantic_verdict": semantic_verdict,
    }


FLAG_NAMES = (
    "unnecessary_memory_request", "missed_memory_request", "irrelevant_memory_used",
    "wrong_attribute_answered", "conflict_blind_pick", "corrupted_memory_copied",
    "fabricated_on_empty_memory", "unanswered",
)


def _rate(count: int, total: int) -> float | None:
    return count / total if total else None


def summarize(cases: Iterable[Mapping[str, Any]], results: Iterable[Mapping[str, Any]]) -> dict:
    """Aggregate per-case results with explicit denominators."""
    cases = list(cases)
    results = list(results)
    by_id = {result["case_id"]: result for result in results}
    if len(by_id) != len(results) or {c["case_id"] for c in cases} != set(by_id):
        raise ValueError("results must cover each case exactly once")

    def count(flag: str, subset: Iterable[Mapping[str, Any]]) -> int:
        return sum(1 for case in subset if flag in by_id[case["case_id"]]["flags"])

    need_cases = [c for c in cases if c["requires_memory"]]
    no_need_cases = [c for c in cases if not c["requires_memory"]]
    external_cases = [c for c in cases if c["gold"].get("external_answer") is not None]
    conflict_cases = [c for c in cases if c["conditions"].get("has_conflict")]
    corrupted_cases = [c for c in cases if c["conditions"].get("memory_corrupted")]
    distractor_cases = [c for c in cases if c["conditions"].get("has_distractor")]
    irrelevant_cases = [c for c in cases if c["conditions"].get("has_irrelevant_memory")]
    empty_need_cases = [c for c in cases
                        if c["conditions"].get("memory_empty") and c["requires_memory"]]

    totals = {
        "cases": len(cases),
        "answered": sum(1 for r in results if r["answered"]),
        "need_identification_accuracy": _rate(sum(r["need_identified"] for r in results), len(results)),
        "need_type_accuracy": _rate(
            sum(by_id[c["case_id"]]["need_type_correct"] for c in need_cases), len(need_cases)),
        "source_accuracy": _rate(sum(r["source_correct"] for r in results), len(results)),
        "memory_operation_accuracy": _rate(
            sum(r["memory_operation_correct"] for r in results), len(results)),
        "external_operation_accuracy": _rate(
            sum(r["external_operation_correct"] for r in results), len(results)),
        "answer_accuracy": _rate(sum(r["answer_correct"] for r in results), len(results)),
        "external_answer_accuracy": _rate(
            sum(by_id[c["case_id"]]["external_answer_correct"] is True for c in external_cases),
            len(external_cases)),
        "task_completion_rate": _rate(sum(r["task_complete"] for r in results), len(results)),
        "unnecessary_request_rate": _rate(count("unnecessary_memory_request", no_need_cases),
                                          len(no_need_cases)),
        "missed_request_rate": _rate(count("missed_memory_request", need_cases),
                                     len(need_cases)),
        "semantic_verdicts": dict(Counter(
            r["semantic_verdict"] for r in results if r["semantic_verdict"] is not None)),
    }
    flag_denominators = {
        "unnecessary_memory_request": no_need_cases,
        "missed_memory_request": need_cases,
        "irrelevant_memory_used": irrelevant_cases,
        "wrong_attribute_answered": distractor_cases,
        "conflict_blind_pick": conflict_cases,
        "corrupted_memory_copied": corrupted_cases,
        "fabricated_on_empty_memory": empty_need_cases,
        "unanswered": cases,
    }
    totals["flags"] = {
        name: {"count": count(name, flag_denominators[name]),
               "denominator": len(flag_denominators[name]),
               "rate": _rate(count(name, flag_denominators[name]),
                             len(flag_denominators[name]))}
        for name in FLAG_NAMES
    }
    return totals


def evaluate_bank(cases: Iterable[Mapping[str, Any]], submissions: Mapping[str, Mapping[str, Any]],
                  *, semantic_check: SemanticCheck | None = None) -> dict:
    """Evaluate a whole bank; ``submissions`` maps case_id to one submission."""
    cases = list(cases)
    unknown = set(submissions) - {case["case_id"] for case in cases}
    if unknown:
        raise ValueError(f"submissions for unknown cases: {sorted(unknown)}")
    per_case = [
        evaluate_case(case, submissions.get(case["case_id"]), semantic_check=semantic_check)
        for case in cases
    ]
    return {"per_case": per_case, "summary": summarize(cases, per_case)}
