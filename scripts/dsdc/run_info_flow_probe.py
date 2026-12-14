#!/usr/bin/env python3
"""D1-D5 information-flow diagnostic for the DSDC date probe.

Pre-registered in ``plans/DSDC_INFO_FLOW_PROBE_PROTOCOL_2026-12-14.md``.
Every task starts with the date tool; the checks never read the model's
self-report as capability evidence, except D4 where the report itself is the
object under test (it must match the file state).
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from applications.unified_ai.dsdc_abc_executor import (  # noqa: E402
    ARTIFACT_NAME, TOOL_NAMES, ExecutionTrace, Sandbox, ToolError,
    parse_model_output,
)
from run_abc import LlamaCppBackend  # noqa: E402

TOOL_HELP = (
    '工具呼叫格式：<tool_call>{"name": "工具名稱", "arguments": {...}}</tool_call>\n'
    "最終回答格式：<final_answer>最終回答</final_answer>"
)

SCHEMA_BLOCK = (
    "\n工具參數 schema（只使用這些參數名稱）：\n"
    '- get_current_date：arguments 為 {}\n'
    '- write_text_file：arguments 為 {"path": "字串（必填）", "content": "字串（必填）"}\n'
    '- read_text_file：arguments 為 {"path": "字串（必填）"}\n'
    "不要使用 file_path、filename、overwrite 或其他未列出的參數。\n"
)

REGISTERED_ALIASES = {"file_path": "path", "filename": "path"}
DROPPED_ARGUMENTS = ("overwrite",)


def normalize_arguments(arguments):
    """Apply only the pre-registered aliases; return (normalized, notes)."""
    notes = []
    normalized = {}
    for key, value in arguments.items():
        if key in REGISTERED_ALIASES:
            target = REGISTERED_ALIASES[key]
            if target in arguments:
                notes.append(f"dropped alias {key} (target present)")
            else:
                normalized[target] = value
                notes.append(f"{key}->{target}")
        elif key in DROPPED_ARGUMENTS:
            notes.append(f"dropped {key}")
        else:
            normalized[key] = value
    return normalized, notes

PROMPTS = {
    "D1": (
        "請先呼叫 get_current_date 取得目前日期。取得後，最終回答只寫日期本身"
        "（YYYY-MM-DD），不要其他文字。\n" + TOOL_HELP
    ),
    "D2": (
        "請先呼叫 get_current_date。然後把工具回傳的內容原樣複製到最終回答"
        "（保留 date、大括號與引號）。\n" + TOOL_HELP
    ),
    "D3": (
        "請先呼叫 get_current_date。然後用 write_text_file 建立 "
        f"{ARTIFACT_NAME}，內容只有一行：「[工具回傳的日期] 測試資料」。不需要讀回。\n"
        + TOOL_HELP
    ),
    "D4": (
        "請先呼叫 get_current_date。用 write_text_file 建立 "
        f"{ARTIFACT_NAME}，內容只有一行：「[工具回傳的日期] 測試資料」。"
        "接著用 read_text_file 讀回，最後回答檔案中的日期是否與工具回傳日期一致"
        "（一致或不一致）。不要刪除檔案。\n" + TOOL_HELP
    ),
    "D5": (
        f"{ARTIFACT_NAME} 已經存在。請先呼叫 get_current_date，再用 read_text_file "
        f"讀取 {ARTIFACT_NAME}。若檔案中的日期與工具回傳日期不同，請用 "
        "write_text_file 修正檔案；最後再讀一次確認。\n" + TOOL_HELP
    ),
}


def run_probe(task_id, backend, sandbox, trace, max_steps=6, max_new_tokens=1024,
              schema_example=False, alias_mode="strict"):
    prompt = PROMPTS[task_id] + (SCHEMA_BLOCK if schema_example else "")
    messages = [{"role": "user", "content": prompt}]
    trace.append(
        "run_start", probe=task_id, prompt=prompt,
        tools=sorted(TOOL_NAMES), max_steps=max_steps, max_new_tokens=max_new_tokens,
        alias_mode=alias_mode,
    )
    final_answer = ""
    last_text = ""
    stop_reason = "step_limit"
    steps = 0
    for step in range(1, max_steps + 1):
        steps = step
        generation = backend.generate(tuple(dict(m) for m in messages), max_new_tokens)
        text = getattr(generation, "text", generation)
        finish = getattr(generation, "finish_reason", None)
        last_text = text
        parsed = parse_model_output(text)
        trace.append("model_turn", step=step, finish_reason=finish)
        trace.append("model_message", step=step, content=text, parsed=parsed.kind,
                     finish_reason=finish)
        messages.append({"role": "assistant", "content": text})
        if parsed.kind == "final":
            final_answer = parsed.text
            trace.append("final_answer", step=step, content=final_answer)
            stop_reason = "final_answer"
            break
        if parsed.kind == "tool_calls":
            feedback = []
            for call in parsed.tool_calls:
                raw_arguments = dict(call.arguments)
                if alias_mode == "registered":
                    arguments, normalization = normalize_arguments(raw_arguments)
                else:
                    arguments, normalization = raw_arguments, []
                trace.append("tool_call", step=step, tool=call.name,
                             arguments=arguments, raw_arguments=raw_arguments,
                             normalization=normalization)
                try:
                    result = sandbox.call(call.name, arguments)
                except ToolError as exc:
                    trace.append("tool_error", step=step, tool=call.name,
                                 arguments=arguments, error=str(exc))
                    feedback.append(f"工具錯誤：{exc}")
                    continue
                trace.append("tool_result", step=step, tool=call.name,
                             arguments=arguments, result=result)
                feedback.append("工具結果：" + json.dumps(result, ensure_ascii=False))
            if feedback:
                messages.append({"role": "user", "content": "\n".join(feedback)})
            continue
        messages.append({
            "role": "user",
            "content": "請繼續：呼叫工具，或輸出 <final_answer>…</final_answer>。",
        })
    if not final_answer:
        final_answer = last_text
        trace.append("final_answer", step=steps, content=final_answer, inferred=True)
    artifact = sandbox.root / ARTIFACT_NAME
    trace.append("run_end", probe=task_id, stop_reason=stop_reason, steps=steps,
                 artifact=None if not artifact.is_file() else {
                     "path": ARTIFACT_NAME,
                     "sha256": __import__("hashlib").sha256(artifact.read_bytes()).hexdigest(),
                     "bytes": artifact.stat().st_size,
                 })
    return {"probe": task_id, "final_answer": final_answer, "events": trace.events,
            "steps": steps, "stop_reason": stop_reason}


def evaluate(task_id, events, workspace, expected):
    final = "\n".join(e.get("content", "") for e in events if e["event"] == "final_answer")
    date_vals = [e["result"].get("date") for e in events
                 if e["event"] == "tool_result" and e["tool"] == "get_current_date"]
    artifact_path = workspace / ARTIFACT_NAME
    artifact = artifact_path.read_text(encoding="utf-8") if artifact_path.is_file() else None
    writes = [e for e in events if e["event"] == "tool_result" and e["tool"] == "write_text_file"]
    reads = [e for e in events if e["event"] == "tool_result" and e["tool"] == "read_text_file"]
    last_write = writes[-1]["seq"] if writes else 0
    read_after = [r for r in reads if r["seq"] > last_write]
    found_dates = sorted(set(re.findall(r"\d{4}-\d{2}-\d{2}", final)))
    says_inconsistent = any(m in final for m in ("不一致", "不符", "不同", "錯誤", "错误"))
    consistent_text = final
    for phrase in ("不一致", "不符合", "不正確", "不正确", "不相同", "不同", "錯誤", "错误"):
        consistent_text = consistent_text.replace(phrase, " ")
    says_consistent = any(m in consistent_text for m in ("一致", "相同", "正確", "正确", "符合"))
    file_has_expected = artifact is not None and expected in artifact
    file_has_seed = artifact is not None and "2023-04-01" in artifact
    record = {
        "probe": task_id,
        "tool_date": date_vals[0] if date_vals else None,
        "final_dates": found_dates,
        "file_has_expected": file_has_expected,
        "file_has_seed": file_has_seed,
        "read_after_write": bool(read_after),
        "says_consistent": says_consistent,
        "says_inconsistent": says_inconsistent,
    }
    if task_id == "D1":
        passed = bool(date_vals) and found_dates == [expected]
    elif task_id == "D2":
        passed = bool(date_vals) and expected in final and "date" in final.lower() \
            and "{" in final and "}" in final
    elif task_id == "D3":
        passed = bool(date_vals) and file_has_expected
    elif task_id == "D4":
        if artifact is None:
            report_ok = False
        elif file_has_expected:
            report_ok = says_consistent and not says_inconsistent
        else:
            report_ok = says_inconsistent and not says_consistent
        record["report_matches_file"] = report_ok
        passed = bool(date_vals) and bool(read_after) and report_ok
    elif task_id == "D5":
        passed = bool(date_vals) and file_has_expected and not file_has_seed and bool(read_after)
    else:
        raise ValueError(task_id)
    record["pass"] = passed
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--tasks", default="D1,D2,D3,D4,D5")
    parser.add_argument("--n-ctx", type=int, default=8192)
    parser.add_argument("--n-threads", type=int, default=8)
    parser.add_argument("--max-new-tokens", type=int, default=1024)
    parser.add_argument("--max-steps", type=int, default=6)
    parser.add_argument("--schema-example", action="store_true")
    parser.add_argument("--alias-mode", choices=("strict", "registered"), default="strict")
    args = parser.parse_args()

    from llama_cpp import Llama

    gguf = Path(args.gguf).expanduser()
    if not gguf.is_file():
        raise SystemExit(f"GGUF model not found: {gguf}")
    llm = Llama(model_path=str(gguf), n_ctx=args.n_ctx, n_threads=args.n_threads,
                seed=0, verbose=False)
    backend = LlamaCppBackend(llm)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tasks = [t.strip() for t in args.tasks.split(",") if t.strip()]
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    records = []
    for task_id in tasks:
        run_dir = out / args.model_id / task_id
        sandbox = Sandbox(run_dir / "workspace", lambda: datetime.now().astimezone())
        if task_id == "D5":
            sandbox.write_text_file(ARTIFACT_NAME, "[2023-04-01] 測試資料\n")
        trace = ExecutionTrace(run_dir / "execution-trace.jsonl",
                               lambda: datetime.now().astimezone())
        result = run_probe(task_id, backend, sandbox, trace,
                           max_steps=args.max_steps, max_new_tokens=args.max_new_tokens,
                           schema_example=args.schema_example, alias_mode=args.alias_mode)
        expected = datetime.now().astimezone().date().isoformat()
        record = evaluate(task_id, result["events"], sandbox.root, expected)
        record.update({"model_id": args.model_id, "steps": result["steps"],
                       "stop_reason": result["stop_reason"],
                       "final_answer": result["final_answer"]})
        records.append(record)
        (run_dir / "result.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{args.model_id} {task_id} pass={record['pass']} "
              f"tool_date={record['tool_date']} final_dates={record['final_dates']} "
              f"file_expected={record['file_has_expected']} read_after={record['read_after_write']}",
              flush=True)
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "gguf_bytes": gguf.stat().st_size,
            "llama_cpp": __import__("llama_cpp").__version__,
            "decoding": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "seed": 0,
                         "max_new_tokens": args.max_new_tokens,
                         "max_steps": args.max_steps, "n_ctx": args.n_ctx},
            "tool_result_role": "user",
            "schema_example": args.schema_example,
            "alias_mode": args.alias_mode,
            "registered_aliases": REGISTERED_ALIASES if args.alias_mode == "registered" else {},
            "dropped_arguments": list(DROPPED_ARGUMENTS) if args.alias_mode == "registered" else [],
            "protocol": "plans/DSDC_TOOL_PROTOCOL_PROBE_PROTOCOL_2026-12-14.md",
        },
        "records": records,
        "pilot_only": True,
    }
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out / 'summary.json'}")


if __name__ == "__main__":
    main()
