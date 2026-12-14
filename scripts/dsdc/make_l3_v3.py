#!/usr/bin/env python3
"""L3 Pilot v3: mask the memory ``category`` from the model-visible snapshot.

v1/v2 are never modified. The category stays available to the scoring side in
``scoring.entry_categories``. A round-trip check proves nothing else changed.
"""
import hashlib
import json
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "research_data" / "dsdc_l3_cases_v2.jsonl"
V3 = ROOT / "research_data" / "dsdc_l3_cases_v3.jsonl"
REPORT = ROOT / "research_data" / "dsdc_l3_v3_mask_report.json"
CHANGED_GENERATION = ("bank_version", "supersedes", "change_reason")


def main():
    v2_bytes = V2.read_bytes()
    cases = [json.loads(line) for line in v2_bytes.decode("utf-8").splitlines()]
    masked, removed = [], {}
    for case in cases:
        fixed = deepcopy(case)
        categories = {}
        for key, item in fixed["imc_snapshot"].items():
            categories[f"IMC:{key}"] = item.pop("category")
        for index, item in enumerate(fixed["emc_snapshot"]):
            categories[f"EMC:{index}:{item['key']}"] = item.pop("category")
        fixed["scoring"] = {"case_id": case["case_id"], "entry_categories": categories}
        fixed["generation"]["bank_version"] = "L3 Pilot v3"
        fixed["generation"]["supersedes"] = case["case_id"]
        fixed["generation"]["change_reason"] = (
            "E5-A2 F1b: memory category masked from the model-visible snapshot; "
            "kept for scoring in scoring.entry_categories"
        )
        removed[case["case_id"]] = sorted(categories)
        masked.append(fixed)

    roundtrip_ok = True
    for original, fixed in zip(cases, masked):
        restored = deepcopy(fixed)
        scoring = restored.pop("scoring")
        for path, category in scoring["entry_categories"].items():
            parts = path.split(":", 2)
            if parts[0] == "IMC":
                restored["imc_snapshot"][parts[1]]["category"] = category
            else:
                restored["emc_snapshot"][int(parts[1])]["category"] = category
        for field in CHANGED_GENERATION:
            restored["generation"][field] = original["generation"].get(field)
        if restored != original:
            roundtrip_ok = False
            break

    prompt_values = [json.dumps(item, ensure_ascii=False)
                     for case in masked
                     for item in [*case["imc_snapshot"].values(), *case["emc_snapshot"]]]
    checks = {
        "case_ids_preserved": {c["case_id"] for c in masked} == {c["case_id"] for c in cases},
        "only_category_removed": roundtrip_ok,
        "no_category_in_visible_entries": not any("category" in item
                                                 for case in masked
                                                 for item in [*case["imc_snapshot"].values(),
                                                              *case["emc_snapshot"]]),
        "gold_unchanged": all(a["gold"] == b["gold"] for a, b in zip(cases, masked)),
        "memory_values_unchanged": all(
            [i["value"] for i in a["imc_snapshot"].values()] + [i["value"] for i in a["emc_snapshot"]]
            == [i["value"] for i in b["imc_snapshot"].values()] + [i["value"] for i in b["emc_snapshot"]]
            for a, b in zip(cases, masked)),
        "categories_kept_for_scoring": sum(len(v) for v in removed.values()) == sum(
            len(c["scoring"]["entry_categories"]) for c in masked),
        "v2_untouched": hashlib.sha256(V2.read_bytes()).hexdigest()
        == hashlib.sha256(v2_bytes).hexdigest(),
        "cases": len(masked) == 460,
        "review_pending": all(c["review"]["status"] == "pending" for c in masked),
    }
    if not all(checks.values()):
        raise SystemExit(f"v3 checks failed: {checks}")
    with V3.open("w", encoding="utf-8") as handle:
        for case in masked:
            handle.write(json.dumps(case, ensure_ascii=False, sort_keys=True) + "\n")
    report = {
        "bank_version": "L3 Pilot v3", "source": str(V2.relative_to(ROOT)),
        "output": str(V3.relative_to(ROOT)),
        "masking_rule": "remove 'category' from imc_snapshot/emc_snapshot entries; "
                        "keep it in scoring.entry_categories",
        "cases": len(masked),
        "cases_with_masked_entries": sum(1 for value in removed.values() if value),
        "entries_masked": sum(len(value) for value in removed.values()),
        "per_case_removed_fields": removed,
        "checks": checks,
        "v2_sha256": hashlib.sha256(v2_bytes).hexdigest(),
        "v3_sha256": hashlib.sha256(V3.read_bytes()).hexdigest(),
        "note": "the evaluator must read categories from scoring.entry_categories before a rerun; "
                "F2 and model reruns are not part of this change",
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in
                      ("cases", "cases_with_masked_entries", "entries_masked", "checks")},
                     ensure_ascii=False, indent=1))
    print(f"report={REPORT}")


if __name__ == "__main__":
    main()
