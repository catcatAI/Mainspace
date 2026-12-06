import hashlib

import pytest

from runtime.assets import (
    AssetBudgetExceeded, AssetCatalog, AssetError, AssetIntegrityError,
    AssetLicenseError, AssetLicensePolicy, AssetLoader, AssetLoaderClosed, AssetManifest,
    AssetNotFound, LicenseProvenance, LicenseStatus, MemoryBlobStore,
)
from runtime.graph import NodeKind


PAYLOAD = b"Mainspace presentation asset: test image bytes"
DIGEST = hashlib.sha256(PAYLOAD).hexdigest()


def license(status=LicenseStatus.APPROVED, *, attribution_required=False, attribution=""):
    return LicenseProvenance(
        "CC0-1.0", "CC0 1.0", status,
        creator="Mainspace test fixture",
        source_uri="urn:mainspace:test-fixture",
        attribution=attribution,
        attribution_required=attribution_required,
        review_record_id="review:test-001" if status is LicenseStatus.APPROVED else "",
    )


def manifest(asset_id="wallpaper", version="1.0", *, payload=PAYLOAD,
             license_record=None, media_type="image/png", **kwargs):
    return AssetManifest(
        asset_id, version, hashlib.sha256(payload).hexdigest(), media_type,
        len(payload), license_record or license(), **kwargs,
    )


def loader_for(payload=PAYLOAD, **kwargs):
    store = MemoryBlobStore()
    store.put(payload)
    return AssetLoader(store, **kwargs)


def test_manifest_canonical_serialization_round_trips_with_schema_version():
    import json
    item = manifest(width=320, height=200, alt_text="wallpaper",
                    metadata=(("palette", "dark"),))
    encoded = item.to_bytes()
    restored = AssetManifest.from_bytes(encoded)
    assert restored == item
    assert restored.to_bytes() == encoded


def test_manifest_parser_rejects_unknown_fields_and_wrong_schema():
    import json
    item = manifest()
    value = json.loads(item.to_bytes())
    value["unexpected"] = True
    with pytest.raises(AssetError, match="fields"):
        AssetManifest.from_bytes(json.dumps(value).encode())
    value = json.loads(item.to_bytes())
    value["schema_version"] = 2
    with pytest.raises(AssetError, match="version"):
        AssetManifest.from_bytes(json.dumps(value).encode())


def test_asset_load_verifies_hash_and_length_and_converts_to_presentation_ref():
    store = MemoryBlobStore()
    digest = store.put(PAYLOAD)
    item = AssetManifest(
        "wallpaper", "1.0", digest, "image/png", len(PAYLOAD), license(),
        width=320, height=200, alt_text="Desktop wallpaper",
    )
    loaded = AssetLoader(store).load(item)
    assert loaded.payload == PAYLOAD
    ref = loaded.to_ref()
    assert ref.content_hash == digest
    assert ref.width == 320 and ref.height == 200
    assert ref.license_id == "CC0-1.0"
    graph_node = item.to_graph_node()
    assert graph_node.kind is NodeKind.ART_ASSET
    assert AssetManifest.from_graph_node(graph_node) == item


def test_catalog_resolves_exact_asset_version_only():
    catalog = AssetCatalog((manifest(version="1.0"), manifest(version="2.0")))
    assert catalog.resolve("wallpaper", "2.0").version == "2.0"
    with pytest.raises(AssetNotFound):
        catalog.resolve("wallpaper", "3.0")


def test_catalog_rejects_duplicate_identity_and_version():
    item = manifest()
    with pytest.raises(AssetError, match="duplicate"):
        AssetCatalog((item, item))


def test_loader_requires_approved_license_by_default():
    store = MemoryBlobStore()
    store.put(PAYLOAD)
    item = manifest(license_record=license(LicenseStatus.REVIEW_REQUIRED))
    with pytest.raises(AssetLicenseError, match="not approved"):
        AssetLoader(store).load(item)


def test_rejected_or_denied_license_is_never_loaded():
    store = MemoryBlobStore()
    store.put(PAYLOAD)
    rejected = manifest(license_record=license(LicenseStatus.REJECTED))
    with pytest.raises(AssetLicenseError):
        AssetLoader(store, license_policy=AssetLicensePolicy(
            allowed_statuses=frozenset(LicenseStatus))).load(rejected)


def test_attribution_requirement_is_enforced_in_manifest():
    with pytest.raises(AssetError, match="attribution"):
        license(attribution_required=True)


def test_per_asset_and_total_memory_budgets_are_enforced():
    store = MemoryBlobStore()
    store.put(PAYLOAD)
    item = manifest()
    with pytest.raises(AssetBudgetExceeded, match="per-asset"):
        AssetLoader(store, max_asset_bytes=len(PAYLOAD) - 1,
                    max_total_bytes=len(PAYLOAD)).load(item)
    loader = AssetLoader(store, max_asset_bytes=len(PAYLOAD),
                         max_total_bytes=len(PAYLOAD), max_loaded_assets=4)
    loader.load(item)
    with pytest.raises(AssetBudgetExceeded, match="total"):
        loader.load(manifest("second"))


def test_loaded_asset_count_budget_and_release_accounting():
    store = MemoryBlobStore()
    store.put(PAYLOAD)
    second_payload = b"second asset"
    second_digest = store.put(second_payload)
    first = manifest("first")
    second = AssetManifest("second", "1.0", second_digest, "image/png",
                           len(second_payload), license())
    loader = AssetLoader(store, max_asset_bytes=1024, max_total_bytes=1024,
                         max_loaded_assets=1)
    loader.load(first)
    assert loader.loaded_bytes == len(PAYLOAD)
    with pytest.raises(AssetBudgetExceeded, match="count"):
        loader.load(second)
    assert loader.release("first", "1.0") is True
    assert loader.loaded_bytes == 0
    loader.load(second)
    assert loader.release("missing", "1.0") is False


def test_missing_blob_is_reported_without_partial_cache_accounting():
    store = MemoryBlobStore()
    item = manifest()
    loader = AssetLoader(store)
    with pytest.raises(AssetNotFound):
        loader.load(item)
    assert loader.loaded_count == 0
    assert loader.loaded_bytes == 0


def test_blob_length_and_digest_mismatches_fail_integrity_check():
    class WrongReader:
        def get_blob_bounded(self, digest, max_bytes):
            return b"x" * len(PAYLOAD)

    item = manifest()
    with pytest.raises(AssetIntegrityError, match="SHA-256"):
        AssetLoader(WrongReader()).load(item)

    class ShortReader:
        def get_blob_bounded(self, digest, max_bytes):
            return b"x"

    with pytest.raises(AssetIntegrityError, match="length"):
        AssetLoader(ShortReader()).load(item)


def test_unsupported_media_type_is_rejected_before_blob_read():
    class NoRead:
        def get_blob_bounded(self, digest, max_bytes):
            raise AssertionError("blob should not be read")

    item = manifest(media_type="application/x-unknown")
    with pytest.raises(AssetError, match="unsupported"):
        AssetLoader(NoRead()).load(item)


def test_same_asset_version_cannot_be_rebound_to_different_manifest():
    store = MemoryBlobStore()
    store.put(PAYLOAD)
    loader = AssetLoader(store)
    loader.load(manifest())
    changed = manifest(payload=b"different bytes")
    with pytest.raises(AssetIntegrityError, match="rebound"):
        loader.load(changed)


def test_close_is_idempotent_and_prevents_future_loads():
    store = MemoryBlobStore()
    store.put(PAYLOAD)
    loader = AssetLoader(store)
    loader.load(manifest())
    loader.close()
    loader.close()
    assert loader.loaded_count == 0
    assert loader.loaded_bytes == 0
    with pytest.raises(AssetLoaderClosed):
        loader.load(manifest())


def test_manifest_rejects_invalid_dimensions_and_duplicate_metadata():
    with pytest.raises(AssetError, match="provided together"):
        manifest(width=10)
    with pytest.raises(AssetError, match="duplicate"):
        manifest(metadata=(("theme", "dark"), ("theme", "light")))


def test_graph_asset_node_rejects_manifest_or_hash_mismatch():
    from dataclasses import replace
    item = manifest()
    node = item.to_graph_node()
    altered = replace(node, content_hash="0" * 64)
    with pytest.raises(AssetIntegrityError, match="identity"):
        AssetManifest.from_graph_node(altered)


def test_manifest_parser_rejects_duplicate_json_keys():
    with pytest.raises(AssetError, match="duplicate"):
        AssetManifest.from_bytes(b'{"schema_version":1,"schema_version":1}')


def test_asset_catalog_resolves_asset_ref_and_rejects_supplied_alt_text_mismatch():
    item = manifest(alt_text="")
    catalog = AssetCatalog((item,))
    from runtime.presentation import AssetRef
    good = AssetRef(item.asset_id, item.content_hash, item.media_type,
                    item.byte_length, version=item.version)
    assert catalog.resolve_ref(good) is item
    bad = AssetRef(item.asset_id, item.content_hash, item.media_type,
                   item.byte_length, alt_text="unexpected label", version=item.version)
    with pytest.raises(AssetIntegrityError, match="alt_text"):
        catalog.resolve_ref(bad)
