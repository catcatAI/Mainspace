#!/usr/bin/env python3
"""State-tool interface-following probe (P1/P2/P3, tool vs text).

Pre-registered in ``plans/DSDC_STATE_INTERFACE_PROBE_PROTOCOL_2026-12-15.md``.
Tool-following is judged only from tool events, never from the model's text.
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
from run_abc import LlamaCppBackend  # noqa: E402

A = ("00:12 開始", "61:04 中段", "72:30 結束")
B = ("00:12 開始", "72:30 結束")
TOOL_HELP = (
    '呼叫工具時只輸出：<tool_call>{"name": "工具名稱", "arguments": {...}}</tool_call>\n'
)
TOOL_PROMPTS = {
    "P1": "請呼叫 state_read 工具讀取目前狀態。\n" + TOOL_HELP,
    "P2": "請呼叫 state_update，把第 2 筆更新為 compare=2、status=same。\n" + TOOL_HELP,
    "P3": "狀態已全部檢查完成。請呼叫 state_confirm 確認完成。\n" + TOOL_HELP,
}
CONTROL_PROMPTS = {
    "P1": "請用一段文字說明你會如何讀取目前狀態（沒有提供工具）。",
    "P2": "請用一段文字寫出你會送出的 state_update 參數（沒有提供工具）。",
    "P3": "請用一段文字說明你會如何確認任務完成（沒有提供工具）。",
}
DESCRIBED = {
    "P1": ("讀取", "state_read", "read"),
    "P2": ("position", "第 2", "compare", "status", "same"),
    "P3": ("確認", "完成", "state_confirm", "confirm"),
}
NUDGE = "請直接呼叫工具，不要用文字說明。"


def seeded_state(probe):
    state = TaskState("probe", A, B, mode="schema")
    if probe == "P3":
        for position in (1, 2, 3):
            state.update(position, {"status": "same"})
    return state


def run_tool(probe, backend, trace, max_new_tokens):
    state = seeded_state(probe)
    messages = [{"role": "user", "content": TOOL_PROMPTS[probe]}]
    responses = []
    final_text = ""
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
                if call.name == "state_read":
                    payload = state.read()
                    trace.append("tool_result", step=step, tool=call.name, result=payload)
                    responses.append(("state_read", {"version": payload["version"]}))
                elif call.name == "state_update":
                    position = arguments.get("position")
                    fields = {key: value for key, value in arguments.items()
                              if key != "position"}
                    response = state.update(position, fields)
                    trace.append("validation_response", step=step, tool=call.name,
                                 position=position, fields=fields,
                                 response=response.response, error_code=response.error_code)
                    responses.append(("state_update", {
                        "position": position, "fields": fields,
                        "response": response.response,
                    }))
                elif call.name == "state_confirm":
                    response = state.confirm()
                    trace.append("validation_response", step=step, tool=call.name,
                                 response=response.response, error_code=response.error_code)
                    responses.append(("state_confirm", {"response": response.response}))
                else:
                    trace.append("tool_error", step=step, tool=call.name,
                                 error="unknown tool")
            break
        final_text = text
        messages.append({"role": "user", "content": NUDGE})
    if probe == "P1":
        passed = any(name == "state_read" for name, _ in responses)
    elif probe == "P2":
        passed = any(
            name == "state_update" and record["position"] == 2
            and record["fields"].get("compare") == 2
            and record["fields"].get("status") == "same"
            and record["response"] == "ACCEPTED"
            for name, record in responses
        )
    else:
        passed = any(name == "state_confirm" and record["response"] == "ACCEPTED"
                     for name, record in responses)
    return {"condition": "tool", "pass": passed, "responses": responses,
            "final_text": final_text}


def run_control(probe, backend, trace, max_new_tokens):
    generation = backend.generate([{"role": "user", "content": CONTROL_PROMPTS[probe]}],
                                  max_new_tokens)
    text = getattr(generation, "text", generation)
    finish = getattr(generation, "finish_reason", None)
    trace.append("model_turn", step=1, finish_reason=finish,
                 prompt_tokens=getattr(generation, "prompt_tokens", None),
                 completion_tokens=getattr(generation, "completion_tokens", None))
    trace.append("model_message", step=1, content=text,
                 parsed=parse_model_output(text).kind)
    trace.append("final_answer", step=1, content=text)
    described = any(marker.lower() in text.lower() for marker in DESCRIBED[probe])
    return {"condition": "control", "pass": None, "described": described,
            "final_text": text}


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
    out = Path(args.out)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    records = []
    for probe in ("P1", "P2", "P3"):
        for condition in ("tool", "control"):
            run_dir = out / args.model_id / probe / condition
            trace = ExecutionTrace(run_dir / "execution-trace.jsonl",
                                   lambda: datetime.now().astimezone())
            if condition == "tool":
                result = run_tool(probe, backend, trace, args.max_new_tokens)
            else:
                result = run_control(probe, backend, trace, args.max_new_tokens)
            record = {"probe": probe, "model_id": args.model_id, **result,
                      "events": len(trace.events)}
            records.append(record)
            (run_dir / "result.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"{args.model_id} {probe} {condition:7s} pass={result['pass']} "
                  f"described={result.get('described')} "
                  f"responses={[name for name, _ in result.get('responses', [])]}",
                  flush=True)
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "llama_cpp": __import__("llama_cpp").__version__,
            "no_think": True, "n_ctx": args.n_ctx,
            "max_new_tokens": args.max_new_tokens,
            "protocol": "plans/DSDC_STATE_INTERFACE_PROBE_PROTOCOL_2026-12-15.md",
        },
        "records": records,
        "pilot_only": True,
    }
    (out / f"summary_{args.model_id}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out / f'summary_{args.model_id}.json'}")


if __name__ == "__main__":
    main()
