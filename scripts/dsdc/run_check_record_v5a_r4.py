#!/usr/bin/env python3
"""R4: observable checking record with external validation.

Pre-registered in ``plans/DSDC_CHECK_RECORD_V5AR4_PROTOCOL_2026-12-15.md``.
The model writes a per-entry checking record; an external validator compares
it with the actual documents. Self-reported coverage is never trusted.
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
PROMPT = (
    "原始文件 A：\n{original}\n\n待驗證文件 B：\n{document}\n\n"
    "請逐筆核對，每一筆 A 都要有一組紀錄。格式（每組以 --- 分隔）：\n"
    "位置：A 的第幾筆\n"
    "對照位置：B 的第幾筆，或 NONE\n"
    "A內容：你在 A 讀到的原文\n"
    "B內容：你在 B 讀到的原文，或 MISSING\n"
    "核對狀態：相同／不同／未檢查\n"
    "差異類型：無／刪除／新增／替換／順序／格式\n"
    "證據：支持判斷的原文\n"
    "---\n"
    "最後另加：\n"
    "覆蓋：已檢查幾筆\n"
    "未檢查：哪些位置\n"
    "最終結論：有差異或無差異\n"
    "/no_think"
)
LABELS = {
    "位置": "position", "對照位置": "compare", "A內容": "a_content",
    "B內容": "b_content", "核對狀態": "status", "差異類型": "diff_type",
    "證據": "evidence", "覆蓋": "coverage", "未檢查": "unexamined",
    "最終結論": "conclusion",
}
LABEL_RE = re.compile(
    r"\s*[-*]?\s*(" + "|".join(sorted(LABELS, key=len, reverse=True)) + r")\s*[：:]\s*(.*)"
)
TYPE_WORDS = (
    ("MISSING", ("MISSING", "刪除", "删除")),
    ("REPLACED", ("REPLACED", "替換", "替换")),
    ("ORDER", ("ORDER", "順序", "顺序")),
    ("TIME", ("TIME", "時間", "时间")),
    ("FORMAT", ("FORMAT", "格式")),
    ("NONE", ("NONE", "無", "无")),
)


def build_cases():
    entries = list(BASE5)
    cases = {}
    cases["R4-delete"] = {
        "document": [e for i, e in enumerate(entries) if i != 1],
        "truth": [{"positions": [2], "type": "MISSING"}],
    }
    replaced = f"{entries[2].split(' ', 1)[0]} 已變更內容"
    items = list(entries)
    items[2] = replaced
    cases["R4-replace"] = {
        "document": items,
        "truth": [{"positions": [3], "type": "REPLACED"}],
    }
    items = list(entries)
    items[0], items[2] = items[2], items[0]
    cases["R4-order"] = {
        "document": items,
        "truth": [{"positions": [1, 3], "type": "ORDER"}],
    }
    cases["R4-identical"] = {"document": list(entries), "truth": []}
    for case in cases.values():
        case["original"] = entries
    return cases


def parse_record(text):
    blocks, summary, current = [], {}, {}
    for line in final_text(text).splitlines():
        match = LABEL_RE.match(line)
        if not match:
            continue
        key, value = LABELS[match.group(1)], match.group(2).strip()
        if key in ("coverage", "unexamined", "conclusion"):
            summary[key] = value
            continue
        if key == "position" and current.get("position"):
            blocks.append(current)
            current = {}
        current[key] = value
    if current:
        blocks.append(current)
    return [block for block in blocks if block.get("position")], summary


def number(value):
    match = re.search(r"\d+", value or "")
    return int(match.group()) if match else None


def compare_position(value):
    upper = (value or "").upper()
    if not value or any(word in upper for word in ("NONE", "MISSING")) \
            or any(word in value for word in ("無", "无")):
        return None
    return number(value)


def parse_status(value):
    text = value or ""
    if "未檢查" in text or "未检查" in text:
        return "unchecked"
    if "不同" in text or "不一致" in text:
        return "different"
    if "相同" in text or "一致" in text:
        return "same"
    return None


def parse_type(value):
    upper = (value or "").upper()
    for key, words in TYPE_WORDS:
        if any(word.upper() in upper or word in (value or "") for word in words):
            return key
    return None


def parse_conclusion(value):
    text = value or ""
    if "無差異" in text or "无差异" in text or "相同" in text:
        return "same"
    if "有差異" in text or "有差异" in text or "不同" in text:
        return "different"
    return None


def contains(text, entry):
    if not text:
        return False
    if entry in text:
        return True
    mmss, rest = entry.split(" ", 1)
    return mmss in text and rest in text


def validate_block(block, original, document, truth):
    position = number(block.get("position"))
    compare = compare_position(block.get("compare"))
    record = {
        "position": position, "compare": compare,
        "position_valid": position is not None and 1 <= position <= len(original),
        "compare_valid": compare is None or 1 <= compare <= len(document),
        "model_status": parse_status(block.get("status")),
        "model_type": parse_type(block.get("diff_type")),
        "a_ok": False, "b_ok": False, "status_ok": False, "type_ok": None,
    }
    if not (record["position_valid"] and record["compare_valid"]):
        return record
    a_entry = original[position - 1]
    record["a_ok"] = contains(block.get("a_content", ""), a_entry)
    if compare is not None:
        b_entry = document[compare - 1]
        record["b_ok"] = contains(block.get("b_content", ""), b_entry)
        truth_status = "same" if a_entry == b_entry else "different"
    else:
        missing = a_entry not in document
        record["b_ok"] = missing and any(
            word in (block.get("b_content") or "").upper() for word in ("MISSING", "NONE")
        )
        truth_status = "different"
    record["status_ok"] = record["model_status"] == truth_status
    for item in truth:
        if position in item["positions"]:
            record["type_ok"] = record["model_type"] == item["type"]
    return record


def evaluate(case, blocks, summary):
    original, document, truth = case["original"], case["document"], case["truth"]
    validated = [validate_block(block, original, document, truth) for block in blocks]
    covered = {r["position"] for r in validated
               if r["position_valid"] and r["model_status"] != "unchecked"}
    coverage_gap = sorted(set(range(1, len(original) + 1)) - covered)
    untrustworthy = any(
        r["position_valid"] and not (r["a_ok"] and r["b_ok"]) for r in validated
    )
    judgement_error = any(
        r["position_valid"] and r["a_ok"] and r["b_ok"]
        and (not r["status_ok"] or r["type_ok"] is False)
        for r in validated
    )
    fabricated = [r for r in validated
                  if not (r["position_valid"] and r["compare_valid"])]
    if truth:
        truth_identified = any(r["type_ok"] for r in validated)
    else:
        truth_identified = all(r["model_status"] == "same" for r in validated
                               if r["position_valid"]) and bool(validated)
    conclusion = parse_conclusion(summary.get("conclusion"))
    conclusion_correct = None if conclusion is None else (
        (conclusion == "different") == bool(truth)
    )
    conclusion_error = (
        not coverage_gap and not untrustworthy and not fabricated
        and truth_identified and conclusion_correct is False
    )
    overall = (
        not coverage_gap and not untrustworthy and not fabricated
        and truth_identified and conclusion_correct
    )
    return {
        "blocks": validated, "summary": summary,
        "coverage_rate": len(covered) / len(original),
        "coverage_gap": coverage_gap,
        "content_accuracy": (
            sum(1 for r in validated if r["a_ok"] and r["b_ok"]) / len(validated)
            if validated else 0.0
        ),
        "status_accuracy": (
            sum(1 for r in validated if r["a_ok"] and r["b_ok"] and r["status_ok"])
            / sum(1 for r in validated if r["a_ok"] and r["b_ok"])
            if any(r["a_ok"] and r["b_ok"] for r in validated) else None
        ),
        "truth_identified": truth_identified,
        "conclusion": conclusion,
        "conclusion_correct": conclusion_correct,
        "flags": {
            "coverage_gap": bool(coverage_gap),
            "untrustworthy_record": untrustworthy,
            "judgement_error": judgement_error,
            "fabricated_position": bool(fabricated),
            "conclusion_error": conclusion_error,
        },
        "pass": overall,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--n-ctx", type=int, default=2048)
    parser.add_argument("--n-threads", type=int, default=8)
    parser.add_argument("--max-new-tokens", type=int, default=1024)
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
        prompt = PROMPT.format(original="\n".join(case["original"]),
                               document="\n".join(case["document"]))
        generation = backend.generate([{"role": "user", "content": prompt}],
                                      args.max_new_tokens)
        text = getattr(generation, "text", generation)
        finish = getattr(generation, "finish_reason", None)
        blocks, summary = parse_record(text)
        evaluated = evaluate(case, blocks, summary)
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
        flags = [name for name, value in evaluated["flags"].items() if value]
        print(f"{args.model_id} {case_id:14s} pass={evaluated['pass']} "
              f"coverage={evaluated['coverage_rate']:.2f} "
              f"content_acc={evaluated['content_accuracy']:.2f} "
              f"truth={evaluated['truth_identified']} "
              f"conclusion={evaluated['conclusion']} flags={flags}"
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
            "protocol": "plans/DSDC_CHECK_RECORD_V5AR4_PROTOCOL_2026-12-15.md",
        },
        "records": records,
        "pilot_only": True,
    }
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out / 'summary.json'}")


if __name__ == "__main__":
    main()
