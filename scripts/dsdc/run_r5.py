#!/usr/bin/env python3
"""R5 state-container pilot runner.

Pre-registered in ``plans/DSDC_R5_STATE_CONTAINER_SPEC_2026-12-15.md`` and
``plans/DSDC_R5_READINESS_REVIEW_2026-12-15.md``. Experimental harness only.
"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from applications.unified_ai.dsdc_abc_executor import ExecutionTrace  # noqa: E402
from applications.unified_ai.dsdc_r5_runner import run_r5_case  # noqa: E402
from run_abc import LlamaCppBackend  # noqa: E402

BASE5 = ("00:12 開始載入", "00:47 讀取設定", "61:04 完成中段",
         "72:30 整理結果", "90:15 全部結束")


def build_cases(instances):
    entries = list(BASE5)
    cases = []
    for offset in range(instances):
        rotated = entries[offset:] + entries[:offset]
        cases.append({"case_id": f"identical-{offset + 1}",
                      "a_entries": rotated, "b_entries": list(rotated)})
    for index in range(instances):
        cases.append({"case_id": f"delete-{index + 1}", "a_entries": entries,
                      "b_entries": [e for i, e in enumerate(entries) if i != index]})
    for index in range(instances):
        mmss = entries[index].split(" ", 1)[0]
        b_entries = entries[:]
        b_entries[index] = f"{mmss} 已變更內容{index + 1}"
        cases.append({"case_id": f"replace-{index + 1}", "a_entries": entries,
                      "b_entries": b_entries})
    swaps = ((0, 1), (1, 2), (2, 3), (3, 4), (0, 4))
    for first, second in swaps[:instances]:
        b_entries = entries[:]
        b_entries[first], b_entries[second] = b_entries[second], b_entries[first]
        cases.append({"case_id": f"order-{first + 1}-{second + 1}",
                      "a_entries": entries, "b_entries": b_entries})
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--arms", default="ABC")
    parser.add_argument("--instances", type=int, default=2)
    parser.add_argument("--case", default="", help="substring filter")
    parser.add_argument("--n-ctx", type=int, default=8192)
    parser.add_argument("--n-threads", type=int, default=8)
    parser.add_argument("--max-new-tokens", type=int, default=512)
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument("--readback-after", type=int, default=3)
    args = parser.parse_args()

    from llama_cpp import Llama

    gguf = Path(args.gguf).expanduser()
    if not gguf.is_file():
        raise SystemExit(f"GGUF model not found: {gguf}")
    arms = [arm for arm in "ABC" if arm in set(args.arms.upper())]
    if not arms:
        raise SystemExit(f"invalid --arms: {args.arms!r}")
    cases = [case for case in build_cases(args.instances)
             if not args.case or args.case in case["case_id"]]
    if not cases:
        raise SystemExit("no cases selected")
    llm = Llama(model_path=str(gguf), n_ctx=args.n_ctx, n_threads=args.n_threads,
                seed=0, verbose=False)
    backend = LlamaCppBackend(llm)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    records = []
    for arm in arms:
        for case in cases:
            run_dir = out / args.model_id / arm / case["case_id"]
            trace = ExecutionTrace(
                run_dir / "execution-trace.jsonl",
                lambda: datetime.now().astimezone(),
            )
            run_result = run_r5_case(
                arm=arm, case_id=case["case_id"],
                a_entries=case["a_entries"], b_entries=case["b_entries"],
                backend=backend, trace=trace, max_steps=args.max_steps,
                max_new_tokens=args.max_new_tokens,
                readback_after=args.readback_after,
            )
            events = list(run_result.events)
            prompt = next((e.get("prompt") for e in events
                           if e["event"] == "run_start"), None)
            turns = [
                {"step": e["step"], "finish_reason": e.get("finish_reason"),
                 "prompt_tokens": e.get("prompt_tokens"),
                 "completion_tokens": e.get("completion_tokens")}
                for e in events if e["event"] == "model_turn"
            ]
            record = {
                "model_id": args.model_id, "arm": arm, "case_id": case["case_id"],
                "prompt": prompt, "final_answer": run_result.final_answer,
                "outcome": run_result.outcome,
                "readback": {
                    "required": run_result.readback["required"],
                    "categories": None if run_result.readback["comparison"] is None
                    else run_result.readback["comparison"]["categories"],
                },
                "validation_log": list(run_result.validation_log),
                "budget": run_result.budget, "turns": turns,
                "max_turn_tokens": max(
                    ((t["prompt_tokens"] or 0) + (t["completion_tokens"] or 0))
                    for t in turns
                ) if turns else 0,
                "n_ctx": args.n_ctx,
            }
            records.append(record)
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "result.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(
                f"{args.model_id} {arm} {case['case_id']:12s} "
                f"conclusion={run_result.outcome['conclusion']} "
                f"correct={run_result.outcome['conclusion_correct']} "
                f"state_ok={run_result.outcome['state_fidelity']} "
                f"binding={run_result.outcome['binding_consistent']} "
                f"maintenance={run_result.outcome['maintenance_categories']} "
                f"complete={run_result.outcome['complete_and_trustworthy']} "
                f"max_turn={record['max_turn_tokens']}/{args.n_ctx} "
                f"truncated={run_result.budget['truncated']}",
                flush=True,
            )
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "gguf_bytes": gguf.stat().st_size,
            "llama_cpp": __import__("llama_cpp").__version__,
            "no_think": True,
            "arms": arms, "instances": args.instances,
            "case_filter": args.case or None,
            "decoding": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "seed": 0,
                         "max_new_tokens": args.max_new_tokens,
                         "max_steps": args.max_steps, "n_ctx": args.n_ctx,
                         "readback_after": args.readback_after},
        },
        "records": records,
        "pilot_only": True,
    }
    (out / f"summary_{args.model_id}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out / f'summary_{args.model_id}.json'}")


if __name__ == "__main__":
    main()
