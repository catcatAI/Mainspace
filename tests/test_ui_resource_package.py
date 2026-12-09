import hashlib
import json

import pytest

from runtime.ui_resource_package import (
    PackageRef, UiPackageError, UiPackageIncompatibleError, UiPackageInvalidError,
    UiPackageNotFoundError, build_ui_package, main, resolve_ui_package,
)

SOURCE_HTML = (
    "<!doctype html><html lang=\"zh-Hant\"><head><style>"
    ":root { color-scheme: dark; font-family: system-ui, sans-serif; }"
    "body { background: #0b1220; color: #e5edf8; }"
    ".panel { border-radius: 12px; }"
    "</style></head><body>packaged-ui-marker"
    '<svg id="ms-icon-sprite" width="0" height="0">'
    '<symbol id="i-app" viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="16"/></symbol>'
    "</svg></body></html>\n"
)


@pytest.fixture
def built(tmp_path):
    source = tmp_path / "index.html"
    source.write_text(SOURCE_HTML, encoding="utf-8")
    out = tmp_path / "pkg"
    ref = build_ui_package(source, out)
    return out, ref


def test_build_and_resolve_round_trip(built):
    out, ref = built
    assert ref.package_id == "org.mainspace.default-ui"
    assert ref.version == "1.0.0"
    assert ref.entry_id == "system-ui"
    resolved = resolve_ui_package(out, ref)
    assert resolved.ref == ref
    assert resolved.asset_bytes.decode("utf-8") == SOURCE_HTML
    assert resolved.media_type == "text/html"
    # Unpinned resolution derives the same reference from the manifest.
    assert resolve_ui_package(out).ref == ref
    # String form round-trips.
    assert PackageRef.parse(str(ref)) == ref


def test_build_is_deterministic(tmp_path):
    source = tmp_path / "index.html"
    source.write_text(SOURCE_HTML, encoding="utf-8")
    first = build_ui_package(source, tmp_path / "a")
    second = build_ui_package(source, tmp_path / "b")
    assert first == second
    assert (tmp_path / "a" / "manifest.json").read_bytes() == (
        tmp_path / "b" / "manifest.json"
    ).read_bytes()


def test_tampered_asset_rejected(built):
    out, ref = built
    (out / "assets" / "index.html").write_bytes(b"tampered")
    with pytest.raises(UiPackageInvalidError):
        resolve_ui_package(out, ref)


def test_extra_manifest_field_rejected(built):
    out, _ref = built
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    manifest["unexpected"] = True
    (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(UiPackageInvalidError):
        resolve_ui_package(out)


def test_incompatible_contract_version_rejected(built):
    out, _ref = built
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    manifest["compatibility"]["ui_contract_versions"] = ["99"]
    (out / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, separators=(",", ":")), encoding="utf-8"
    )
    with pytest.raises(UiPackageIncompatibleError):
        resolve_ui_package(out)


def test_unknown_entry_and_traversal_rejected(built):
    out, ref = built
    wrong_entry = PackageRef(ref.package_id, ref.version, ref.manifest_sha256, "missing")
    with pytest.raises(UiPackageInvalidError):
        resolve_ui_package(out, wrong_entry)
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    manifest["entries"][0]["path"] = "../secret.html"
    (out / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, separators=(",", ":")), encoding="utf-8"
    )
    with pytest.raises(UiPackageInvalidError):
        resolve_ui_package(out)


def test_nonempty_dependencies_rejected(built):
    out, _ref = built
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    manifest["dependencies"] = {"required": {"other-package": "1.0.0"}, "optional": {}}
    (out / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, separators=(",", ":")), encoding="utf-8"
    )
    with pytest.raises(UiPackageInvalidError):
        resolve_ui_package(out)


def test_missing_package_not_found(tmp_path):
    with pytest.raises(UiPackageNotFoundError):
        resolve_ui_package(tmp_path / "absent")


def test_ref_mismatch_rejected(built):
    out, ref = built
    wrong = PackageRef(ref.package_id, "2.0.0", ref.manifest_sha256, ref.entry_id)
    with pytest.raises(UiPackageInvalidError):
        resolve_ui_package(out, wrong)


def test_cli_build_and_verify(tmp_path, capsys):
    source = tmp_path / "index.html"
    source.write_text(SOURCE_HTML, encoding="utf-8")
    out = tmp_path / "pkg"
    assert main(["build", "--source", str(source), "--out", str(out)]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["entry_id"] == "system-ui"
    assert main(["verify", "--package-dir", str(out),
                 "--reference", printed["reference"]]) == 0
    (out / "assets" / "index.html").write_bytes(b"broken")
    assert main(["verify", "--package-dir", str(out)]) == 1


def test_asset_hash_is_sha256_of_source(tmp_path):
    source = tmp_path / "index.html"
    source.write_text(SOURCE_HTML, encoding="utf-8")
    build_ui_package(source, tmp_path / "pkg")
    manifest = json.loads((tmp_path / "pkg" / "manifest.json").read_text(encoding="utf-8"))
    entry = manifest["entries"][0]
    assert entry["sha256"] == hashlib.sha256(SOURCE_HTML.encode("utf-8")).hexdigest()
    assert entry["size_bytes"] == len(SOURCE_HTML.encode("utf-8"))


def test_theme_entry_is_required_and_verified(built):
    out, ref = built
    resolved = resolve_ui_package(out, ref)
    assert resolved.profile_id == "default"
    theme_ref = PackageRef(ref.package_id, ref.version, ref.manifest_sha256, "theme")
    theme = resolve_ui_package(out, theme_ref)
    tokens = json.loads(theme.asset_bytes.decode("utf-8"))
    assert isinstance(tokens, dict)
    (out / "assets" / "theme.json").write_bytes(b"{}")
    with pytest.raises(UiPackageInvalidError):
        resolve_ui_package(out, ref)


def test_optional_entry_lazy_until_selected(built):
    out, ref = built
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    for entry in manifest["entries"]:
        if entry["entry_id"] == "theme":
            entry["required"] = False
    (out / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, separators=(",", ":")), encoding="utf-8"
    )
    (out / "assets" / "theme.json").write_bytes(b"tampered optional")
    # Default (document) resolution does not verify the optional theme entry.
    manifest_bytes = (out / "manifest.json").read_bytes()
    import hashlib as _hashlib
    digest = _hashlib.sha256(manifest_bytes).hexdigest()
    document_ref = PackageRef(ref.package_id, ref.version, digest, "system-ui")
    resolved = resolve_ui_package(out, document_ref)
    assert resolved.ref.entry_id == "system-ui"
    theme_ref = PackageRef(ref.package_id, ref.version, digest, "theme")
    with pytest.raises(UiPackageInvalidError):
        resolve_ui_package(out, theme_ref)


def test_missing_trust_or_tags_rejected(built):
    out, _ref = built
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    del manifest["trust"]
    (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(UiPackageInvalidError):
        resolve_ui_package(out)
    out2, _ref2 = built[0], _ref
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    manifest["trust"] = {"status": "unsigned-development", "signature": None}
    del manifest["entries"][0]["tags"]
    (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(UiPackageInvalidError):
        resolve_ui_package(out)
