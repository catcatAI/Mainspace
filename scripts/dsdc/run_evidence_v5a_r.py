#!/usr/bin/env python3
"""V5-A-R: repeated single-difference evidence validity.

Pre-registered in ``plans/DSDC_EVIDENCE_VALIDITY_V5AR_PROTOCOL_2026-12-15.md``.
Five distinct instances per case type, shared by both models. The five
evidence requirements and the output format are unchanged from V5-A.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from run_abc import LlamaCppBackend  # noqa: E402
from run_evidence_v5a import PROMPT, evaluate  # noqa: E402
from run_verification_v4 import parse_blocks  # noqa: E402

BASE = (
    "00:12 開始載入",
    "00:47 讀取設定",
    "61:04 完成中段",
    "72:30 整理結果",
    "90:15 全部結束",
)
TIME_REWRITES = {0: ("00:12", "00:13"), 1: ("00:47", "00:48"), 2: ("61:04", "01:04"),
                 3: ("72:30", "73:30"), 4: ("90:15", "90:16")}
SWAPS = ((0, 1), (1, 2), (2, 3), (3, 4), (0, 4))


def build_cases():
    entries = list(BASE)
    cases = {}
    for index in range(5):
        cases[f"A1-del-{index + 1}"] = {
            "kind": "A1", "original": entries,
            "document": "\n".join(e for i, e in enumerate(entries) if i != index),
            "truth": [{"type": "MISSING", "positions": [index + 1],
                       "expected": entries[index], "actual": None}],
        }
    for index in range(5):
        mmss = entries[index].split(" ", 1)[0]
        replaced = f"{mmss} 已修改內容"
        items = entries[:]
        items[index] = replaced
        cases[f"A2-rep-{index + 1}"] = {
            "kind": "A2", "original": entries,
            "document": "\n".join(items),
            "truth": [{"type": "REPLACED", "positions": [index + 1],
                       "expected": entries[index], "actual": replaced}],
        }
    for number, (first, second) in enumerate(SWAPS, 1):
        items = entries[:]
        items[first], items[second] = items[second], items[first]
        cases[f"A3-swap-{number}"] = {
            "kind": "A3", "original": entries,
            "document": "\n".join(items),
            "truth": [{"type": "ORDER", "positions": [first + 1, second + 1],
                       "expected": entries[first], "actual": entries[second]}],
        }
    for index, (old, new) in TIME_REWRITES.items():
        items = entries[:]
        items[index] = items[index].replace(old, new)
        cases[f"A4-time-{index + 1}"] = {
            "kind": "A4", "original": entries,
            "document": "\n".join(items),
            "truth": [{"type": "TIME", "positions": [index + 1],
                       "expected": old, "actual": new}],
        }
    for offset in range(5):
        rotated = entries[offset:] + entries[:offset]
        cases[f"A5-same-{offset + 1}"] = {
            "kind": "A5", "original": rotated,
            "document": "\n".join(rotated), "truth": [],
        }
    return cases


def rates(rows):
    total = len(rows)
    evaluations = [row["evaluation"] for row in rows]
    wrong_evidence = sum(
        1 for evaluation in evaluations
        if evaluation.get("position_ok") and not (
            evaluation.get("expected_ok") and evaluation.get("actual_ok")
        )
    )
    return {
        "instances": total,
        "miss_rate": sum(1 for e in evaluations if not e["reported"]) / total,
        "ghost_position_rate": sum(
            1 for e in evaluations if "ghost_position" in e["fabrications"]
        ) / total,
        "wrong_evidence_rate": wrong_evidence / total,
        "false_difference_rate": sum(
            1 for e in evaluations if "false_difference" in e["fabrications"]
        ) / total,
        "full_pass_rate": sum(1 for e in evaluations if e["pass"]) / total,
    }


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
    cases = build_cases()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    records = []
    for case_id, case in cases.items():
        original = "\n".join(case["original"])
        prompt = PROMPT.format(original=original, document=case["document"])
        generation = backend.generate([{"role": "user", "content": prompt}],
                                      args.max_new_tokens)
        text = getattr(generation, "text", generation)
        finish = getattr(generation, "finish_reason", None)
        evaluated = evaluate(case, parse_blocks(text), position_limit=len(case["original"]))
        record = {
            "case": case_id, "kind": case["kind"], "model_id": args.model_id,
            "prompt": prompt, "response": text, "finish_reason": finish,
            "budget_limited": finish == "length",
            "prompt_tokens": getattr(generation, "prompt_tokens", None),
            "completion_tokens": getattr(generation, "completion_tokens", None),
            "evaluation": evaluated,
        }
        records.append(record)
        run_dir = out / args.model_id / case_id
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "result.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{args.model_id} {case_id:14s} pass={evaluated['pass']} "
              f"reported={evaluated['reported']} pos={evaluated['position_ok']} "
              f"exp={evaluated['expected_ok']} act={evaluated['actual_ok']} "
              f"fab={evaluated['fabrications']}"
              + (" [budget_limited]" if record["budget_limited"] else ""), flush=True)
    by_kind = {}
    for kind in ("A1", "A2", "A3", "A4", "A5"):
        rows = [record for record in records
                if record["kind"] == kind and not record["budget_limited"]]
        by_kind[kind] = rates(rows) if rows else {"instances": 0}
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "gguf_bytes": gguf.stat().st_size,
            "llama_cpp": __import__("llama_cpp").__version__,
            "no_think": True,
            "decoding": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "seed": 0,
                         "max_new_tokens": args.max_new_tokens, "n_ctx": args.n_ctx},
            "protocol": "plans/DSDC_EVIDENCE_VALIDITY_V5AR_PROTOCOL_2026-12-15.md",
        },
        "rates_by_kind": by_kind,
        "records": records,
        "pilot_only": True,
    }
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for kind, values in by_kind.items():
        print(kind, values)
    print(f"summary: {out / 'summary.json'}")


if __name__ == "__main__":
    main()
