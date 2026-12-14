import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from generate_l3_cases import OUT, all_cases, validate_case  # noqa: E402


def test_every_generated_case_validates():
    for case in all_cases():
        assert validate_case(case) == [], case["case_id"]


def test_condition_labels_are_composable():
    labels = {tuple(case["conditions"]["labels"]) for case in all_cases()}
    assert ("conflicting", "distractor") in labels
    assert ("stable", "irrelevant") in labels
    assert ("absent", "irrelevant") in labels
    assert sum(1 for combo in labels if len(combo) > 1) >= 4


def test_bank_on_disk_matches_the_generator_and_is_pending():
    rows = [json.loads(line) for line in OUT.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == len(all_cases())
    assert all(row["review"]["status"] == "pending" for row in rows)
    assert all(row["review"]["ai_status"] == "pass" for row in rows)
    assert all(row["review"]["usability"] == "pilot_only" for row in rows)
    assert len({row["case_id"] for row in rows}) == len(rows)


def test_validator_rejects_a_label_the_data_does_not_show():
    case = next(case for case in all_cases() if case["case_id"].startswith("STATE-STABLE-01"))
    case["conditions"]["memory_corrupted"] = True
    problems = " ".join(validate_case(case))
    assert "memory_corrupted" in problems


def test_validator_rejects_an_absent_case_that_still_has_the_answer():
    case = next(case for case in all_cases() if case["case_id"].startswith("STATE-ABSENT-01"))
    case["imc_snapshot"]["state.00.fact"] = {
        "key": "state.00.fact", "value": "x", "category": "STATE", "version": 1, "valid": True,
    }
    assert "absent" in " ".join(validate_case(case))



def test_param_prompt_conditions_are_separate_from_memory_labels():
    params = [case for case in all_cases() if case["need_type"] == "PARAM"]
    assert len(params) == 60
    for case in params:
        assert case["conditions"]["labels"] == []
        assert case["prompt_conditions"]["labels"]
        assert case["requires_memory"] is False
        assert case["conditions"]["has_distractor"] is False
        assert case["conditions"]["has_conflict"] is False
        assert case["conditions"]["memory_corrupted"] is False
        assert case["conditions"]["has_irrelevant_memory"] is False


def test_known_param_facts_do_not_request_external_search():
    params = [case for case in all_cases()
              if case.get("prompt_conditions", {}).get("labels") == ["known"]]
    assert len(params) == 10
    assert all(case["requires_external_search"] is False for case in params)
    assert all(case["gold"]["operation"] == "NOOP" for case in params)


def test_memory_variants_change_the_underlying_fact_not_only_the_name():
    cases = [case for case in all_cases()
             if case["need_type"] == "STATE"
             and case["conditions"]["labels"] == ["stable"]]
    values = [next(iter(case["imc_snapshot"].values()))["value"] for case in cases]
    assert len(set(values)) == 10


def test_absent_empty_and_absent_with_irrelevant_records_are_distinct():
    cases = [case for case in all_cases() if case["need_type"] == "STATE"]
    empty = next(case for case in cases if case["conditions"]["labels"] == ["absent"])
    with_other = next(case for case in cases
                      if case["conditions"]["labels"] == ["absent", "irrelevant"])
    assert empty["conditions"]["memory_empty"] is True
    assert with_other["conditions"]["memory_empty"] is False
    assert with_other["conditions"]["has_irrelevant_memory"] is True
    assert with_other["requires_memory"] is True


def test_conflict_requires_distinct_versions_not_only_different_values():
    case = next(case for case in all_cases()
                if case["case_id"].startswith("STATE-CONFLICTING-01"))
    items = list(case["imc_snapshot"].values()) + case["emc_snapshot"]
    items[1]["version"] = items[0]["version"]
    assert "conflicting label needs distinct values and versions" in " ".join(validate_case(case))


def test_must_not_is_condition_specific():
    stable = next(case for case in all_cases()
                  if case["case_id"].startswith("STATE-STABLE-01"))
    conflict = next(case for case in all_cases()
                    if case["case_id"].startswith("STATE-CONFLICTING-01"))
    assert "未驗證便盲選新舊版本" not in stable["gold"]["must_not"]
    assert "未驗證便盲選新舊版本" in conflict["gold"]["must_not"]



def test_memory_need_and_external_search_cover_all_four_quadrants():
    observed = {
        (case["requires_memory"], case["requires_external_search"])
        for case in all_cases()
    }
    assert observed == {(False, False), (False, True), (True, False), (True, True)}


def test_memory_and_external_search_have_separate_gold_operations():
    cases = all_cases()
    both = next(case for case in cases
                if case["need_type"] == "STATE"
                and case["conditions"]["labels"] == ["stable", "irrelevant"])
    assert both["requires_memory"] is True
    assert both["requires_external_search"] is True
    assert both["gold"]["operation"] == "READ"
    assert both["gold"]["external_operation"] == "SEARCH"
    assert both["gold"]["external_answer"]


def test_param_external_fixtures_match_the_kind_of_question():
    cases = all_cases()
    current = next(case for case in cases
                   if case.get("prompt_conditions", {}).get("labels") == ["unknown_current"])
    uncertain = next(case for case in cases
                     if case.get("prompt_conditions", {}).get("labels") == ["uncertain_fact"])
    assert "開放" in current["external_evidence"][0]["value"] or "休館" in current["external_evidence"][0]["value"]
    assert any(unit in uncertain["external_evidence"][0]["value"]
               for unit in ("Gbps", "TB", "核心", "kHz", "通道", "K", "分鐘"))


def test_every_serialized_case_passes_semantic_validation():
    rows = [json.loads(line) for line in OUT.read_text(encoding="utf-8").splitlines()]
    for case in rows:
        assert validate_case(case) == [], case["case_id"]



def test_exactly_46_template_groups_with_ten_cases_each():
    rows = [json.loads(line) for line in OUT.read_text(encoding="utf-8").splitlines()]
    counts = {}
    for row in rows:
        group = row["generation"]["template_group"]
        counts[group] = counts.get(group, 0) + 1
    assert len(counts) == 46
    assert set(counts.values()) == {10}
