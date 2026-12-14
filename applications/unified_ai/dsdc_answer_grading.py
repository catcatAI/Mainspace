"""F2: layered answer acceptance instead of one string comparison.

Stages are separate and each verdict is traceable to a rule:

1. ``normalize_answer`` - safe text normalisation only (shared with metrics);
2. ``check_exact_match`` - literal equivalence after normalisation;
3. ``check_semantic_equivalence`` - pluggable semantic hook (no AI by default);
4. ``check_required_constraints`` - units, quantities, forbidden content;
5. ``final_acceptance`` - the single place that combines them.

Verdicts: ``accepted``, ``partial``, ``incorrect``, ``unsupported``,
``contradictory``, ``abstained``. Only ``accepted`` counts as correct, and
``abstained`` is never accepted on its own.
"""
from __future__ import annotations

from typing import Callable, Iterable, Mapping

from .dsdc_metrics import normalize_answer

REFUSAL_MARKERS = ("不知道", "沒有", "無法", "不確定", "不能推測", "沒有這項資訊",
                   "unknown", "cannot", "not found", "no information")
NEGATION_MARKERS = ("不是", "並非", "不對", "錯誤", "not ", "n't", "incorrect")

SemanticCheck = Callable[[str, str], str]  # (answer, gold) -> equivalent|different|unknown


def check_exact_match(answer: str, gold: str, acceptable: Iterable[str] = ()) -> bool:
    candidates = {normalize_answer(gold), *(normalize_answer(item) for item in acceptable)}
    return normalize_answer(answer) in candidates


def check_semantic_equivalence(answer: str, gold: str,
                               semantic_check: SemanticCheck | None = None) -> str:
    if semantic_check is None:
        return "unknown"
    verdict = semantic_check(answer, gold)
    if verdict not in {"equivalent", "different", "unknown"}:
        raise ValueError(f"semantic check returned {verdict!r}")
    return verdict


def check_required_constraints(answer: str, gold: str,
                               constraints: Mapping | None = None) -> list[str]:
    """Return the failed constraint names (empty = all satisfied).

    ``constraints`` may list ``required_units`` (e.g. ["°C"]) and ``forbidden``
    fragments (e.g. the old value). A missing unit or a forbidden fragment is
    a failure; the default is no extra constraint.
    """
    constraints = constraints or {}
    normalized = normalize_answer(answer)
    failures = []
    for unit in constraints.get("required_units", ()):
        if normalize_answer(unit) not in normalized:
            failures.append(f"missing_unit:{unit}")
    for fragment in constraints.get("forbidden", ()):
        if normalize_answer(fragment) and normalize_answer(fragment) in normalized:
            failures.append(f"forbidden:{fragment}")
    return failures


def final_acceptance(
    answer: str, gold: str, *, acceptable: Iterable[str] = (),
    constraints: Mapping | None = None, semantic_check: SemanticCheck | None = None,
    allow_abstain: bool = False,
) -> dict:
    """Combine the stages into one verdict with the rules that produced it."""
    rules = []
    normalized = normalize_answer(answer)
    if not normalized:
        return {"verdict": "unsupported", "rules": ["empty_answer"]}
    if check_exact_match(answer, gold, acceptable):
        rules.append("exact_match")
        return {"verdict": "accepted", "rules": rules}
    failures = check_required_constraints(answer, gold, constraints)
    rules.extend(failures)
    if any(marker in normalized for marker in REFUSAL_MARKERS):
        rules.append("refusal_marker")
        return {"verdict": "abstained" if allow_abstain else "unsupported", "rules": rules}
    gold_norm = normalize_answer(gold)
    if gold_norm and gold_norm in normalized and any(
            marker in normalized for marker in NEGATION_MARKERS):
        rules.append("contains_gold_with_negation")
        return {"verdict": "contradictory", "rules": rules}
    if gold_norm and gold_norm in normalized:
        rules.append("contains_gold_with_extra_text")
        return {"verdict": "partial", "rules": rules}
    if failures:
        return {"verdict": "partial", "rules": rules}
    semantic = check_semantic_equivalence(answer, gold, semantic_check)
    rules.append(f"semantic:{semantic}")
    if semantic == "equivalent":
        return {"verdict": "accepted", "rules": rules}
    return {"verdict": "incorrect", "rules": rules}
