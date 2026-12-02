"""Phase 5 拆解器（軟體層）：使用成熟 Capstone 反組譯器。

- 反組譯 x86_64 位元組。
- 擷取函式邊界（以 call 目標 + 入口啟發式）。
- 產生 manifest（含 digest）。
- 回退驗證（雜湊比對）。
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from runtime.missheatmap import MissHeatmap
from typing import Any

try:
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64, CS_OPT_DETAIL
    _CAPSTONE_AVAILABLE = True
except Exception:  # noqa: BLE001
    _CAPSTONE_AVAILABLE = False
    Cs = None


@dataclass
class Instruction:
    address: int
    mnemonic: str
    op_str: str
    size: int
    bytes_hex: str


@dataclass
class Function:
    start: int
    end: int
    instructions: list[Instruction] = field(default_factory=list)

    @property
    def size(self) -> int:
        return self.end - self.start


TRAP_INSTRUCTION = 0xCC  # int3 (x86_64 trap slot)


@dataclass
class FunctionIR:
    name: str
    start: int
    end: int
    instructions: list[dict[str, Any]] = field(default_factory=list)
    call_targets: list[int] = field(default_factory=list)
    trap_slot: int = 0  # offset in patched binary where trap was inserted

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "start": self.start,
            "end": self.end,
            "size": self.end - self.start,
            "instruction_count": len(self.instructions),
            "call_targets": list(self.call_targets),
            "trap_slot": self.trap_slot,
            "instructions": list(self.instructions),
        }


def decompose_enabled() -> bool:
    """PERSONA_DECOMPOSE env flag (default True). Set to 'off'/'0'/'false' to disable."""
    v = os.environ.get("PERSONA_DECOMPOSE", "on").strip().lower()
    return v not in {"off", "0", "false", "no"}


def insert_traps(data: bytes, base_address: int, functions: list[Function]) -> tuple[bytes, list[tuple[int, int]]]:
    """Insert trap slots (int3) at function entry points.

    Returns (patched_data, trap_slots) where trap_slots is a list of
    (file_offset, original_byte) for restoration. The original byte at each
    function's first instruction is saved; the patched data has 0xCC at that
    position. If a function's start is outside the data range, it is skipped.
    """
    if not data:
        return (bytes(data), [])
    buf = bytearray(data)
    slots: list[tuple[int, int]] = []
    seen: set[int] = set()
    for f in functions:
        off = f.start - base_address
        if off < 0 or off >= len(buf):
            continue
        if off in seen:
            continue
        seen.add(off)
        slots.append((off, buf[off]))
        buf[off] = TRAP_INSTRUCTION
    return (bytes(buf), slots)


def restore_traps(data: bytes, trap_slots: list[tuple[int, int]]) -> bytes:
    """Restore original bytes at trap slot positions."""
    buf = bytearray(data)
    for off, orig in trap_slots:
        if 0 <= off < len(buf):
            buf[off] = orig
    return bytes(buf)


def generate_ir(data: bytes, base_address: int = 0) -> list[FunctionIR]:
    """Generate function-level IR from binary data.

    Each FunctionIR contains the function's instructions, call targets,
    and trap slot offset. This is a structured IR that can later be fed
    to a backend (LLVM/FEX) for code generation.
    """
    insns = disassemble(data, base_address)
    funcs = extract_functions(insns, base_address)
    irs: list[FunctionIR] = []
    for f in funcs:
        calls = []
        for ins in f.instructions:
            if ins.mnemonic == "call":
                op = ins.op_str.strip()
                if op.startswith("0x"):
                    try:
                        calls.append(int(op, 16))
                    except ValueError:
                        pass
        ir_insns = [
            {"address": i.address, "mnemonic": i.mnemonic,
             "op_str": i.op_str, "size": i.size, "bytes_hex": i.bytes_hex}
            for i in f.instructions
        ]
        irs.append(FunctionIR(
            name=f"sub_{f.start:x}",
            start=f.start,
            end=f.end,
            instructions=ir_insns,
            call_targets=calls,
            trap_slot=f.start - base_address,
        ))
    return irs


def decompose_with_traps(name: str, data: bytes, base_address: int = 0) -> dict[str, Any]:
    """Full decomposition with trap insertion and IR generation.

    Returns decompose() result plus trap_slots, patched_digest, and ir.
    """
    if not decompose_enabled():
        return {"name": name, "disabled": True, "reason": "PERSONA_DECOMPOSE=off"}
    result = decompose(name, data, base_address)
    insns = disassemble(data, base_address)
    funcs = extract_functions(insns, base_address)
    patched, slots = insert_traps(data, base_address, funcs)
    irs = generate_ir(data, base_address)
    result["trap_slots"] = [{"offset": off, "original_byte": orig} for off, orig in slots]
    result["trap_count"] = len(slots)
    result["patched_digest"] = compute_digest(patched)
    result["ir"] = [ir.to_dict() for ir in irs]
    result["ir_function_count"] = len(irs)
    return result


def capstone_available() -> bool:
    return _CAPSTONE_AVAILABLE


def disassemble(data: bytes, base_address: int = 0) -> list[Instruction]:
    if not _CAPSTONE_AVAILABLE:
        raise RuntimeError("capstone not available")
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("data must be bytes")
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    out: list[Instruction] = []
    for insn in md.disasm(bytes(data), base_address):
        out.append(Instruction(
            address=insn.address,
            mnemonic=insn.mnemonic,
            op_str=insn.op_str,
            size=insn.size,
            bytes_hex=insn.bytes.hex(),
        ))
    return out


def _call_targets(instructions: list[Instruction]) -> set[int]:
    targets: set[int] = set()
    for ins in instructions:
        if ins.mnemonic == "call":
            # op_str like "0x401000" or "sub_..."
            op = ins.op_str.strip()
            if op.startswith("0x"):
                try:
                    targets.add(int(op, 16))
                except ValueError:
                    pass
    return targets


def extract_functions(instructions: list[Instruction], base_address: int = 0) -> list[Function]:
    if not instructions:
        return []
    targets = _call_targets(instructions)
    # function starts: base + call targets within range
    starts = {base_address}
    addr_set = {i.address for i in instructions}
    for t in targets:
        if t in addr_set:
            starts.add(t)
    starts_sorted = sorted(s for s in starts if s in addr_set)
    # build functions: from each start to next start (or end)
    funcs: list[Function] = []
    for idx, s in enumerate(starts_sorted):
        end = starts_sorted[idx + 1] if idx + 1 < len(starts_sorted) else (instructions[-1].address + instructions[-1].size)
        members = [i for i in instructions if s <= i.address < end]
        if members:
            funcs.append(Function(start=s, end=end, instructions=members))
    if not funcs:
        funcs.append(Function(start=instructions[0].address,
                             end=instructions[-1].address + instructions[-1].size,
                             instructions=list(instructions)))
    return funcs


def compute_digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_manifest(name: str, data: bytes, version: str = "1.0",
                   entry: str = "") -> "Any":
    from runtime.manifest import AppManifest
    return AppManifest(
        name=name, version=version,
        entry=entry or f"{name}.bin",
        digest=compute_digest(data),
        arch="x86_64",
        abi_major=2, abi_minor=1,
        metadata={"size_bytes": len(data),
                  "instruction_count": None},
    )


def verify_rollback(original_digest: str, data: bytes) -> bool:
    return compute_digest(data) == original_digest


def decompose(name: str, data: bytes, base_address: int = 0) -> dict[str, Any]:
    insns = disassemble(data, base_address)
    funcs = extract_functions(insns, base_address)
    manifest = build_manifest(name, data)
    return {
        "name": name,
        "size": len(data),
        "instruction_count": len(insns),
        "function_count": len(funcs),
        "functions": [{"start": f.start, "end": f.end, "size": f.size,
                       "instruction_count": len(f.instructions)} for f in funcs],
        "digest": compute_digest(data),
        "manifest": manifest.to_dict(),
        "capstone_available": True,
    }




class DecompositionManager:
    """Phase 5: wraps decomposer + miss heatmap + re-decompose capability.

    - decompose(): initial decomposition with traps + IR.
    - record_miss(): record a miss for background re-decomposition.
    - re_decompose(): re-run decomposition (e.g. triggered by miss heatmap).
    - heatmap: MissHeatmap instance for miss aggregation.
    """

    def __init__(self) -> None:
        self.heatmap = MissHeatmap()
        self._images: dict[str, dict[str, Any]] = {}  # name -> last decompose result
        self._re_decompose_count: int = 0

    def decompose(self, name: str, data: bytes, base_address: int = 0) -> dict[str, Any]:
        result = decompose_with_traps(name, data, base_address)
        self._images[name] = result
        return result

    def record_miss(self, *, image: str, function: str, trap: str,
                    args_shape: str = "", now: float = 0.0,
                    sticky_rate: float = 0.0) -> None:
        self.heatmap.record(image=image, function=function, trap=trap,
                            args_shape=args_shape, now=now,
                            sticky_rate=sticky_rate)

    def re_decompose(self, name: str, data: bytes, base_address: int = 0) -> dict[str, Any]:
        """Re-run decomposition (background re-decompose triggered by misses)."""
        self._re_decompose_count += 1
        result = decompose_with_traps(name, data, base_address)
        self._images[name] = result
        return result

    def top_misses(self, n: int = 10) -> list:
        return self.heatmap.top(n)

    def total_misses(self) -> int:
        return self.heatmap.total_misses()

    def miss_by_image(self) -> dict[str, int]:
        return self.heatmap.by_image()

    def miss_by_trap(self) -> dict[str, int]:
        return self.heatmap.by_trap()

    def re_decompose_count(self) -> int:
        return self._re_decompose_count

    def get_last(self, name: str):
        return self._images.get(name)


__all__ = ["capstone_available", "disassemble", "extract_functions", "compute_digest",
           "build_manifest", "verify_rollback", "decompose", "Instruction", "Function",
           "TRAP_INSTRUCTION", "insert_traps", "restore_traps", "generate_ir",
           "FunctionIR", "decompose_with_traps", "decompose_enabled",
           "DecompositionManager"]
