import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "dsdc"))

from run_l3_d1_smoke import run  # noqa: E402


def test_l3_d1_smoke_passes_without_expectation_mismatches():
    """The evaluator must recognise every scripted success and fault."""
    report = run()
    assert report["verdict"] == "pass"
    assert report["summary"]["evaluations"] == 920
    assert report["summary"]["mismatches"] == 0
    assert report["summary"]["perfect_task_completion"] == 1.0
    assert report["summary"]["faulty_task_completion"] == 0.0
    assert report["summary"]["groups"] == 46
    assert report["summary"]["simulator_admission_denied"] == 0
    assert all(group["fault_hit"] == group["fault_expected"]
               for group in report["groups"])


def test_l3_d1_report_on_disk_is_reproducible():
    import json

    from run_l3_d1_smoke import REPORT_PATH

    stored = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    assert stored["verdict"] == "pass"
    assert stored["summary"] == run()["summary"]
