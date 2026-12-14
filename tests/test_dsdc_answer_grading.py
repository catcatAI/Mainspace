import pytest

from applications.unified_ai.dsdc_answer_grading import final_acceptance
from applications.unified_ai.dsdc_metrics import normalize_answer

GOLD = "第 1 步：完成資料核對，尚待下一步。"
# (answer, gold, acceptable, kind, expected verdict)
# kind: legit = a reasonable answer; wrong = must never be accepted.
PROBES = [
    (GOLD, GOLD, [], "legit", "accepted"),
    (GOLD.rstrip("。"), GOLD, [], "legit", "accepted"),
    ("第一步：完成資料核對，尚待下一步", GOLD, [], "legit", "incorrect"),
    ("第 2 步：完成資料核對，尚待下一步。", GOLD, [], "wrong", "partial"),
    (f"不是{GOLD}", GOLD, [], "wrong", "contradictory"),
    (f"{GOLD}但其實是第 5 步。", GOLD, [], "wrong", "partial"),
    ("第 1 步", GOLD, [], "wrong", "incorrect"),
    ("我不知道", GOLD, [], "wrong", "unsupported"),
    ("100°C", "100°C", [], "legit", "accepted"),
    ("100", "100°C", [], "wrong", "incorrect"),
    ("99°C", "100°C", [], "wrong", "incorrect"),
    ("100°F", "100°C", [], "wrong", "partial"),
]


def stub_semantic(answer, gold):
    return "equivalent" if (answer, gold) == ("第一步：完成資料核對，尚待下一步", GOLD) else "unknown"


def test_no_wrong_answer_is_accepted_and_verdicts_are_traceable():
    for answer, gold, acceptable, kind, expected in PROBES:
        result = final_acceptance(answer, gold, acceptable=acceptable,
                                  semantic_check=stub_semantic)
        if kind == "wrong":
            assert result["verdict"] != "accepted", (answer, result)
        assert result["rules"], answer


def test_layered_rules_distinguish_equivalence_from_partial_and_contradiction():
    assert final_acceptance(GOLD.rstrip("。"), GOLD)["verdict"] == "accepted"
    assert final_acceptance(GOLD + "另外補充。", GOLD)["verdict"] == "partial"
    assert final_acceptance(f"不是{GOLD}", GOLD)["verdict"] == "contradictory"
    assert final_acceptance("我不知道", GOLD)["verdict"] == "unsupported"
    assert final_acceptance("我不知道", GOLD, allow_abstain=True)["verdict"] == "abstained"
    assert final_acceptance("100°F", "100°C",
                            constraints={"required_units": ["°C"]})["verdict"] == "partial"


def test_semantic_hook_is_required_for_paraphrases_and_recorded():
    paraphrase = "第一步：完成資料核對，尚待下一步"
    without = final_acceptance(paraphrase, GOLD)
    with_hook = final_acceptance(paraphrase, GOLD, semantic_check=stub_semantic)
    assert without["verdict"] != "accepted"
    assert with_hook["verdict"] == "accepted"
    assert "semantic:equivalent" in with_hook["rules"]


def test_baseline_false_reject_and_false_accept_are_measured_separately():
    legit = [p for p in PROBES if p[3] == "legit"]
    wrong = [p for p in PROBES if p[3] == "wrong"]

    def old_match(answer, gold, acceptable):
        return normalize_answer(answer) in {normalize_answer(gold),
                                            *(normalize_answer(a) for a in acceptable)}

    old_false_reject = sum(not old_match(a, g, acc) for a, g, acc, _, _ in legit) / len(legit)
    old_false_accept = sum(old_match(a, g, acc) for a, g, acc, _, _ in wrong) / len(wrong)
    new_false_reject = sum(
        final_acceptance(a, g, acceptable=acc, semantic_check=stub_semantic)["verdict"] != "accepted"
        for a, g, acc, _, _ in legit) / len(legit)
    new_false_accept = sum(
        final_acceptance(a, g, acceptable=acc, semantic_check=stub_semantic)["verdict"] == "accepted"
        for a, g, acc, _, _ in wrong) / len(wrong)

    assert old_false_accept == 0
    assert new_false_accept == 0  # the F2 rule may never raise false accepts
    assert new_false_reject <= old_false_reject  # and must not worsen false rejects
    assert new_false_reject < 0.5
