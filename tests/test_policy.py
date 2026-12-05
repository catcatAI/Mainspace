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


def test_unknown_policy_point_is_deferred_by_policy_module(tmp_path: Path) -> None:
    p = PolicyModule(None)
    reply = p.query("PO_UNDECLARED_GATE_OPERATION", obj_type="file", rights=1)
    assert reply.decision == "DEFER"
    assert "unimplemented" in reply.policy_id


def test_explicit_mainspace_baseline_policy_points_allow_only_complete_context():
    p = PolicyModule(None)
    assert p.query("PO_OBJECT_CREATE", obj_type="file", rights=1).decision == "ALLOW"
    assert p.query("PO_HANDLE_USE", obj_type="file", rights=1).decision == "ALLOW"
    assert p.query("PO_HANDLE_CLOSE", obj_type="file", rights=1).decision == "ALLOW"
    assert p.query("PO_MEM_ALLOC", obj_type="shm", rights=2).decision == "ALLOW"
    assert p.query("PO_MEM_ALLOC", obj_type="file", rights=2).decision == "DEFER"
    assert p.query("PO_HANDLE_GRANT", obj_type="file", rights=0).decision == "DEFER"


def test_policy_module_concurrent_query_and_trust_updates_are_consistent():
    import threading
    from concurrent.futures import ThreadPoolExecutor

    policy = PolicyModule(None)
    errors = []
    guard = threading.Lock()

    def worker(index):
        try:
            for turn in range(100):
                subject = f"exec-{index}"
                policy.trust(subject)
                assert policy.is_trusted(subject)
                reply = policy.query("PO_HANDLE_USE", obj_type="file", rights=1)
                assert reply.decision == "ALLOW"
                policy.revoke_trust(subject)
                assert not policy.is_trusted(subject)
        except Exception as exc:
            with guard:
                errors.append(exc)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(worker, range(8)))
    assert errors == []
