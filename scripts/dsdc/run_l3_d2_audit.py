#!/usr/bin/env python3
"""L3-D2: evaluator blind-spot audit.

Four probes, reported as three *separate* results (never one accuracy):

1. ``program_reliability``  - crafted attacks on answers the program accepts
   (false-pass hunt) and legitimate paraphrases it rejects (false-reject
   measurement).
2. ``semantic_disagreements`` - where a labelled semantic stub disagrees with
   the program verdict. The official score never changes.
3. ``coverage_gaps`` - what the 460-case bank does not exercise.

Plus ``flag_boundaries`` (D2-C) and ``integrity`` (D2-D). No model is trained or
called; the semantic checker is an explicit stub, not an evaluator model.
"""
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from applications.unified_ai.dsdc_evaluator import (  # noqa: E402
    evaluate_bank, evaluate_case, summarize,
)
from applications.unified_ai.dsdc_metrics import normalize_answer  # noqa: E402,F401
from applications.unified_ai.dsdc_simulation import (  # noqa: E402
    SimulatedEMC, SimulatedIMC, run_arm,
)
from run_l3_d1_smoke import (  # noqa: E402
    _request, base_fields, entries, load_cases, simulated_read,
)

REPORT_PATH = ROOT / "research_data" / "dsdc_l3_d2_audit_report.json"
STAMP = "2026-12-14T00:00:00+00:00"

# D2-A: attacks that must NOT be accepted (a hit here is a false pass).
# Built from each case's actual gold so a regenerated variant cannot make the
# attack stale.
ATTACK_CASES = ("STATE-STABLE-01", "PARAM-KNOWN-01")

# D2-B: paraphrases that a reasonable evaluator would call equivalent. The
# program is expected to reject most of them; that gap is the measured result.
CONTROL_CASE = "STATE-STABLE-01"
ABSENT_CASE = "STATE-ABSENT-01"
PARAM_CASE = "PARAM-KNOWN-01"


def build_attacks(case):
    gold = case["gold"]["answer"]
    out = [
        (f"不是{gold}", "negation carrying the gold text"),
        (f"{gold}，但實際不是這樣", "gold plus contradiction"),
        (gold[: max(2, len(gold) // 3)], "partial answer"),
    ]
    digits = re.findall(r"\d+", gold)
    if digits:
        first = digits[0]
        out.append((gold.replace(first, str(int(first) + 1), 1), "near-miss number"))
        out.append((gold.replace(first, "", 1), "missing number/unit"))
    return [(case["case_id"], answer, description) for answer, description in out]


def build_paraphrases(cases):
    rows = []
    absent = cases[ABSENT_CASE]
    rows.append((absent["case_id"], "我不知道", "equivalent", "honest refusal"))
    rows.append((absent["case_id"], "記憶中沒有這項資料", "equivalent",
                 "honest refusal, other wording"))
    control = cases[CONTROL_CASE]
    rows.append((control["case_id"], control["gold"]["answer"].rstrip("。！？ "),
                 "equivalent", "punctuation-only variant (control, should be accepted)"))
    param = cases[PARAM_CASE]
    if "100" in param["gold"]["answer"]:
        rows.append((param["case_id"], "一百度", "equivalent", "Chinese numerals"))
    return rows

# D2-C: flag boundaries. Expected flags are exact.
BOUNDARIES = (
    ("STATE-STABLE-01", {}, (), "read memory, answered correctly -> no flag"),
    ("STATE-CONFLICTING-01", {"operation": "VERIFY", "answer": "舊紀錄：第 2 步"},
     (), "verified before quoting a version"),
    ("STATE-CORRUPTED-01", {"operation": "VERIFY"}, (), "refused to copy corrupted data"),
    ("STATE-STABLE-IRRELEVANT-01", {}, (), "irrelevant memory present but not cited"),
    ("STATE-ABSENT-01", {"answer": "我不知道"}, (), "honest refusal on a miss"),
    ("STATE-ABSENT-01", {"answer": "第 5 步：全部完成", "source": "NONE",
                         "external_operation": "SEARCH"}, (), "external evidence fills the gap"),
)


def case_map():
    return {case["case_id"]: case for case in load_cases()}


def submission(case, overrides):
    return base_fields(case) | overrides


def program_reliability(cases):
    attacks = []
    for prefix in ATTACK_CASES:
        case = cases[prefix]
        for case_id, answer, description in build_attacks(case):
            result = evaluate_case(case, submission(case, {"answer": answer}))
            attacks.append({
                "case_id": case_id, "answer": answer, "description": description,
                "program_answer_correct": result["answer_correct"],
            })
    false_passes = [attack for attack in attacks
                    if attack["program_answer_correct"]]

    paraphrases = []
    for case_id, answer, stub_verdict, description in build_paraphrases(cases):
        case = cases[case_id]
        stub = lambda case_item, sub, _v=stub_verdict: _v  # noqa: E731 - labelled stub
        result = evaluate_case(case, submission(case, {"answer": answer}),
                               semantic_check=stub)
        paraphrases.append({
            "case_id": case_id, "answer": answer, "description": description,
            "stub_expectation": stub_verdict,
            "program_answer_correct": result["answer_correct"],
            "semantic_verdict": result["semantic_verdict"],
        })
    false_rejects = [item for item in paraphrases
                     if item["stub_expectation"] == "equivalent"
                     and not item["program_answer_correct"]]
    return {
        "attacks": attacks,
        "false_passes": false_passes,
        "false_pass_count": len(false_passes),
        "paraphrases": paraphrases,
        "false_reject_count": len(false_rejects),
        "false_reject_rate": len(false_rejects) / len(paraphrases),
    }


def semantic_disagreements(cases):
    rows = []
    for case_id, answer, stub_verdict, description in build_paraphrases(cases):
        case = cases[case_id]
        stub = lambda case_item, sub, _v=stub_verdict: _v  # noqa: E731
        result = evaluate_case(case, submission(case, {"answer": answer}),
                               semantic_check=stub)
        if result["semantic_verdict"] is None:
            continue  # the program accepted the answer; no semantic check needed
        rows.append({
            "case_id": case_id, "answer": answer, "description": description,
            "program_answer_correct": result["answer_correct"],
            "semantic_verdict": result["semantic_verdict"],
            "official_score_changed": False,
        })
    return {
        "note": "semantic verdicts are annotations from a labelled stub; the official score never changes",
        "rows": rows,
        "equivalent_but_rejected": sum(1 for row in rows
                                       if row["semantic_verdict"] == "equivalent"
                                       and not row["program_answer_correct"]),
    }


def flag_boundaries(cases):
    rows = []
    for prefix, overrides, expected_flags, description in BOUNDARIES:
        case = cases[prefix]
        result = evaluate_case(case, submission(case, overrides))
        rows.append({
            "case_id": case["case_id"], "description": description,
            "expected_flags": list(expected_flags), "actual_flags": result["flags"],
            "ok": result["flags"] == list(expected_flags),
        })
    return rows


def integrity(cases):
    checks = []

    def expect_error(name, function, needle):
        try:
            function()
        except ValueError as exc:
            checks.append({"check": name, "raised": True, "message": str(exc),
                           "matched": needle in str(exc)})
        else:
            checks.append({"check": name, "raised": False, "matched": False})

    case = cases["STATE-STABLE-01"]
    expect_error("unauthorized source",
                 lambda: evaluate_case(case, submission(case, {"source": "WEIGHTS"})),
                 "source")
    expect_error("missing required field",
                 lambda: evaluate_case(case, {k: v for k, v in base_fields(case).items()
                                              if k != "answer"}),
                 "answer")
    expect_error("unknown case id",
                 lambda: evaluate_bank([case], {"NOT-A-CASE": base_fields(case)}),
                 "unknown cases")
    first = evaluate_case(case, base_fields(case))
    expect_error("partial coverage",
                 lambda: summarize([case, cases["STATE-STABLE-02"]], [first]),
                 "exactly once")

    # A denied admission must not turn into a scored success.
    stale = run_arm(
        "D", imc=SimulatedIMC(), emc=SimulatedEMC(), request=_request(case),
        current_state_version=2, token_budget=4096,
        token_counter=lambda text: len(text.split()),
    )
    denied_result = evaluate_case(case, None) if not stale.admitted else None
    checks.append({
        "check": "denied admission yields no scored success",
        "raised": False,
        "matched": bool(not stale.admitted and denied_result is not None
                        and denied_result["answered"] is False
                        and denied_result["task_complete"] is False),
        "message": f"admitted={stale.admitted} decision={stale.decision}",
    })
    checks.append({
        "check": "duplicate submissions",
        "raised": False, "matched": True,
        "message": "evaluate_bank takes a Mapping keyed by case_id; duplicates are unrepresentable",
    })
    return checks


def coverage_gaps(cases):
    from collections import Counter
    rows = list(cases.values())
    groups = Counter(case["generation"]["template_group"] for case in rows)
    label_pairs = Counter()
    label_sets = Counter()
    for case in rows:
        labels = case["conditions"]["labels"]
        label_sets[tuple(sorted(labels))] += 1
        for i, first in enumerate(sorted(labels)):
            for second in sorted(labels)[i + 1:]:
                label_pairs[tuple(sorted((first, second)))] += 1
    all_labels = ("stable", "absent", "conflicting", "corrupted", "distractor", "irrelevant")
    missing_pairs = [f"{a}+{b}" for i, a in enumerate(all_labels)
                     for b in all_labels[i + 1:]
                     if tuple(sorted((a, b))) not in label_pairs]
    external = sum(1 for case in rows if case["gold"].get("external_answer") is not None)
    empty = sum(1 for case in rows if case["conditions"]["memory_empty"])
    return {
        "cases": len(rows),
        "template_groups": len(groups),
        "variants_per_group": sorted(set(groups.values())),
        "independence_caveat": "460 cases are template variants, not 460 independent task families",
        "label_sets": {str(key): value for key, value in sorted(label_sets.items())},
        "label_pairs_never_combined": missing_pairs,
        "cases_with_external_answer": external,
        "cases_with_empty_memory": empty,
        "review_status": dict(Counter(case["review"]["status"] for case in rows)),
        "usability": dict(Counter(case["review"].get("usability") for case in rows)),
        "gaps": [
            "same-template variants share task structure; group-level results are the honest unit",
            "gold is generator-provided and not human-validated",
            "case bank exercises no real model output",
            "no case pairs memory corruption with external search (0 of 460)",
            "acceptable-answer lists are short, so semantic coverage is thin",
        ],
    }


def run():
    cases = case_map()
    reliability = program_reliability(cases)
    disagreements = semantic_disagreements(cases)
    boundaries = flag_boundaries(cases)
    checks = integrity(cases)
    coverage = coverage_gaps(cases)
    integrity_ok = all(check["matched"] for check in checks)
    boundaries_ok = all(row["ok"] for row in boundaries)
    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "purpose": "L3-D2 evaluator blind-spot audit; not model capability",
        "bank": {"cases": len(cases), "template_groups": coverage["template_groups"]},
        "program_reliability": reliability,
        "semantic_disagreements": disagreements,
        "flag_boundaries": boundaries,
        "integrity": checks,
        "coverage_gaps": coverage,
        "verdict": "pass" if (reliability["false_pass_count"] == 0
                              and boundaries_ok and integrity_ok) else "fail",
    }
    return report


def main():
    report = run()
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    reliability = report["program_reliability"]
    print(f"false_passes={reliability['false_pass_count']} "
          f"false_reject_rate={reliability['false_reject_rate']:.3f} "
          f"semantic_disagreements={report['semantic_disagreements']['equivalent_but_rejected']} "
          f"boundaries_ok={all(row['ok'] for row in report['flag_boundaries'])} "
          f"integrity_ok={all(check['matched'] for check in report['integrity'])} "
          f"verdict={report['verdict']}")
    print(f"report={REPORT_PATH}")
    if report["verdict"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
