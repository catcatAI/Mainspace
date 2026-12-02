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
