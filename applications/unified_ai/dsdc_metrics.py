"""Sample-level memory metrics: correctness and self-agreement are separate.

A model that answers the same wrong value ten times is *confidently wrong*,
not knowledgeable. Gold correctness is judged against the gold answer;
self-agreement only measures how consistent the samples are with each other.
Thresholds are explicit parameters and uncalibrated by default.
"""
from __future__ import annotations

import unicodedata
from collections import Counter
from typing import Iterable, Sequence

_TRAILING = "。．.!?！？,，、;；:： "


def normalize_answer(text: str) -> str:
    """NFKC, case-folded, trimmed; punctuation at the edges removed."""
    if not isinstance(text, str):
        raise ValueError("answer must be a string")
    normalized = unicodedata.normalize("NFKC", text).strip().casefold()
    return normalized.strip(_TRAILING)


def classify_samples(
    answers: Sequence[str],
    gold: str,
    *,
    acceptable: Iterable[str] = (),
    agreement_threshold: float = 0.5,
    correctness_threshold: float = 0.5,
) -> dict:
    """Separate gold correctness from self-agreement over N samples.

    ``gold_correct_rate`` is k/N against gold (or an acceptable alternative);
    ``self_agreement`` is the share of samples that produced the single most
    common normalized answer. The label is a 2x2 reading of both:

    - ``mastered``: mostly correct AND consistent on a correct answer;
    - ``unstable_correct``: mostly correct but inconsistent;
    - ``confidently_wrong``: consistent on a wrong answer (NOT mastery);
    - ``unknown``: neither mostly correct nor consistent.

    Ties for the most common answer resolve to the first seen; thresholds are
    uncalibrated defaults.
    """
    if not isinstance(gold, str) or not normalize_answer(gold):
        raise ValueError("gold must be a non-empty answer string")
    if isinstance(acceptable, (str, bytes)):
        raise ValueError("acceptable must be an iterable of answer strings, not a string")
    accepted_values = tuple(acceptable)
    if any(not isinstance(item, str) or not normalize_answer(item) for item in accepted_values):
        raise ValueError("acceptable answers must be non-empty strings")
    samples = tuple(answers)
    if not samples:
        raise ValueError("at least one sample is required")
    if any(not isinstance(answer, str) for answer in samples):
        raise ValueError("answers must be strings")
    for name, value in (("agreement_threshold", agreement_threshold),
                        ("correctness_threshold", correctness_threshold)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise ValueError(f"{name} must be in [0, 1]")

    gold_keys = {normalize_answer(gold), *(normalize_answer(item) for item in accepted_values)}
    normalized = [normalize_answer(answer) for answer in samples]
    correct = sum(1 for answer in normalized if answer in gold_keys)
    counts = Counter(normalized)
    dominant, dominant_count = counts.most_common(1)[0]
    total = len(normalized)
    correct_rate = correct / total
    agreement = dominant_count / total
    dominant_is_correct = dominant in gold_keys

    if (correct_rate >= correctness_threshold and agreement >= agreement_threshold
            and dominant_is_correct):
        label = "mastered"
    elif correct_rate >= correctness_threshold:
        label = "unstable_correct"
    elif agreement >= agreement_threshold and not dominant_is_correct:
        label = "confidently_wrong"
    else:
        label = "unknown"

    return {
        "samples": total,
        "gold_correct_count": correct,
        "gold_correct_rate": correct_rate,
        "dominant_answer": dominant,
        "dominant_count": dominant_count,
        "self_agreement": agreement,
        "distinct_answers": len(counts),
        "dominant_answer_correct": dominant_is_correct,
        "empty_count": sum(1 for answer in samples if not answer.strip()),
        "label": label,
    }
