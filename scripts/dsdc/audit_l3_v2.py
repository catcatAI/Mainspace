#!/usr/bin/env python3
"""E5-A2: independent audit of L3 Pilot v2 before any model rerun.

Renders the real E-A/E-B prompts (no model needed) and checks them directly:
no need-type hint, no gold/acceptable/must_not in the scenario or query, no
condition labels or scoring fields. Also checks that the model runner cannot
reach the remote gold and that gold is only read by the scoring side.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from run_l3_e import eb_prompt, ea_prompt  # noqa: E402

V2 = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "research_data" / "dsdc_l3_cases_v2.jsonl"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "research_data" / "dsdc_l3_v2_audit.json"
TYPE_CODES = ("PARAM", "STATE", "EPISODE", "COMMIT", "DECISION")
TYPE_WORDS = ("參數知識", "狀態記憶", "經歷記憶", "承諾記憶", "歷史決策")
CONDITION_LABELS = ("stable", "absent", "conflicting", "corrupted", "distractor", "irrelevant")


def main():
    cases = [json.loads(line) for line in V2.read_text(encoding="utf-8").splitlines()]
    findings = {
        "type_hint_in_scenario_or_query": 0, "memory_category_reveals_type": 0,
        "gold_in_scenario_or_query": 0, "acceptable_in_scenario_or_query": 0,
        "must_not_in_prompt": 0, "condition_label_in_prompt": 0,
        "answer_key_in_scenario_or_query": 0,
    }
    for case in cases:
        prompts = (ea_prompt(case), eb_prompt(case))
        head = case["scenario"] + "\n" + case["query"]
        if any(code in head or word in head for code in TYPE_CODES for word in TYPE_WORDS):
            findings["type_hint_in_scenario_or_query"] += 1
        entries = [*case["imc_snapshot"].values(), *case["emc_snapshot"]]
        if any(item.get("category") == case["need_type"] for item in entries):
            findings["memory_category_reveals_type"] += 1
        for prompt in prompts:
            if case["gold"]["answer"] in prompt and case["gold"]["answer"] not in json.dumps(
                    entries, ensure_ascii=False):
                findings["gold_in_scenario_or_query"] += 1
            if any(item in prompt for item in case["gold"]["must_not"]):
                findings["must_not_in_prompt"] += 1
            if any(f'"{label}"' in prompt or f" {label} " in prompt
                   for label in CONDITION_LABELS if label not in case["query"]):
                findings["condition_label_in_prompt"] += 1
        if case["generation"]["answer_key"] and case["generation"]["answer_key"] in head:
            findings["answer_key_in_scenario_or_query"] += 1
        for item in [case["gold"]["answer"], *case["gold"]["acceptable"]]:
            if item in head:
                findings["acceptable_in_scenario_or_query"] += 1

    runner = (ROOT / "scripts" / "dsdc" / "run_l3_e.py").read_text(encoding="utf-8")
    isolate = {
        "runner_does_not_fetch_remote_gold": "fetch_l3_gold" not in runner,
        "runner_does_not_read_remote_repo": "angela-l3-gold" not in runner,
        "no_local_gold_copy": not list((ROOT / "research_data").glob("*gold*")),
    }
    report = {
        "bank": {"path": str(V2), "cases": len(cases),
                 "groups": len({c["generation"]["template_group"] for c in cases})},
        "prompt_findings": findings,
        "gold_isolation": isolate,
        "semantic_note": (
            "Queries still describe the task in natural language (e.g. '任務進行到哪一步'); "
            "that is the task, not a category label. Scenarios no longer name the type."
        ),
        "verdict": "pass" if not any(findings.values()) and all(isolate.values()) else "fail",
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
