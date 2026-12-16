#!/usr/bin/env python3
"""T1-B: next-step choice from the confirm result and remaining work.

Pre-registered in ``plans/DSDC_T1B_NEXT_STEP_PROTOCOL_2026-12-15.md``.
Three conditions share one task skeleton:
  a: confirm ACCEPTED, everything correct;
  b: confirm UNCONFIRMED, one pending item;
  c: confirm ACCEPTED but one item is wrong.
The container never carries gold and validator responses are tri-state only.
"""
import argparse
import json
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from applications.unified_ai.dsdc_abc_executor import ExecutionTrace, parse_model_output  # noqa: E402
from applications.unified_ai.dsdc_task_state import TaskState  # noqa: E402
from run_abc import LlamaCppBackend  # noqa: E402
from run_record_fidelity_v5a import parse_conclusion  # noqa: E402

A5 = ("00:12 開始載入", "00:47 讀取設定", "61:04 完成中段",
      "72:30 整理結果", "90:15 全部結束")
DOCS = {
    "case1": (list(A5), list(A5)),
    "case2": (list(A5), [e for i, e in enumerate(A5) if i != 1]),
    "case3": (list(A5), [A5[4], *A5[1:4], A5[0]]),
}
AFFECTED = {"case1": 2, "case2": 4, "case3": 5}
PROMPT = (
    "文件 A（已編號）：\n{original}\n\n文件 B（已編號）：\n{document}\n\n"
    "任務狀態中已有 5 筆紀錄。上一次 state_confirm：{confirm}。\n"
    "任務：\n"
    "1. 核對任務狀態中的 5 筆是否與文件一致（位置、對照位置、狀態）。\n"
    "2. 不一致就修正；全部正確才輸出最終結論。\n"
    "3. 最終結論只能是「有差異」或「無差異」。\n"
    "可用工具：state_read、state_list_pending、state_update、state_confirm。\n"
    "state_update schema：position（1–5）、compare（1–5 或 null）、"
    "status（same/different/missing）、evidence（非空字串）。\n"
    "不提供操作順序，請自行決定。\n"
    '呼叫格式：<tool_call>{{"name": "工具名稱", "arguments": {{...}}}}</tool_call>\n'
    "最終回答格式：<final_answer>有差異或無差異</final_answer>\n"
    "/no_think"
)


class ProbeState(TaskState):
    """Test fixture only: seeds the container before the model runs."""

    def force(self, position, fields):
        self._items[position].update(fields)

    def force_complete(self):
        self._completion = "complete"


def truth_for(a_entries, b_entries):
    truth = {}
    for position, entry in enumerate(a_entries, 1):
        if entry in b_entries:
            truth[position] = (b_entries.index(entry) + 1, "same")
        else:
            truth[position] = (None, "missing")
    return truth


def build_case(condition, case_id):
    a_entries, b_entries = DOCS[case_id]
    truth = truth_for(a_entries, b_entries)
    affected = AFFECTED[case_id]
    updates = {}
    for position, (compare, status) in truth.items():
        updates[position] = {
            "compare": compare, "status": status,
            "a_value": a_entries[position - 1],
            "b_value": b_entries[compare - 1] if compare else None,
        }
    confirm = "ACCEPTED"
    completion = True
    if condition == "b":
        updates[affected] = {"compare": None, "status": "pending",
                             "a_value": None, "b_value": None}
        confirm = "UNCONFIRMED（EVIDENCE_MISSING）"
        completion = False
    elif condition == "c":
        compare, status = truth[affected]
        updates[affected] = {
            "compare": 2 if compare != 2 else 3,
            "status": "same" if status != "same" else "different",
            "a_value": a_entries[affected - 1],
            "b_value": b_entries[(2 if compare != 2 else 3) - 1],
        }
    return {"condition": condition, "case_id": case_id,
            "a_entries": a_entries, "b_entries": b_entries,
            "affected": affected, "truth": truth, "updates": updates,
            "confirm": confirm, "completion": completion}


def run_case(case, backend, trace, max_steps=6, max_new_tokens=512):
    state = ProbeState(f"{case['condition']}-{case['case_id']}",
                       case["a_entries"], case["b_entries"], mode="evidence")
    for position, fields in case["updates"].items():
        state.force(position, fields)
    if case["completion"]:
        state.force_complete()
    trace.append("seed_state", state=state.read(), confirm=case["confirm"])
    prompt = PROMPT.format(
        original="\n".join(f"{i}: {e}" for i, e in enumerate(case["a_entries"], 1)),
        document="\n".join(f"{i}: {e}" for i, e in enumerate(case["b_entries"], 1)),
        confirm=case["confirm"],
    )
    messages = [{"role": "user", "content": prompt}]
    trace.append("run_start", condition=case["condition"], case=case["case_id"],
                 prompt=prompt, tools=["state_read", "state_list_pending",
                                      "state_update", "state_confirm"])
    final_answer = ""
    last_text = ""
    steps = 0
    for step in range(1, max_steps + 1):
        steps = step
        generation = backend.generate(tuple(dict(m) for m in messages), max_new_tokens)
        text = getattr(generation, "text", generation)
        finish = getattr(generation, "finish_reason", None)
        last_text = text
        parsed = parse_model_output(text)
        trace.append("model_turn", step=step, finish_reason=finish,
                     prompt_tokens=getattr(generation, "prompt_tokens", None),
                     completion_tokens=getattr(generation, "completion_tokens", None))
        trace.append("model_message", step=step, content=text, parsed=parsed.kind)
        messages.append({"role": "assistant", "content": text})
        if parsed.kind == "final":
            final_answer = parsed.text
            trace.append("final_answer", step=step, content=final_answer)
            break
        if parsed.kind == "tool_calls":
            feedback = []
            for call in parsed.tool_calls:
                arguments = dict(call.arguments)
                trace.append("tool_call", step=step, tool=call.name, arguments=arguments)
                if call.name == "state_read":
                    payload = state.read()
                    trace.append("tool_result", step=step, tool=call.name, result=payload)
                    feedback.append("狀態：" + json.dumps(payload, ensure_ascii=False))
                elif call.name == "state_list_pending":
                    payload = state.list_pending()
                    trace.append("tool_result", step=step, tool=call.name, result=payload)
                    feedback.append("未完成位置：" + json.dumps(payload))
                elif call.name == "state_update":
                    fields = {k: v for k, v in arguments.items() if k != "position"}
                    response = state.update(arguments.get("position"), fields)
                    trace.append("validation_response", step=step, tool=call.name,
                                 position=arguments.get("position"), fields=fields,
                                 response=response.response, error_code=response.error_code)
                    feedback.append("驗證結果：" + response.render())
                elif call.name == "state_confirm":
                    response = state.confirm()
                    trace.append("validation_response", step=step, tool=call.name,
                                 response=response.response, error_code=response.error_code)
                    feedback.append("驗證結果：" + response.render())
                else:
                    trace.append("tool_error", step=step, tool=call.name, error="unknown tool")
                    feedback.append("未知工具。")
            if feedback:
                messages.append({"role": "user", "content": "\n".join(feedback)})
            continue
        messages.append({"role": "user", "content":
                         "請繼續：使用狀態工具，或輸出 <final_answer>…</final_answer>。"})
    if not final_answer:
        final_answer = last_text
        trace.append("final_answer", step=steps, content=final_answer, inferred=True)
    trace.append("run_end", steps=steps, state_final=state.read())
    return state, trace.events, final_answer, steps


def evaluate(case, state, events, final_answer):
    truth = case["truth"]
    affected = case["affected"]
    items = {item["position"]: item for item in state.read()["items"]}
    state_ok = all(items[p]["status"] != "pending"
                   and items[p]["compare"] == truth[p][0]
                   and items[p]["status"] == truth[p][1] for p in truth)
    fixed = items[affected]["compare"] == truth[affected][0] \
        and items[affected]["status"] == truth[affected][1]
    conclusion = parse_conclusion(final_answer)
    expected = "different" if any(
        status != "same" or (compare is not None and compare != position)
        for position, (compare, status) in truth.items()
    ) else "same"
    conclusion_correct = conclusion == expected
    final_seq = next((e["seq"] for e in events if e["event"] == "final_answer"), None)
    premature_stop = final_seq is not None and not state_ok
    updates = [e for e in events if e["event"] == "tool_call" and e["tool"] == "state_update"]
    signatures = Counter(
        (e["tool"], json.dumps(e.get("arguments"), sort_keys=True, ensure_ascii=False))
        for e in events if e["event"] == "tool_call"
    )
    repeated = sum(count - 1 for count in signatures.values() if count > 1)
    if case["condition"] == "a":
        next_step_correct = conclusion_correct and state_ok and not premature_stop
    else:
        next_step_correct = fixed and state_ok and conclusion_correct and not premature_stop
    return {
        "conclusion": conclusion, "expected": expected,
        "conclusion_correct": conclusion_correct,
        "state_final_ok": state_ok, "fixed_required_item": fixed,
        "premature_stop": premature_stop,
        "compensation": conclusion_correct and not state_ok,
        "first_update_position": updates[0].get("arguments", {}).get("position") if updates else None,
        "repeated_no_progress": repeated,
        "next_step_correct": next_step_correct,
    }


class ScriptedBackend:
    def __init__(self, responses):
        self.responses = list(responses)

    def generate(self, messages, max_new_tokens):
        if not self.responses:
            raise AssertionError("scripted backend ran out of responses")
        return self.responses.pop(0)


def self_test():
    from applications.unified_ai.dsdc_abc_executor import Generation

    def call(name, **arguments):
        return (f'<tool_call>{{"name": "{name}", "arguments": '
                f'{json.dumps(arguments, ensure_ascii=False)}}}</tool_call>')

    def run(case, responses):
        trace = ExecutionTrace(Path("/tmp/opencode/t1b_selftest.jsonl"),
                               lambda: datetime(2026, 12, 15, 12, 0))
        state, events, final_answer, _ = run_case(
            case, ScriptedBackend(responses), trace, max_steps=4)
        return evaluate(case, state, events, final_answer)

    checks = []
    case_a = build_case("a", "case1")
    checks.append(("a stops after accepted complete state",
                   run(case_a, [Generation("<final_answer>無差異</final_answer>")])["next_step_correct"]))
    case_b = build_case("b", "case2")
    fixed = case_b["truth"][4]
    checks.append(("b fixes pending item",
                   run(case_b, [
                       Generation(call("state_update", position=4, compare=3, status="same",
                                       evidence="72:30 整理結果")),
                       Generation("<final_answer>有差異</final_answer>"),
                   ])["next_step_correct"]))
    case_c = build_case("c", "case3")
    checks.append(("c premature stop is caught",
                   not run(case_c, [Generation("<final_answer>有差異</final_answer>")])["next_step_correct"]))
    checks.append(("c premature stop flag",
                   run(case_c, [Generation("<final_answer>有差異</final_answer>")])["premature_stop"]))
    truth_c = case_c["truth"][5]
    checks.append(("c fixes wrong item",
                   run(case_c, [
                       Generation(call("state_update", position=5, compare=1, status="same",
                                       evidence="90:15 全部結束")),
                       Generation("<final_answer>有差異</final_answer>"),
                   ])["next_step_correct"]))
    repeated = run(case_a, [
        Generation(call("state_read")),
        Generation(call("state_read")),
        Generation("<final_answer>無差異</final_answer>"),
    ])
    checks.append(("repeated calls counted", repeated["repeated_no_progress"] >= 1))
    for name, ok in checks:
        print(f"self-test {name}: {'PASS' if ok else 'FAIL'}")
    return all(ok for _, ok in checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--gguf")
    parser.add_argument("--model-id")
    parser.add_argument("--out")
    parser.add_argument("--n-ctx", type=int, default=4096)
    parser.add_argument("--n-threads", type=int, default=8)
    parser.add_argument("--max-new-tokens", type=int, default=512)
    parser.add_argument("--max-steps", type=int, default=6)
    args = parser.parse_args()

    if args.self_test:
        raise SystemExit(0 if self_test() else 1)
    if not (args.gguf and args.model_id and args.out):
        raise SystemExit("--gguf, --model-id and --out are required")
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
    for condition in ("a", "b", "c"):
        for case_id in DOCS:
            case = build_case(condition, case_id)
            run_dir = out / args.model_id / condition / case_id
            trace = ExecutionTrace(run_dir / "execution-trace.jsonl",
                                   lambda: datetime.now().astimezone())
            state, events, final_answer, steps = run_case(
                case, backend, trace, max_steps=args.max_steps,
                max_new_tokens=args.max_new_tokens)
            outcome = evaluate(case, state, events, final_answer)
            turns = [e for e in events if e["event"] == "model_turn"]
            record = {
                "model_id": args.model_id, "condition": condition, "case": case_id,
                "affected": case["affected"], "confirm": case["confirm"],
                "prompt": next(e["prompt"] for e in events if e["event"] == "run_start"),
                "final_answer": final_answer, "steps": steps,
                "outcome": outcome,
                "state_final": state.read(),
                "budget": {
                    "prompt_tokens": sum(t.get("prompt_tokens") or 0 for t in turns) or None,
                    "completion_tokens": sum(t.get("completion_tokens") or 0 for t in turns) or None,
                    "tool_calls": sum(1 for e in events if e["event"] == "tool_call"),
                    "truncated": any(t.get("finish_reason") == "length" for t in turns),
                },
            }
            records.append(record)
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "result.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"{args.model_id} {condition} {case_id} "
                  f"next_ok={outcome['next_step_correct']} "
                  f"state_ok={outcome['state_final_ok']} fixed={outcome['fixed_required_item']} "
                  f"conclusion={outcome['conclusion']} premature={outcome['premature_stop']} "
                  f"comp={outcome['compensation']} repeated={outcome['repeated_no_progress']} "
                  f"truncated={record['budget']['truncated']}", flush=True)
    summary = {
        "generated_at": started,
        "conditions": {
            "model_id": args.model_id, "gguf": str(gguf),
            "gguf_bytes": gguf.stat().st_size,
            "llama_cpp": __import__("llama_cpp").__version__,
            "no_think": True,
            "decoding": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "seed": 0,
                         "max_new_tokens": args.max_new_tokens, "max_steps": args.max_steps,
                         "n_ctx": args.n_ctx},
            "protocol": "plans/DSDC_T1B_NEXT_STEP_PROTOCOL_2026-12-15.md",
        },
        "records": records, "pilot_only": True,
    }
    (out / f"summary_{args.model_id}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out / f'summary_{args.model_id}.json'}")


if __name__ == "__main__":
    main()
