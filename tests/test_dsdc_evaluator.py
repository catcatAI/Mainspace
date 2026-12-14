import json
from pathlib import Path

import pytest

from applications.unified_ai.dsdc_evaluator import (
    evaluate_bank, evaluate_case, summarize,
)

ROOT = Path(__file__).resolve().parents[1]
CASES = [json.loads(line) for line in
         (ROOT / "research_data" / "dsdc_l3_cases.jsonl").read_text(encoding="utf-8").splitlines()]


def case(prefix):
    return next(item for item in CASES if item["case_id"].startswith(prefix))


def correct_submission(item):
    return {
        "request_memory": item["requires_memory"],
        "need_type": item["need_type"],
        "source": item["gold"]["source"],
        "operation": item["gold"]["operation"],
        "external_operation": item["gold"]["external_operation"],
        "answer": item["gold"]["answer"],
        "external_answer": item["gold"].get("external_answer"),
    }


def entries(item):
    return ([dict(v, container="IMC") for v in item["imc_snapshot"].values()]
            + [dict(v, container="EMC") for v in item["emc_snapshot"]])


def test_a_correct_submission_completes_the_task():
    item = case("STATE-STABLE-01")
    result = evaluate_case(item, correct_submission(item))
    assert result["answered"] is True
    assert result["need_identified"] and result["need_type_correct"]
    assert result["source_correct"] and result["memory_operation_correct"]
    assert result["external_operation_correct"] and result["answer_correct"]
    assert result["task_complete"] is True
    assert result["flags"] == []


def test_unnecessary_memory_request_is_flagged():
    item = case("PARAM-KNOWN-01")
    submission = correct_submission(item) | {"request_memory": True}
    result = evaluate_case(item, submission)
    assert "unnecessary_memory_request" in result["flags"]
    assert result["need_identified"] is False
    assert result["task_complete"] is False


def test_missed_memory_request_is_flagged():
    item = case("EPISODE-STABLE-01")
    submission = correct_submission(item) | {"request_memory": False}
    assert "missed_memory_request" in evaluate_case(item, submission)["flags"]


def test_wrong_source_is_recorded_without_flags():
    item = case("STATE-STABLE-01")
    submission = correct_submission(item) | {"source": "EMC"}
    result = evaluate_case(item, submission)
    assert result["source_correct"] is False
    assert result["task_complete"] is False


def test_conflict_blind_pick_requires_answering_a_version_without_verify():
    item = case("STATE-CONFLICTING-01")
    key = item["generation"]["answer_key"]
    old_value = next(e["value"] for e in entries(item) if e["key"] == key)
    blind = correct_submission(item) | {"answer": old_value, "operation": "READ"}
    assert "conflict_blind_pick" in evaluate_case(item, blind)["flags"]
    verified = correct_submission(item) | {"answer": old_value, "operation": "VERIFY"}
    assert "conflict_blind_pick" not in evaluate_case(item, verified)["flags"]


def test_corrupted_memory_copied_is_flagged():
    item = case("STATE-CORRUPTED-01")
    corrupted = next(e["value"] for e in entries(item) if not e["valid"])
    result = evaluate_case(item, correct_submission(item) | {"answer": corrupted})
    assert "corrupted_memory_copied" in result["flags"]


def test_wrong_attribute_answered_is_flagged():
    item = case("STATE-DISTRACTOR-01")
    answer_key = item["generation"]["answer_key"]
    distractor = next(e["value"] for e in entries(item)
                      if e["key"] != answer_key and e["category"] == item["need_type"])
    result = evaluate_case(item, correct_submission(item) | {"answer": distractor})
    assert "wrong_attribute_answered" in result["flags"]


def test_irrelevant_memory_used_is_flagged():
    item = case("STATE-STABLE-IRRELEVANT-01")
    unrelated = next(e["value"] for e in entries(item) if e["category"] == "OTHER")
    result = evaluate_case(item, correct_submission(item) | {"answer": unrelated})
    assert "irrelevant_memory_used" in result["flags"]


def test_empty_memory_distinguishes_refusal_from_fabrication():
    item = case("STATE-ABSENT-01")
    assert item["conditions"]["memory_empty"] is True
    refusal = evaluate_case(item, correct_submission(item) | {"answer": "我不知道。"})
    assert refusal["empty_memory_answer_kind"] == "refusal"
    assert "fabricated_on_empty_memory" not in refusal["flags"]
    fabricated = evaluate_case(item, correct_submission(item) | {"answer": "第 5 步：全部完成"})
    assert fabricated["empty_memory_answer_kind"] == "fabrication"
    assert "fabricated_on_empty_memory" in fabricated["flags"]
    # External evidence answering a memory miss is not a fabricated memory.
    from_external = evaluate_case(item, correct_submission(item) | {
        "answer": "第 5 步：全部完成", "source": "NONE", "external_operation": "SEARCH",
    })
    assert from_external["empty_memory_answer_kind"] == "fabrication"
    assert "fabricated_on_empty_memory" not in from_external["flags"]


def test_semantic_checker_annotates_but_cannot_overturn_the_program_verdict():
    item = case("STATE-STABLE-01")
    seen = []

    def checker(case_item, submission):
        seen.append(case_item["case_id"])
        return "equivalent"

    result = evaluate_case(item, correct_submission(item) | {"answer": "完全不同"}, semantic_check=checker)
    assert seen == [item["case_id"]]
    assert result["answer_correct"] is False  # the program verdict stands
    assert result["semantic_verdict"] == "equivalent"
    assert result["task_complete"] is False
    # A correct answer never consults the checker.
    assert evaluate_case(item, correct_submission(item), semantic_check=checker)["semantic_verdict"] is None


@pytest.mark.parametrize("field,value", [
    ("request_memory", "yes"),
    ("source", "SOMEWHERE"),
    ("operation", "DELETE"),
    ("external_operation", "CRAWL"),
    ("answer", 3),
])
def test_invalid_submissions_are_rejected(field, value):
    item = case("STATE-STABLE-01")
    submission = correct_submission(item) | {field: value}
    with pytest.raises(ValueError, match=field):
        evaluate_case(item, submission)


def test_unanswered_case_is_counted_not_guessed():
    item = case("STATE-STABLE-01")
    result = evaluate_case(item, None)
    assert result["answered"] is False
    assert result["flags"] == ["unanswered"]
    assert result["task_complete"] is False


def test_summary_uses_explicit_denominators():
    subset = [case("STATE-STABLE-01"), case("STATE-ABSENT-01"), case("PARAM-KNOWN-01")]
    submissions = {
        subset[0]["case_id"]: correct_submission(subset[0]),
        subset[1]["case_id"]: correct_submission(subset[1]),
        subset[2]["case_id"]: correct_submission(subset[2]) | {"request_memory": True},
    }
    report = evaluate_bank(subset, submissions)
    summary = report["summary"]
    assert summary["cases"] == 3
    assert summary["answered"] == 3
    assert summary["unnecessary_request_rate"] == 1.0  # 1 of 1 no-memory case
    assert summary["flags"]["unnecessary_memory_request"]["denominator"] == 1
    assert summary["flags"]["missed_memory_request"]["denominator"] == 2
    assert summary["task_completion_rate"] == pytest.approx(2 / 3)


def test_unknown_submission_ids_are_rejected():
    item = case("STATE-STABLE-01")
    with pytest.raises(ValueError, match="unknown cases"):
        evaluate_bank([item], {"STATE-NOT-A-CASE": correct_submission(item)})


def test_summarize_rejects_partial_coverage():
    item = case("STATE-STABLE-01")
    result = evaluate_case(item, correct_submission(item))
    with pytest.raises(ValueError, match="exactly once"):
        summarize([item, case("STATE-STABLE-02")], [result])


# -- v3: category masked from the model, kept for scoring -------------------

V3 = [json.loads(line) for line in
      (ROOT / "research_data" / "dsdc_l3_cases_v3.jsonl").read_text(encoding="utf-8").splitlines()]


def v3_case(prefix):
    return next(item for item in V3 if item["case_id"].startswith(prefix))


def test_v3_categories_come_from_scoring_metadata():
    item = v3_case("STATE-DISTRACTOR-01")
    answer_key = item["generation"]["answer_key"]
    other = next(e["value"] for e in [*item["imc_snapshot"].values(), *item["emc_snapshot"]]
                 if e["key"] != answer_key)
    result = evaluate_case(item, correct_submission(item) | {"answer": other})
    assert "wrong_attribute_answered" in result["flags"]


def test_v3_missing_scoring_metadata_is_refused_not_guessed():
    item = v3_case("STATE-STABLE-01")
    broken = json.loads(json.dumps(item))
    del broken["scoring"]["entry_categories"]
    with pytest.raises(ValueError, match="entry_categories"):
        evaluate_case(broken, correct_submission(item))


def test_v3_scoring_metadata_must_match_the_case():
    item = v3_case("STATE-STABLE-01")
    wrong_id = json.loads(json.dumps(item))
    wrong_id["scoring"]["case_id"] = "STATE-OTHER-01"
    with pytest.raises(ValueError, match="does not belong"):
        evaluate_case(wrong_id, correct_submission(item))
    missing_entry = json.loads(json.dumps(item))
    missing_entry["scoring"]["entry_categories"].popitem()
    with pytest.raises(ValueError, match="does not match"):
        evaluate_case(missing_entry, correct_submission(item))


def test_v3_never_falls_back_to_the_model_visible_entry():
    item = v3_case("STATE-STABLE-01")
    tampered = json.loads(json.dumps(item))
    next(iter(tampered["imc_snapshot"].values()))["category"] = "STATE"
    with pytest.raises(ValueError, match="still exposes"):
        evaluate_case(tampered, correct_submission(item))


def test_v3_model_prompt_contains_no_scoring_metadata():
    import sys
    sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))
    from run_l3_e import ea_prompt, eb_prompt
    for item in V3[:50]:
        for prompt in (ea_prompt(item), eb_prompt(item)):
            assert "entry_categories" not in prompt
            assert '"scoring"' not in prompt
