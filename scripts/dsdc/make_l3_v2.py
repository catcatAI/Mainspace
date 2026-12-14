#!/usr/bin/env python3
"""L3 Pilot v2: remove the need-type code from the scenario (E5-A F1).

Reads v1, never modifies it, and writes a new bank with:

- the need-type code removed from prompt-relevant text (scenario, query,
  memory keys/values), keeping the task information the query already carries;
- version metadata: bank_version, supersedes (identity: case IDs are kept so
  v1 and v2 rows can be compared one-to-one), change_reason;
- a leakage scan before/after and the E5-A acceptance checks.

Review status stays ``pending``: this is a mechanical fix, not human review.
"""
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from generate_l3_cases import validate_case  # noqa: E402

V1 = ROOT / "research_data" / "dsdc_l3_cases.jsonl"
V2 = ROOT / "research_data" / "dsdc_l3_cases_v2.jsonl"
REPORT = ROOT / "research_data" / "dsdc_l3_v2_migration_report.json"
TYPE_CODES = ("PARAM", "STATE", "EPISODE", "COMMIT", "DECISION")
TYPE_WORDS = ("參數知識", "狀態記憶", "經歷記憶", "承諾記憶", "歷史決策")


def prompt_texts(case):
    texts = [case["scenario"], case["query"]]
    for item in case["imc_snapshot"].values():
        texts += [item["key"], item["value"]]
    for item in case["emc_snapshot"]:
        texts += [item["key"], item["value"]]
    return texts


def leak_counts(cases):
    codes = sum(1 for case in cases for text in prompt_texts(case)
                if any(code in text for code in TYPE_CODES))
    words = sum(1 for case in cases for text in prompt_texts(case)
                if any(word in text for word in TYPE_WORDS))
    return {"type_code_occurrences": codes, "type_word_occurrences": words}


def migrate(case):
    fixed = json.loads(json.dumps(case))
    need = fixed["need_type"]
    # Only the scenario names the type; the query already carries the task.
    scenario = fixed["scenario"]
    for code in TYPE_CODES:
        scenario = scenario.replace(code, "")  # \b fails between ASCII and CJK
    for word in TYPE_WORDS:
        scenario = scenario.replace(word, "知識" if word == "參數知識" else "記憶")
    fixed["scenario"] = re.sub(r"\s+", " ", scenario).strip()
    fixed["generation"]["bank_version"] = "L3 Pilot v2"
    fixed["generation"]["supersedes"] = case["case_id"]
    fixed["generation"]["change_reason"] = (
        "E5-A F1: removed the need-type code and Chinese type words from the "
        f"scenario ({need}); case data otherwise unchanged"
    )
    return fixed


def main():
    v1_bytes = V1.read_bytes()
    cases = [json.loads(line) for line in v1_bytes.decode("utf-8").splitlines()]
    migrated = [migrate(case) for case in cases]
    before, after = leak_counts(cases), leak_counts(migrated)

    problems = {case["case_id"]: validate_case(case) for case in migrated}
    problems = {cid: items for cid, items in problems.items() if items}
    groups = Counter(case["generation"]["template_group"] for case in migrated)
    checks = {
        "type_code_leak": after["type_code_occurrences"] == 0,
        "type_word_leak": after["type_word_occurrences"] == 0,
        "cases_parse": len(migrated) == len(cases) == 460,
        "groups_preserved": len(groups) == 46 and set(groups.values()) == {10},
        "gold_consistency": not problems,
        "v1_untouched": hashlib.sha256(V1.read_bytes()).hexdigest()
        == hashlib.sha256(v1_bytes).hexdigest(),
        "review_pending": all(case["review"]["status"] == "pending" for case in migrated),
    }
    if not all(checks.values()):
        raise SystemExit(f"v2 checks failed: {checks} problems={list(problems)[:5]}")

    with V2.open("w", encoding="utf-8") as handle:
        for case in migrated:
            handle.write(json.dumps(case, ensure_ascii=False, sort_keys=True) + "\n")
    report = {
        "bank_version": "L3 Pilot v2", "source": str(V1.relative_to(ROOT)),
        "output": str(V2.relative_to(ROOT)),
        "cases": len(migrated), "template_groups": len(groups),
        "id_mapping": "identity (case_id kept so v1 and v2 rows match one-to-one)",
        "change_reason": "E5-A F1: scenario contained the need-type code",
        "leakage_before": before, "leakage_after": after, "checks": checks,
        "v1_sha256": hashlib.sha256(v1_bytes).hexdigest(),
        "v2_sha256": hashlib.sha256(V2.read_bytes()).hexdigest(),
        "review_status": "pending (mechanical fix only, not human review)",
        "note": "acceptable-answer coverage (F2) is NOT changed in v2",
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in
                      ("cases", "template_groups", "leakage_before", "leakage_after", "checks")},
                     ensure_ascii=False, indent=1))
    print(f"report={REPORT}")


if __name__ == "__main__":
    main()
