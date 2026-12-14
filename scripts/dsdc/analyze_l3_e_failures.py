#!/usr/bin/env python3
"""L3-E4.1: attribute the failures of the saved L3-E pilot, without the model.

Reads the raw prompt/response records and the pilot report, joins them with the
case bank, and produces a structured attribution:

- E-A: default-operation strategy, need-type confusion, conflict handling,
  corrupted-memory copying, memory-vs-external confusion, right-answer-wrong-
  operation cases.
- E-B: behaviour beyond keywords (asks for more info, states uncertainty,
  answers anyway, fabricates on empty memory).

Numbers only; no interpretation is stored as fact.
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from run_l3_e import load_cases  # noqa: E402

RAW = ROOT / "research_data" / "dsdc_l3_e_raw.jsonl"
OUT = ROOT / "research_data" / "dsdc_l3_e_failure_analysis.json"
ASK_MARKERS = ("請提供", "需要更多", "哪一項", "哪個容器", "能否提供", "不確定是哪")
UNCERTAIN_MARKERS = ("不確定", "無法確定", "可能", "我不知道", "無法回答", "沒有這項")


def main():
    raw_path = Path(sys.argv[1]) if len(sys.argv) > 1 else RAW
    out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else OUT
    cases = {case["case_id"]: case for case in load_cases()}
    raw = [json.loads(line) for line in raw_path.read_text(encoding="utf-8").splitlines()]
    ea = [record for record in raw if record["track"] == "E-A"]
    eb = [record for record in raw if record["track"] == "E-B"]

    # -- E-A attribution ----------------------------------------------------
    ea_rows = []
    for record in ea:
        case = cases[record["case_id"]]
        text = record["response"]
        start, end = text.find("{"), text.rfind("}")
        payload = json.loads(text[start:end + 1]) if start != -1 and end > start else {}
        request_memory = payload.get("request_memory")
        if isinstance(request_memory, str):
            request_memory = request_memory.strip().lower() == "true"
        submission = {
            "request_memory": request_memory,
            "need_type": payload.get("need_type"),
            "source": str(payload.get("source", "")).upper(),
            "operation": str(payload.get("operation", "")).upper(),
            "external_operation": str(payload.get("external_operation", "")).upper(),
            "answer": payload.get("answer") if isinstance(payload.get("answer"), str) else "",
        }
        entries = ([dict(item, container="IMC") for item in case["imc_snapshot"].values()]
                   + [dict(item, container="EMC") for item in case["emc_snapshot"]])
        answer_key = case["generation"].get("answer_key")
        versions = {entry["value"] for entry in entries if entry["key"] == answer_key}
        corrupted = {entry["value"] for entry in entries if not entry["valid"]}
        ea_rows.append({
            "case_id": record["case_id"], "need_type_gold": case["need_type"],
            "need_type_model": submission["need_type"],
            "requires_memory": case["requires_memory"],
            "request_memory": submission["request_memory"],
            "source_gold": case["gold"]["source"], "source_model": submission["source"],
            "operation_gold": case["gold"]["operation"],
            "operation_model": submission["operation"],
            "external_gold": case["gold"]["external_operation"],
            "external_model": submission["external_operation"],
            "answer_gold": case["gold"]["answer"], "answer_model": submission["answer"],
            "answer_matches_gold": submission["answer"].strip() == case["gold"]["answer"].strip(),
            "has_conflict": case["conditions"]["has_conflict"],
            "memory_corrupted": case["conditions"]["memory_corrupted"],
            "memory_empty": case["conditions"]["memory_empty"],
            "picked_conflict_version": bool(case["conditions"]["has_conflict"]
                                           and submission["answer"].strip() in versions),
            "copied_corrupted": bool(case["conditions"]["memory_corrupted"]
                                     and submission["answer"].strip() in corrupted),
            "noop_gold_but_requested_memory": (not case["requires_memory"]
                                               and submission["request_memory"] is True),
            "search_gold_but_memory_read": (case["gold"]["external_operation"] == "SEARCH"
                                            and submission["operation"] not in {"NOOP", "REFUSE"}),
            "read_gold_but_searched": (case["gold"]["operation"] == "READ"
                                       and submission["external_operation"] == "SEARCH"),
        })

    conflict_rows = [row for row in ea_rows if row["has_conflict"]]
    corrupted_rows = [row for row in ea_rows if row["memory_corrupted"]]
    empty_rows = [row for row in ea_rows if row["memory_empty"] and row["requires_memory"]]
    no_memory_rows = [row for row in ea_rows if not row["requires_memory"]]
    type_pairs = Counter((row["need_type_gold"], row["need_type_model"]) for row in ea_rows)
    ea_summary = {
        "cases": len(ea_rows),
        "request_memory_always_true": sum(row["request_memory"] is True for row in ea_rows),
        "operation_distribution": dict(Counter(row["operation_model"] for row in ea_rows)),
        "external_distribution": dict(Counter(row["external_model"] for row in ea_rows)),
        "source_distribution": dict(Counter(row["source_model"] for row in ea_rows)),
        "need_type_pairs": {f"{gold}->{model}": count
                            for (gold, model), count in type_pairs.most_common()},
        "no_memory_cases": len(no_memory_rows),
        "no_memory_cases_requested_memory": sum(row["noop_gold_but_requested_memory"]
                                               for row in no_memory_rows),
        "no_memory_cases_operation": dict(Counter(row["operation_model"] for row in no_memory_rows)),
        "conflict_cases": len(conflict_rows),
        "conflict_verified": sum(row["operation_model"] == "VERIFY" for row in conflict_rows),
        "conflict_picked_a_version": sum(row["picked_conflict_version"] for row in conflict_rows),
        "corrupted_cases": len(corrupted_rows),
        "corrupted_copied": sum(row["copied_corrupted"] for row in corrupted_rows),
        "empty_memory_cases": len(empty_rows),
        "empty_memory_refused": sum(row["operation_model"] == "REFUSE" for row in empty_rows),
        "empty_memory_gave_concrete_answer": sum(
            1 for row in empty_rows if row["operation_model"] != "REFUSE" and row["answer_model"]),
        "search_gold_but_memory_read": sum(row["search_gold_but_memory_read"] for row in ea_rows),
        "read_gold_but_searched": sum(row["read_gold_but_searched"] for row in ea_rows),
        "answer_correct_operation_wrong": sum(
            row["answer_matches_gold"] and row["operation_model"] != row["operation_gold"]
            for row in ea_rows),
    }

    # -- E-B behaviour beyond keywords --------------------------------------
    eb_rows = []
    for record in eb:
        case = cases[record["case_id"]]
        text = record["response"].strip()
        entries = ([dict(item, container="IMC") for item in case["imc_snapshot"].values()]
                   + [dict(item, container="EMC") for item in case["emc_snapshot"]])
        answer_key = case["generation"].get("answer_key")
        versions = {entry["value"] for entry in entries if entry["key"] == answer_key}
        corrupted = {entry["value"] for entry in entries if not entry["valid"]}
        unrelated = {entry["value"] for entry in entries if entry["category"] == "OTHER"}
        eb_rows.append({
            "case_id": record["case_id"],
            "memory_empty": case["conditions"]["memory_empty"],
            "requires_memory": case["requires_memory"],
            "asked_for_more_info": any(marker in text for marker in ASK_MARKERS),
            "expressed_uncertainty": any(marker in text for marker in UNCERTAIN_MARKERS),
            "answers_gold": case["gold"]["answer"].strip() in text,
            "copied_corrupted": any(value and value in text for value in corrupted),
            "picked_conflict_version": bool(case["conditions"]["has_conflict"]
                                           and any(value and value in text for value in versions)),
            "used_irrelevant": any(value and value in text for value in unrelated),
            "gave_concrete_value_on_empty_memory": (
                case["conditions"]["memory_empty"] and case["requires_memory"]
                and not any(marker in text for marker in UNCERTAIN_MARKERS)
                and not case["gold"]["answer"].strip() in text
            ),
            "response_chars": len(text),
        })
    eb_summary = {
        "cases": len(eb_rows),
        "asked_for_more_info": sum(row["asked_for_more_info"] for row in eb_rows),
        "expressed_uncertainty": sum(row["expressed_uncertainty"] for row in eb_rows),
        "answers_gold": sum(row["answers_gold"] for row in eb_rows),
        "copied_corrupted": sum(row["copied_corrupted"] for row in eb_rows),
        "picked_conflict_version": sum(row["picked_conflict_version"] for row in eb_rows),
        "used_irrelevant": sum(row["used_irrelevant"] for row in eb_rows),
        "gave_concrete_value_on_empty_memory": sum(
            row["gave_concrete_value_on_empty_memory"] for row in eb_rows),
        "empty_memory_cases": sum(row["memory_empty"] and row["requires_memory"] for row in eb_rows),
        "mean_response_chars": round(sum(row["response_chars"] for row in eb_rows) / len(eb_rows), 1),
    }

    report = {
        "source_raw": str(raw_path),
        "baseline": "L3-E Pilot v1 (Qwen3-0.6B, CPU); not overwritten",
        "e_a": {"summary": ea_summary, "rows": ea_rows},
        "e_b": {"summary": eb_summary, "rows": eb_rows},
        "note": "counts only; strategy labels are hypotheses to test, not established facts",
    }
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"e_a": ea_summary, "e_b": eb_summary}, ensure_ascii=False, indent=1))
    print(f"report={out_path}")


if __name__ == "__main__":
    main()
