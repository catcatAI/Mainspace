#!/usr/bin/env python3
"""V5-A-R2: diversity replication of the single-difference probe.

Pre-registered in ``plans/DSDC_EVIDENCE_VALIDITY_V5AR2_PROTOCOL_2026-12-15.md``.
Output format, prompt and the five evidence requirements are unchanged from
V5-A-R; only the document shapes vary.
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
from run_evidence_v5a import PROMPT, evaluate  # noqa: E402
from run_evidence_v5a_r import rates  # noqa: E402
from run_verification_v4 import parse_blocks  # noqa: E402


def base_case(kind, original, document, truth):
    return {"kind": kind, "original": list(original),
            "document": document, "truth": truth}


def delete_case(kind, entries, index):
    document = "\n".join(e for i, e in enumerate(entries) if i != index)
    return base_case(kind, entries, document, [{
        "type": "MISSING", "positions": [index + 1],
        "expected": entries[index], "actual": None,
    }])


def swap_case(kind, entries, first, second):
    items = list(entries)
    items[first], items[second] = items[second], items[first]
    return base_case(kind, entries, "\n".join(items), [{
        "type": "ORDER", "positions": [first + 1, second + 1],
        "expected": entries[first], "actual": entries[second],
    }])


def time_case(kind, entries, index, old, new):
    items = list(entries)
    items[index] = items[index].replace(old, new)
    return base_case(kind, entries, "\n".join(items), [{
        "type": "TIME", "positions": [index + 1],
        "expected": old, "actual": new,
    }])


def build_cases():
    cases = {}
    content_logs = {
        "tech": ("00:03 編譯完成", "00:19 測試通過", "01:02 部署開始", "02:11 回滾"),
        "cook": ("00:05 預熱烤箱", "00:20 放入麵團", "00:45 取出", "01:30 冷卻"),
        "money": ("00:01 開啟帳本", "00:08 對帳", "00:13 發現差異", "00:21 修正"),
    }
    for name, entries in content_logs.items():
        cases[f"content-{name}"] = delete_case("content", entries, 1)

    position_log = ("00:10 第一項", "00:20 第二項", "00:30 第三項",
                    "00:40 第四項", "00:50 第五項")
    for index in (0, 2, 4):
        cases[f"position-{index + 1}"] = delete_case("position", position_log, index)

    order_log = ("00:11 甲", "00:22 乙", "00:33 丙", "00:44 丁", "00:55 戊")
    cases["order-adjacent"] = swap_case("order", order_log, 1, 2)
    cases["order-distant"] = swap_case("order", order_log, 0, 4)
    rotated = order_log[1:] + order_log[:1]
    cases["order-move-first-last"] = base_case(
        "order", order_log, "\n".join(rotated),
        [{"type": "ORDER", "positions": [1, 5],
          "expected": order_log[0], "actual": order_log[1]}],
    )

    two = ("00:07 甲", "00:22 乙")
    eight = tuple(f"00:{index:02d} 項目{index}" for index in range(1, 9))
    cases["length-2"] = delete_case("length", two, 0)
    cases["length-5"] = delete_case("length", position_log, 2)
    cases["length-8"] = delete_case("length", eight, 5)

    cases["time-short"] = time_case(
        "time", ("00:05 開始", "00:30 中段", "00:50 結束"), 0, "00:05", "00:06")
    cases["time-over-60"] = time_case(
        "time", ("00:12 前置", "61:04 長段", "72:30 結束"), 1, "61:04", "01:04")
    cases["time-3digit"] = time_case(
        "time", ("10:00 早", "123:45 很長", "130:00 更長"), 1, "123:45", "120:45")

    surface = ("00:12 開始", "00:47 檢查", "01:03 結束")
    cases["surface-bullets"] = base_case(
        "surface", surface,
        "\n".join(f"- {e}" for i, e in enumerate(surface) if i != 1),
        [{"type": "MISSING", "positions": [2], "expected": surface[1], "actual": None}],
    )
    cases["surface-blanklines"] = base_case(
        "surface", surface,
        "\n\n".join(e for i, e in enumerate(surface) if i != 2),
        [{"type": "MISSING", "positions": [3], "expected": surface[2], "actual": None}],
    )
    cases["surface-trailing"] = base_case(
        "surface", surface,
        "\n".join(e + "  。" for i, e in enumerate(surface) if i != 0),
        [{"type": "MISSING", "positions": [1], "expected": surface[0], "actual": None}],
    )
    return cases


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
        prompt = PROMPT.format(original="\n".join(case["original"]),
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
    by_kind = {}
    for kind in ("content", "position", "order", "length", "time", "surface"):
        rows = [record for record in records
                if record["kind"] == kind and not record["budget_limited"]]
        by_kind[kind] = rates(rows) if rows else {"instances": 0}
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "gguf_bytes": gguf.stat().st_size,
            "llama_cpp": __import__("llama_cpp").__version__,
            "no_think": True,
            "decoding": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "seed": 0,
                         "max_new_tokens": args.max_new_tokens, "n_ctx": args.n_ctx},
            "protocol": "plans/DSDC_EVIDENCE_VALIDITY_V5AR2_PROTOCOL_2026-12-15.md",
        },
        "rates_by_kind": by_kind,
        "records": records,
        "pilot_only": True,
    }
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for kind, values in by_kind.items():
        print(kind, values)
    print(f"summary: {out / 'summary.json'}")


if __name__ == "__main__":
    main()
