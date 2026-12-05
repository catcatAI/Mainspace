# Persisted graph-catalog `/1` fixtures

These fixtures are immutable byte-level inputs for the W1.13-B1-F6 persisted catalog acceptance tests. They are deliberately separate from the in-memory validator contract tests.

- `valid/root.json`, `valid/shard-5a.json`, and `valid/shard-c8.json` are the canonical golden catalog produced by the frozen `golden.app` / `golden.lib` graph. Their root and shard SHA-256 values must continue to match `tests/test_graph_public_api_golden.py`.
- `malformed/root/` contains persisted invalid JSON, unsupported format, boolean revision, uppercase graph hash, and malformed shard-index cases.
- `malformed/shard/` contains wrong shard ownership, unowned outgoing source, duplicate node descriptor, and invalid edge relation cases.

The integration tests write these exact fixture bytes into a temporary CAS filesystem, close/reopen the `CASStore`, and only then call `CASGraphCatalog.open()` or trigger lazy shard loading. The daily host must not execute these filesystem tests; execution requires a separately authorized RAM-only disposable VM. No fixture authoring step performs CAS/filesystem integration.
