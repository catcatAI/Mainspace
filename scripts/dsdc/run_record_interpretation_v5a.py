#!/usr/bin/env python3
"""R4.3: unambiguous records, text vs JSON presentation.

Pre-registered in ``plans/DSDC_RECORD_INTERPRETATION_V5AR43_PROTOCOL_2026-12-15.md``.
The model receives only a verified record (no documents) and must output the
final conclusion. The record content is identical across the two formats.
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
from run_record_fidelity_v5a import (  # noqa: E402
    build_documents, parse_conclusion, truth_for,
)
from run_verification_v4 import final_text  # noqa: E402

PROMPT = (
    "已驗證的檢查紀錄（外部驗證器已確認正確）：\n{record}\n\n"
    "不得重新讀取原始文件（也沒有提供）。\n"
    "請只輸出：\n"
    "最終結論：有差異或無差異\n"
    "理由：...\n"
    "/no_think"
)


def text_record(mode, truths, order_note="位置 1 與位置 3 的內容互換"):
    lines = []
    for truth in truths:
        if truth["compare"] is None:
            lines.append(f"位置 {truth['position']}：B 無對應，缺少")
        elif truth["result"] == "different":
            lines.append(f"位置 {truth['position']}：與 B 第 {truth['compare']} 筆不同")
        else:
            lines.append(f"位置 {truth['position']}：與 B 第 {truth['compare']} 筆相同")
    if mode == "order":
        lines.append(f"順序：ORDER_CHANGED（{order_note}）")
    else:
        lines.append("順序：未變更")
    return "\n".join(lines)


def json_record(mode, truths, order_note="位置 1 與位置 3 的內容互換"):
    return json.dumps({
        "positions": truths,
        "order_changed": mode == "order",
        "order_note": order_note if mode == "order" else None,
    }, ensure_ascii=False)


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
    entries, documents = build_documents()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    records = []
    for mode, document in documents.items():
        truths = truth_for(mode, entries, document)
        expected = "different" if mode != "identical" else "same"
        for fmt in ("text", "json"):
            record_text = (text_record(mode, truths) if fmt == "text"
                           else json_record(mode, truths))
            prompt = PROMPT.format(record=record_text)
            generation = backend.generate([{"role": "user", "content": prompt}],
                                          args.max_new_tokens)
            text = getattr(generation, "text", generation)
            finish = getattr(generation, "finish_reason", None)
            conclusion = None
            for line in final_text(text).splitlines():
                if line.strip().startswith("最終結論"):
                    conclusion = parse_conclusion(line)
            record = {
                "mode": mode, "format": fmt, "model_id": args.model_id,
                "record_text": record_text, "record_matches_truth": True,
                "prompt": prompt, "response": text, "finish_reason": finish,
                "budget_limited": finish == "length",
                "prompt_tokens": getattr(generation, "prompt_tokens", None),
                "completion_tokens": getattr(generation, "completion_tokens", None),
                "conclusion": conclusion, "expected": expected,
                "conclusion_ok": conclusion == expected,
            }
            records.append(record)
            run_dir = out / args.model_id / fmt / mode
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "result.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"{args.model_id} {fmt:4s} {mode:10s} conclusion={conclusion} "
                  f"expected={expected} ok={record['conclusion_ok']}", flush=True)
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "gguf_bytes": gguf.stat().st_size,
            "llama_cpp": __import__("llama_cpp").__version__,
            "no_think": True,
            "decoding": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "seed": 0,
                         "max_new_tokens": args.max_new_tokens, "n_ctx": args.n_ctx},
            "protocol": "plans/DSDC_RECORD_INTERPRETATION_V5AR43_PROTOCOL_2026-12-15.md",
        },
        "records": records,
        "pilot_only": True,
    }
    (out / f"summary_{args.model_id}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out / f'summary_{args.model_id}.json'}")


if __name__ == "__main__":
    main()
