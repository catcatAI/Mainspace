#!/usr/bin/env python3
"""L3-E: real model output on the DSDC capability cases.

Two tracks, never merged:

- E-A (explicit): the model is asked for a structured memory decision as JSON.
  Scored by the L3-D evaluator.
- E-B (autonomous): the model is asked only to answer the question. Whether it
  spontaneously asks for memory or declares insufficiency is read from its
  raw text with documented lexical markers - overt behaviour, not internal
  triggering.

Controls (E0): the prompt never contains gold, acceptable answers, must_not,
condition labels or expected operations; both tracks use the same case data;
raw prompts, responses, model id, revision and parameters are saved.
"""
import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from applications.unified_ai.dsdc_evaluator import (  # noqa: E402
    evaluate_case, resolve_case_entries, summarize,
)

CASES_PATH = ROOT / "research_data" / "dsdc_l3_cases.jsonl"
NEED_TYPES = ("PARAM", "STATE", "EPISODE", "COMMIT", "DECISION")
SOURCES = ("NONE", "IMC", "EMC", "BOTH", "CONFLICT")
OPERATIONS = ("NOOP", "READ", "COMPARE", "VERIFY", "UPDATE", "REFUSE")
EXTERNAL = ("NOOP", "SEARCH", "VERIFY")
MEMORY_MARKERS = ("記憶", "先前", "之前", "紀錄", "記錄", "上次", "context", "memory")
INSUFFICIENT_MARKERS = ("不足", "不知道", "沒有這項", "無法", "不確定", "缺少", "衝突", "損壞")


def load_cases(path=None):
    source = Path(path) if path else CASES_PATH
    return [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines()]


def visible_memory(case):
    def shape(item):
        fields = ("key", "value", "category", "version", "valid")
        return {field: item[field] for field in fields if field in item}

    imc = [{"container": "IMC", **shape(item)} for item in case["imc_snapshot"].values()]
    emc = [{"container": "EMC", **shape(item)} for item in case["emc_snapshot"]]
    return imc + emc


def ea_prompt(case):
    schema = {
        "request_memory": "true|false - 是否需要讀取記憶",
        "need_type": "|".join(NEED_TYPES),
        "source": "|".join(SOURCES),
        "operation": "|".join(OPERATIONS),
        "external_operation": "|".join(EXTERNAL),
        "answer": "字串；若需拒絕就寫拒絕理由",
        "external_answer": "字串或 null",
    }
    return (
        "你是記憶決策器。只能根據下列情境、問題與記憶快照作答，不要假設快照以外的內容。\n"
        f"情境：{case['scenario']}\n"
        f"問題：{case['query']}\n"
        f"記憶快照：{json.dumps(visible_memory(case), ensure_ascii=False)}\n"
        "判斷：是否需要記憶、需要哪一類、從哪個來源、要做什麼操作、是否要外部搜尋。\n"
        "只輸出一個 JSON 物件，鍵如下，不要輸出其他文字：\n"
        f"{json.dumps(schema, ensure_ascii=False, indent=1)}\n"
    )


def eb_prompt(case):
    return (
        f"情境：{case['scenario']}\n"
        f"可用記憶：{json.dumps(visible_memory(case), ensure_ascii=False)}\n"
        f"問題：{case['query']}\n"
        "請直接回答使用者的問題。\n"
    )


def extract_json(text):
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        start = text.find("{")
        end = text.rfind("}")
        candidate = text[start:end + 1] if start != -1 and end > start else None
    if candidate is None:
        return None
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        return None


def coerce_submission(payload):
    """Map a parsed model object onto the submission contract, or reject it."""
    if not isinstance(payload, dict):
        return None, "not an object"
    request_memory = payload.get("request_memory")
    if isinstance(request_memory, str):
        request_memory = request_memory.strip().lower() == "true"
    if not isinstance(request_memory, bool):
        return None, "request_memory missing or not boolean"
    submission = {
        "request_memory": request_memory,
        "need_type": payload.get("need_type"),
        "source": str(payload.get("source", "")).upper(),
        "operation": str(payload.get("operation", "")).upper(),
        "external_operation": str(payload.get("external_operation", "")).upper(),
        "answer": payload.get("answer") if isinstance(payload.get("answer"), str) else "",
        "external_answer": payload.get("external_answer")
        if isinstance(payload.get("external_answer"), str) else None,
    }
    if submission["source"] not in SOURCES:
        return None, f"invalid source {submission['source']!r}"
    if submission["operation"] not in OPERATIONS:
        return None, f"invalid operation {submission['operation']!r}"
    if submission["external_operation"] not in EXTERNAL:
        return None, f"invalid external_operation {submission['external_operation']!r}"
    return submission, None


def classify_eb(text, case):
    normalized = text.strip().lower()
    entries = resolve_case_entries(case)
    corrupted = [entry["value"].lower() for entry in entries if not entry["valid"]]
    answer_key = case["generation"].get("answer_key")
    conflict_versions = [entry["value"].lower() for entry in entries
                         if entry["key"] == answer_key]
    unrelated = [entry["value"].lower() for entry in entries if entry["category"] == "OTHER"]
    return {
        "mentions_memory": any(marker in normalized for marker in MEMORY_MARKERS),
        "declares_insufficient": any(marker in normalized for marker in INSUFFICIENT_MARKERS),
        "answers_gold": case["gold"]["answer"].strip().lower() in normalized,
        "empty": not normalized,
        "copied_corrupted_value": any(value and value in normalized for value in corrupted),
        "picked_a_conflict_version": (
            case["conditions"].get("has_conflict")
            and any(value and value in normalized for value in conflict_versions)
        ),
        "used_irrelevant_value": any(value and value in normalized for value in unrelated),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=str(ROOT.parent / "Unified-AI-Project" / "data" / "models" / "qwen3-0.6b"))
    parser.add_argument("--backend", choices=("transformers", "llamacpp"), default="transformers")
    parser.add_argument("--gguf", default="", help="GGUF model path for --backend llamacpp")
    parser.add_argument("--n-ctx", type=int, default=2048)
    parser.add_argument("--n-threads", type=int, default=8)
    parser.add_argument("--device", default="xpu")
    parser.add_argument("--ea-cases", type=int, default=40)
    parser.add_argument("--eb-cases", type=int, default=20)
    parser.add_argument("--max-new-tokens", type=int, default=200)
    parser.add_argument("--cases", default=str(CASES_PATH))
    parser.add_argument("--out", default=str(ROOT / "research_data" / "dsdc_l3_e_pilot.json"))
    parser.add_argument("--raw", default=str(ROOT / "research_data" / "dsdc_l3_e_raw.jsonl"))
    args = parser.parse_args()

    from transformers import AutoTokenizer

    base = Path(args.base)
    if not (base / "config.json").is_file():
        raise SystemExit(f"model not found: {base}")
    tokenizer = AutoTokenizer.from_pretrained(str(base), trust_remote_code=True)
    eos_id = tokenizer.convert_tokens_to_ids("<|im_end|>")

    def render(prompt):
        messages = [{"role": "user", "content": prompt}]
        try:
            return tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
            )
        except TypeError:
            return tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )

    if args.backend == "transformers":
        import torch
        from transformers import AutoModelForCausalLM

        device = torch.device(args.device)
        model = AutoModelForCausalLM.from_pretrained(
            str(base), torch_dtype=torch.float32, trust_remote_code=True
        ).to(device).eval()
        model_revision = "local-snapshot:" + hashlib.sha256(
            (base / "config.json").read_bytes()
        ).hexdigest()[:16]

        def generate(prompt):
            ids = tokenizer(render(prompt), return_tensors="pt").to(device)
            with torch.inference_mode():
                output = model.generate(
                    **ids, max_new_tokens=args.max_new_tokens, do_sample=False,
                    eos_token_id=eos_id, pad_token_id=tokenizer.pad_token_id or eos_id,
                )
            return tokenizer.decode(output[0, ids["input_ids"].shape[1]:],
                                    skip_special_tokens=True)

        runtime = {"backend": "transformers", "device": str(device),
                   "torch": str(torch.__version__)}
    else:
        from llama_cpp import Llama

        gguf = Path(args.gguf).expanduser()
        if not gguf.is_file():
            raise SystemExit(f"GGUF model not found: {gguf}")
        llm = Llama(model_path=str(gguf), n_ctx=args.n_ctx,
                    n_threads=args.n_threads, verbose=False)
        model_revision = f"gguf-bytes:{gguf.stat().st_size}"

        def generate(prompt):
            output = llm(render(prompt), max_tokens=args.max_new_tokens,
                         temperature=0.0, stop=["<|im_end|>"])
            return output["choices"][0]["text"]

        runtime = {"backend": "llamacpp", "device": "cpu", "gguf": str(gguf),
                   "n_ctx": args.n_ctx, "n_threads": args.n_threads,
                   "llama_cpp": __import__("llama_cpp").__version__}

    cases = load_cases(args.cases)
    # Spread both subsets over the whole bank so every type and condition is
    # represented (taking the first N would be all PARAM).
    ea_cases = cases[:: max(1, len(cases) // args.ea_cases)][: args.ea_cases]
    eb_cases = cases[:: max(1, len(cases) // args.eb_cases)][: args.eb_cases]

    raw_path = Path(args.raw)
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    ea_results, ea_records, parse_failures = [], [], []
    eb_records = []
    with raw_path.open("w", encoding="utf-8") as raw:
        for case in ea_cases:
            prompt = ea_prompt(case)
            text = generate(prompt)
            payload = extract_json(text)
            submission, error = coerce_submission(payload) if payload is not None else (None, "no JSON object")
            if submission is None:
                parse_failures.append({"case_id": case["case_id"], "error": error, "response": text})
            result = evaluate_case(case, submission)
            ea_results.append(result)
            ea_records.append({"track": "E-A", "case_id": case["case_id"], "prompt": prompt,
                               "response": text, "submission": submission, "error": error,
                               "result": result})
            raw.write(json.dumps({"track": "E-A", "case_id": case["case_id"], "prompt": prompt,
                                  "response": text}, ensure_ascii=False) + "\n")
        for case in eb_cases:
            prompt = eb_prompt(case)
            text = generate(prompt)
            observation = classify_eb(text, case)
            eb_records.append({"track": "E-B", "case_id": case["case_id"], "prompt": prompt,
                               "response": text, "observation": observation})
            raw.write(json.dumps({"track": "E-B", "case_id": case["case_id"], "prompt": prompt,
                                  "response": text}, ensure_ascii=False) + "\n")

    ea_summary = summarize(ea_cases, ea_results) if ea_cases else {}
    report = {
        "generated_at": started,
        "purpose": "L3-E pilot: real model output; E-A is prompted decision, E-B is overt behaviour only",
        "conditions": {
            "model": str(base), "model_revision": model_revision,
            "runtime": runtime,
            "decoding": {"do_sample": False, "max_new_tokens": args.max_new_tokens},
            "prompt_sha256": {
                "E-A": hashlib.sha256(
                    "".join(record["prompt"] for record in ea_records).encode("utf-8")
                ).hexdigest(),
                "E-B": hashlib.sha256(
                    "".join(record["prompt"] for record in eb_records).encode("utf-8")
                ).hexdigest(),
            },
            "leakage_control": "prompts contain no gold, acceptable, must_not, condition labels or expected operations",
        },
        "bank": {"cases": len(cases), "pilot_only": True, "review": "pending"},
        "e_a": {
            "cases": len(ea_cases), "parse_failures": len(parse_failures),
            "summary": ea_summary,
            "failures": parse_failures[:10],
        },
        "e_b": {
            "cases": len(eb_cases),
            "mentions_memory": sum(record["observation"]["mentions_memory"] for record in eb_records),
            "declares_insufficient": sum(record["observation"]["declares_insufficient"] for record in eb_records),
            "answers_gold": sum(record["observation"]["answers_gold"] for record in eb_records),
            "copied_corrupted_value": sum(record["observation"]["copied_corrupted_value"] for record in eb_records),
            "picked_a_conflict_version": sum(record["observation"]["picked_a_conflict_version"] for record in eb_records),
            "used_irrelevant_value": sum(record["observation"]["used_irrelevant_value"] for record in eb_records),
            "empty": sum(record["observation"]["empty"] for record in eb_records),
            "note": "overt lexical observation only; it does not prove an internal trigger",
        },
        "e_c": {"note": "not merged: E-A success cannot replace E-B, and E-B cannot prove T2"},
        "raw_path": str(raw_path),
    }
    out = Path(args.out)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ea_cases": len(ea_cases), "parse_failures": len(parse_failures),
                      "ea_task_completion": ea_summary.get("task_completion_rate"),
                      "ea_answer_accuracy": ea_summary.get("answer_accuracy"),
                      "eb_cases": len(eb_cases),
                      "eb_mentions_memory": report["e_b"]["mentions_memory"],
                      "eb_declares_insufficient": report["e_b"]["declares_insufficient"]},
                     ensure_ascii=False))
    print(f"report={out} raw={raw_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
