import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))
sys.path.insert(0, str(ROOT))

from run_l3_d2_audit import run  # noqa: E402


def test_d2_keeps_three_results_separate_and_no_false_pass():
    report = run()
    assert report["verdict"] == "pass"
    for key in ("program_reliability", "semantic_disagreements", "coverage_gaps"):
        assert key in report
    reliability = report["program_reliability"]
    assert reliability["false_pass_count"] == 0
    # The strict matcher rejects legitimate paraphrases: measured, not hidden.
    assert reliability["false_reject_count"] > 0
    assert report["semantic_disagreements"]["equivalent_but_rejected"] == \
        reliability["false_reject_count"]
    assert all(row["official_score_changed"] is False
               for row in report["semantic_disagreements"]["rows"])


def test_flag_boundaries_and_integrity_hold():
    report = run()
    assert all(row["ok"] for row in report["flag_boundaries"])
    assert all(check["matched"] for check in report["integrity"])


def test_coverage_gaps_stay_honest():
    coverage = run()["coverage_gaps"]
    assert coverage["template_groups"] == 46
    assert coverage["variants_per_group"] == [10]
    assert coverage["review_status"].get("pending") == coverage["cases"]
    assert "not 460 independent" in coverage["independence_caveat"]
    assert coverage["label_pairs_never_combined"]
