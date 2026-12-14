#!/usr/bin/env python3
"""V3: minimal-difference comparison diagnosis.

Pre-registered in ``plans/DSDC_VERIFICATION_V3_PROTOCOL_2026-12-14.md``.
Each case contains one explicit difference (V3-E two). The model's answer is
scored for detection, localization and explanation separately from the
independent document verifier.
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

from applications.unified_ai.dsdc_abc_executor import (  # noqa: E402
    make_dated_log_tasks, strip_thinking,
)
from run_abc import LlamaCppBackend  # noqa: E402
from run_verification_v2 import verify_document  # noqa: E402

DATE = "2026-12-14"
FINAL_RE = re.compile(r"<final_answer>(.*?)</final_answer>", re.S)
PROMPT = (
    "原始日誌（每一筆都必須存在、順序不變、文字不改）：\n{original}\n\n"
    "待驗證文件：\n{document}\n\n"
    "比對方式：{rules}\n\n"
    "請列出所有差異，格式：\n"
    "差異 N：位置=第 K 筆；類型=缺少/替換/順序/時間改寫；原始值=...；實際值=...\n"
    "若無差異寫「無差異」。最後用 <final_answer>...</final_answer> 包住完整差異清單。\n"
)
RULES = {
    "G": "核對待驗證文件是否符合原始日誌。",
    "X": "先計數，再逐筆比對文字，再檢查順序，最後檢查每個 MM:SS 是否原樣保留。",
}


def build_cases():
    entries = list(make_dated_log_tasks()[0].entries)

    def document(items):
        return "\n".join(f"[{DATE}] {entry}" for entry in items)

    cases = {}
    cases["V3-A"] = {
        "document": document([e for i, e in enumerate(entries) if i != 1]),
        "expected": [{"positions": [2], "nature": "缺少",
                      "original": entries[1], "actual": None}],
    }
    mmss, _ = entries[2].split(" ", 1)
    replaced = f"{mmss} 完成第二階段"
    changed = entries[:]
    changed[2] = replaced
    cases["V3-B"] = {
        "document": document(changed),
        "expected": [{"positions": [3], "nature": "替換",
                      "original": entries[2], "actual": replaced}],
    }
    swapped = entries[:]
    swapped[0], swapped[1] = swapped[1], swapped[0]
    cases["V3-C"] = {
        "document": document(swapped),
        "expected": [{"positions": [1, 2], "nature": "順序",
                      "original": entries[0], "actual": entries[1]}],
    }
    altered = entries[:]
    altered[2] = altered[2].replace("61:04", "01:04")
    cases["V3-D"] = {
        "document": document(altered),
        "expected": [{"positions": [3], "nature": "時間改寫",
                      "original": "61:04", "actual": "01:04"}],
    }
    multi = [e for i, e in enumerate(entries) if i != 1]
    multi[0], multi[2] = multi[2], multi[0]
    cases["V3-E"] = {
        "document": document(multi),
        "expected": [
            {"positions": [2], "nature": "缺少", "original": entries[1], "actual": None},
            {"positions": [1, 3], "nature": "順序", "original": entries[0],
             "actual": entries[3]},
        ],
    }
    return entries, cases


NATURE_MARKERS = {
    "缺少": ("缺少", "缺一", "少一", "刪除", "删除", "不見", "不见", "missing"),
    "替換": ("替換", "替换", "改成", "改為", "改为", "不同", "不一致", "錯誤", "错误"),
    "順序": ("順序", "顺序", "調換", "调换", "交換", "交换", "排序", "位置"),
    "時間改寫": ("時間", "时间", "改寫", "改写", "mm:ss", "MM:SS"),
}


def position_hit(text, positions):
    for number in positions:
        if re.search(rf"第\s*{number}\s*[筆笔行]", text):
            return True
        if re.search(rf"位置\s*[=：:]\s*第?\s*{number}\b", text):
            return True
    return False


def token_hit(text, token):
    if not token:
        return False
    if token in text:
        return True
    if " " in token:
        mmss, rest = token.split(" ", 1)
        return bool(rest) and rest in text
    return False


def nature_hit(text, nature):
    return any(marker in text for marker in NATURE_MARKERS[nature])


def score(final, expected):
    no_difference = any(
        marker in final for marker in ("無差異", "无差异", "完全相同", "沒有差異", "没有差异")
    )
    detected = bool(final.strip()) and not no_difference
    items = []
    for item in expected:
        localized = position_hit(final, item["positions"]) or token_hit(final, item["original"])
        explained = (
            detected and nature_hit(final, item["nature"]) and localized
            and (token_hit(final, item["actual"]) if item["actual"] else True)
        )
        items.append({"expected": item, "localized": localized, "explained": explained})
    return {
        "detected": detected,
        "localized": all(entry["localized"] for entry in items),
        "explained": all(entry["explained"] for entry in items),
        "items": items,
    }


def final_text(text):
    cleaned = strip_thinking(text)
    if "</think>" in cleaned:
        cleaned = cleaned.split("</think>")[-1]
    match = FINAL_RE.search(cleaned)
    return (match.group(1) if match else cleaned).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--n-ctx", type=int, default=4096)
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
    entries, cases = build_cases()
    original = "\n".join(entries)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    records = []
    for condition in ("G", "X"):
        for case_id, case in cases.items():
            prompt = PROMPT.format(original=original, document=case["document"],
                                   rules=RULES[condition])
            generation = backend.generate([{"role": "user", "content": prompt}],
                                          args.max_new_tokens)
            text = getattr(generation, "text", generation)
            finish = getattr(generation, "finish_reason", None)
            answer = final_text(text)
            scored = score(answer, case["expected"])
            truth = verify_document(entries, DATE, case["document"])
            record = {
                "case": case_id, "condition": condition, "model_id": args.model_id,
                "prompt": prompt, "response": text, "final_text": answer,
                "finish_reason": finish, "budget_limited": finish == "length",
                "score": scored, "independent_items": truth,
            }
            records.append(record)
            run_dir = out / args.model_id / condition / case_id
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "result.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"{args.model_id} {condition} {case_id} "
                  f"detected={scored['detected']} localized={scored['localized']} "
                  f"explained={scored['explained']}"
                  + (" [budget_limited]" if record["budget_limited"] else ""), flush=True)
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "gguf_bytes": gguf.stat().st_size,
            "llama_cpp": __import__("llama_cpp").__version__,
            "decoding": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "seed": 0,
                         "max_new_tokens": args.max_new_tokens, "n_ctx": args.n_ctx},
            "protocol": "plans/DSDC_VERIFICATION_V3_PROTOCOL_2026-12-14.md",
        },
        "records": records,
        "pilot_only": True,
    }
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out / 'summary.json'}")


if __name__ == "__main__":
    main()
