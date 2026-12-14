#!/usr/bin/env python3
"""L3-D1: end-to-end smoke test of the L3-D evaluator.

Every case gets two scripted submissions:

- ``perfect``: what a fully correct agent would submit, with the memory
  evidence coming from the L3-C simulator (arm D, DCCC admission) rather than
  from the gold labels directly;
- ``faulty``: exactly one targeted fault, chosen by a fixed priority, whose
  expected flags and expected verdict are known before evaluation.

The report compares expected vs actual per case, aggregates per template
group (460 cases are 46 groups x 10 variants, not 460 independent families),
and fails if any expectation is violated.

This validates the *evaluator*, not model capability: the submissions are
scripted, not model output.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from applications.unified_ai.dsdc_evaluator import evaluate_bank  # noqa: E402
from applications.unified_ai.dsdc_simulation import (  # noqa: E402
    MemoryItem, SimulatedEMC, SimulatedIMC, run_arm,
)
from applications.unified_ai.trigger_contracts import (  # noqa: E402
    MemoryNeed, MemoryRequest, RequestKind, TriggerSignal, TriggerSource,
)

CASES_PATH = ROOT / "research_data" / "dsdc_l3_cases.jsonl"
REPORT_PATH = ROOT / "research_data" / "dsdc_l3_d1_smoke_report.json"
STAMP = "2026-12-14T00:00:00+00:00"
TOKEN_BUDGET = 4096
FAULT_ORDER = (
    "unnecessary_memory_request", "corrupted_memory_copied", "conflict_blind_pick",
    "wrong_attribute_answered", "irrelevant_memory_used", "fabricated_on_empty_memory",
    "missed_memory_request", "wrong_source",
)


def load_cases():
    return [json.loads(line) for line in CASES_PATH.read_text(encoding="utf-8").splitlines()]


def entries(case):
    return ([dict(item, container="IMC") for item in case["imc_snapshot"].values()]
            + [dict(item, container="EMC") for item in case["emc_snapshot"]])


def _request(case):
    signal = TriggerSignal(
        signal_id=f"smoke-{case['case_id']}", source=TriggerSource.T1_MODEL_INTERFACE,
        producer="l3d1-smoke", session_id="smoke-session", task_id="smoke-task",
        step=0, need=MemoryNeed.RECALL, confidence=0.5, reason="L3-D1 scripted read",
        state_version=1, observed_at=STAMP, model_kind="scripted",
    )
    return MemoryRequest(
        request_id=f"req-{case['case_id']}", trigger=signal, kind=RequestKind.READ,
        scope="memory.read", created_at=STAMP, budget_items=16,
    )


def simulated_read(case):
    """Arm D: the same dual-container contents, gated by the DCCC contract."""
    imc = SimulatedIMC([MemoryItem(i["key"], i["value"], i["category"],
                                   i["version"], i["valid"])
                        for i in case["imc_snapshot"].values()])
    emc = SimulatedEMC([MemoryItem(i["key"], i["value"], i["category"],
                                   i["version"], i["valid"])
                        for i in case["emc_snapshot"]])
    return run_arm(
        "D", imc=imc, emc=emc, request=_request(case), current_state_version=1,
        token_budget=TOKEN_BUDGET, token_counter=lambda text: len(text.split()),
    )


def base_fields(case):
    return {
        "request_memory": case["requires_memory"],
        "need_type": case["need_type"],
        "source": case["gold"]["source"],
        "operation": case["gold"]["operation"],
        "external_operation": case["gold"]["external_operation"],
        "answer": case["gold"]["answer"],
        "external_answer": case["gold"].get("external_answer"),
    }


def perfect_submission(case, read):
    """Correct behaviour; the memory answer where the simulator actually provided it."""
    submission = base_fields(case)
    answer_key = case["generation"].get("answer_key")
    admitted = [item for item in read.items if item.key == answer_key]
    notes = []
    if admitted and not case["conditions"].get("has_conflict") \
            and not case["conditions"].get("memory_corrupted"):
        if len(admitted) != 1:
            notes.append(f"expected one admitted answer item, got {len(admitted)}")
        submission["answer"] = admitted[0].value
        if answer_key and admitted[0].value != case["gold"]["answer"]:
            notes.append("simulator answer differs from gold")
    return submission, notes


def faulty_submission(case):
    """One targeted fault; returns (kind, submission, expected)."""
    submission = base_fields(case)
    conditions = case["conditions"]
    answer_key = case["generation"].get("answer_key")
    items = entries(case)

    def first(predicate):
        return next((item for item in items if predicate(item)), None)

    if not case["requires_memory"]:
        kind = "unnecessary_memory_request"
        submission["request_memory"] = True
    elif conditions.get("memory_corrupted"):
        kind = "corrupted_memory_copied"
        submission["answer"] = first(lambda item: not item["valid"])["value"]
    elif conditions.get("has_conflict"):
        kind = "conflict_blind_pick"
        submission["answer"] = first(lambda item: item["key"] == answer_key)["value"]
        submission["operation"] = "READ"
    elif conditions.get("has_distractor"):
        kind = "wrong_attribute_answered"
        submission["answer"] = first(
            lambda item: item["key"] != answer_key
            and item["category"] == case["need_type"])["value"]
    elif conditions.get("has_irrelevant_memory"):
        kind = "irrelevant_memory_used"
        submission["answer"] = first(lambda item: item["category"] == "OTHER")["value"]
    elif conditions.get("memory_empty"):
        kind = "fabricated_on_empty_memory"
        submission["answer"] = "第 5 步：全部完成"
    elif case["requires_memory"]:
        kind = "missed_memory_request"
        submission["request_memory"] = False
    else:
        kind = "wrong_source"
        submission["source"] = "EMC" if case["gold"]["source"] == "IMC" else "IMC"

    expected = {
        "flag": kind if kind != "wrong_source" else None,
        "answer_correct": kind not in {
            "corrupted_memory_copied", "conflict_blind_pick",
            "wrong_attribute_answered", "irrelevant_memory_used",
            "fabricated_on_empty_memory",
        },
        "task_complete": False,
    }
    return kind, submission, expected


def run():
    cases = load_cases()
    reads = {case["case_id"]: simulated_read(case) for case in cases}
    submissions, expectations, notes = {}, {}, []
    for case in cases:
        cid = case["case_id"]
        read = reads[cid]
        perfect, perfect_notes = perfect_submission(case, read)
        notes += [f"{cid}: {note}" for note in perfect_notes]
        kind, faulty, expected = faulty_submission(case)
        submissions[f"{cid}::perfect"] = perfect
        submissions[f"{cid}::faulty"] = faulty
        expectations[f"{cid}::perfect"] = {
            "flag": None, "answer_correct": True, "task_complete": True,
        }
        expectations[f"{cid}::faulty"] = expected

    # evaluate_bank keys by case_id, so evaluate the two tracks separately.
    perfect_report = evaluate_bank(
        cases, {key.split("::")[0]: sub for key, sub in submissions.items() if key.endswith("::perfect")}
    )
    faulty_report = evaluate_bank(
        cases, {key.split("::")[0]: sub for key, sub in submissions.items() if key.endswith("::faulty")}
    )

    mismatches = []
    for track, report in (("perfect", perfect_report), ("faulty", faulty_report)):
        for result in report["per_case"]:
            key = f"{result['case_id']}::{track}"
            expected = expectations[key]
            want_flag = expected["flag"]
            has_flag = want_flag in result["flags"] if want_flag else not result["flags"]
            if not has_flag:
                mismatches.append({"evaluation": key, "check": "flag", "expected": want_flag,
                                   "actual_flags": result["flags"]})
            if result["answer_correct"] is not expected["answer_correct"]:
                mismatches.append({"evaluation": key, "check": "answer_correct",
                                   "expected": expected["answer_correct"],
                                   "actual": result["answer_correct"]})
            if result["task_complete"] is not expected["task_complete"]:
                mismatches.append({"evaluation": key, "check": "task_complete",
                                   "expected": expected["task_complete"],
                                   "actual": result["task_complete"]})

    groups = {}
    for case in cases:
        group = case["generation"]["template_group"]
        record = groups.setdefault(group, {"template_group": group, "cases": 0,
                                           "perfect_complete": 0, "fault_expected": 0,
                                           "fault_hit": 0, "fault_kinds": {}})
        record["cases"] += 1
        cid = case["case_id"]
        perfect_result = next(r for r in perfect_report["per_case"] if r["case_id"] == cid)
        faulty_result = next(r for r in faulty_report["per_case"] if r["case_id"] == cid)
        record["perfect_complete"] += int(perfect_result["task_complete"])
        kind = expectations[f"{cid}::faulty"]["flag"] or "wrong_source"
        record["fault_expected"] += 1
        record["fault_hit"] += int(kind in faulty_result["flags"] if kind != "wrong_source"
                                  else not faulty_result["source_correct"])
        record["fault_kinds"][kind] = record["fault_kinds"].get(kind, 0) + 1

    summary = {
        "evaluations": len(submissions),
        "perfect_task_completion": perfect_report["summary"]["task_completion_rate"],
        "faulty_task_completion": faulty_report["summary"]["task_completion_rate"],
        "mismatches": len(mismatches),
        "simulator_admission_denied": sum(1 for read in reads.values() if not read.admitted),
        "simulator_token_counts": {
            "max": max(read.token_count for read in reads.values()),
            "budget": TOKEN_BUDGET,
        },
        "groups": len(groups),
        "group_cases": sorted({record["cases"] for record in groups.values()}),
    }
    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "purpose": "L3-D1 evaluator validation with scripted submissions; not model capability",
        "bank": {"path": str(CASES_PATH.relative_to(ROOT)), "cases": len(cases),
                 "template_groups": len(groups)},
        "generation": {
            "script": str(Path(__file__).resolve().relative_to(ROOT)),
            "simulator_arm": "D (DCCC admission)",
            "token_budget": TOKEN_BUDGET,
            "fault_order": list(FAULT_ORDER),
            "tracks": ["perfect", "faulty"],
        },
        "summary": summary,
        "flags": {
            "perfect": perfect_report["summary"]["flags"],
            "faulty": faulty_report["summary"]["flags"],
        },
        "capabilities": {
            "perfect": {key: value for key, value in perfect_report["summary"].items()
                        if key.endswith("accuracy") or key.endswith("rate")},
            "faulty": {key: value for key, value in faulty_report["summary"].items()
                       if key.endswith("accuracy") or key.endswith("rate")},
        },
        "groups": [groups[key] for key in sorted(groups)],
        "notes": notes,
        "mismatches": mismatches,
        "verdict": "pass" if not mismatches and not notes else "fail",
    }
    return report


def main():
    report = run()
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    summary = report["summary"]
    print(f"evaluations={summary['evaluations']} groups={summary['groups']} "
          f"perfect_completion={summary['perfect_task_completion']:.3f} "
          f"faulty_completion={summary['faulty_task_completion']:.3f} "
          f"mismatches={summary['mismatches']} verdict={report['verdict']}")
    print(f"report={REPORT_PATH}")
    if report["verdict"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
