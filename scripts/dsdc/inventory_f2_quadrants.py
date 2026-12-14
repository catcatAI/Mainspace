#!/usr/bin/env python3
"""F2 historical inventory: old vs new answer grading on real model output.

For every E-A record of the saved runs, the model's answer is graded twice:
by the old exact matcher and by the layered F2 grader. Cases fall into four
quadrants (old_reject/new_accept, old_accept/new_reject, both_reject,
both_accept); every quadrant keeps real examples with the raw answers so the
judgement can be made per case, without picking only friendly examples.
No old result is modified.
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from applications.unified_ai.dsdc_answer_grading import final_acceptance  # noqa: E402
from applications.unified_ai.dsdc_metrics import normalize_answer  # noqa: E402

OUT = ROOT / "research_data" / "dsdc_f2_quadrant_inventory.json"
RUNS = (
    ("0.6B-v1", "research_data/dsdc_l3_e_raw.jsonl", "research_data/dsdc_l3_cases.jsonl"),
    ("4B-v1", "research_data/dsdc_l3_e_raw_qwen4b.jsonl", "research_data/dsdc_l3_cases.jsonl"),
    ("0.6B-v3", "research_data/dsdc_l3_e_raw_v3_qwen06b.jsonl", "research_data/dsdc_l3_cases_v3.jsonl"),
    ("4B-v3", "research_data/dsdc_l3_e_raw_v3_qwen4b.jsonl", "research_data/dsdc_l3_cases_v3.jsonl"),
)


def parse_answer(response):
    start, end = response.find("{"), response.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        payload = json.loads(response[start:end + 1])
    except json.JSONDecodeError:
        return None
    answer = payload.get("answer")
    return answer if isinstance(answer, str) else None


def old_match(answer, gold):
    return normalize_answer(answer) in {normalize_answer(gold["answer"]),
                                        *(normalize_answer(a) for a in gold["acceptable"])}


def main():
    report = {"purpose": "F2 quadrant inventory on saved model output; no old result modified",
              "runs": {}}
    for name, raw_path, bank_path in RUNS:
        cases = {json.loads(line)["case_id"]: json.loads(line)
                 for line in (ROOT / bank_path).read_text(encoding="utf-8").splitlines()}
        quadrants = {"old_reject_new_accept": [], "old_accept_new_reject": [],
                     "both_reject": [], "both_accept": []}
        unparsed = 0
        for line in (ROOT / raw_path).read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            if record["track"] != "E-A":
                continue
            case = cases[record["case_id"]]
            answer = parse_answer(record["response"])
            if answer is None:
                unparsed += 1
                continue
            old = old_match(answer, case["gold"])
            new = final_acceptance(answer, case["gold"]["answer"],
                                   acceptable=case["gold"]["acceptable"])["verdict"]
            if old and new == "accepted":
                key = "both_accept"
            elif not old and new != "accepted":
                key = "both_reject"
            elif not old:
                key = "old_reject_new_accept"
            else:
                key = "old_accept_new_reject"
            quadrants[key].append({"case_id": record["case_id"], "answer": answer[:80],
                                   "gold": case["gold"]["answer"][:80], "new_verdict": new})
        report["runs"][name] = {
            "raw": raw_path, "bank": bank_path, "unparsed": unparsed,
            "counts": {key: len(value) for key, value in quadrants.items()},
            "cases": {key: value for key, value in quadrants.items() if value},
            "totals": dict(Counter(value["new_verdict"] for value in
                                   sum(quadrants.values(), []))),
        }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name, data in report["runs"].items():
        print(name, data["counts"], "unparsed:", data["unparsed"])
    print(f"report={OUT}")


if __name__ == "__main__":
    main()
