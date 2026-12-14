#!/usr/bin/env python3
"""Minimal Gemini API client for the DSDC comparison, with key redaction.

The API key is read from an .env file (default: the workspace .env) or the
GEMINI_API_KEY environment variable. The key is NEVER printed: every message
goes through ``redact``.

Usage:
  query_gemini.py --check                 list models available to the key
  query_gemini.py --prompt "..."          one generation, raw response printed
  query_gemini.py --prompt-file P.jsonl   batch: one prompt per line field "prompt"
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_ENV = Path("/home/cxuo/文件/GitHub/.env")
API = "https://generativelanguage.googleapis.com/v1beta"
KEY = ""


def redact(text: str) -> str:
    return text.replace(KEY, "<redacted>") if KEY else text


def load_key(env_file: Path) -> str:
    global KEY
    value = os.environ.get("GEMINI_API_KEY", "")
    if not value and env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("GEMINI_API_KEY=") and not line.startswith("#"):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                break
    if not value:
        raise SystemExit("GEMINI_API_KEY not found in the environment or the .env file")
    if value in {"your_gemini_api_key_here", "YOUR_API_KEY"} or value.lower().startswith("your_"):
        raise SystemExit("GEMINI_API_KEY is a placeholder, not a real key")
    KEY = value
    return value


def request(url: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json"},
                                 method="GET" if payload is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise SystemExit(redact(f"HTTP {exc.code}: {body[:500]}")) from None
    except urllib.error.URLError as exc:
        raise SystemExit(redact(f"network error: {exc.reason}")) from None


def check(key: str) -> int:
    models = request(f"{API}/models?key={key}").get("models", [])
    usable = [m for m in models if "generateContent" in m.get("supportedGenerationMethods", [])]
    print(f"key_status=ok models_total={len(models)} text_models={len(usable)}")
    for model in usable[:25]:
        print(" ", model["name"].removeprefix("models/"))
    return 0


def generate(key: str, model: str, prompt: str, max_tokens: int) -> dict:
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": max_tokens},
    }
    return request(f"{API}/models/{model}:generateContent?key={key}", payload)


def text_of(response: dict) -> str:
    candidates = response.get("candidates") or []
    if not candidates:
        return ""
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(part.get("text", "") for part in parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", default=str(DEFAULT_ENV))
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--model", default="gemini-2.5-flash")
    parser.add_argument("--prompt", default="")
    parser.add_argument("--prompt-file", default="")
    parser.add_argument("--max-tokens", type=int, default=200)
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    key = load_key(Path(args.env_file))
    if args.check:
        return check(key)
    if args.prompt_file:
        rows = [json.loads(line) for line in Path(args.prompt_file).read_text(encoding="utf-8").splitlines()]
        results = []
        for index, row in enumerate(rows):
            response = generate(key, args.model, row["prompt"], args.max_tokens)
            results.append({"index": index, "prompt": row["prompt"],
                            "response": text_of(response), "raw": response})
            print(f"[{index + 1}/{len(rows)}] {text_of(response)[:80]!r}", file=sys.stderr)
        if args.out:
            Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
            print(f"saved={args.out}")
        return 0
    if not args.prompt:
        parser.error("use --check, --prompt or --prompt-file")
    response = generate(key, args.model, args.prompt, args.max_tokens)
    print(text_of(response))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
