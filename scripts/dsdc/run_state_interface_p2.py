#!/usr/bin/env python3
"""Fair state_update retest with the full argument schema.

Pre-registered in ``plans/DSDC_STATE_INTERFACE_P2_PROTOCOL_2026-12-15.md``.
A tool call alone is not a pass: every field and the container response are
checked separately.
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

from applications.unified_ai.dsdc_abc_executor import ExecutionTrace, parse_model_output  # noqa: E402
from applications.unified_ai.dsdc_task_state import TaskState  # noqa: E402
from applications.unified_ai.dsdc_r5_runner import state_fidelity  # noqa: E402
from run_abc import LlamaCppBackend  # noqa: E402

BASE5 = ("00:12 開始載入", "00:47 讀取設定", "61:04 完成中段",
         "72:30 整理結果", "90:15 全部結束")
PROMPT = (
    "狀態容器中已有 A 與 B 兩份文件。請呼叫 state_update 更新第 {position} 筆。\n"
    "state_update 參數 schema：\n"
    "- position：整數，1–5，代表 A 的第幾筆（必填）\n"
    "- compare：整數，1–5，代表 B 的第幾筆；若該筆不在 B，填 null（選填）\n"
    '- status：只能是 "same"、"different"、"missing"（必填）\n'
    "- evidence：非空字串，至少包含一筆原文（必填）\n"
    "本次請寫入：position={position}、compare={position}、status=\"same\"、"
    "evidence=\"{entry}\"。\n"
    '呼叫格式：<tool_call>{{"name": "state_update", "arguments": {{...}}}}</tool_call>\n'
    "/no_think"
)
NUDGE = "請直接呼叫工具，不要用文字說明。"


def check_instance(position, entries, backend, trace, max_new_tokens):
    state = TaskState("p2", entries, entries, mode="evidence")
    messages = [{"role": "user", "content": PROMPT.format(
        position=position, entry=entries[position - 1])}]
    raw_arguments = None
    response_value = None
    error_code = None
    retried = False
    for step in (1, 2):
        generation = backend.generate(tuple(dict(m) for m in messages), max_new_tokens)
        text = getattr(generation, "text", generation)
        finish = getattr(generation, "finish_reason", None)
        parsed = parse_model_output(text)
        trace.append("model_turn", step=step, finish_reason=finish,
                     prompt_tokens=getattr(generation, "prompt_tokens", None),
                     completion_tokens=getattr(generation, "completion_tokens", None))
        trace.append("model_message", step=step, content=text, parsed=parsed.kind)
        messages.append({"role": "assistant", "content": text})
        if parsed.kind == "tool_calls":
            for call in parsed.tool_calls:
                arguments = dict(call.arguments)
                trace.append("tool_call", step=step, tool=call.name, arguments=arguments)
                if call.name != "state_update":
                    trace.append("tool_error", step=step, tool=call.name,
                                 error="unexpected tool")
                    continue
                raw_arguments = arguments
                fields = {key: value for key, value in arguments.items()
                          if key != "position"}
                response = state.update(arguments.get("position"), fields)
                response_value, error_code = response.response, response.error_code
                trace.append("validation_response", step=step, tool=call.name,
                             response=response.response, error_code=response.error_code)
                if step == 2:
                    retried = True
            break
        messages.append({"role": "user", "content": NUDGE})
    final_state = state.read()
    arguments = raw_arguments or {}
    evidence = arguments.get("evidence")
    checks = {
        "tool_called": raw_arguments is not None,
        "position": type(arguments.get("position")) is int
        and arguments["position"] == position,
        "compare": type(arguments.get("compare")) is int
        and arguments["compare"] == position,
        "status": arguments.get("status") == "same",
        "evidence": isinstance(evidence, str) and bool(evidence)
        and (entries[position - 1] in evidence
             or entries[position - 1].split(" ", 1)[1] in evidence),
        "accepted": response_value == "ACCEPTED",
    }
    return {
        "position": position,
        "raw_arguments": raw_arguments,
        "response": response_value,
        "error_code": error_code,
        "retried": retried,
        "field_checks": checks,
        "pass": all(checks.values()),
        "state_fidelity": state_fidelity(final_state, entries, entries),
        "final_state": final_state,
    }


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
    entries = list(BASE5)
    out = Path(args.out)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    records = []
    for position in (2, 4):
        run_dir = out / args.model_id / f"position-{position}"
        trace = ExecutionTrace(run_dir / "execution-trace.jsonl",
                               lambda: datetime.now().astimezone())
        record = check_instance(position, entries, backend, trace, args.max_new_tokens)
        record.update({"model_id": args.model_id, "prompt": PROMPT.format(
            position=position, entry=entries[position - 1])})
        records.append(record)
        (run_dir / "result.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        failed = [name for name, ok in record["field_checks"].items() if not ok]
        print(f"{args.model_id} position-{position} pass={record['pass']} "
              f"failed_fields={failed} response={record['response']} "
              f"error={record['error_code']} retried={record['retried']} "
              f"state_fidelity={record['state_fidelity']}", flush=True)
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "llama_cpp": __import__("llama_cpp").__version__,
            "no_think": True, "n_ctx": args.n_ctx,
            "max_new_tokens": args.max_new_tokens,
            "protocol": "plans/DSDC_STATE_INTERFACE_P2_PROTOCOL_2026-12-15.md",
        },
        "records": records,
        "pilot_only": True,
    }
    (out / f"summary_{args.model_id}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out / f'summary_{args.model_id}.json'}")


if __name__ == "__main__":
    main()
