#!/usr/bin/env python3
"""Read L3 gold from the remote-only repo, in memory, without saving it.

The gold answers live in a private GitHub repository that is never cloned:
this script calls the GitHub API, decodes the content in memory and prints
only what was asked for. Nothing is written to disk.

Usage:
  fetch_l3_gold.py --check            availability and record count only
  fetch_l3_gold.py --case STATE-...   one case's gold record
  fetch_l3_gold.py --json             the whole gold set to stdout (for scoring)
"""
import argparse
import base64
import json
import subprocess

REPO = "catcatAI/angela-l3-gold"
PATH = "dsdc_l3_gold_v2.jsonl"


def fetch() -> list[dict]:
    completed = subprocess.run(
        ["gh", "api", f"repos/{REPO}/contents/{PATH}"],
        capture_output=True, text=True, check=False,
    )
    if completed.returncode != 0:
        raise SystemExit(f"cannot read {REPO}/{PATH}: {completed.stderr.strip()[:300]}")
    payload = json.loads(completed.stdout)
    text = base64.b64decode(payload["content"]).decode("utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--case", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    rows = fetch()
    if args.case:
        match = next((row for row in rows if row["case_id"] == args.case), None)
        if match is None:
            raise SystemExit(f"case not found remotely: {args.case}")
        print(json.dumps(match, ensure_ascii=False, indent=2))
    elif args.json:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False))
    else:
        groups = len({row["template_group"] for row in rows})
        print(f"remote_gold=available records={len(rows)} template_groups={groups} "
              f"repo={REPO} (private, not cloned, nothing saved locally)")


if __name__ == "__main__":
    main()
