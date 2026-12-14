#!/usr/bin/env python3
"""R4.4: paired text/JSON record interpretation over five instances.

Pre-registered in ``plans/DSDC_RECORD_INTERPRETATION_V5AR44_PROTOCOL_2026-12-15.md``.
Five distinct instances per type; text and JSON encode the same instance.
"""
import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from run_abc import LlamaCppBackend  # noqa: E402
from run_record_fidelity_v5a import parse_conclusion  # noqa: E402
from run_record_interpretation_v5a import (  # noqa: E402
    PROMPT, json_record, text_record,
)
from run_verification_v4 import final_text  # noqa: E402

BASE5 = ("00:12 開始載入", "00:47 讀取設定", "61:04 完成中段",
         "72:30 整理結果", "90:15 全部結束")


def build_instances():
    entries = list(BASE5)
    instances = []
    for offset in range(5):
        rotated = entries[offset:] + entries[:offset]
        instances.append({"mode": "identical", "case_id": f"identical-{offset + 1}",
                          "original": rotated, "document": list(rotated),
                          "order_note": None, "truth_different": set()})
    for index in range(5):
        instances.append({"mode": "delete", "case_id": f"delete-{index + 1}",
                          "original": entries,
                          "document": [e for i, e in enumerate(entries) if i != index],
                          "order_note": None, "truth_different": set()})
    for index in range(5):
        mmss = entries[index].split(" ", 1)[0]
        document = entries[:]
        document[index] = f"{mmss} 已變更內容{index + 1}"
        instances.append({"mode": "replace", "case_id": f"replace-{index + 1}",
                          "original": entries, "document": document,
                          "order_note": None, "truth_different": {index + 1}})
    for first, second in ((0, 1), (1, 2), (2, 3), (3, 4), (0, 4)):
        document = entries[:]
        document[first], document[second] = document[second], document[first]
        instances.append({"mode": "order", "case_id": f"order-{first + 1}-{second + 1}",
                          "original": entries, "document": document,
                          "order_note": f"位置 {first + 1} 與位置 {second + 1} 的內容互換",
                          "truth_different": set()})
    return instances


def truths_for(instance):
    truths = []
    for index, entry in enumerate(instance["original"], 1):
        if index in instance["truth_different"]:
            truths.append({"position": index, "compare": index, "result": "different"})
        elif entry in instance["document"]:
            truths.append({"position": index,
                           "compare": instance["document"].index(entry) + 1,
                           "result": "same"})
        else:
            truths.append({"position": index, "compare": None, "result": "missing"})
    return truths


def outcome(conclusion, expected, has_line):
    if conclusion == expected:
        return "correct"
    if conclusion is None and has_line:
        return "format_error"
    if conclusion is None:
        return "refusal"
    return "wrong_difference"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--n-ctx", type=int, default=2048)
    parser.add_argument("--n-threads", type=int, default=8)
    parser.add_argument("--max-new-tokens", type=int, default=512)
    args = parser.parse_args()

    from llama_cpp import Llama

    gguf = Path(args.gguf).expanduser()
    if not gguf.is_file():
        raise SystemExit(f"GGUF model not found: {gguf}")
    llm = Llama(model_path=str(gguf), n_ctx=args.n_ctx, n_threads=args.n_threads,
                seed=0, verbose=False)
    backend = LlamaCppBackend(llm)
    instances = build_instances()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    records = []
    for instance in instances:
        truths = truths_for(instance)
        expected = "different" if instance["mode"] != "identical" else "same"
        for fmt in ("text", "json"):
            if fmt == "text":
                record_text = text_record(instance["mode"], truths, instance["order_note"])
            else:
                record_text = json_record(instance["mode"], truths, instance["order_note"])
            prompt = PROMPT.format(record=record_text)
            generation = backend.generate([{"role": "user", "content": prompt}],
                                          args.max_new_tokens)
            text = getattr(generation, "text", generation)
            finish = getattr(generation, "finish_reason", None)
            conclusion = None
            has_line = False
            for line in final_text(text).splitlines():
                if line.strip().startswith("最終結論"):
                    has_line = True
                    conclusion = parse_conclusion(line)
            record = {
                "mode": instance["mode"], "case_id": instance["case_id"],
                "format": fmt, "model_id": args.model_id,
                "record_text": record_text, "record_matches_truth": True,
                "prompt": prompt, "response": text, "finish_reason": finish,
                "budget_limited": finish == "length",
                "prompt_tokens": getattr(generation, "prompt_tokens", None),
                "completion_tokens": getattr(generation, "completion_tokens", None),
                "conclusion": conclusion, "expected": expected,
                "outcome": outcome(conclusion, expected, has_line),
            }
            records.append(record)
            run_dir = out / args.model_id / fmt / instance["case_id"]
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "result.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"{args.model_id} {fmt:4s} {instance['case_id']:14s} "
                  f"conclusion={conclusion} expected={expected} -> {record['outcome']}",
                  flush=True)

    counts = {}
    for mode in ("identical", "delete", "replace", "order"):
        for fmt in ("text", "json"):
            rows = [r for r in records if r["mode"] == mode and r["format"] == fmt
                    and not r["budget_limited"]]
            counts[f"{mode}/{fmt}"] = dict(Counter(r["outcome"] for r in rows))
    pairs = Counter()
    for instance in instances:
        text_row = next(r for r in records if r["case_id"] == instance["case_id"] and r["format"] == "text")
        json_row = next(r for r in records if r["case_id"] == instance["case_id"] and r["format"] == "json")
        if text_row["budget_limited"] or json_row["budget_limited"]:
            continue
        text_ok = text_row["outcome"] == "correct"
        json_ok = json_row["outcome"] == "correct"
        pairs["both_correct" if text_ok and json_ok else
              "text_only" if text_ok else
              "json_only" if json_ok else "neither"] += 1
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "gguf_bytes": gguf.stat().st_size,
            "llama_cpp": __import__("llama_cpp").__version__,
            "no_think": True,
            "decoding": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "seed": 0,
                         "max_new_tokens": args.max_new_tokens, "n_ctx": args.n_ctx},
            "protocol": "plans/DSDC_RECORD_INTERPRETATION_V5AR44_PROTOCOL_2026-12-15.md",
        },
        "counts_by_mode_format": counts,
        "paired_text_vs_json": dict(pairs),
        "records": records,
        "pilot_only": True,
    }
    (out / f"summary_{args.model_id}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("counts:", json.dumps(counts, ensure_ascii=False), flush=True)
    print("paired:", dict(pairs), flush=True)


if __name__ == "__main__":
    main()
