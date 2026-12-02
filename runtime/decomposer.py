"""Phase 5 拆解器（軟體層）：使用成熟 Capstone 反組譯器。

- 反組譯 x86_64 位元組。
- 擷取函式邊界（以 call 目標 + 入口啟發式）。
- 產生 manifest（含 digest）。
- 回退驗證（雜湊比對）。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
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


__all__ = ["capstone_available", "disassemble", "extract_functions", "compute_digest",
           "build_manifest", "verify_rollback", "decompose", "Instruction", "Function"]
