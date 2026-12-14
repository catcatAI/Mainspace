#!/usr/bin/env python3
"""Record the completed AI static template review on the generated L3 bank.

This does not perform semantic review by itself. It refuses to record a pass
unless the reviewed template report exists and every serialized case passes
the generator's structural/semantic invariants. Human review stays pending.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))
from generate_l3_cases import validate_case  # noqa: E402

BANK = ROOT / "research_data" / "dsdc_l3_cases.jsonl"
REPORT = ROOT / "plans" / "DSDC_L3_TEMPLATE_REVIEW_2026-12-14.md"


def main():
    if not REPORT.is_file():
        raise SystemExit(f"review report missing: {REPORT}")
    rows = [json.loads(line) for line in BANK.read_text(encoding="utf-8").splitlines()]
    if len(rows) != 460 or len({row["case_id"] for row in rows}) != 460:
        raise SystemExit("expected 460 unique cases")
    failures = {}
    for row in rows:
        problems = validate_case(row)
        if problems:
            failures[row["case_id"]] = problems
    if failures:
        raise SystemExit(f"case validation failed: {failures}")
    groups = {row["generation"]["template_group"] for row in rows}
    if len(groups) != 46:
        raise SystemExit(f"expected 46 template groups, got {len(groups)}")
    if {len([row for row in rows if row["generation"]["template_group"] == group])
            for group in groups} != {10}:
        raise SystemExit("each template group must contain exactly 10 cases")
    quadrants = {(row["requires_memory"], row["requires_external_search"]) for row in rows}
    if quadrants != {(False, False), (False, True), (True, False), (True, True)}:
        raise SystemExit(f"orthogonal quadrants incomplete: {quadrants}")

    for row in rows:
        row["review"]["ai_status"] = "pass"
        row["review"]["ai_notes"] = (
            "AI static review passed at template/schema/snapshot level; "
            "synthetic evidence only; not human-approved and not final benchmark gold."
        )
        row["review"]["usability"] = "pilot_only"
        row["review"]["status"] = "pending"
    BANK.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )
    print("AI review record applied:", len(rows), "cases /", len(groups), "groups")
    print("human review remains pending; usability is pilot_only")


if __name__ == "__main__":
    main()
