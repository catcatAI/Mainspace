#!/usr/bin/env python3
"""V5-A-R3: targeted re-check of surface format, order/position and pairing.

Pre-registered in ``plans/DSDC_EVIDENCE_VALIDITY_V5AR3_PROTOCOL_2026-12-15.md``.
Same output format and five evidence requirements as V5-A-R2.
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
from run_evidence_v5a import PROMPT, evaluate, is_different  # noqa: E402
from run_evidence_v5a_r import rates  # noqa: E402
from run_verification_v4 import norm_type, parse_blocks  # noqa: E402

FORMAT_NOTE = "\n註：空白行、項目符號（-）、尾端空白或標點只是呈現方式，不算資料差異。\n"
R3_PROMPT = PROMPT.replace("/no_think", FORMAT_NOTE + "/no_think")

BASE5 = ("00:12 開始載入", "00:47 讀取設定", "61:04 完成中段",
         "72:30 整理結果", "90:15 全部結束")
BASE8 = tuple(f"00:{index:02d} 項目{index}" for index in range(1, 9))


def base_case(group, original, document, truth):
    return {"kind": group, "original": list(original),
            "document": document, "truth": truth}


def formatted(entries, style):
    if style == "blank":
        return "\n\n".join(entries)
    if style == "bullet":
        return "\n".join(f"- {entry}" for entry in entries)
    if style == "punct":
        return "\n".join(entry + "  。" for entry in entries)
    return "\n".join(entries)


def build_cases():
    cases = {}
    for style in ("blank", "bullet", "punct"):
        cases[f"surface-{style}-same"] = base_case(
            "surface-same", BASE5, formatted(BASE5, style), [])
        without = [e for i, e in enumerate(BASE5) if i != 2]
        cases[f"surface-{style}-diff"] = base_case(
            "surface-diff", BASE5, formatted(without, style),
            [{"type": "MISSING", "positions": [3],
              "expected": BASE5[2], "actual": None}])

    for name, (first, second) in {"adjacent": (0, 1), "distant": (0, 4)}.items():
        items = list(BASE5)
        items[first], items[second] = items[second], items[first]
        cases[f"order-only-{name}"] = base_case(
            "order-only", BASE5, "\n".join(items),
            [{"type": "ORDER", "positions": [first + 1, second + 1],
              "expected": BASE5[first], "actual": BASE5[second]}])
    rotated = BASE5[1:] + BASE5[:1]
    cases["order-only-rotate"] = base_case(
        "order-only", BASE5, "\n".join(rotated),
        [{"type": "ORDER", "positions": [1, 5],
          "expected": BASE5[0], "actual": BASE5[1]}])

    for index in (0, 2, 3):
        mmss = BASE5[index].split(" ", 1)[0]
        replaced = f"{mmss} 已變更內容"
        items = list(BASE5)
        items[index] = replaced
        cases[f"replace-real-{index + 1}"] = base_case(
            "replace-real", BASE5, "\n".join(items),
            [{"type": "REPLACED", "positions": [index + 1],
              "expected": BASE5[index], "actual": replaced}])

    for name, entries, style in (
        ("plain5", BASE5, "plain"),
        ("plain8", BASE8, "plain"),
        ("bullet3", BASE5[:3], "bullet"),
    ):
        cases[f"paired-{name}-same"] = base_case(
            "paired-same", entries, formatted(entries, style), [])
        without = entries[:-1]
        cases[f"paired-{name}-diff"] = base_case(
            "paired-diff", entries, formatted(without, style),
            [{"type": "MISSING", "positions": [len(entries)],
              "expected": entries[-1], "actual": None}])
    return cases


def type_confusion(records):
    summary = {}
    for group in ("order-only", "replace-real"):
        rows = [r for r in records if r["kind"] == group and not r["budget_limited"]]
        types = [
            norm_type(block.get("type"))
            for row in rows for block in row["evaluation"]["blocks"]
            if is_different(block)
        ]
        if group == "order-only":
            summary[group] = {"ORDER": types.count("ORDER"),
                              "MISSING_or_REPLACED": types.count("MISSING") + types.count("REPLACED")}
        else:
            summary[group] = {"REPLACED": types.count("REPLACED"),
                              "ORDER": types.count("ORDER")}
    return summary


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
        prompt = R3_PROMPT.format(original="\n".join(case["original"]),
                                 document=case["document"])
        generation = backend.generate([{"role": "user", "content": prompt}],
                                      args.max_new_tokens)
        text = getattr(generation, "text", generation)
        finish = getattr(generation, "finish_reason", None)
        evaluated = evaluate(case, parse_blocks(text),
                             position_limit=len(case["original"]))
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
        print(f"{args.model_id} {case_id:22s} pass={evaluated['pass']} "
              f"reported={evaluated['reported']} pos={evaluated['position_ok']} "
              f"exp={evaluated['expected_ok']} act={evaluated['actual_ok']} "
              f"fab={evaluated['fabrications']}"
              + (" [budget_limited]" if record["budget_limited"] else ""), flush=True)
    groups = ("surface-same", "surface-diff", "order-only", "replace-real",
              "paired-same", "paired-diff")
    by_group = {}
    for group in groups:
        rows = [record for record in records
                if record["kind"] == group and not record["budget_limited"]]
        by_group[group] = rates(rows) if rows else {"instances": 0}
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "gguf_bytes": gguf.stat().st_size,
            "llama_cpp": __import__("llama_cpp").__version__,
            "no_think": True,
            "format_note": FORMAT_NOTE.strip(),
            "decoding": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "seed": 0,
                         "max_new_tokens": args.max_new_tokens, "n_ctx": args.n_ctx},
            "protocol": "plans/DSDC_EVIDENCE_VALIDITY_V5AR3_PROTOCOL_2026-12-15.md",
        },
        "rates_by_group": by_group,
        "type_confusion": type_confusion(records),
        "records": records,
        "pilot_only": True,
    }
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for group, values in by_group.items():
        print(group, values)
    print("type_confusion", summary["type_confusion"])
    print(f"summary: {out / 'summary.json'}")


if __name__ == "__main__":
    main()
