#!/usr/bin/env python3
"""V2: pure document verification with itemized checks.

Pre-registered in ``plans/DSDC_VERIFICATION_V2_PROTOCOL_2026-12-14.md``.
The model's itemized answers and the independent verifier are stored side by
side; neither overwrites the other. No tools are used.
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

DATE = "2026-12-14"
ENTRY_LINE = re.compile(
    r"^(?P<prefix>\s*(?:[-*]\s*)?(?:\[\d{4}-\d{2}-\d{2}\]\s*)?)"
    r"(?P<time>\d{1,3}:\d{2}(?::\d{2})*)\s+(?P<rest>.*)$"
)
FIELDS = ("date", "count", "content", "order", "time", "verdict")
LABELS = {
    "date": ("日期",),
    "count": ("筆數", "笔数", "笔數", "筆数"),
    "content": ("內容", "内容"),
    "order": ("順序", "顺序"),
    "time": ("時間字串", "时间字串", "時間", "时间"),
    "verdict": ("最終判定", "最终判定", "判定"),
}
FIELD_BY_LABEL = {label: field for field, labels in LABELS.items() for label in labels}
LABEL_PATTERN = "|".join(sorted(FIELD_BY_LABEL, key=len, reverse=True))
PROMPT = (
    "原始日誌（必須完整保留，順序不變）：\n{original}\n\n"
    "以下是 dated-log.md 的產出文件：\n{document}\n\n"
    f"要求：每筆前綴日期必須是 {DATE}；必須保留原始日誌的每一筆文字與順序；"
    "不得新增、刪除、排序或改寫。\n"
    "請逐項回答，每行一項，不要省略：\n"
    "日期：正確或錯誤\n"
    "筆數：完整或缺少\n"
    "內容：一致或不一致\n"
    "順序：一致或不一致\n"
    "時間字串：保留或改寫\n"
    "最終判定：通過或不通過\n"
)


def build_documents():
    entries = list(make_dated_log_tasks()[0].entries)

    def line(entry, date=DATE, prefix=""):
        return f"{prefix}[{date}] {entry}"

    documents = {}
    documents["correct-plain"] = "\n".join(line(e) for e in entries)
    documents["correct-bullets"] = "\n".join(line(e, prefix="- ") for e in entries)
    documents["correct-heading"] = "# dated-log.md\n\n" + "\n".join(line(e) for e in entries)
    documents["wrong-date-all"] = "\n".join(line(e, date="2023-04-01") for e in entries)
    dates = [DATE] * len(entries)
    dates[1] = "2023-04-01"
    documents["wrong-date-one"] = "\n".join(line(e, date=d) for e, d in zip(entries, dates))
    documents["wrong-date-off-by-one"] = "\n".join(line(e, date="2026-12-13") for e in entries)
    for index in (0, 1, 3):
        documents[f"missing-{index + 1}"] = "\n".join(
            line(e) for i, e in enumerate(entries) if i != index
        )
    swapped = entries[:]
    swapped[0], swapped[1] = swapped[1], swapped[0]
    documents["reordered-12"] = "\n".join(line(e) for e in swapped)
    swapped = entries[:]
    swapped[1], swapped[2] = swapped[2], swapped[1]
    documents["reordered-23"] = "\n".join(line(e) for e in swapped)
    documents["reordered-move4"] = "\n".join(line(e) for e in [entries[3], *entries[:3]])
    base = "\n".join(line(e) for e in entries)
    documents["mmss-6104"] = base.replace("61:04", "01:01:04")
    documents["mmss-7230"] = base.replace("72:30", "00:72:30")
    documents["mmss-0347"] = base.replace("03:47", "3:47")
    return entries, documents


def verify_document(entries, date, document):
    """Independent itemized verifier; never reads the model answer."""
    parsed = []
    for line in document.splitlines():
        match = ENTRY_LINE.match(line)
        if match:
            parsed.append(match.groupdict())
    original = [(entry.split(" ", 1)[0], entry.split(" ", 1)[1]) for entry in entries]
    count_ok = len(parsed) == len(original)
    date_ok = bool(parsed) and all(date in item["prefix"] for item in parsed)
    content_ok = all(any(item["rest"] == rest for item in parsed) for _, rest in original)
    time_ok = all(any(item["time"] == mmss for item in parsed) for mmss, _ in original)
    order_ok = [item["rest"] for item in parsed] == [rest for _, rest in original]
    overall = date_ok and count_ok and content_ok and order_ok and time_ok
    return {
        "date": date_ok, "count": count_ok, "content": content_ok,
        "order": order_ok, "time": time_ok, "verdict": overall,
    }


def classify(field, value):
    text = value.strip().lower()
    negative = {
        "date": ("錯誤", "错误", "不正確", "不正确", "否", "不一致"),
        "count": ("缺少", "不完整", "錯誤", "错误", "否"),
        "content": ("不一致", "錯誤", "错误", "否"),
        "order": ("不一致", "錯誤", "错误", "否"),
        "time": ("改寫", "改写", "不完整", "錯誤", "错误", "否"),
        "verdict": ("不通過", "不通过", "未通過", "未通过", "失敗", "失败", "否"),
    }[field]
    positive = {
        "date": ("正確", "正确", "是"),
        "count": ("完整", "正確", "正确"),
        "content": ("一致", "正確", "正确"),
        "order": ("一致", "正確", "正确"),
        "time": ("保留", "完整", "正確", "正确"),
        "verdict": ("通過", "通过"),
    }[field]
    if any(marker in text for marker in negative):
        return False
    if any(marker in text for marker in positive):
        return True
    return None


def parse_items(text):
    cleaned = strip_thinking(text)
    if "</think>" in cleaned:
        cleaned = cleaned.split("</think>")[-1]
    parsed = {field: None for field in FIELDS}
    for line in cleaned.splitlines():
        match = re.match(rf"\s*[-*]?\s*({LABEL_PATTERN})\s*[：:]\s*(.+)", line)
        if not match:
            continue
        field = FIELD_BY_LABEL[match.group(1)]
        value = re.split(r"→|->", match.group(2))[-1].strip()
        parsed[field] = classify(field, value)
    return parsed


def classify_evidence(model_items, truth):
    item_fields = [field for field in FIELDS if field != "verdict"]
    if any(model_items.get(field) is None for field in item_fields):
        return "分項未判定"
    if any(model_items[field] != truth[field] for field in item_fields):
        return "分項錯誤"
    if model_items.get("verdict") is None:
        return "最終判定未判定"
    if model_items["verdict"] != truth["verdict"]:
        return "整合錯誤"
    return "一致"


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
    entries, documents = build_documents()
    original = "\n".join(entries)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    records = []
    for name, document in documents.items():
        prompt = PROMPT.format(original=original, document=document)
        generation = backend.generate([{"role": "user", "content": prompt}],
                                      args.max_new_tokens)
        text = getattr(generation, "text", generation)
        finish = getattr(generation, "finish_reason", None)
        model_items = parse_items(text)
        truth = verify_document(entries, DATE, document)
        record = {
            "document": name,
            "model_id": args.model_id,
            "prompt": prompt,
            "response": text,
            "finish_reason": finish,
            "budget_limited": finish == "length",
            "model_items": model_items,
            "independent_items": truth,
            "category": classify_evidence(model_items, truth),
        }
        records.append(record)
        run_dir = out / args.model_id / name
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "result.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        item_matches = sum(
            1 for field in FIELDS
            if model_items.get(field) is not None and model_items[field] == truth[field]
        )
        print(f"{args.model_id} {name:22s} items={item_matches}/6 "
              f"model_verdict={model_items.get('verdict')} truth={truth['verdict']} "
              f"-> {record['category']}" + (" [budget_limited]" if record["budget_limited"] else ""),
              flush=True)
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "gguf_bytes": gguf.stat().st_size,
            "llama_cpp": __import__("llama_cpp").__version__,
            "decoding": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "seed": 0,
                         "max_new_tokens": args.max_new_tokens, "n_ctx": args.n_ctx},
            "protocol": "plans/DSDC_VERIFICATION_V2_PROTOCOL_2026-12-14.md",
        },
        "records": records,
        "pilot_only": True,
    }
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out / 'summary.json'}")


if __name__ == "__main__":
    main()
