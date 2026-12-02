from runtime.decomposer import (capstone_available, disassemble, extract_functions,
                               compute_digest, verify_rollback, decompose, build_manifest)


def test_capstone_available():
    assert capstone_available() is True


def test_disassemble_simple():
    # mov eax, 1; ret
    data = bytes([0xb8, 0x01, 0x00, 0x00, 0x00, 0xc3])
    insns = disassemble(data, 0x1000)
    assert len(insns) == 2
    assert insns[0].mnemonic == "mov"
    assert insns[1].mnemonic == "ret"
    assert insns[0].address == 0x1000


def test_disassemble_invalid_type():
    try:
        disassemble("no")
        assert False
    except TypeError:
        pass


def test_extract_functions():
    data = bytes([0xb8, 0x01, 0x00, 0x00, 0x00, 0xc3])
    insns = disassemble(data, 0x1000)
    funcs = extract_functions(insns, 0x1000)
    assert len(funcs) >= 1
    assert funcs[0].start == 0x1000


def test_compute_digest():
    d = compute_digest(b"hello")
    assert len(d) == 64


def test_verify_rollback():
    data = b"hello"
    dg = compute_digest(data)
    assert verify_rollback(dg, data) is True
    assert verify_rollback(dg, b"world") is False


def test_decompose():
    data = bytes([0xb8, 0x01, 0x00, 0x00, 0x00, 0xc3])
    r = decompose("testbin", data, 0x1000)
    assert r["capstone_available"] is True
    assert r["instruction_count"] == 2
    assert r["function_count"] >= 1
    assert r["digest"] == compute_digest(data)
    assert r["manifest"]["name"] == "testbin"


def test_build_manifest():
    data = b"abc"
    m = build_manifest("app", data)
    assert m.digest == compute_digest(data)
    assert m.arch == "x86_64"


def test_decompose_enabled_default():
    import os
    os.environ.pop("PERSONA_DECOMPOSE", None)
    from runtime.decomposer import decompose_enabled
    assert decompose_enabled() is True


def test_decompose_disabled():
    import os
    os.environ["PERSONA_DECOMPOSE"] = "off"
    from runtime.decomposer import decompose_enabled, decompose_with_traps
    assert decompose_enabled() is False
    data = bytes([0xb8, 0x01, 0x00, 0x00, 0x00, 0xc3])
    r = decompose_with_traps("t", data, 0x1000)
    assert r.get("disabled") is True
    os.environ.pop("PERSONA_DECOMPOSE", None)


def test_insert_traps():
    from runtime.decomposer import disassemble, extract_functions, insert_traps, restore_traps, TRAP_INSTRUCTION
    data = bytes([0xb8, 0x01, 0x00, 0x00, 0x00, 0xc3])
    insns = disassemble(data, 0x1000)
    funcs = extract_functions(insns, 0x1000)
    patched, slots = insert_traps(data, 0x1000, funcs)
    assert len(slots) >= 1
    assert patched[0] == TRAP_INSTRUCTION
    assert slots[0][1] == data[0]  # original byte saved
    # restore
    restored = restore_traps(patched, slots)
    assert restored == data


def test_insert_traps_empty():
    from runtime.decomposer import insert_traps
    patched, slots = insert_traps(b"", 0x1000, [])
    assert patched == b""
    assert slots == []


def test_generate_ir():
    from runtime.decomposer import generate_ir
    data = bytes([0xb8, 0x01, 0x00, 0x00, 0x00, 0xc3])
    irs = generate_ir(data, 0x1000)
    assert len(irs) >= 1
    d = irs[0].to_dict()
    assert d["start"] == 0x1000
    assert d["instruction_count"] == 2
    assert "instructions" in d
    assert "call_targets" in d


def test_decompose_with_traps():
    import os
    os.environ.pop("PERSONA_DECOMPOSE", None)
    from runtime.decomposer import decompose_with_traps
    data = bytes([0xb8, 0x01, 0x00, 0x00, 0x00, 0xc3])
    r = decompose_with_traps("t", data, 0x1000)
    assert r["capstone_available"] is True
    assert r["trap_count"] >= 1
    assert "trap_slots" in r
    assert "patched_digest" in r
    assert "ir" in r
    assert r["ir_function_count"] >= 1
    assert r["patched_digest"] != r["digest"]  # traps changed bytes


def test_restore_roundtrip():
    from runtime.decomposer import disassemble, extract_functions, insert_traps, restore_traps, compute_digest
    data = bytes([0x55, 0x48, 0x89, 0xe5, 0xb8, 0x01, 0x00, 0x00, 0x00, 0x5d, 0xc3])
    insns = disassemble(data, 0x2000)
    funcs = extract_functions(insns, 0x2000)
    patched, slots = insert_traps(data, 0x2000, funcs)
    restored = restore_traps(patched, slots)
    assert restored == data
    assert compute_digest(restored) == compute_digest(data)


def test_decomposition_manager():
    import os
    os.environ.pop("PERSONA_DECOMPOSE", None)
    from runtime.decomposer import DecompositionManager
    mgr = DecompositionManager()
    data = bytes([0xb8, 0x01, 0x00, 0x00, 0x00, 0xc3])
    r = mgr.decompose("img1", data, 0x1000)
    assert r["trap_count"] >= 1
    assert mgr.get_last("img1") is not None

    # record misses
    mgr.record_miss(image="img1", function="sub_1000", trap="gate_fs_open", now=1.0)
    mgr.record_miss(image="img1", function="sub_1000", trap="gate_fs_open", now=2.0)
    assert mgr.total_misses() == 2
    assert mgr.miss_by_image() == {"img1": 2}
    assert mgr.miss_by_trap() == {"gate_fs_open": 2}

    # re-decompose
    r2 = mgr.re_decompose("img1", data, 0x1000)
    assert r2["trap_count"] >= 1
    assert mgr.re_decompose_count() == 1

    # top misses
    top = mgr.top_misses(5)
    assert len(top) == 1
    assert top[0].count == 2
