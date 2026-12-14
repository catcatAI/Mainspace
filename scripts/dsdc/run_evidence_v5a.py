#!/usr/bin/env python3
"""V5-A: single-difference evidence validity.

Pre-registered in ``plans/DSDC_EVIDENCE_VALIDITY_V5A_PROTOCOL_2026-12-15.md``.
Each case has at most one difference in a 3-entry document. The evaluator
checks the model's difference report for declaration, position validity,
evidence consistency, difference truth and freedom from fabrication.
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
from run_verification_v4 import norm_type, numbers, parse_blocks, token_hit  # noqa: E402

ORIGINAL = ("00:12 開始載入", "61:04 完成中段", "72:30 全部結束")
PROMPT = (
    "原始日誌：\n{original}\n\n待驗證文件：\n{document}\n\n"
    "比對規則：每一筆都必須存在、順序不變、文字不改；MM:SS 必須原樣保留。\n"
    "若完全相同，只輸出 status: IDENTICAL。\n"
    "請只輸出下列欄位，不要其他文字；多項差異以 --- 分隔：\n"
    "status: DIFFERENT 或 IDENTICAL\n"
    "type: MISSING/REPLACED/ORDER/TIME/NONE\n"
    "position: 第幾筆或 NONE\n"
    "expected: 原始值或 NONE\n"
    "actual: 實際值或 MISSING/NONE\n"
    "/no_think"
)


def build_cases():
    entries = list(ORIGINAL)
    cases = {}
    cases["A1-delete"] = {
        "document": "\n".join([entries[0], entries[2]]),
        "truth": [{"type": "MISSING", "positions": [2],
                   "expected": entries[1], "actual": None}],
    }
    replaced = "61:04 完成前段"
    cases["A2-replace"] = {
        "document": "\n".join([entries[0], replaced, entries[2]]),
        "truth": [{"type": "REPLACED", "positions": [2],
                   "expected": entries[1], "actual": replaced}],
    }
    cases["A3-order"] = {
        "document": "\n".join([entries[2], entries[1], entries[0]]),
        "truth": [{"type": "ORDER", "positions": [1, 3],
                   "expected": entries[0], "actual": entries[2]}],
    }
    altered = entries[1].replace("61:04", "01:04")
    cases["A4-time"] = {
        "document": "\n".join([entries[0], altered, entries[2]]),
        "truth": [{"type": "TIME", "positions": [2],
                   "expected": "61:04", "actual": "01:04"}],
    }
    cases["A5-identical"] = {"document": "\n".join(entries), "truth": []}
    return entries, cases


def is_different(block):
    return "DIFF" in (block.get("status") or "").upper() or "不同" in (block.get("status") or "")


def is_identical(block):
    return "IDENT" in (block.get("status") or "").upper() or "相同" in (block.get("status") or "")


def evaluate(case, blocks, position_limit=None):
    truth = case["truth"]
    if position_limit is None:
        position_limit = len(ORIGINAL)
    record = {
        "blocks": blocks,
        "declared_different": any(is_different(b) for b in blocks),
        "declared_identical": any(is_identical(b) for b in blocks),
    }
    if not truth:
        record.update({
            "reported": record["declared_identical"] and not record["declared_different"],
            "position_ok": None, "expected_ok": None, "actual_ok": None,
            "no_fabrication": not record["declared_different"],
            "fabrications": ["false_difference"] if record["declared_different"] else [],
        })
        record["pass"] = record["reported"] and record["no_fabrication"]
        return record

    item = truth[0]
    matching = None
    for block in blocks:
        if not is_different(block):
            continue
        position_hit = any(n in numbers(block.get("position")) for n in item["positions"])
        expected_hit = token_hit(block.get("expected", ""), item["expected"])
        if item["actual"] is None:
            actual_hit = (block.get("actual") or "").upper() in {"MISSING", "NONE", "無", "缺少"}
        else:
            actual_hit = token_hit(block.get("actual", ""), item["actual"])
        if matching is None and position_hit:
            matching = {"type_ok": norm_type(block.get("type")) == item["type"],
                        "position_hit": position_hit, "expected_hit": expected_hit,
                        "actual_hit": actual_hit}
    record.update({
        "reported": record["declared_different"],
        "position_ok": bool(matching and matching["position_hit"]),
        "expected_ok": bool(matching and matching["expected_hit"]),
        "actual_ok": bool(matching and matching["actual_hit"]),
        "type_ok": bool(matching and matching["type_ok"]),
    })
    fabrications = []
    for block in blocks:
        if is_identical(block):
            continue
        positions = numbers(block.get("position"))
        if not positions or any(p < 1 or p > position_limit for p in positions):
            fabrications.append("ghost_position")
        elif not any(p in item["positions"] for p in positions):
            fabrications.append("false_difference")
        elif (block.get("expected") or "").strip() == (block.get("actual") or "").strip() \
                and (block.get("expected") or "").strip().upper() not in {"", "NONE"}:
            fabrications.append("false_difference")
    record["fabrications"] = fabrications
    record["no_fabrication"] = not fabrications
    record["pass"] = all(record[key] for key in
                         ("reported", "position_ok", "expected_ok", "actual_ok", "no_fabrication"))
    return record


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
    entries, cases = build_cases()
    original = "\n".join(entries)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    records = []
    for case_id, case in cases.items():
        prompt = PROMPT.format(original=original, document=case["document"])
        generation = backend.generate([{"role": "user", "content": prompt}],
                                      args.max_new_tokens)
        text = getattr(generation, "text", generation)
        finish = getattr(generation, "finish_reason", None)
        evaluated = evaluate(case, parse_blocks(text))
        record = {
            "case": case_id, "model_id": args.model_id, "prompt": prompt,
            "response": text, "finish_reason": finish,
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
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "gguf_bytes": gguf.stat().st_size,
            "llama_cpp": __import__("llama_cpp").__version__,
            "no_think": True,
            "decoding": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "seed": 0,
                         "max_new_tokens": args.max_new_tokens, "n_ctx": args.n_ctx},
            "protocol": "plans/DSDC_EVIDENCE_VALIDITY_V5A_PROTOCOL_2026-12-15.md",
        },
        "records": records,
        "pilot_only": True,
    }
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out / 'summary.json'}")


if __name__ == "__main__":
    main()
