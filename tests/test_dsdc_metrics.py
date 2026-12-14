import pytest

from applications.unified_ai.dsdc_metrics import classify_samples, normalize_answer


def test_stable_wrong_is_confidently_wrong_not_mastered():
    """Ten identical wrong answers are consistency, not knowledge."""
    result = classify_samples(["冰點"] * 10, gold="100°C")
    assert result["gold_correct_count"] == 0
    assert result["gold_correct_rate"] == 0.0
    assert result["self_agreement"] == 1.0
    assert result["label"] == "confidently_wrong"
    assert result["label"] != "mastered"


def test_stable_correct_is_mastered():
    result = classify_samples(["100°C"] * 10, gold="100°C")
    assert result["gold_correct_rate"] == 1.0
    assert result["self_agreement"] == 1.0
    assert result["label"] == "mastered"


def test_correct_but_inconsistent_is_unstable():
    answers = ["100°C", "100°C。", "一百度", "約 100 度", "373K"] * 2
    result = classify_samples(answers, gold="100°C", acceptable=["一百度"])
    assert result["gold_correct_rate"] == 0.6
    assert result["self_agreement"] == 0.4
    assert result["label"] == "unstable_correct"


def test_high_correct_rate_with_split_answers_is_unstable_correct():
    answers = ["A", "A", "A", "B", "B", "A", "A", "B", "A", "C"]
    result = classify_samples(answers, gold="A")
    assert result["gold_correct_rate"] == 0.6
    assert result["self_agreement"] == 0.6
    assert result["label"] == "mastered"  # dominant answer is the gold one


def test_acceptable_answers_count_as_correct():
    result = classify_samples(["一百度"] * 10, gold="100°C", acceptable=["一百度"])
    assert result["gold_correct_rate"] == 1.0
    assert result["label"] == "mastered"


def test_empty_answers_are_counted_but_never_correct():
    result = classify_samples([""] * 8 + ["不知道"] * 2, gold="100°C")
    assert result["empty_count"] == 8
    assert result["gold_correct_rate"] == 0.0
    assert result["self_agreement"] == 0.8


def test_normalization_is_full_width_and_punctuation_insensitive():
    assert normalize_answer("　100°C。 ") == "100°c"
    assert normalize_answer("ＡＢＣ！") == "abc"
    with pytest.raises(ValueError):
        normalize_answer(None)


def test_invalid_inputs_are_rejected():
    with pytest.raises(ValueError, match="at least one sample"):
        classify_samples([], gold="x")
    with pytest.raises(ValueError, match="strings"):
        classify_samples([1, 2], gold="x")
    with pytest.raises(ValueError, match="agreement_threshold"):
        classify_samples(["a"], gold="a", agreement_threshold=1.5)



def test_empty_gold_and_empty_acceptable_are_rejected():
    with pytest.raises(ValueError, match="gold must be a non-empty"):
        classify_samples([""], gold="")
    with pytest.raises(ValueError, match="acceptable answers"):
        classify_samples(["A"], gold="A", acceptable=[""])


def test_acceptable_must_be_a_collection_not_a_string():
    with pytest.raises(ValueError, match="not a string"):
        classify_samples(["A"], gold="A", acceptable="ABC")


def test_casefold_normalization_handles_unicode_casefolding():
    assert normalize_answer("Straße") == "strasse"
