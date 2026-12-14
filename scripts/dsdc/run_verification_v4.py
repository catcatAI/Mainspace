#!/usr/bin/env python3
"""V4: minimal-difference comparison with structured output.

Pre-registered in ``plans/DSDC_VERIFICATION_V4_PROTOCOL_2026-12-14.md``.
Both models run with ``/no_think`` (the 4B thinking path was not measurable);
V4 is therefore not comparable to the V3 thinking runs.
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
from run_verification_v3 import PROMPT, RULES  # noqa: E402

DATE = "2026-12-14"
FINAL_RE = re.compile(r"<final_answer>(.*?)</final_answer>", re.S)
STRUCTURED = (
    "\n請只輸出下列結構化欄位，不要其他文字。若有多項差異，每項重複一組並以 --- 分隔：\n"
    "status: DIFFERENT 或 IDENTICAL\n"
    "type: MISSING/REPLACED/ORDER/TIME/NONE\n"
    "position: 第幾筆或 NONE\n"
    "expected: 原始值或 NONE\n"
    "actual: 實際值或 MISSING/NONE\n"
    "/no_think"
)
FIELD_RE = re.compile(
    r"[\s\"'{-]*\b(status|type|position|expected|actual)\b\s*[\"']?\s*[:：]\s*(.*?)\s*[\"']?,?\s*$",
    re.I,
)
NATURE_TO_TYPE = {"缺少": "MISSING", "替換": "REPLACED", "順序": "ORDER", "時間改寫": "TIME"}


def build_cases():
    entries = list(make_dated_log_tasks()[0].entries)

    def document(items):
        return "\n".join(f"[{DATE}] {entry}" for entry in items)

    cases = {}
    for index in (0, 1, 3):
        cases[f"A-del-{index + 1}"] = {
            "document": document([e for i, e in enumerate(entries) if i != index]),
            "expected": [{"positions": [index + 1], "nature": "缺少",
                          "original": entries[index], "actual": None}],
        }
    for index in (0, 2, 3):
        mmss = entries[index].split(" ", 1)[0]
        other_rest = entries[(index + 1) % 4].split(" ", 1)[1]
        replaced = f"{mmss} {other_rest}"
        items = entries[:]
        items[index] = replaced
        cases[f"B-rep-{index + 1}"] = {
            "document": document(items),
            "expected": [{"positions": [index + 1], "nature": "替換",
                          "original": entries[index], "actual": replaced}],
        }
    for first, second in ((0, 1), (1, 2), (0, 3)):
        items = entries[:]
        items[first], items[second] = items[second], items[first]
        cases[f"C-swap-{first + 1}-{second + 1}"] = {
            "document": document(items),
            "expected": [{"positions": [first + 1, second + 1], "nature": "順序",
                          "original": entries[first], "actual": entries[second]}],
        }
    for index, (old, new) in {0: ("00:12", "00:13"), 2: ("61:04", "01:04"),
                             3: ("72:30", "00:72:30")}.items():
        items = entries[:]
        items[index] = items[index].replace(old, new)
        cases[f"D-time-{index + 1}"] = {
            "document": document(items),
            "expected": [{"positions": [index + 1], "nature": "時間改寫",
                          "original": old, "actual": new}],
        }
    for number, (delete, first, second) in enumerate(((1, 0, 2), (3, 0, 1), (0, 1, 3)), 1):
        items = [e for i, e in enumerate(entries) if i != delete]
        first_index, second_index = items.index(entries[first]), items.index(entries[second])
        items[first_index], items[second_index] = items[second_index], items[first_index]
        cases[f"E-multi-{number}"] = {
            "document": document(items),
            "expected": [
                {"positions": [delete + 1], "nature": "缺少",
                 "original": entries[delete], "actual": None},
                {"positions": [first_index + 1, second_index + 1], "nature": "順序",
                 "original": entries[first], "actual": entries[second]},
            ],
        }
    return entries, cases


def final_text(text):
    cleaned = strip_thinking(text)
    if "</think>" in cleaned:
        cleaned = cleaned.split("</think>")[-1]
    match = FINAL_RE.search(cleaned)
    return (match.group(1) if match else cleaned).strip()


def parse_blocks(text):
    blocks, current = [], {}
    for line in final_text(text).splitlines():
        if line.strip() in {"---", "```", "```json"}:
            if current:
                blocks.append(current)
                current = {}
            continue
        match = FIELD_RE.match(line)
        if not match:
            continue
        key, value = match.group(1).lower(), match.group(2).strip().strip('"').strip("'")
        if key == "status" and current.get("status"):
            blocks.append(current)
            current = {}
        current[key] = value
    if current:
        blocks.append(current)
    return [block for block in blocks if block.get("status")]


def norm_type(value):
    upper = (value or "").upper()
    for key, aliases in {
        "MISSING": ("MISSING", "缺少", "缺"),
        "REPLACED": ("REPLACED", "替換", "替换"),
        "ORDER": ("ORDER", "順序", "顺序"),
        "TIME": ("TIME", "時間", "时间", "MMSS"),
    }.items():
        if any(alias in upper for alias in aliases):
            return key
    return "NONE" if "NONE" in upper else upper


def numbers(value):
    return [int(match) for match in re.findall(r"\d+", value or "")]


def token_hit(text, token):
    if not token or not text:
        return False
    if token in text:
        return True
    if " " in token:
        return token.split(" ", 1)[1] in text
    return False


def score(final, expected):
    blocks = parse_blocks(final)
    detected = any(
        "DIFF" in (block.get("status") or "").upper()
        or "不同" in (block.get("status") or "")
        for block in blocks
    )
    used: set[int] = set()
    explained_items, localized_items = [], []
    for item in expected:
        wanted = NATURE_TO_TYPE[item["nature"]]
        localized = False
        explained = False
        for index, block in enumerate(blocks):
            if index in used:
                continue
            position_hit = any(n in numbers(block.get("position")) for n in item["positions"])
            expected_hit = token_hit(block.get("expected", ""), item["original"])
            actual_hit = token_hit(block.get("actual", ""), item["actual"]) if item["actual"] else True
            localized = localized or position_hit or expected_hit
            if norm_type(block.get("type")) == wanted and position_hit and expected_hit and actual_hit:
                used.add(index)
                explained = True
                break
        explained_items.append(explained)
        localized_items.append(localized)
    return {
        "detected": detected,
        "localized": all(localized_items),
        "explained": detected and all(explained_items),
        "blocks": blocks,
        "blocks_total": len(blocks),
        "matched_blocks": len(used),
        "spurious_blocks": len(blocks) - len(used),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--n-ctx", type=int, default=4096)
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
    entries, cases = build_cases()
    original = "\n".join(entries)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    records = []
    for condition in ("G", "X"):
        for case_id, case in cases.items():
            prompt = PROMPT.format(original=original, document=case["document"],
                                   rules=RULES[condition]) + STRUCTURED
            generation = backend.generate([{"role": "user", "content": prompt}],
                                          args.max_new_tokens)
            text = getattr(generation, "text", generation)
            finish = getattr(generation, "finish_reason", None)
            scored = score(text, case["expected"])
            record = {
                "case": case_id, "condition": condition, "model_id": args.model_id,
                "prompt": prompt, "response": text,
                "finish_reason": finish, "budget_limited": finish == "length",
                "prompt_tokens": getattr(generation, "prompt_tokens", None),
                "completion_tokens": getattr(generation, "completion_tokens", None),
                "score": scored, "expected": case["expected"],
            }
            records.append(record)
            run_dir = out / args.model_id / condition / case_id
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "result.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"{args.model_id} {condition} {case_id:14s} "
                  f"detected={scored['detected']} localized={scored['localized']} "
                  f"explained={scored['explained']} tokens={record['completion_tokens']}"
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
            "protocol": "plans/DSDC_VERIFICATION_V4_PROTOCOL_2026-12-14.md",
        },
        "records": records,
        "pilot_only": True,
    }
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out / 'summary.json'}")


if __name__ == "__main__":
    main()
