from runtime.placement import classify, PlacementInput, TIER_FAST, TIER_CAPACITY


def test_r1_metadata_fast():
    d = classify(PlacementInput(intent="BULK", is_metadata=True))
    assert d.tier == TIER_FAST and d.rule == "R1"


def test_r2_latency_fast():
    d = classify(PlacementInput(intent="LATENCY", size=10))
    assert d.tier == TIER_FAST and d.rule == "R2"


def test_r3_regenerable_unused_capacity():
    d = classify(PlacementInput(intent="DURABLE", regenerable=True, access_30d=0))
    assert d.tier == TIER_CAPACITY and d.rule == "R3"


def test_r4_bulk_capacity():
    d = classify(PlacementInput(intent="BULK", size=100))
    assert d.tier == TIER_CAPACITY and d.rule == "R4"


def test_r4_large_sequential_capacity():
    d = classify(PlacementInput(intent="DURABLE", size=2 * 1024**3, sequential_ratio=0.9))
    assert d.tier == TIER_CAPACITY and d.rule == "R4"


def test_r5_durable_redundancy_fast():
    d = classify(PlacementInput(intent="DURABLE", durability=2, has_fast_redundancy=True))
    assert d.tier == TIER_FAST and d.rule == "R5"


def test_r5_durable_no_fast_redundancy_capacity():
    d = classify(PlacementInput(intent="DURABLE", durability=2, has_fast_redundancy=False))
    assert d.tier == TIER_CAPACITY and d.rule == "R5"


def test_r6_hot_fast():
    d = classify(PlacementInput(intent="DURABLE", access_30d=5, fast_space_available=True))
    assert d.tier == TIER_FAST and d.rule == "R6"


def test_r6_hot_fast_full_capacity():
    d = classify(PlacementInput(intent="DURABLE", access_30d=5, fast_space_available=False))
    assert d.tier == TIER_CAPACITY and d.rule == "R6_full"


def test_r7_default_capacity():
    d = classify(PlacementInput(intent="DURABLE", access_30d=1))
    assert d.tier == TIER_CAPACITY and d.rule == "R7"


def test_r1_before_r2():
    # metadata wins even for LATENCY
    d = classify(PlacementInput(intent="LATENCY", is_metadata=True))
    assert d.rule == "R1"


def test_r3_before_r4():
    # regenerable unused wins over bulk-ish
    d = classify(PlacementInput(intent="BULK", regenerable=True, access_30d=0))
    assert d.rule == "R3"


def test_placement_integrated_into_resmgr(tmp_path):
    from runtime.resmgr import ResMgr
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    out = r.place("o", "DURABLE", 10, is_metadata=True)
    assert out["ok"] is True
    assert out["tier"] == "fast"
    assert out["placement_rule"] == "R1"
    assert r._objects["o"]["placement_rule"] == "R1"


def test_placement_hot_no_space(tmp_path):
    from runtime.resmgr import ResMgr
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    out = r.place("o", "DURABLE", 10, access_30d=5, fast_space_available=False)
    assert out["tier"] == "capacity"
    assert out["placement_rule"] == "R6_full"
