#!/usr/bin/env python3
"""Budget feasibility probe before V4.

Measures, on the longest V3 input, whether a fixed structured answer fits in
a candidate generation budget. It never changes the V3 records.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from run_verification_v3 import PROMPT, RULES, build_cases  # noqa: E402

STRUCTURED = (
    "\n請只輸出下列結構化欄位，不要其他文字。若有多項差異，每項重複一組並以 --- 分隔：\n"
    "status: DIFFERENT 或 IDENTICAL\n"
    "type: MISSING/REPLACED/ORDER/TIME/NONE\n"
    "position: 第幾筆或 NONE\n"
    "expected: 原始值或 NONE\n"
    "actual: 實際值或 MISSING/NONE\n"
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--max-new-tokens", type=int, default=2048)
    parser.add_argument("--n-ctx", type=int, default=8192)
    parser.add_argument("--n-threads", type=int, default=8)
    parser.add_argument("--generate", action="store_true")
    args = parser.parse_args()

    from llama_cpp import Llama

    gguf = Path(args.gguf).expanduser()
    llm = Llama(model_path=str(gguf), n_ctx=args.n_ctx, n_threads=args.n_threads,
                seed=0, verbose=False)
    entries, cases = build_cases()
    original = "\n".join(entries)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    measured = []
    for condition in ("G", "X"):
        for case_id, case in cases.items():
            prompt = PROMPT.format(original=original, document=case["document"],
                                   rules=RULES[condition]) + STRUCTURED
            tokens = llm.tokenize(prompt.encode("utf-8"))
            measured.append({"condition": condition, "case": case_id,
                             "input_tokens": len(tokens)})
    measured.sort(key=lambda item: item["input_tokens"], reverse=True)
    longest = measured[0]
    print(f"input token counts (top 5): {measured[:5]}", flush=True)

    record = {"model_id": args.model_id, "gguf": str(gguf),
              "n_ctx": args.n_ctx, "max_new_tokens": args.max_new_tokens,
              "measured": measured, "longest": longest, "generation": None}
    if args.generate:
        condition, case_id = longest["condition"], longest["case"]
        prompt = PROMPT.format(original=original, document=cases[case_id]["document"],
                               rules=RULES[condition]) + STRUCTURED
        output = llm.create_chat_completion(
            messages=[{"role": "user", "content": prompt}],
            max_tokens=args.max_new_tokens, temperature=0.0, top_p=1.0,
            top_k=1, seed=0,
        )
        choice = output["choices"][0]
        record["generation"] = {
            "condition": condition, "case": case_id,
            "finish_reason": choice.get("finish_reason"),
            "usage": output.get("usage"),
            "content": choice["message"].get("content"),
        }
        print(f"longest={longest['condition']}/{longest['case']} "
              f"input={longest['input_tokens']} "
              f"finish={choice.get('finish_reason')} usage={output.get('usage')}", flush=True)
        print(choice["message"].get("content") or "", flush=True)

    (out / f"{args.model_id}.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
