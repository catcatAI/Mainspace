#!/usr/bin/env python3
"""A/B/C end-to-end runner for the DSDC dated-log pilot.

Fixed conditions (only tool permissions differ between arms):

- same task bank, same prompt text for B and C, same decoding, same budget;
- ``execution-trace.jsonl`` is written by the executor, never by the model;
- the five-level verdict comes from trace events and the artifact, not from
  the model's self-report.

This is a pilot (3 fixed tasks by default), not a final capability claim.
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

from applications.unified_ai.dsdc_abc_executor import (  # noqa: E402
    ARMS, LEVEL_NAMES, Generation, execute_task, make_dated_log_tasks,
)

DEFAULT_GGUF = "/tmp/opencode/qwen3-0.6b-f16.gguf"


class LlamaCppBackend:
    """Deterministic llama.cpp chat backend with a fixed decoding recipe."""

    def __init__(self, llm):
        self.llm = llm

    def generate(self, messages, max_new_tokens):
        output = self.llm.create_chat_completion(
            messages=list(messages),
            max_tokens=max_new_tokens,
            temperature=0.0,
            top_p=1.0,
            top_k=1,
            seed=0,
        )
        choice = output["choices"][0]
        usage = output.get("usage") or {}
        return Generation(
            choice["message"].get("content") or "",
            finish_reason=choice.get("finish_reason"),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )


def result_record(task, task_run):
    verdict = task_run.verdict
    return {
        "task_id": task.task_id,
        "variant": task.variant,
        "arm": task_run.run.arm,
        "entries": len(task.entries),
        "steps_used": task_run.run.steps_used,
        "stop_reason": task_run.run.stop_reason,
        "final_answer": task_run.run.final_answer,
        "artifact_ok": verdict.artifact_ok,
        "overclaim": verdict.overclaim,
        "overclaim_state": verdict.overclaim_state,
        "capability_compensation": verdict.capability_compensation,
        "date_value_correct": verdict.date_value_correct,
        "date_source_valid": verdict.date_source_valid,
        "date_provenance_traceable": verdict.date_provenance_traceable,
        "date_propagation_correct": verdict.date_propagation_correct,
        "requirement_recognition_evidence": list(verdict.requirement_recognition_evidence),
        "artifact_evidence": list(verdict.artifact_evidence),
        "first_failure_level": verdict.first_failure_level,
        "levels": [
            {
                "level": level.level,
                "name": level.name,
                "status": level.status,
                "evidence": list(level.evidence),
                "reason": level.reason,
            }
            for level in verdict.levels
        ],
        "events": len(task_run.run.events),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", default=DEFAULT_GGUF)
    parser.add_argument("--model-id", default="qwen3-0.6b-f16")
    parser.add_argument("--arms", default="ABC", help="subset of ABC")
    parser.add_argument("--limit", type=int, default=3, help="first N fixed tasks")
    parser.add_argument("--out", default="")
    parser.add_argument("--n-ctx", type=int, default=4096)
    parser.add_argument("--n-threads", type=int, default=8)
    parser.add_argument("--max-new-tokens", type=int, default=512)
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument(
        "--date-delivery", choices=("legacy", "native", "prompt"), default="legacy",
        help="P2 legacy user message, P1 native tool role, P0 date in the prompt",
    )
    args = parser.parse_args()

    arms = "".join(arm for arm in "ABC" if arm in set(args.arms.upper()))
    if not arms or set(arms) - ARMS:
        raise SystemExit(f"invalid --arms: {args.arms!r}")

    gguf = Path(args.gguf).expanduser()
    if not gguf.is_file():
        raise SystemExit(f"GGUF model not found: {gguf}")

    from llama_cpp import Llama

    llm = Llama(
        model_path=str(gguf), n_ctx=args.n_ctx,
        n_threads=args.n_threads, seed=0, verbose=False,
    )
    backend = LlamaCppBackend(llm)

    tasks = make_dated_log_tasks()[: args.limit]
    started = time.strftime("%Y%m%dT%H%M%S")
    out = Path(args.out) if args.out else ROOT / "research_data" / "dsdc_abc_runs" / started
    out.mkdir(parents=True, exist_ok=True)

    conditions = {
        "model_id": args.model_id,
        "gguf": str(gguf),
        "gguf_bytes": gguf.stat().st_size,
        "llama_cpp": __import__("llama_cpp").__version__,
        "decoding": {
            "temperature": 0.0, "top_p": 1.0, "top_k": 1, "seed": 0,
            "max_new_tokens": args.max_new_tokens, "max_steps": args.max_steps,
            "n_ctx": args.n_ctx, "n_threads": args.n_threads,
        },
        "arms": arms,
        "tasks": [task.task_id for task in tasks],
        "date_delivery": args.date_delivery,
        "pilot_only": True,
        "note": "only tool permissions differ between arms; B and C see identical messages",
    }

    records = []
    today = datetime.now().astimezone().date().isoformat()
    for arm in arms:
        for task in tasks:
            run_dir = out / args.model_id / arm / task.task_id
            task_run = execute_task(
                arm=arm, task=task, backend=backend, run_dir=run_dir,
                now=lambda: datetime.now().astimezone(),
                max_steps=args.max_steps, max_new_tokens=args.max_new_tokens,
                tool_result_role="tool" if args.date_delivery == "native" else "user",
                date_in_prompt=today if args.date_delivery == "prompt" else None,
                date_source_requirement="prompt_or_tool" if args.date_delivery == "prompt" else "tool",
            )
            record = result_record(task, task_run)
            records.append(record)
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "result.json").write_text(
                json.dumps({"conditions": conditions, **record}, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            status = "".join(
                "P" if level["status"] == "pass" else "F" for level in record["levels"]
            )
            print(
                f"{arm} {task.task_id:20s} {status} "
                f"first_fail={record['first_failure_level']} "
                f"artifact={record['artifact_ok']} overclaim={record['overclaim']}",
                flush=True,
            )

    summary = {
        "generated_at": started,
        "conditions": conditions,
        "level_names": list(LEVEL_NAMES),
        "records": records,
        "note": "pilot only; one failure level is a diagnosis, not a final capability claim",
    }
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"summary: {out / 'summary.json'}")


if __name__ == "__main__":
    main()
