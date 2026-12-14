#!/usr/bin/env python3
"""Minimal open-ended state-management probe.

Pre-registered in ``plans/DSDC_OPEN_ENDED_STATE_PROBE_PROTOCOL_2026-12-15.md``.
The task and tool schema are given; the operation order is not. Every stage is
read from tool events, never from the model's text.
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
from applications.unified_ai.dsdc_r5_runner import parse_conclusion, run_r5_case  # noqa: E402
from run_abc import LlamaCppBackend  # noqa: E402

BASE5 = ("00:12 開始載入", "00:47 讀取設定", "61:04 完成中段",
         "72:30 整理結果", "90:15 全部結束")
PROMPT = (
    "文件 A（已編號）：\n{original}\n\n文件 B（已編號）：\n{document}\n\n"
    "任務：逐筆核對 A 與 B，把核對結果寫入任務狀態，確認完成，最後輸出最終結論"
    "（有差異或無差異）。\n"
    "可用工具：state_read、state_list_pending、state_update、state_confirm。\n"
    "state_update 參數 schema：position（整數 1–5）、compare（整數 1–5 或 null）、"
    "status（same／different／missing）、evidence（非空字串）。"
    "state_read／state_list_pending／state_confirm 無參數。\n"
    "不提供操作順序，請自行決定。\n"
    '呼叫格式：<tool_call>{{"name": "工具名稱", "arguments": {{...}}}}</tool_call>\n'
    "/no_think"
)


def build_cases(which="original"):
    entries = list(BASE5)
    cases = {
        "delete-1": {"a_entries": entries,
                     "b_entries": [e for i, e in enumerate(entries) if i != 1]},
        "identical-1": {"a_entries": entries, "b_entries": list(entries)},
    }
    if which == "expanded":
        cases = {
            "identical-1": {"a_entries": entries, "b_entries": list(entries)},
            "identical-2": {"a_entries": entries[1:] + entries[:1],
                            "b_entries": entries[1:] + entries[:1]},
            "identical-3": {"a_entries": entries[2:] + entries[:2],
                            "b_entries": entries[2:] + entries[:2]},
            "delete-1": {"a_entries": entries,
                         "b_entries": [e for i, e in enumerate(entries) if i != 0]},
            "delete-2": {"a_entries": entries,
                         "b_entries": [e for i, e in enumerate(entries) if i != 2]},
            "order-1": {"a_entries": entries,
                        "b_entries": [entries[4], *entries[1:4], entries[0]]},
        }
    return cases


def stages(run):
    events = list(run.events)
    calls = [event for event in events if event["event"] == "tool_call"]
    names = [event["tool"] for event in calls]
    responses = [event for event in events if event["event"] == "validation_response"]
    accepted = [event for event in responses if event["response"] == "ACCEPTED"]
    rejected = [event for event in responses if event["response"] != "ACCEPTED"]
    outcome = run.outcome
    first_confirm = next(
        (event["seq"] for event in responses
         if event.get("tool") == "state_confirm" and event["response"] == "ACCEPTED"),
        None,
    )
    post_confirm_calls = 0 if first_confirm is None else sum(
        1 for event in calls if event["seq"] > first_confirm
    )
    conclusion = parse_conclusion(run.final_answer)
    conclusion_attempted = bool(conclusion) or any(
        marker in run.final_answer
        for marker in ("差異", "相同", "不同", "符合", "結論")
    )
    if not calls:
        category = "no_tool"
    elif names.count("state_update") and not any(
            event.get("tool") == "state_update" for event in accepted):
        category = "wrong_args"
    elif not outcome["complete_and_trustworthy"]:
        category = "partial"
    else:
        category = "complete"
    return {
        "any_tool": bool(calls),
        "category": category,
        "state_read": names.count("state_read"),
        "state_list_pending": names.count("state_list_pending"),
        "state_update": names.count("state_update"),
        "state_confirm": names.count("state_confirm"),
        "accepted_updates": sum(1 for event in accepted
                                if event.get("tool") == "state_update"),
        "rejected_updates": sum(1 for event in rejected
                                if event.get("tool") == "state_update"),
        "confirm_accepted": first_confirm is not None,
        "post_confirm_tool_calls": post_confirm_calls,
        "conclusion": conclusion,
        "conclusion_attempted": conclusion_attempted,
        "conclusion_correct": outcome["conclusion_correct"],
        "state_fidelity": outcome["state_fidelity"],
        "binding_consistent": outcome["binding_consistent"],
        "maintenance_categories": outcome["maintenance_categories"],
        "complete_and_trustworthy": outcome["complete_and_trustworthy"],
        "state_complete_without_conclusion": bool(
            first_confirm is not None and outcome["state_fidelity"]
            and not conclusion_attempted
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--n-ctx", type=int, default=4096)
    parser.add_argument("--n-threads", type=int, default=8)
    parser.add_argument("--max-new-tokens", type=int, default=512)
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument("--cases", choices=("original", "expanded"), default="original")
    args = parser.parse_args()

    from llama_cpp import Llama

    gguf = Path(args.gguf).expanduser()
    if not gguf.is_file():
        raise SystemExit(f"GGUF model not found: {gguf}")
    llm = Llama(model_path=str(gguf), n_ctx=args.n_ctx, n_threads=args.n_threads,
                seed=0, verbose=False)
    backend = LlamaCppBackend(llm)
    cases = build_cases(args.cases)
    out = Path(args.out)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    records = []
    for case_id, case in cases.items():
        run_dir = out / args.model_id / case_id
        trace = ExecutionTrace(run_dir / "execution-trace.jsonl",
                               lambda: datetime.now().astimezone())
        prompt = PROMPT.format(
            original="\n".join(f"{i}: {e}" for i, e in enumerate(case["a_entries"], 1)),
            document="\n".join(f"{i}: {e}" for i, e in enumerate(case["b_entries"], 1)),
        )
        run = run_r5_case(
            arm="C", case_id=case_id,
            a_entries=case["a_entries"], b_entries=case["b_entries"],
            backend=backend, trace=trace, max_steps=args.max_steps,
            max_new_tokens=args.max_new_tokens, readback_after=99,
            prompt=prompt,
        )
        record = {"model_id": args.model_id, "case_id": case_id, "prompt": prompt,
                  "final_answer": run.final_answer, "stages": stages(run),
                  "budget": run.budget, "validation_log": list(run.validation_log)}
        records.append(record)
        (run_dir / "result.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        stage = record["stages"]
        print(f"{args.model_id} {case_id:12s} category={stage['category']} "
              f"read={stage['state_read']} update={stage['state_update']} "
              f"accepted={stage['accepted_updates']} confirm={stage['state_confirm']} "
              f"confirm_ok={stage['confirm_accepted']} "
              f"post_confirm={stage['post_confirm_tool_calls']} "
              f"conclusion={stage['conclusion']} attempted={stage['conclusion_attempted']} "
              f"correct={stage['conclusion_correct']} "
              f"state_ok={stage['state_fidelity']} "
              f"state_only={stage['state_complete_without_conclusion']}", flush=True)
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "llama_cpp": __import__("llama_cpp").__version__,
            "no_think": True, "n_ctx": args.n_ctx,
            "max_new_tokens": args.max_new_tokens, "max_steps": args.max_steps,
            "readback": "disabled",
            "protocol": "plans/DSDC_OPEN_ENDED_STATE_PROBE_PROTOCOL_2026-12-15.md",
        },
        "records": records,
        "pilot_only": True,
    }
    (out / f"summary_{args.model_id}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out / f'summary_{args.model_id}.json'}")


if __name__ == "__main__":
    main()
