import json
import tempfile
from pathlib import Path

from runtime.journal import append, read_all, write_checkpoint, read_checkpoint, replay


def test_append_and_read():
    with tempfile.TemporaryDirectory() as d:
        jp = Path(d) / "j.jsonl"
        append(jp, {"kind": "session_open", "session_id": "s1", "seq": 1})
        append(jp, {"kind": "job_start", "job_id": "j1", "seq": 2})
        entries = read_all(jp)
        assert len(entries) == 2
        assert entries[0]["kind"] == "session_open"


def test_checkpoint_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        cp = Path(d) / "cp.json"
        write_checkpoint(cp, {"state": {"x": 1}})
        assert read_checkpoint(cp)["state"]["x"] == 1


def test_replay():
    entries = [
        {"kind": "session_open", "session_id": "s1", "seq": 1},
        {"kind": "job_start", "job_id": "j1", "seq": 2},
        {"kind": "session_close", "session_id": "s1", "seq": 3},
    ]
    state = replay({}, entries)
    assert "s1" not in state["sessions"]
    assert "j1" in state["jobs"]
    assert state["last_seq"] == 3


def test_torn_last_journal_line_is_skipped_not_fatal():
    """Power cut during append can leave one partial line; boot must continue."""
    with tempfile.TemporaryDirectory() as d:
        jp = Path(d) / "j.jsonl"
        append(jp, {"kind": "session_open", "session_id": "s1", "seq": 1})
        with jp.open("a", encoding="utf-8") as f:
            f.write('{"kind": "session_open", "session_id": "s2", "s')
        entries = read_all(jp)
        assert [e["session_id"] for e in entries] == ["s1"]
        state = replay({}, entries)
        assert state["sessions"] == ["s1"]


def test_corrupt_checkpoint_is_quarantined_and_treated_as_absent():
    with tempfile.TemporaryDirectory() as d:
        cp = Path(d) / "checkpoint.json"
        cp.write_text('{"state": {"x"', encoding="utf-8")
        assert read_checkpoint(cp) is None
        assert not cp.exists()
        kept = list(Path(d).glob("checkpoint.json.corrupt-*"))
        assert len(kept) == 1
        assert kept[0].read_text(encoding="utf-8").startswith('{"state": {"x"')
