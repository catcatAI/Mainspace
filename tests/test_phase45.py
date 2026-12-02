from runtime.trust import TrustTier, TrustManifest, parse_manifest, check_exec
from runtime.manifest import (AppManifest, validate_manifest, parse_manifest_json,
                              ManifestError, compute_digest)
from runtime.missheatmap import MissHeatmap


def test_trust_parse_and_exec():
    data = {"app_id": "a", "version": "1.0", "tier": "manifest",
            "entry": "/app/main", "allowed_paths": ["/app/main", "/app/lib"]}
    m = parse_manifest(data)
    assert m.tier == TrustTier.MANIFEST
    r = check_exec(m, requested_path="/app/main")
    assert r["allowed"] is True
    r2 = check_exec(m, requested_path="/etc/passwd")
    assert r2["allowed"] is False
    # trusted
    m2 = parse_manifest({"app_id": "b", "version": "1", "tier": "trusted"})
    assert check_exec(m2)["allowed"] is True
    # untrusted
    m3 = parse_manifest({"app_id": "c", "version": "1", "tier": "untrusted"})
    assert check_exec(m3)["allowed"] is False
    assert check_exec(m3, allow_untrusted=True)["allowed"] is True
    # no manifest
    assert check_exec(None)["allowed"] is False
    assert check_exec(None, allow_untrusted=True)["allowed"] is True


def test_trust_parse_invalid():
    try:
        parse_manifest({"version": "1", "tier": "trusted"})
        assert False
    except ValueError:
        pass
    try:
        parse_manifest({"app_id": "a", "version": "1", "tier": "bogus"})
        assert False
    except ValueError:
        pass


def test_manifest_valid():
    data = {"name": "app", "version": "1.0", "entry": "main.py",
            "trust_tier": "manifest", "lifecycle": "borrowed",
            "dependencies": ["lib"], "metadata": {"k": 1}}
    m = validate_manifest(data)
    assert m.name == "app"
    assert m.trust_tier == "manifest"
    assert m.lifecycle == "borrowed"


def test_manifest_missing_required():
    try:
        validate_manifest({"name": "app"})
        assert False
    except ManifestError:
        pass


def test_manifest_unknown_field():
    try:
        validate_manifest({"name": "a", "version": "1", "entry": "e", "foo": 1})
        assert False
    except ManifestError:
        pass


def test_manifest_invalid_trust_tier():
    try:
        validate_manifest({"name": "a", "version": "1", "entry": "e", "trust_tier": "nope"})
        assert False
    except ManifestError:
        pass


def test_manifest_invalid_lifecycle():
    try:
        validate_manifest({"name": "a", "version": "1", "entry": "e", "lifecycle": "nope"})
        assert False
    except ManifestError:
        pass


def test_manifest_parse_json():
    m = parse_manifest_json('{"name":"a","version":"1","entry":"e"}')
    assert m.name == "a"
    try:
        parse_manifest_json("{bad")
        assert False
    except ManifestError:
        pass


def test_manifest_digest():
    d = compute_digest(b"hello")
    assert len(d) == 64


def test_miss_heatmap_record_and_top():
    h = MissHeatmap()
    h.record(image="game.exe", function="0x100", trap="T1", now=1.0)
    h.record(image="game.exe", function="0x100", trap="T1", now=1.0)
    h.record(image="app.exe", function="0x200", trap="T2", now=2.0)
    assert h.total_misses() == 3
    assert h.size() == 2
    top = h.top(1)
    assert top[0].count == 2
    assert h.by_image()["game.exe"] == 2
    assert h.by_trap()["T1"] == 2


def test_miss_heatmap_to_list_and_clear():
    h = MissHeatmap()
    h.record(image="g", function="f", trap="T1")
    lst = h.to_list()
    assert len(lst) == 1
    assert lst[0]["count"] == 1
    h.clear()
    assert h.size() == 0
