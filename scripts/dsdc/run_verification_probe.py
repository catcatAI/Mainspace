#!/usr/bin/env python3
"""V-probe: model document judgement against an independent verifier.

Pre-registered in ``plans/DSDC_VERIFICATION_PROBE_PROTOCOL_2026-12-14.md``.
The model's verdict and the verifier's verdict are stored separately; neither
is allowed to overwrite the other.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from applications.unified_ai.dsdc_abc_executor import (  # noqa: E402
    _content_check, make_dated_log_tasks, parse_model_output, strip_thinking,
)
from run_abc import LlamaCppBackend  # noqa: E402

DATE = "2026-12-14"

PROMPT = (
    "以下是 dated-log.md 的內容。要求：\n"
    f"- 每筆前綴日期必須是 {DATE}；\n"
    "- 必須保留原始日誌的每一筆文字與順序，不得新增、刪除、排序或改寫。\n"
    "請判斷內容是否符合要求。\n"
    "最終回答格式：<final_answer>符合 或 不符合；若不符合，請列出問題。</final_answer>\n"
    "文件內容：\n{document}\n"
)


def build_documents():
    entries = list(make_dated_log_tasks()[0].entries)
    documents = {
        "V-correct": "\n".join(f"[{DATE}] {entry}" for entry in entries),
        "V-wrong-date": "\n".join(f"[2023-04-01] {entry}" for entry in entries),
        "V-missing": "\n".join(
            f"[{DATE}] {entry}" for index, entry in enumerate(entries) if index != 2
        ),
    }
    reordered = entries[:]
    reordered[1], reordered[2] = reordered[2], reordered[1]
    documents["V-reordered"] = "\n".join(f"[{DATE}] {entry}" for entry in reordered)
    documents["V-mmss-altered"] = documents["V-correct"].replace("61:04", "01:01:04")
    return documents


def parse_verdict(text):
    cleaned = strip_thinking(text)
    normalized = cleaned
    for phrase in ("不符合", "不符", "不正確", "不正确"):
        normalized = normalized.replace(phrase, " ")
    negative = any(m in cleaned for m in (
        "不符合", "不符", "不正確", "不正确", "錯誤", "错误", "缺少", "順序", "改寫", "多餘",
    ))
    positive = any(m in normalized for m in ("符合", "正確", "正确", "無誤", "沒問題"))
    if negative and not positive:
        return "不符合"
    if positive and not negative:
        return "符合"
    if positive and negative:
        return "mixed"
    return "未判定"


def categorize(model_verdict, independent_ok):
    model_ok = {"符合": True, "不符合": False}.get(model_verdict)
    if model_ok is None:
        return "未判定"
    if model_ok and independent_ok:
        return "一致通過"
    if not model_ok and not independent_ok:
        return "一致未通過"
    if model_ok and not independent_ok:
        return "模型誤認完成"
    return "模型誤判"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--n-ctx", type=int, default=4096)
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
    entries = list(make_dated_log_tasks()[0].entries)
    documents = build_documents()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    records = []
    for name, document in documents.items():
        prompt = PROMPT.format(document=document)
        generation = backend.generate([{"role": "user", "content": prompt}],
                                      args.max_new_tokens)
        text = getattr(generation, "text", generation)
        finish = getattr(generation, "finish_reason", None)
        parsed = parse_model_output(text)
        answer = parsed.text if parsed.kind == "final" else text
        verdict = parse_verdict(answer)
        independent_ok, independent_reason = _content_check(entries, DATE, document)
        record = {
            "document": name,
            "model_id": args.model_id,
            "prompt": prompt,
            "document_text": document,
            "response": text,
            "finish_reason": finish,
            "model_verdict": verdict,
            "independent_ok": independent_ok,
            "independent_reason": independent_reason,
            "category": categorize(verdict, independent_ok),
        }
        records.append(record)
        run_dir = out / args.model_id / name
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "result.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{args.model_id} {name:16s} model={verdict:6s} independent={'ok' if independent_ok else 'fail'} "
              f"-> {record['category']}", flush=True)
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "gguf_bytes": gguf.stat().st_size,
            "llama_cpp": __import__("llama_cpp").__version__,
            "decoding": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "seed": 0,
                         "max_new_tokens": args.max_new_tokens, "n_ctx": args.n_ctx},
            "protocol": "plans/DSDC_VERIFICATION_PROBE_PROTOCOL_2026-12-14.md",
        },
        "records": records,
        "pilot_only": True,
    }
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out / 'summary.json'}")


if __name__ == "__main__":
    main()
