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
