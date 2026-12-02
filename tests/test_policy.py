from pathlib import Path

from runtime.policy import PolicyModule


def test_po_open_default_allow(tmp_path: Path) -> None:
    p = PolicyModule(tmp_path / "decisions.jsonl")
    r = p.query("PO_OPEN", obj_type="file", rights=1)
    assert r.decision == "ALLOW"
    assert r.policy_id == "policy.PO_OPEN.default"


def test_po_open_missing_rights_defer(tmp_path: Path) -> None:
    p = PolicyModule(tmp_path / "decisions.jsonl")
    r = p.query("PO_OPEN")
    assert r.decision == "DEFER"
    assert r.policy_id == "policy.PO_OPEN.missing_rights"


def test_po_exec_trusted(tmp_path: Path) -> None:
    p = PolicyModule(tmp_path / "decisions.jsonl")
    p.trust("bash")
    r = p.query("PO_EXEC", subject="bash")
    assert r.decision == "ALLOW"
    assert r.policy_id == "policy.PO_EXEC.trusted"


def test_po_exec_denied(tmp_path: Path) -> None:
    p = PolicyModule(tmp_path / "decisions.jsonl")
    p.deny("evil")
    r = p.query("PO_EXEC", subject="evil")
    assert r.decision == "DENY"
    assert r.policy_id == "policy.PO_EXEC.denied"


def test_po_exec_unverified_defer(tmp_path: Path) -> None:
    p = PolicyModule(tmp_path / "decisions.jsonl")
    r = p.query("PO_EXEC", subject="unknown")
    assert r.decision == "DEFER"
    assert r.policy_id == "policy.PO_EXEC.unverified"


def test_po_exec_persona_trusted(tmp_path: Path) -> None:
    p = PolicyModule(tmp_path / "decisions.jsonl")
    r = p.query("PO_EXEC", persona="trusted")
    assert r.decision == "ALLOW"


def test_unknown_po_defer(tmp_path: Path) -> None:
    p = PolicyModule(tmp_path / "decisions.jsonl")
    r = p.query("PO_FOO")
    assert r.decision == "DEFER"
    assert "unimplemented" in r.policy_id


def test_default_allow_non_po(tmp_path: Path) -> None:
    p = PolicyModule(tmp_path / "decisions.jsonl")
    r = p.query("SOMETHING")
    assert r.decision == "ALLOW"


def test_decision_record_written(tmp_path: Path) -> None:
    dp = tmp_path / "decisions.jsonl"
    p = PolicyModule(dp)
    p.query("PO_OPEN", obj_type="file", rights=1)
    assert dp.exists()
    lines = dp.read_text().strip().splitlines()
    assert len(lines) == 1


def test_revoke_trust(tmp_path: Path) -> None:
    p = PolicyModule(tmp_path / "decisions.jsonl")
    p.trust("x")
    assert p.is_trusted("x")
    p.revoke_trust("x")
    assert not p.is_trusted("x")
    r = p.query("PO_EXEC", subject="x")
    assert r.decision == "DEFER"


def test_no_decisions_path_no_crash(tmp_path: Path) -> None:
    p = PolicyModule(None)
    r = p.query("PO_OPEN", obj_type="file", rights=1)
    assert r.decision == "ALLOW"
