#!/usr/bin/env python3
"""R4.1/R4.2: record fidelity without document reconstruction.

Pre-registered in ``plans/DSDC_RECORD_FIDELITY_V5AR41_R42_PROTOCOL_2026-12-15.md``.

- r41: A and B are given as indexed lines; the model outputs only the pairing
  and comparison result.
- r42: a verified record is given; the model outputs only the conclusion.

The two modes are stored and summarized separately.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from run_abc import LlamaCppBackend  # noqa: E402
from run_verification_v4 import final_text  # noqa: E402

BASE5 = ("00:12 開始載入", "00:47 讀取設定", "61:04 完成中段",
         "72:30 整理結果", "90:15 全部結束")

R41_PROMPT = (
    "文件 A（已編號）：\n{original}\n\n文件 B（已編號）：\n{document}\n\n"
    "請逐筆比較 A 的每一筆與 B。只輸出：\n"
    "位置：A 的第幾筆\n"
    "對照位置：B 的第幾筆，或 NONE\n"
    "結果：相同／不同／缺少\n"
    "---\n"
    "（每筆一組）\n"
    "最終結論：有差異或無差異\n"
    "/no_think"
)

R42_PROMPT = (
    "已驗證的檢查紀錄（外部驗證器已確認內容正確）：\n{record}\n\n"
    "不得重新讀取原始文件（也沒有提供）。\n"
    "請只根據紀錄輸出：\n"
    "最終結論：有差異或無差異\n"
    "理由：...\n"
    "/no_think"
)


def build_documents():
    entries = list(BASE5)
    documents = {"identical": list(entries)}
    documents["delete"] = [e for i, e in enumerate(entries) if i != 1]
    replaced = f"{entries[2].split(' ', 1)[0]} 已變更內容"
    items = list(entries)
    items[2] = replaced
    documents["replace"] = items
    items = list(entries)
    items[0], items[2] = items[2], items[0]
    documents["order"] = items
    return entries, documents


def truth_for(mode, original, document):
    truths = []
    for index, entry in enumerate(original, 1):
        if mode == "replace" and index == 3:
            truths.append({"position": index, "compare": 3, "result": "different"})
        elif entry in document:
            truths.append({"position": index,
                           "compare": document.index(entry) + 1, "result": "same"})
        else:
            truths.append({"position": index, "compare": None, "result": "missing"})
    return truths


def parse_r41(text):
    blocks, conclusion, current = [], None, {}
    for line in final_text(text).splitlines():
        match = re.match(r"\s*(位置|對照位置|結果|最終結論)\s*[：:]\s*(.*)", line)
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()
        if key == "最終結論":
            conclusion = value
            continue
        if key == "位置" and current:
            blocks.append(current)
            current = {}
        current[{"位置": "position", "對照位置": "compare", "結果": "result"}[key]] = value
    if current:
        blocks.append(current)
    return blocks, conclusion


def parse_compare(value):
    text = value or ""
    upper = text.upper()
    if any(word in upper for word in ("NONE", "MISSING")) or any(w in text for w in ("無", "无")):
        return None
    match = re.search(r"\d+", text)
    return int(match.group()) if match else None


def parse_result(value):
    text = value or ""
    if "缺少" in text or "缺" in text or "MISSING" in text.upper():
        return "missing"
    if "不同" in text or "不一致" in text or "DIFF" in text.upper():
        return "different"
    if "相同" in text or "一致" in text or "SAME" in text.upper():
        return "same"
    return None


def parse_conclusion(value):
    text = value or ""
    if "無差異" in text or "无差异" in text:
        return "same"
    if "有差異" in text or "有差异" in text:
        return "different"
    return None


def evaluate_r41(blocks, conclusion, truths, has_difference):
    by_position = {}
    for block in blocks:
        match = re.search(r"\d+", block.get("position", ""))
        if match:
            by_position[int(match.group())] = block
    rows = []
    for truth in truths:
        block = by_position.get(truth["position"], {})
        compare = parse_compare(block.get("compare"))
        result = parse_result(block.get("result"))
        rows.append({
            "position": truth["position"],
            "compare_ok": compare == truth["compare"],
            "result_ok": result == truth["result"],
            "reported_compare": compare,
            "reported_result": result,
        })
    conclusion_value = parse_conclusion(conclusion)
    conclusion_ok = conclusion_value == ("different" if has_difference else "same")
    return {
        "rows": rows,
        "compare_accuracy": sum(r["compare_ok"] for r in rows) / len(rows),
        "result_accuracy": sum(r["result_ok"] for r in rows) / len(rows),
        "conclusion": conclusion_value,
        "conclusion_ok": conclusion_ok,
        "pass": all(r["compare_ok"] and r["result_ok"] for r in rows) and conclusion_ok,
    }


def build_r42_records(entries, documents):
    records = {}
    for mode, document in documents.items():
        truths = truth_for(mode, entries, document)
        lines = []
        for truth in truths:
            if truth["compare"] is None:
                lines.append(f"位置 {truth['position']}：無對應，缺少")
            elif truth["result"] == "different":
                lines.append(f"位置 {truth['position']}：B 第 {truth['compare']} 筆，不同")
            else:
                lines.append(f"位置 {truth['position']}：B 第 {truth['compare']} 筆，相同")
        records[f"R42-{mode}"] = {
            "record": "\n".join(lines),
            "has_difference": mode != "identical",
        }
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--n-ctx", type=int, default=2048)
    parser.add_argument("--n-threads", type=int, default=8)
    parser.add_argument("--max-new-tokens", type=int, default=768)
    args = parser.parse_args()

    from llama_cpp import Llama

    gguf = Path(args.gguf).expanduser()
    if not gguf.is_file():
        raise SystemExit(f"GGUF model not found: {gguf}")
    llm = Llama(model_path=str(gguf), n_ctx=args.n_ctx, n_threads=args.n_threads,
                seed=0, verbose=False)
    backend = LlamaCppBackend(llm)
    entries, documents = build_documents()
    indexed_original = "\n".join(f"{i}: {e}" for i, e in enumerate(entries, 1))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")

    r41_records = []
    for mode, document in documents.items():
        indexed_document = "\n".join(f"{i}: {e}" for i, e in enumerate(document, 1))
        prompt = R41_PROMPT.format(original=indexed_original, document=indexed_document)
        generation = backend.generate([{"role": "user", "content": prompt}],
                                      args.max_new_tokens)
        text = getattr(generation, "text", generation)
        finish = getattr(generation, "finish_reason", None)
        blocks, conclusion = parse_r41(text)
        truths = truth_for(mode, entries, document)
        evaluated = evaluate_r41(blocks, conclusion, truths, mode != "identical")
        record = {"mode": mode, "model_id": args.model_id, "prompt": prompt,
                  "response": text, "finish_reason": finish,
                  "budget_limited": finish == "length",
                  "prompt_tokens": getattr(generation, "prompt_tokens", None),
                  "completion_tokens": getattr(generation, "completion_tokens", None),
                  "evaluation": evaluated}
        r41_records.append(record)
        run_dir = out / "r41" / args.model_id / mode
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "result.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"R41 {args.model_id} {mode:10s} pass={evaluated['pass']} "
              f"compare_acc={evaluated['compare_accuracy']:.2f} "
              f"result_acc={evaluated['result_accuracy']:.2f} "
              f"conclusion={evaluated['conclusion']}", flush=True)

    records = build_r42_records(entries, documents)
    r42_records = []
    for case_id, case in records.items():
        prompt = R42_PROMPT.format(record=case["record"])
        generation = backend.generate([{"role": "user", "content": prompt}],
                                      args.max_new_tokens)
        text = getattr(generation, "text", generation)
        finish = getattr(generation, "finish_reason", None)
        conclusion = None
        for line in final_text(text).splitlines():
            match = re.match(r"\s*最終結論\s*[：:]\s*(.*)", line)
            if match:
                conclusion = parse_conclusion(match.group(1))
        expected = "different" if case["has_difference"] else "same"
        record = {"case": case_id, "model_id": args.model_id, "prompt": prompt,
                  "response": text, "finish_reason": finish,
                  "budget_limited": finish == "length",
                  "prompt_tokens": getattr(generation, "prompt_tokens", None),
                  "completion_tokens": getattr(generation, "completion_tokens", None),
                  "conclusion": conclusion, "expected": expected,
                  "conclusion_ok": conclusion == expected}
        r42_records.append(record)
        run_dir = out / "r42" / args.model_id / case_id
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "result.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"R42 {args.model_id} {case_id:14s} conclusion={conclusion} "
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
            "protocol": "plans/DSDC_RECORD_FIDELITY_V5AR41_R42_PROTOCOL_2026-12-15.md",
        },
        "r41_records": r41_records,
        "r42_records": r42_records,
        "pilot_only": True,
    }
    safe_id = re.sub(r"[^A-Za-z0-9_.-]", "_", args.model_id)
    summary_path = out / f"summary_{safe_id}.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {summary_path}")


if __name__ == "__main__":
    main()
